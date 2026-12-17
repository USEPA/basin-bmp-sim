"""Verify native Fivemile bookings, signed benefits and paired report values."""

import pandas as pd
import pytest

from scripts.east_fork_economics import _mode, _study_inputs, report, sizing
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_price_inputs import price_settings
from scripts.east_fork_price_results import _accounts, _booking, reconcile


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
    ledger = _accounts(bookings, schedules)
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
        _accounts(bookings, schedules)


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
    ledger = _accounts({name: plans}, schedules)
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
