"""Check ledgers in the East Fork example."""

from __future__ import annotations

import json
from copy import deepcopy
from types import SimpleNamespace

import pandas as pd
import pytest

from examples.east_fork.tests.fixtures import _trials
from examples.east_fork.tools.cost_metrics import (
    CHOICE,
    COLUMNS,
    KEY,
    SUMMARY,
    _block_means,
    _paired_ratios,
    _ratios,
    comparison_tables,
    cost_tables,
    program_summary,
    validate_costs,
)
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.ledgers import _accounts as ledgers_accounts
from examples.east_fork.tools.ledgers import (
    REQUIRED,
    _booking,
    _charge,
    _collect,
    _mode,
    _publish,
    _reuse_plan,
    _study_inputs,
    account,
    check_accounts,
    physical_record,
    reconcile,
    report,
    sizing,
)
from examples.east_fork.tools.prices import prepare_prices
from examples.east_fork.tools.rates import (
    DEFAULT_SCHEDULE,
    price_cases,
    price_settings,
    program_cases,
)
from examples.east_fork.tools.records import PLAN, SEEDS, check_paired_outcomes
from examples.east_fork.tools.verify import verify_review


def _plan(code, price, count=1):
    """Represent one or two fully treated one-acre units with a common offer seed.

    Parameters
    ----------
    code : int
        Practice on every placement.
    price : float
        Payment for each acre.
    count : int, optional
        Number of consecutive fields funded.

    Returns
    -------
    dict
        Physical and payment fields consumed by the accounting checks.
    """
    placements = []
    for i in range(1, count + 1):
        design = dict(family="infield", cost_quantity_ha=ACRE_HA, treated=[dict(pid=str(i), fraction=1.)])
        placements.append(dict(placement_id=i, pid=str(i), cps=code, cost_usd=price, design=design))
    return dict(landscape_sha256="fields", placements=placements, total_cost_usd=count * price,
                stop_reason="budget_limit", seed=2**63 + 1)


def test_fixed_payment_and_reenrollment():
    """Reprice the county fields separately from enrolling a shorter affordable prefix."""
    key = (1, "uniform", "budget", 590, 1)
    cases = price_settings(all_programs=True)
    schedules, bookings = {}, {}
    for name, price, count in ((DEFAULT_SCHEDULE, 25.22, 2), ("nutrient_369", 33.14, 1)):
        schedules[name] = dict(cases[name], budget_usd=60.)
        inv = _plan(590, price, count)
        bookings[name] = {key: _booking(inv, 590, price / ACRE_HA, name)}
    ledger = ledgers_accounts(bookings, schedules)
    high = ledger[ledger.price_case == "nutrient_369"].set_index("experiment")
    fixed, new = high.loc["same_treatment"], high.loc["reenroll"]
    assert fixed.ordered_pids == "1 2" and fixed.evaluated_price_case == DEFAULT_SCHEDULE
    assert (fixed.booked_usd, fixed.public_usd, fixed.overrun_usd) == (50.44, 66.28, 6.28)
    assert new.ordered_pids == "1" and new.evaluated_price_case == "nutrient_369"
    assert (new.public_usd, new.gross_usd, new.unspent_usd) == (33.14, 32.07, 26.86)
    assert fixed.gross_usd == 2 * new.gross_usd and new.acre_change_from_county == -1.
    assert not fixed.changed_treatment and new.changed_treatment
    assert ledger.net_farm_usd.isna().all()
    same = _booking(_plan(590, 33.14, 2), 590, 33.14 / ACRE_HA, "repriced")
    assert same[2] == fixed.physical_sha256 != new.physical_sha256
    bookings["nutrient_369"][key][0]["seed"] += 1
    with pytest.raises(ValueError, match="physical draw"):
        ledgers_accounts(bookings, schedules)


def test_booking_checks_each_placement():
    """Reject a balanced total that hides wrong field payments or treatment fractions."""
    inv = _plan(329, 18.15, 2)
    first, last = inv["placements"]
    first["cost_usd"], last["cost_usd"] = 18.14, 18.16
    with pytest.raises(ValueError, match="payment"):
        _booking(inv, 329, 18.15 / ACRE_HA, "wrong charges")
    first["cost_usd"] = last["cost_usd"] = 18.15
    last["design"]["treated"][0]["fraction"] = .5
    with pytest.raises(ValueError, match="placement"):
        _booking(inv, 329, 18.15 / ACRE_HA, "partial")


def _comparison():
    """Supply two independent blocks with hand-computed package estimates.

    Returns
    -------
    tuple
        Plan ledger, signed annual data, rates, block metrics and paired estimates.
    """
    name = DEFAULT_SCHEDULE
    schedules = {name: price_settings()[name]}
    plans, rows, metrics, estimates = {}, [], [], []
    common = dict(price_case=name, case="susceptible", pollutant="TP")
    for code, price, effects in ((329, 18.15, (-2., 6.)), (340, 65.91, (-1., 1.)), (590, 25.22, (3., 9.))):
        for block, effect in enumerate(effects, 1):
            key = (block, "uniform", "budget", code, 1)
            plans[key] = _booking(_plan(code, price), code, price / ACRE_HA, str(key))
            rows.append(dict(**common, rule="uniform", limit="budget", cps=code, block=block, inventory=1,
                             landscape_id=1, response_id=1, replicate_id=1, avoided_kg_yr=effect))
            metrics.append(dict(**common, block=block, strategy=f"uniform_budget_{code}", n_inventories=1,
                                n_evaluations=1, mean_avoided_kg_yr=effect, mean_public_usd=price,
                                target_kg_yr=5., target_fraction=float(effect >= 5.), affordable_fraction=1.,
                                joint_fraction=float(effect >= 5.)))
    # Package paired estimates are lower CPS minus higher CPS in avoided mass.
    for left, right, mean, se in ((329, None, 2., 4.), (340, None, 0., 1.), (590, None, 6., 3.),
                                  (329, 340, 2., 3.), (329, 590, -4., 1.), (340, 590, -6., 2.)):
        estimates.append(dict(**common, left=f"uniform_budget_{left}", right=f"uniform_budget_{right}" if right else "",
                              mean_avoided_kg_yr=mean, mcse_kg_yr=se))
    ledger = ledgers_accounts({name: plans}, schedules)
    return ledger, {name: pd.DataFrame(rows)}, schedules, pd.DataFrame(metrics[::-1]), pd.DataFrame(estimates)


def test_signed_price_ratios_and_paired_direction():
    """Include the adverse block and preserve the sign and covariance of the 590 minus 329 gap."""
    table, gaps, blocks = reconcile(*_comparison())
    assert len(blocks) == 6
    table = table.set_index("cps")
    assert table.at[329, "public_usd_kg"] == pytest.approx(18.15 / 2)
    assert table.at[329, "adverse_share"] == table.at[329, "joint_fraction"] == .5
    assert pd.isna(table.at[340, "public_usd_kg"])
    pair = gaps.set_index(["left_cps", "right_cps"]).loc[590, 329]
    assert (pair.mean_kg_yr, pair.mcse_kg_yr) == (4., 1.)
    assert pair.public_gap_usd_kg == pytest.approx(25.22 / 6 - 18.15 / 2)
    assert pair.public_gap_mcse_usd_kg == pytest.approx(18.15 - 25.22 / 12)


def test_inconsistent_native_estimates():
    """Reject missing blocks, changed costs and a reversed sign in the package report."""
    ledger, frames, schedules, metrics, estimates = _comparison()
    with pytest.raises(ValueError, match="Incomplete"):
        reconcile(ledger, frames, schedules, metrics.iloc[1:], estimates)
    with pytest.raises(ValueError, match="public_usd"):
        reconcile(ledger, frames, schedules, metrics.assign(mean_public_usd=metrics.mean_public_usd + .01), estimates)
    estimates.loc[estimates.mean_avoided_kg_yr == -4., "mean_avoided_kg_yr"] = 4.
    with pytest.raises(ValueError, match="mean_kg_yr"):
        reconcile(ledger, frames, schedules, metrics, estimates)


def test_price_index_and_report_protection(tmp_path):
    """Recognize exact payment schedules and refuse a changed rate or a report overwrite.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary experiment directory.
    """
    assert _mode(price_settings()) == "funding"
    assert _mode(price_settings(all_programs=True)) == "all_programs"
    cases = price_settings(nutrient_prices=True)
    assert _mode(cases) == "nutrient_prices"
    rate = cases["fivemile_ratio"]["pricing"]["rates"]["590"]
    rate["public_usd_ac"] = round(rate["public_usd_ac"], 2)
    with pytest.raises(ValueError, match="saved prices"):
        _mode(cases)
    (tmp_path / "report").mkdir()
    with pytest.raises(FileExistsError):
        report(tmp_path)


def test_paired_sizing_uses_whole_blocks():
    """Use a fresh design, count both members of a pair and withhold zero-spread forecasts."""
    _, gaps, _ = reconcile(*_comparison())
    pair = gaps.query("left_cps == 590 and right_cps == 329").copy()
    pair["draws"] = 32
    # Variance is two. A 0.75 kg/yr precision target needs four complete new blocks.
    plan = sizing(pair, "TP", .75)
    assert plan.fresh_blocks.item() == 4 and plan.pair_evaluations.item() == 128
    assert sizing(pair, "TP", 100.).fresh_blocks.item() == 2
    assert sizing(pair.assign(sd_kg_yr=0.), "TP", 1.).fresh_blocks.isna().all()
    for invalid in (0., -1., float("nan"), float("inf")):
        with pytest.raises(ValueError, match="MCSE"):
            sizing(pair, "TP", invalid)


def test_portable_study_inputs(tmp_path):
    """Bind the actual plan assets to the corresponding schedule after moving a review.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Simulated study directory before packaging.
    """
    relative = (tmp_path / "price_2864/budget/combined").relative_to(tmp_path)
    plan = {"configuration_sha256": {r"C:\run\study_combined.yaml": "config"},
            "assets": {"costs": [{"path": "/study/payments.csv", "sha256": "rate"}]}}
    prepared = {"price_2864/budget/study_combined.yaml": "config", "price_2864/budget/payments.csv": "rate"}
    _study_inputs(plan, relative, prepared)
    prepared["price_2864/budget/payments.csv"] = "different rate"
    with pytest.raises(ValueError, match="payments.csv"):
        _study_inputs(plan, relative, prepared)


def test_repricing_and_prefix_integrity():
    """Keep all placement and connection metadata when comparing costs."""
    inv = dict(landscape_sha256="domain", total_cost_usd=62.85, stop_reason="budget_limit",
               placements=[dict(pid="11", cps=340, placement_id=1, cost_usd=62.85,
                                design=dict(cost_quantity_ha=ACRE_HA, treated=[dict(pid="11", fraction=1.)]))])
    key = (1, "uniform", "budget", 340, 1)
    old = {key: (inv, "booked", "physical")}
    cases = price_cases(63.)
    fixed = account(old, old, "county_standard", cases["county_standard"], "same_treatment", 1400.).iloc[0]
    assert (fixed.public_usd, fixed.gross_usd, fixed.overrun_usd, fixed.unspent_usd) == (65.91, 83.80, 2.91, 0.)
    changed = deepcopy(inv)
    changed["total_cost_usd"] = changed["placements"][0]["cost_usd"] = 65.91
    assert physical_record(changed) == physical_record(inv)
    newer = {key: (changed, "new price", "physical")}
    with pytest.raises(ValueError, match="cap"):
        account(newer, old, "county_standard", cases["county_standard"], "reenroll", 1400.)
    for item in ("landscape", "fraction", "quantity"):
        other = deepcopy(changed)
        design = other["placements"][0]["design"]
        if item == "landscape":
            other["landscape_sha256"] = "different network"
        elif item == "fraction":
            design["treated"][0]["fraction"] = .9
        else:
            design["cost_quantity_ha"] += .1
        assert physical_record(other) != physical_record(inv)
        data = {key: (other, "changed", "different")}
        for mode in ("same_treatment", "reenroll"):
            with pytest.raises(ValueError, match="treatment, landscape"):
                account(data, old, "coverage_target", cases["coverage_target"], mode, 1400.)
    assert inv["placements"][0]["cost_usd"] == 62.85


def test_policy_cases():
    """Distinguish cap changes, subsidy sensitivities and gross-only stress."""
    prices = price_cases(87990.)
    assert prices["coverage_target"]["budget_usd"] == 92274.
    assert all(item["budget_usd"] == 87990. for k, item in prices.items() if k != "coverage_target")
    assert prices["gross_stress"]["gross_factor"] == 1.1
    assert prices["gross_stress"]["pricing"] == prices["county_standard"]["pricing"]
    altered = prices["nutrient_369"]["pricing"]["rates"]
    county = prices["county_standard"]["pricing"]["rates"]
    assert all(altered[k] == county[k] for k in ("329", "340"))
    assert altered["590"]["public_usd_ac"] == 33.14
    assert altered["590"]["resource_usd_ac"] == county["590"]["resource_usd_ac"] == 32.07


def _accounts():
    """Reprice an acre at all payments and remove it where it no longer fits.

    Returns
    -------
    tuple
        Shuffled plan ledger with both experiments, limits and price settings.
    """
    design = dict(public_budget_usd=26., area_limit_acres=1.)
    schedules = program_cases(26.)
    rows = []
    for name, schedule in schedules.items():
        for experiment in ("same_treatment", "reenroll"):
            for limit in ("matched", "budget"):
                matched = limit == "matched"
                price = schedule["pricing"]["rates"]["590"]["public_usd_ac"]
                empty = experiment == "reenroll" and not matched and price > 26
                public, gross = (0., 0.) if empty else (price, 32.07)
                rows.append(dict(block=1, inventory=1, rule="uniform", cps=590, limit=limit,
                                 price_case=name, experiment=experiment, count=int(not empty),
                                 ordered_pids=None if empty else "51", physical_sha256="empty" if empty else "full",
                                 acres=0. if empty else 1., crop_ha=0. if empty else ACRE_HA,
                                 booked_usd=public if experiment == "reenroll" else 25.22,
                                 public_usd=public, gross_usd=gross, changed_from_county=empty,
                                 benchmark_residual_usd=round(gross - public, 2), net_farm_usd=None,
                                 area_limit_acres=1. if matched else None, budget_usd=None if matched else 26.,
                                 unspent_usd=None if matched else round(max(0., 26 - public), 2),
                                 overrun_usd=None if matched else round(max(0., public - 26), 2)))
    return pd.DataFrame(rows).sample(frac=1, random_state=123), design, schedules


def test_funding_identities():
    """Keep fixed overruns, negative residuals and no enrollment distinct."""
    ledger, design, schedules = _accounts()
    check_accounts(ledger, design, schedules)
    cases = [
        (0, "unspent_usd", 0., "matched area"),
        (0, "area_limit_acres", .5, "matched area"),
        (0, "crop_ha", 1., "acreage"),
        (1, "gross_usd", 57.29, "field rates"),
        (6, "public_usd", 28.65, "Conflicting"),
        (1, "benchmark_residual_usd", 0., "residual"),
        (1, "net_farm_usd", 0., "farm costs"),
        (5, "overrun_usd", 0., "overrun"),
        (5, "booked_usd", 28.64, "Booked payment"),
        (6, "ordered_pids", "52", "county plan"),
        (7, "unspent_usd", 0., "balance"),
        (7, "changed_from_county", False, "county plan"),
    ]
    for index, field, value, message in cases:
        bad = ledger.copy()
        bad.loc[index, field] = value
        with pytest.raises(ValueError, match=message):
            check_accounts(bad, design, schedules)
    with pytest.raises(ValueError, match="one account"):
        check_accounts(pd.concat([ledger, ledger.loc[[1]]]), design, schedules)


def test_separate_placement_rounding():
    """Two half-cent placements cost two cents even though their total rounds to one."""
    assert _charge(.02, 5., .002, 2) == 2
    assert _charge(.01, 5., .001, 1) == 1
    with pytest.raises(ValueError, match="placement rounding"):
        _charge(.03, 5., .002, 2)
    with pytest.raises(ValueError, match="placement rounding"):
        _charge(.005, 5., .001, 1)


def test_price_selection(tmp_path):
    """Keep only the county case and two one-factor price sensitivities.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Unused destination for the rejected mode combination.
    """
    cases = program_cases(142.37)
    assert list(cases) == ["county_standard", "price_2864", "nutrient_369"]
    for case, payment in zip(cases.values(), (25.22, 28.64, 33.14), strict=True):
        rates = case["pricing"]["rates"]
        assert case["budget_usd"] == 142.37 and case["gross_factor"] == 1.
        assert [rates[str(k)]["public_usd_ac"] for k in (329, 340, 590)] == [18.15, 65.91, payment]
        assert rates["590"]["resource_usd_ac"] == 32.07 and rates["590"]["scenario"] == 370
    with pytest.raises(ValueError, match="only one"):
        prepare_prices(tmp_path / "conflict", all_programs=True, nutrient_prices=True)
    assert not (tmp_path / "conflict").exists()


def test_all_program_report(tmp_path):
    """Check a 24-program ledger against the annual records and its published tables.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary report folder.
    """
    schedules = price_settings(all_programs=True)
    trials = _trials(full=True)
    bookings, frames = {}, {}
    for name, settings in schedules.items():
        plans = {}
        for key in trials[PLAN].drop_duplicates().itertuples(index=False, name=None):
            _, _, limit, code, _ = key
            rate = settings["pricing"]["rates"][str(code)]
            inventory = _plan(code, rate["public_usd_ac"])
            inventory["stop_reason"] = "placement_limit" if limit == "matched" else "eligibility_exhausted"
            plans[key] = _booking(inventory, code, rate["public_usd_ha"], str(key))
        bookings[name] = plans
    ledger = ledgers_accounts(bookings, schedules)
    summary = program_summary(ledger, schedules, 2, 2)
    assert len(summary) == 72 and summary.plans.eq(4).all()
    stops = ["exhausted_eligible", "stopped_at_area", "stopped_at_budget"]
    assert summary[stops].sum(axis=1).eq(4).all()
    with pytest.raises(ValueError, match="24-program"):
        program_summary(ledger.iloc[1:], schedules, 2, 2)
    cols = ["public_usd", "crop_ha", "inventory_sha256"]
    for name, plans in ledger[ledger.experiment == "reenroll"].groupby("price_case"):
        frames[name] = trials.drop(columns=cols).merge(
            plans[[*PLAN, *cols, "physical_sha256"]], on=PLAN, validate="many_to_one")
    table, gaps, blocks = cost_tables(*comparison_tables(ledger, frames, schedules), schedules)
    assert len(table) == 864 and len(gaps) == 756 and len(blocks) == 2 * len(table)
    assert table.mean_net_farm_usd.isna().all() and table.net_farm_usd_kg.isna().all()
    assert set(gaps.loc[gaps.limit == "prior", "left_cps"]) == {340}
    assert gaps.change_mean_kg_yr.eq(0).all()
    nutrient = table.query("cps == 590 and limit == 'budget' and rule == 'uniform' "
                           "and case == 'susceptible' and pollutant == 'TP'")
    assert nutrient.mean_public_usd.nunique() == 3 and nutrient.mean_gross_usd.nunique() == 1
    assert nutrient.mean_avoided_kg_yr.nunique() == 1
    _publish(tmp_path, schedules, _mode(schedules), {}, ledger, frames, table, gaps, blocks, studies={}, holdout=None)
    verify_review(tmp_path, REQUIRED)
    meta = json.loads((tmp_path / "manifest.json").read_bytes())
    assert meta["evaluations"] == 4 * 24 * 4 * len(schedules)
    assert meta["validation_status"] == "pending" and pd.read_csv(tmp_path / "validation.csv").empty
    assert len(pd.read_csv(tmp_path / "primary_tp.csv")) == 9
    annual = pd.read_csv(tmp_path / "annual.csv.gz", dtype=dict.fromkeys(SEEDS, str))
    assert set(annual.evaluation_seed) == {str(2**64 - i) for i in range(1, 5)}
    (tmp_path / "practice_gaps.csv").write_bytes(b"edited")
    with pytest.raises(ValueError, match="practice_gaps"):
        verify_review(tmp_path, REQUIRED)


def test_unpaired_payments():
    """Reject changes to shared draws or outcomes for an unchanged physical plan."""
    data = _trials()
    data["physical_sha256"] = data.inventory_sha256
    with pytest.raises(ValueError, match="Unpaired"):
        check_paired_outcomes(data, data.assign(response_seed="0"))
    with pytest.raises(ValueError, match="Incomplete annual"):
        check_paired_outcomes(data, data.iloc[1:])
    with pytest.raises(ValueError, match="Identical treatments"):
        check_paired_outcomes(data, data.assign(avoided_kg_yr=data.avoided_kg_yr + 1))


def _sample():
    """Make two independent blocks with both positive and nonpositive means.

    Returns
    -------
    pandas.DataFrame
        A pair with a shared error term and a practice with no mean benefit.
    """
    rows = []
    # Both positive practices have exactly the same linearized error.
    for code, y, cost in ((329, [1., 3.], [8., 12.]), (590, [2., 6.], [10., 6.]),
                          (340, [-1., 1.], [9., 9.])):
        for i in range(2):
            rows.append(dict(price_case="county_standard", case="susceptible", rule="uniform",
                             limit="budget", pollutant="TP", cps=code, block=i + 1,
                             public_usd=cost[i], gross_usd=cost[i] * 2, avoided_kg_yr=y[i],
                             zero_share=0., adverse_share=float(y[i] < 0)))
    return pd.DataFrame(rows)


def test_paired_cost_ratios():
    """Recover a ratio of means, covariance and cancellation in the paired contrast."""
    rows = _sample()
    summary, terms = _ratios(rows.sample(frac=1, random_state=5))
    lookup = summary.set_index("cps")
    a = lookup.loc[329]
    assert a.public_usd_kg == 5 and a.gross_usd_kg == 10
    assert a.public_mcse_usd_kg == pytest.approx(1.5)
    assert a.ratio_status == "uncertain" and a.forgone_kg_yr == 2.
    assert lookup.at[590, "public_mcse_usd_kg"] == pytest.approx(1.5)
    zero = lookup.loc[340]
    assert zero.ratio_status == "near_zero" and zero.nonpositive_share == .5
    assert pd.isna(zero.public_usd_kg) and pd.isna(zero.gross_mcse_usd_kg)
    labels = summary[CHOICE].iloc[0].to_dict()
    gaps = pd.DataFrame([dict(labels, left_cps=590, right_cps=c) for c in (329, 340)])
    combined = _paired_ratios(gaps, summary, terms).set_index("right_cps")
    assert combined.at[329, "public_gap_usd_kg"] == -3
    assert combined.at[329, "gross_gap_usd_kg"] == -6
    assert combined.at[329, "public_gap_mcse_usd_kg"] == pytest.approx(0.)
    assert pd.isna(combined.at[340, "public_gap_usd_kg"])
    assert pd.isna(combined.at[340, "gross_gap_mcse_usd_kg"])


def test_adverse_and_single_repeat():
    """Never divide by an adverse or negligible mean and withhold single-block MCSE."""
    data = _sample().query("block == 1").copy()
    data.loc[data.cps == 590, "avoided_kg_yr"] = 1e-12
    summary, _ = _ratios(data)
    lookup = summary.set_index("cps")
    assert lookup.at[340, "ratio_status"] == "adverse" and lookup.at[590, "ratio_status"] == "near_zero"
    assert lookup.at[329, "ratio_status"] == "one_block" and lookup.at[329, "public_usd_kg"] == 8.
    assert lookup.loc[[340, 590], ["gross_usd_kg", "public_usd_kg"]].isna().all().all()
    assert summary.public_mcse_usd_kg.isna().all()


def test_inventory_weight_and_regret():
    """Retain adverse outcomes and distinguish a fixed choice from hindsight."""
    accounts, draws = [], []
    for code in (329, 590):
        for inventory in (1, 2):
            key = dict(rule="area", limit="budget", block=1, inventory=inventory, cps=code)
            for mode in ("reenroll", "same_treatment"):
                paid = inventory * (10 if mode == "reenroll" else 12)
                accounts.append(dict(key, experiment=mode, price_case="test", public_usd=paid, gross_usd=24,
                                     acres=5, unspent_usd=24 - paid, overrun_usd=0, benchmark_residual_usd=24 - paid))
            effects = [-1, 0, 4, 5] if code == 329 else [2, 2, 2, 2]
            for replicate in (1, 2):
                draws.append(dict(key, case="combined", pollutant="TP", landscape_id=1, response_id=1,
                                  replicate_id=replicate, public_usd=999,
                                  avoided_kg_yr=effects[2 * inventory + replicate - 3]))
    costs = pd.DataFrame(accounts)
    frame = pd.DataFrame(draws)
    blocks = _block_means(costs, {"test": frame})
    assert len(blocks) == 2 and not blocks.duplicated([*KEY, "block"]).any()
    summary, _ = _ratios(blocks)
    r = summary.set_index("cps").loc[329]
    assert r.mean_public_usd == 15 and r.mean_fixed_public_usd == 18
    assert r.mean_avoided_kg_yr == 2. and r.public_usd_kg == 7.5
    assert r.adverse_share == r.zero_share == .25
    assert r.forgone_kg_yr == 0 and r.mean_regret_kg_yr == 1.25
    more = pd.concat([frame, frame.assign(replicate_id=frame.replicate_id + 2)])
    pd.testing.assert_frame_equal(blocks, _block_means(costs, {"test": more}))
    with pytest.raises(ValueError, match="Missing program cost"):
        _block_means(costs.loc[costs.cps == 590], {"test": frame})


def _row(label, **values):
    """Make a fictional held-out cover crop invoice.

    Parameters
    ----------
    label : str
        Pseudonymous record and farm identifier.
    **values : dict
        Overrides to the default input fields.

    Returns
    -------
    dict
        One complete comparison with optional predictive interval.
    """
    row = dict(evaluation_id=label, holdout_unit="farm", holdout_id=label, held_out=True,
               cps=340, price_year=2025, evidence="invoice", cost_basis="gross", scope="drill",
               predicted_usd=120, observed_usd=100, nominal_coverage="", lower_usd="", upper_usd="")
    return dict(row, **values)


def test_holdout_summary(tmp_path):
    """Separate obligations, bids and invoices, including invoices without intervals.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for a fictional external validation sample.
    """
    rows = [_row("001", nominal_coverage=.9, lower_usd=100, upper_usd=125),
            _row("002", nominal_coverage=.9, lower_usd=60, upper_usd=90, predicted_usd=70),
            _row("003", predicted_usd=101), _row("004", evidence="bid", holdout_id="001"),
            _row("005", evidence="obligation", cost_basis="public", predicted_usd=0),
            _row("006", price_year=2026), _row("007", scope="terminate"), _row("008", cps=329),
            _row("009", holdout_unit="project"), _row("010", holdout_unit="year", holdout_id="2024")]
    path = tmp_path / "observations.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    data, scores = validate_costs(path)
    assert list(data) == COLUMNS and list(scores) == SUMMARY
    assert data.holdout_id.iloc[0] == "001" and len(scores) == 8
    invoice = scores.loc[scores.n.eq(3)].iloc[0]
    assert invoice.predicted_usd == 291 and invoice.observed_usd == 300 and invoice.bias_usd == -9
    assert invoice.median_error_usd == 1 and invoice.median_absolute_error_usd == 20
    assert invoice.n_intervals == 2 and invoice.nominal_coverage == .9 and invoice.coverage == .5
    assert scores.loc[scores.n.eq(1), ["coverage", "nominal_coverage"]].isna().all().all()
    assert scores.loc[scores.evidence.eq("obligation"), "bias_usd"].item() == -100


def test_no_holdout_data(tmp_path):
    """No external evidence produces headers only.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for an empty input template.
    """
    data, summary = validate_costs()
    assert data.empty and summary.empty
    path = tmp_path / "empty.csv"
    data.to_csv(path, index=False)
    empty, scores = validate_costs(path)
    assert empty.empty and scores.empty and list(empty) == COLUMNS and list(scores) == SUMMARY


def test_invalid_holdouts(tmp_path):
    """Reject leakage, double counting, unmatched cost bases and invalid interval claims.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Folder for intentionally invalid evidence.
    """
    path = tmp_path / "invalid.csv"
    first = _row("one", nominal_coverage=.8, lower_usd=90, upper_usd=150)
    for change in (dict(held_out=False), dict(holdout_unit="field"), dict(holdout_id="one"),
                   dict(evaluation_id="one"), dict(cost_basis="public"), dict(evidence="obligation"),
                   dict(evidence="estimate"), dict(scope="  "), dict(cps=313), dict(price_year=""),
                   dict(holdout_unit="year"), dict(predicted_usd="NaN"), dict(observed_usd=-1),
                   dict(predicted_usd="inf"), dict(lower_usd=0), dict(nominal_coverage=.9),
                   dict(nominal_coverage=.8, lower_usd=110, upper_usd=90),
                   dict(nominal_coverage=80, lower_usd=90, upper_usd=110),
                   dict(nominal_coverage=.95, lower_usd=80, upper_usd=140)):
        pd.DataFrame([first, _row("two", **change)]).to_csv(path, index=False)
        with pytest.raises(ValueError):
            validate_costs(path)
    pd.DataFrame([first]).drop(columns="held_out").to_csv(path, index=False)
    with pytest.raises(ValueError, match="columns"):
        validate_costs(path)

def test_reuse_requires_full_physical_identity():
    """Equal acreage cannot justify reusing a map, seed, order or susceptibility change."""
    base = _booking(_plan(590, 25.22, 2), 590, 25.22 / ACRE_HA, "base")
    higher = _booking(_plan(590, 33.14, 2), 590, 33.14 / ACRE_HA, "higher")
    assert _reuse_plan(base, higher) == higher
    for key in ["order", "seed", "landscape", "design"]:
        target = deepcopy(higher[0])
        if key == "order":
            target["placements"].reverse()
        elif key == "seed":
            target["seed"] += 1
        elif key == "landscape":
            target["landscape_sha256"] = "different"
        else:
            target["placements"][0]["design"]["new_attribute"] = 1
        with pytest.raises(ValueError, match="Cannot reuse"):
            _reuse_plan(base, _booking(target, 590, 33.14 / ACRE_HA, "changed"))

def test_rebooked_annual_trace(tmp_path):
    """Preserve the evaluated payment, source and seeds while booking the new matched rate.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Simulated source directory for a verified county response.
    """
    source = _plan(590, 25.22)
    key = (1, "uniform", "matched", 590, 1)
    target = _booking(_plan(590, 33.14), 590, 33.14 / ACRE_HA, "new")
    rates = {name: values["pricing"]["rates"] for name, values in program_cases(87990.).items()}
    draws = dict(landscape_seed=3, response_seed=4, bmp_fail_rate=.15)
    data = SimpleNamespace(
        manifest_sha256="native", manifest={"sampled_parameters": {"1": draws}},
        configuration={"experiment": {"parameter_sets": 1, "parameter_draws": {"landscape_seed": {"values": [3]}}}},
        inventories={1: source},
        records=[dict(realization_id=1, total_cost_usd=25.22, inventory_sha256="original",
                      parameter_set_id=1, replicate_id=1, inventory_seed=source["seed"], evaluation_seed=2**63 + 7,
                      values={p + "_export": {"1": dict(baseline=3., scenario=2., change=-1.)}
                              for p in ("TN", "TP", "TSS")})])
    saved = deepcopy(data)
    bookings, rows = {}, []
    _collect("susceptible", 1, "uniform_matched_590", tmp_path / DEFAULT_SCHEDULE / "matched", data,
             root=tmp_path, rates=rates, projected={key: target}, bookings=bookings, rows=rows)
    assert data == saved
    assert bookings == {key: target} and len(rows) == 3
    for row in rows:
        assert (row["evaluated_public_usd"], row["public_usd"]) == (25.22, 33.14)
        assert (row["evaluated_inventory_sha256"], row["inventory_sha256"]) == ("original", "new")
        assert row["evaluation_seed"] == str(2**63 + 7) and row["avoided_kg_yr"] == 1.
        assert row["evaluated_price_case"] == DEFAULT_SCHEDULE and row["run_manifest_sha256"] == "native"
