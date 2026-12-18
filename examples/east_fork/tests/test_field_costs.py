"""Check field costs in the East Fork example."""

from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from examples.east_fork.tools import field_costs as prices
from examples.east_fork.tools import field_costs as study
from examples.east_fork.tools.field_costs import quotes
from examples.east_fork.tools.ledgers import account
from examples.east_fork.tools.rates import resolve_pricing
from examples.east_fork.tools.records import PLAN


def _farm():
    """Create made-up numbers solely for unit checks of annual accounting.

    Returns
    -------
    dict
        Fully specified test inputs.
    """
    farm = study.load_farm()
    farm["329"].update(conversion_usd=1000, benefiting_acres=100, benefit_years=5,
                       planting_change_usd_ac=2, unshared_herbicide_change_usd_ac=0,
                       owned_chisel_avoidable_usd_ac=7)
    farm["340"].update(pure_live_lb_ac=50, pure_live_fraction=.8, delivered_usd_lb=.4,
                       mix_change_usd_ac=2, dedicated_product_usd_ac=4)
    farm["590"].update(initial_plan_usd=1200, benefiting_acres=100, benefit_years=3,
                       records_usd_ac=1, fertilizer_change_lb_ac=-10, fertilizer_usd_lb=.6)
    for key in ("329", "340", "590"):
        farm[key].update(margin_loss_usd_ac=-2., payment_usd_ac=5.)
    return farm


def _plans():
    """Supply two unequal fields to each mutually exclusive practice.

    Returns
    -------
    tuple
        Six-acre plan per practice and field acreage lookup.
    """
    selected = pd.DataFrame([dict(block=1, inventory=1, rule="uniform", limit="budget", cps=c,
                                  acres=6., ordered_pids="10 20", count=2) for c in (329, 340, 590)])
    fields = pd.DataFrame(dict(block=[1, 1], pid=["10", "20"], acres=[2., 4.]))
    return selected, fields


def test_annual_scenarios():
    """Distinguish passes, payments, product changes, allocations and signed savings."""
    selected, fields = _plans()
    rates, farm = study.load_rates(), _farm()
    groups = study.assignments(selected)
    _, summary = study.compare(selected, fields, groups, farm, rates, 241, 32)
    fixed = summary.query("family == 'fixed' and grouping == 'shared'").set_index("case")
    assert len(fixed) == 15 and fixed.unpriced.eq("").all()
    np.testing.assert_allclose(fixed.mean_net_farm_usd, fixed.mean_operating_change_usd - 7 * 6)
    costs = fixed.mean_operating_change_usd / 6
    assert costs.no_pass_displaced == 4.
    assert costs.hired_chisel_displaced == pytest.approx(4 - 23.58)
    assert costs.owned_chisel_displaced == -3.
    assert costs.unchanged_spring == pytest.approx(25 + 21.57)
    assert costs.changed_mix == pytest.approx(costs.unchanged_spring + 2)
    assert costs.dedicated_spray == pytest.approx(costs.unchanged_spring + 4 + 10.63)
    assert costs.test_unchanged_same_pass == pytest.approx(4 + 1 - 6)
    assert costs.test_3yr_replace == pytest.approx(-1 + 8.55 / 3 + 1.28)
    assert costs.test_4yr_additional == pytest.approx(-1 + 8.55 / 4 + 10.96)
    farm["590"].update(old_pass_usd_ac=15, new_pass_usd_ac=13)
    _, replacement = study.compare(selected, fields, groups, farm, rates, 241, 32)
    both = replacement.loc[replacement.case == "test_3yr_replace"]
    np.testing.assert_allclose(both.mean_operating_change_usd / 6, -1 + 8.55 / 3 - 2)
    assert both.sd_usd.eq(0).all()


def test_job_aggregation_and_unknowns(tmp_path):
    """Compare analytical and simulated moments and recover each shared service draw.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Job labels for two distinct contractor arrangements.
    """
    selected, fields = _plans()
    groups = study.assignments(selected)
    rates = study.load_rates()
    n = 30_000
    _, summary = study.compare(selected, fields, groups, study.load_farm(), rates, 314, n)
    assert summary.mean_operating_change_usd.isna().all() and summary.mean_net_farm_usd.isna().all()
    assert summary.loc[summary.case == "owned_chisel_displaced", "mean_subtotal_usd"].isna().all()
    rows = summary.loc[summary.expected_sd_usd > 0]
    assert ((rows.mean_subtotal_usd - rows.expected_subtotal_usd).abs() < 5 * rows.expected_sd_usd / np.sqrt(n)).all()
    np.testing.assert_allclose(rows.sd_usd, rows.expected_sd_usd, rtol=.025)
    drill = rows.query("case == 'unchanged_spring' and family == 'lognormal'").set_index("grouping")
    assert drill.at["independent", "expected_sd_usd"] == pytest.approx(np.sqrt(20) * 7.36)
    assert drill.at["shared", "expected_sd_usd"] == pytest.approx(6 * 7.36)
    assert drill.at["shared", "unpriced"] == "seed"
    job_file = tmp_path / "jobs.csv"
    jobs = pd.DataFrame([(s, pid, "A" if s == "drill_cover" else pid) for s, pid in groups["shared"]],
                        columns=["service", "pid", "job_id"])
    jobs.to_csv(job_file, index=False)
    mapping = study.assignments(selected, job_file)["assigned"]
    totals = study._service_totals({"20": 4., "10": 2.}, mapping, study.SERVICES[340], rates, "gamma", 99, 32)
    np.testing.assert_allclose(totals["drill_cover"][0], 6 * quotes(rates, "drill_cover", "gamma", 99, "A", 32))
    assert totals["spray_self_propelled"][1] == pytest.approx(20 * 2.81**2)
    for bad in (jobs.iloc[:-1], pd.concat([jobs, jobs.iloc[:1]]), jobs.assign(job_id=" ")):
        bad.to_csv(job_file, index=False)
        with pytest.raises(ValueError):
            study.assignments(selected, job_file)


def test_farm_coverage(tmp_path):
    """Reject mixed years, stacked benchmarks and incomplete paired quotes.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Farm JSON inputs.
    """
    path = tmp_path / "farm.json"
    farm = _farm()
    path.write_text(json.dumps(farm))
    assert study.load_farm(path) == farm
    for update in ({"price_year": 2025}, {"340": dict(farm["340"], pure_live_fraction=1.1)},
                   {"329": dict(farm["329"], benefit_years=0)}, {"340": dict(farm["340"], gross_usd_ac=83.8)},
                   {"590": dict(farm["590"], old_pass_usd_ac=9)}, {"590": dict(farm["590"], records_usd_ac=-1)},
                   {"340": dict(farm["340"], delivered_usd_lb=float("nan"))}):
        path.write_text(json.dumps(dict(farm, **update)))
        with pytest.raises(ValueError):
            study.load_farm(path)


def test_frozen_plans_and_portable_results(tmp_path):
    """Keep prices off the enrollment axis and detect edits after a move.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Experiment workspace.
    """
    output = tmp_path / "first"
    other = tmp_path / "other"
    study.run(output, draws=100)
    custom = tmp_path / "custom.json"
    custom.write_text(json.dumps(_farm()))
    study.run(other, seed=11, draws=25, farm_path=custom)
    for name in ("plans.csv", "fields.csv", "jobs.csv"):
        assert (output / name).read_bytes() == (other / name).read_bytes()
    plans = pd.read_csv(other / "plans.csv")
    assert json.loads((other / "settings.json").read_bytes())["origin"] == "generated"
    assert len(plans) == 6 and plans.inventory_sha256.str.len().eq(64).all()
    matched = plans.loc[plans.limit == "matched"]
    assert matched.ordered_pids.nunique() == 1 and matched.acres.le(1400).all()
    funded = plans.loc[plans.limit == "budget"].set_index("cps")
    assert funded.public_usd.le(87990).all() and funded.at[340, "count"] == 46
    assert funded.at[340, "acres"] == pytest.approx(1329.49403)
    assert pd.read_csv(other / "summary.csv").mean_net_farm_usd.notna().all()
    with pytest.raises(FileExistsError):
        study.run(other)
    moved = output.rename(tmp_path / "moved")
    study.verify(moved)
    (moved / "settings.json").write_text("{}")
    with pytest.raises(ValueError, match="settings"):
        study.verify(moved)


def test_use_booked_fields_without_reselection(tmp_path, monkeypatch):
    """Join retained annual identities to county bookings without generating a new plan.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Small saved report containing one inventory per program.
    monkeypatch : pytest.MonkeyPatch
        Supply the retained records and intercept any fresh generation attempt.
    """
    report = tmp_path / "report"
    report.mkdir()
    pricing = resolve_pricing()
    bookings = study._preview(pricing)
    settings = dict(pricing=pricing, budget_usd=87990, gross_factor=1.)
    ledger = account(bookings, bookings, "county_standard", settings, "reenroll", 1400)
    ledger.to_csv(report / "reenrollment.csv", index=False)
    annual = ledger[[*PLAN, "inventory_sha256", "price_case"]].copy()
    annual["case"] = "susceptible"
    annual["run"] = [f"{r.limit}_{r.cps}" for r in annual.itertuples()]
    annual.to_csv(report / "annual.csv.gz", index=False)
    (report / "manifest.json").write_text("{}")
    runs = {f"{limit}_{cps}": SimpleNamespace(inventories={1: inv},
                                            records=[dict(realization_id=1, inventory_sha256=digest)])
            for (_, _, limit, cps, _), (inv, digest, _) in bookings.items()}
    checked = []
    monkeypatch.setattr("examples.east_fork.tools.ledgers.verify", checked.append)
    monkeypatch.setattr(study, "load_retained_stream_results", lambda path: runs[path.name])
    monkeypatch.setattr(study, "_preview", lambda _: pytest.fail("Unexpected field generation"))
    selected, _, _, origin, _ = study._selection(tmp_path)
    assert checked == [tmp_path] and origin == "retained"
    assert set(selected.inventory_sha256) == set(ledger.inventory_sha256)
    ledger.loc[0, "public_usd"] += .01
    ledger.to_csv(report / "reenrollment.csv", index=False)
    with pytest.raises(ValueError, match="ledger"):
        study._selection(tmp_path)


def test_empty_and_invalid_plans():
    """Omit per-acre results on zero acres and guard against unmatched selections."""
    selected, fields = _plans()
    empty = selected.assign(acres=0., ordered_pids="", count=0)
    groups = study.assignments(empty)
    farm, rates = study.load_farm(), study.load_rates()
    _, rows = study.compare(empty, fields.head(0), groups, farm, rates, 17, 4)
    assert rows.mean_operating_change_usd.eq(0).all() and rows.p05_usd_ac.isna().all()
    assert rows.expected_subtotal_usd_ac.isna().all()
    with pytest.raises(ValueError, match="acreage"):
        study.compare(selected.assign(acres=7.), fields, groups, farm, rates, 17, 4)
    for pids in ("10 10 20", "10 30"):
        with pytest.raises(ValueError, match="mapped field"):
            study.compare(selected.assign(ordered_pids=pids), fields, groups, farm, rates, 17, 4)
    with pytest.raises(ValueError, match="two draws"):
        study.compare(selected, fields, groups, farm, rates, 17, 1)


def test_service_moments():
    """Recover survey moments for each operation and both positive families."""
    rates = prices.load_rates()
    assert json.loads(json.dumps(rates, allow_nan=False)) == rates
    for service, mean, sd in (("chisel", 23.58, 5.40), ("drill_cover", 21.57, 7.36),
                              ("spray_self_propelled", 10.63, 2.81), ("sample_grid", 8.55, 2.57),
                              ("variable_rate", 10.96, 3.36), ("dry_fixed_rate", 9.68, 2.34)):
        row = rates[service]
        assert (row["mean_usd_ac"], row["sd"]) == (mean, sd)
        np.testing.assert_array_equal(prices.quotes(rates, service, "fixed", 90, "job", 4), [mean] * 4)
        for family in ("lognormal", "gamma"):
            draws = prices.quotes(rates, service, family, 90, "job", 150_000)
            assert (draws > 0).all()
            assert abs(draws.mean() - mean) < 5 * sd / np.sqrt(len(draws))
            assert draws.std() == pytest.approx(sd, rel=.015)
    for service, mu, sigma in (("drill_cover", 3.0162, .3319), ("spray_self_propelled", 2.3299, .2599)):
        assert rates[service]["mu_log"] == pytest.approx(mu, abs=.00005)
        assert rates[service]["sigma_log"] == pytest.approx(sigma, abs=.00005)


def test_quote_identity():
    """Retain a common quote across requests while keeping other jobs and services distinct."""
    rates = prices.load_rates()
    for family in ("lognormal", "gamma"):
        first = prices.quotes(rates, "chisel", family, 0, "contract 1", 12)
        other = prices.quotes(rates, "chisel", family, 0, "contract 2", 12)
        assert not np.array_equal(first, other)
        assert not np.array_equal(first, prices.quotes(rates, "chisel", family, 1, "contract 1", 12))
        same_rates = {"other": rates["chisel"]}
        assert not np.array_equal(first, prices.quotes(same_rates, "other", family, 0, "contract 1", 12))
        np.testing.assert_array_equal(first, prices.quotes(rates, "chisel", family, 0, "contract 1", 16)[:12])
    with pytest.raises(ValueError, match="job ID"):
        prices.quotes(rates, "chisel", "gamma", 0, " ", 12)
    with pytest.raises(ValueError, match="family"):
        prices.quotes(rates, "chisel", "normal", 0, "job", 12)


def test_invalid_service_inputs(tmp_path, monkeypatch):
    """Reject duplicate, mixed-year and malformed survey inputs before fitting.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary alternative source.
    monkeypatch : pytest.MonkeyPatch
        Redirect just this test to the temporary source.
    """
    data = pd.read_csv(prices.SERVICE_PATH)
    monkeypatch.setattr(prices, "SERVICE_PATH", tmp_path / "rates.csv")
    for invalid in (data.iloc[:-1], pd.concat([data, data.iloc[:1]]), data.assign(sd=-1), data.assign(year=2024)):
        invalid.to_csv(prices.SERVICE_PATH, index=False)
        with pytest.raises(ValueError, match="Ohio"):
            prices.load_rates()
