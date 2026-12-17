"""Check paired enrollment and the complete standard study path on a small crop domain."""

import json

import geopandas as gpd

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
import yaml

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.east_fork_framework_results import _paired, enrolled_loads
from scripts.east_fork_pilot import CASES, run
from scripts.east_fork_pilot_plans import Design, candidate_table
from scripts.east_fork_framework_plans import generate_plans, verify_generation
from scripts.east_fork_review import study_index
from scripts.east_fork_practice_study import _geometry
from scripts.east_fork_practice_costs import resolve_pricing


def test_eligibility_is_applied_before_sampling(tmp_path):
    """Check native exclusion on every prior-use plan against the saved eligible set.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary physical input directory.
    """
    ids = list(range(1, 11))
    land = pd.DataFrame(dict(pid=ids, crop_ha=1., tile_crop_ha=np.arange(10) / 10))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=ids), crs=32617,
              geometry=[box(x, 4335522, x + 100, 4335622) for x in range(232085, 233285, 120)]))
    fields, _ = candidate_table(land)
    _, choices, orders, _ = generate_plans(tmp_path, Design(inventories=2), fields, resolve_pricing(), publish=False)
    prior = choices.query("limit == 'prior'").merge(orders, on=["inventory", "rule"], suffixes=("", "_all"))
    assert len(prior) == 12 and prior["count"].min() < len(ids)
    for row in prior.itertuples():
        available = getattr(row, f"available_{row.cps}_pids").split()
        assert set(row.ordered_pids.split()) == set(available)


def test_admissible_land_and_design():
    """Reject invalid axes, ambiguous area, duplicate units and absent tile support."""
    for kwargs in (dict(inventories=0), dict(parameters=True), dict(seed=-1), dict(seed=2**64),
                   dict(replicates=3.5), dict(landscapes=0), dict(landscapes=True),
                   dict(payment_schedule="missing"), dict(public_budget_usd=1.001),
                   dict(public_budget_usd=-1), dict(area_limit_acres=float("nan")),
                   dict(area_limit_acres=False), dict(nutrient_scenario=0),
                   dict(payment_schedule="statewide_standard", nutrient_scenario=369)):
        with pytest.raises(ValueError):
            Design(**kwargs)
    land = pd.DataFrame(dict(pid=[11, 12], crop_ha=[1., 2.], tile_crop_ha=[0., .5]))
    for bad in (land[::-1], land.assign(pid=1), land.assign(crop_ha=np.nan),
                land.assign(tile_crop_ha=0.), land.assign(tile_crop_ha=[2., 0.])):
        with pytest.raises(ValueError):
            candidate_table(bad)
    fields, cap = candidate_table(land)
    assert cap == 8799000
    np.testing.assert_allclose(fields.drainage, [1 / 6, 5 / 6])
    np.testing.assert_allclose(fields[["uniform", "area", "drainage"]].sum(), 1.)


def test_same_plan_cohort_after_extending_scientific_axes(tmp_path):
    """Check random order, costs and eligibility with a binding cap.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Synthetic ten-unit example.
    """
    assert Design().landscape_seeds == Design(landscapes=7, parameters=3, inventories=2).landscape_seeds[:4]
    assert set(Design().landscape_seeds).isdisjoint(Design(seed=902).landscape_seeds)
    fields, cap = candidate_table(pd.DataFrame(dict(pid=list(range(1, 11)), crop_ha=[300.] * 10,
                                                    tile_crop_ha=np.arange(10) * 10.)))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=fields.pid), crs=32617,
              geometry=[box(x, 4335000, x + 1000, 4338000) for x in range(230000, 240000, 1000)]))
    _, detailed, _, inclusion = generate_plans(tmp_path, Design(inventories=6), fields, resolve_pricing(),
                                               publish=False)
    larger = Design(inventories=7, parameters=5, replicates=6)
    _, extended, _, _ = generate_plans(tmp_path, larger, fields, resolve_pricing(), publish=False)
    pd.testing.assert_frame_equal(detailed, extended[extended.inventory <= 6].reset_index(drop=True))
    matched = detailed.query("limit == 'matched'")
    assert matched["count"].eq(1).all()
    assert matched.groupby(["inventory", "rule"]).ordered_pids.nunique().eq(1).all()
    assert detailed.query("limit == 'budget' and cps == 329")["count"].eq(6).all()
    assert detailed.query("limit == 'budget' and cps == 590")["count"].eq(4).all()
    assert not detailed.query("limit == 'prior' and cps == 590").shape[0]
    assert detailed.public_usd.max() <= cap / 100
    assert inclusion.included.sum() == detailed["count"].sum()


def test_enrollment_mass_uses_only_booked_units():
    """Sum native field masses once, even for empty or differently ordered plans."""
    fields = pd.DataFrame([dict(pid=pid, landscape_seed="11", pollutant=p, pathway=path, mass_kg_yr=value)
                           for p in ("TN", "TP", "TSS") for pid, value in (("11", 10.), ("20", 100.))
                           for path in ("surface", "shallow subsurface", "deep subsurface")])
    details = pd.DataFrame(dict(rule="area", limit="budget", cps=340, inventory=[1, 2, 3],
                                ordered_pids=["20 11", "", "11"]))
    table = enrolled_loads(fields, details)
    np.testing.assert_allclose(table[table.pollutant == "TP"].enrolled_kg_yr, [330., 0., 30.])
    with pytest.raises(ValueError, match="Duplicate"):
        enrolled_loads(fields, details.assign(ordered_pids="11 11"))
    with pytest.raises(ValueError, match="Incomplete"):
        enrolled_loads(fields, details.assign(ordered_pids="12"))


def test_small_pilot(tmp_path, monkeypatch):
    """Exercise real studies, saved sources, pairing and a changed model input.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh location for study and replay outputs.
    monkeypatch : pytest.MonkeyPatch
        Substitute a tiny geographic fixture only. The framework and model run normally.
    """
    units = gpd.GeoDataFrame(dict(pid=[10, 11, 12], crop_ha=[1.] * 3, tile_crop_ha=[0., .25, .5]),
                             crs=32617, geometry=[box(x, 4335522, x + 100, 4335622)
                                                  for x in (232085, 232205, 232325)])
    monkeypatch.setattr("scripts.east_fork_pilot.pilot_land", lambda: units)
    dest = tmp_path / "small"
    cfg = Design(seed=112, inventories=2, parameters=2, replicates=2, landscapes=2)
    run(dest, cfg)
    with pytest.raises(FileExistsError):
        run(dest, cfg)
    saved = pd.read_csv(dest / "plans.csv.gz")
    recorded = json.loads((dest / "design.json").read_text(encoding="utf-8"))
    assert recorded["pricing"] == resolve_pricing()
    assert recorded["public_limit_usd"] == 87990
    assert saved.net_farm_usd.isna().all()
    assert len(saved) == 2 * 24
    assert recorded["selector"] == "BMPStrategy"
    verify_generation(dest)
    recipe = dest / "inputs/inventories/area_prior_329/generation/2.yaml"
    original = recipe.read_bytes()
    recipe.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="Changed pilot strategy"):
        verify_generation(dest)
    recipe.write_bytes(original)
    matched = saved[saved.limit == "matched"]
    assert matched.groupby(["inventory", "rule"]).ordered_pids.nunique().eq(1).all()
    assert saved.loc[saved.limit != "matched", "public_usd"].max() <= 87990
    np.testing.assert_allclose(saved.gross_usd, saved.benchmark_residual_usd + saved.public_usd)
    inc = pd.read_csv(dest / "inclusion.csv")
    assert inc.included.sum() == saved["count"].sum()
    np.testing.assert_allclose(inc.frequency, inc.included / 2)

    records = pd.read_csv(dest / "evaluations.csv", dtype={"landscape_seed": str, "response_seed": str})
    index = pd.DataFrame(study_index(dest)).query("study in @CASES")
    assert len(index) == 24 * len(CASES) and index.inventory.eq("saved").all()
    assert set(index.run_manifest_sha256) == set(records.run_manifest_sha256)
    assert len(records) == 24 * 2 * (1 + 6 * 2 + 2 * 2 * 2) * 3
    assert records.groupby(["case", "landscape_id", "pollutant"]).baseline_kg_yr.nunique().eq(1).all()
    stochastic = records[records.case == "stochastic"]
    assert stochastic.groupby("response_id")[["response_seed", "bmp_fail_rate"]].nunique().eq(1).all().all()
    assert stochastic.response_seed.nunique() == 2
    assert set(stochastic.landscape_seed) == set(map(str, cfg.landscape_seeds))
    assert stochastic.query("pollutant == 'TN'").baseline_kg_yr.nunique() == 2
    assert records.groupby(["inventory", "rule", "limit", "cps"]).inventory_sha256.nunique().eq(1).all()
    np.testing.assert_allclose(records.avoided_kg_yr, records.baseline_kg_yr - records.scenario_kg_yr)
    summary = pd.read_csv(dest / "summary.csv")
    assert len(summary) == len(CASES) * 24 * 3
    assert len(pd.read_csv(dest / "paired.csv")) == len(CASES) * 42 * 3
    assert len(pd.read_csv(dest / "variance.csv")) == 4 * len(summary)
    crossed = pd.read_csv(dest / "crossed_variance.csv")
    assert len(crossed) == 8 * (len(CASES) - 1) * 24 * 3
    for case in CASES:
        plan, _ = load_completed_study(dest / case)
        assert len(plan["strategies"]) == 24
        result = load_retained_stream_results(dest / case / "runs/uniform_matched_340")
        assert set(records.query("case == @case and rule == 'uniform' and limit == 'matched' and cps == 340")
                   .run_manifest_sha256) == {result.manifest_sha256}
        assert result.configuration["factory"] == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert set(result.inventories) == {1, 2}
        expected = [-r["values"]["TN_export"]["1"]["change"] for r in result.records]
        label = "rule == 'uniform' and limit == 'matched' and cps == 340 and pollutant == 'TN' and case == @case"
        np.testing.assert_allclose(records.query(label).avoided_kg_yr, expected)
        row = summary.query(label).iloc[0]
        np.testing.assert_allclose([row["mean"], row.p05, row.p50, row.p95],
                                   [np.mean(expected), *np.percentile(expected, [5, 50, 95])])
        if case == "fixed":
            np.testing.assert_allclose(expected, 27.)
        else:
            assert np.ptp(expected) > 0
            grid = np.reshape(expected, (2, 2, -1))
            parts = crossed.query(label)
            assert parts.variance.sum() == pytest.approx(np.var(grid))
            rms = np.sqrt(np.var(grid.mean(axis=2), axis=0).mean())
            np.testing.assert_allclose(parts.rms_within_factor_inventory_sd, rms, atol=1e-8)

    fields = pd.read_csv(dest / "background_pathways.csv.gz", dtype={"landscape_seed": str})
    assert set(fields.landscape_seed) == set(stochastic.landscape_seed)
    assert len(fields) == 2 * 3 * 3 * 3
    enrolled = pd.read_csv(dest / "enrolled_loads.csv")
    assert len(enrolled) == 2 * 2 * 24 * 3
    totals = enrolled.query("rule == 'uniform' and limit == 'matched' and cps == 590 and pollutant == 'TP'")
    assert totals.enrolled_kg_yr.nunique() == 2
    np.testing.assert_allclose(totals.shallow_kg_yr, .4 * totals.enrolled_kg_yr)
    rates = fields.groupby(["landscape_seed", "pollutant", "pid"]).load_rate_kg_ha_yr.sum()
    assert rates.groupby(level=[0, 1]).nunique().eq(3).all()
    tp = pd.read_csv(dest / "susceptibility.csv", dtype={"landscape_seed": str})
    assert len(tp) == 4 and tp.groupby("landscape_seed").susceptible_fraction.nunique().eq(1).all()
    np.testing.assert_allclose(tp.design_kg_yr, totals.sort_values(["inventory", "landscape_id"]).shallow_kg_yr)
    np.testing.assert_allclose(tp.design_kg_yr, tp.exposed_kg_yr + tp.unaffected_kg_yr)
    np.testing.assert_allclose(tp.nominal_tp_avoided_kg_yr - tp.susceptible_tp_avoided_kg_yr,
                               .25 * tp.unaffected_kg_yr)
    np.testing.assert_allclose(tp.nominal_tp_avoided_kg_yr - tp.half_tp_avoided_kg_yr, .125 * tp.design_kg_yr)
    assert len(pd.read_csv(dest / "contact/contact.csv")) == 10
    splits = pd.read_csv(dest / "sensitivity_pathways.csv.gz", dtype={"landscape_seed": str})
    assert len(splits) == 5 * len(fields)
    keys = ["landscape_seed", "pid", "pollutant", "pathway"]
    wide = splits[splits.case == "paths_wide"].set_index(keys).sort_index()
    uniform = splits[splits.case == "paths_uniform"].set_index(keys).sort_index()
    np.testing.assert_allclose(wide.mass_fraction, uniform.mass_fraction)
    assert wide.xs("TN", level="pollutant").mass_fraction.nunique() > 3
    threshold = pd.read_csv(dest / "tn_threshold.csv", dtype={"landscape_seed": str})
    assert len(threshold) == 6 * 3 * 2 * 2 and set(threshold.rule) == {"area", "uniform", "drainage"}
    np.testing.assert_allclose(threshold.difference_kg_yr,
                               threshold.enrolled_kg_yr * (.05 - .15 * threshold.deep_fraction))
    assert len(pd.read_csv(dest / "load_contact/load_contact.csv")) == 6
    records.loc[0, "baseline_kg_yr"] += 1.
    with pytest.raises(ValueError, match="Unpaired"):
        list(_paired(records))

    # An external user can rerun the emitted inputs using the normal engine.
    # Set just one practice's TN effects to zero and hold the inventories fixed.
    inputs = dest / "inputs"
    study = yaml.safe_load((inputs / "study_fixed.yaml").read_text())
    study["strategies"] = [s for s in study["strategies"] if s["name"] == "uniform_matched_340"]
    (inputs / "one.yaml").write_text(yaml.safe_dump(study))
    path = inputs / "efficiency_fixed.csv"
    effects = pd.read_csv(path)
    effects.loc[(effects.cps == 340) & (effects.pollutant == "TN"), "value"] = 0.
    effects.to_csv(path, index=False)
    run_study(inputs / "one.yaml", tmp_path / "rerun")
    rerun = load_retained_stream_results(tmp_path / "rerun/runs/uniform_matched_340")
    assert all(r["values"]["TN_export"]["1"]["change"] == 0 for r in rerun.records)
    assert rerun.inventories == result.inventories
    (dest / "fixed/study.yaml").write_bytes(b"changed")
    with pytest.raises(ValueError, match="study artifacts differ"):
        study_index(dest / "fixed")
    with pytest.raises(ValueError, match="No completed strategy"):
        study_index(dest / "inputs")


def test_area_and_funding_limits_are_independent(tmp_path):
    """Changing one limit leaves the other enrollment constraint and prices intact.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Three one-acre fields with a binding cap.
    """
    land = pd.DataFrame(dict(pid=[1, 2, 3], crop_ha=[.40468564224] * 3, tile_crop_ha=[0., 0., .1]))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=land.pid), crs=32617,
              geometry=[box(x, 4335522, x + 100, 4335562.468564224)
                        for x in (232085, 232205, 232325)]))
    results = []
    for area, dollars in ((2.1, 65.91), (2.1, 131.82), (1.1, 131.82)):
        design = Design(inventories=1, area_limit_acres=area, public_budget_usd=dollars)
        fields, cap = candidate_table(land, public_budget_usd=design.public_budget_usd)
        _, details, order, _ = generate_plans(tmp_path, design, fields, resolve_pricing(), publish=False)
        example = details.query("rule == 'uniform' and cps == 340").set_index("limit")
        results.append((example.at["matched", "count"], example.at["budget", "count"]))
        assert example.at["budget", "public_usd"] == dollars
        assert example.at["budget", "ordered_pids"].split() == order.iloc[0].ordered_pids.split()[:round(dollars / 65.91)]
    assert results == [(2, 1), (2, 2), (1, 2)]
