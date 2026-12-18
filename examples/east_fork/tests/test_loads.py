"""Check loads in the East Fork example."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from itertools import product
from math import fsum
from pathlib import Path
from statistics import pvariance

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.assets import discover_evaluation_assets
from basin_bmp_sim.config.annual.inputs import load_and_validate_all
from basin_bmp_sim.config.annual.settings import normalize_config, resolve_config_paths
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.evaluator import create_evaluator
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from basin_bmp_sim.science.annual.realization import AnnualModelRealization
from examples.east_fork.tools.cases import build_inputs
from examples.east_fork.tools.land import write_neighborhoods
from examples.east_fork.tools.rates import quantile_mean
from examples.east_fork.tools.records import PATHWAYS, RULES
from examples.east_fork.tools.responses import (
    _paired_responses,
    _threshold,
    check_thresholds,
)

ROOT = Path(__file__).resolve().parents[1]

CASES = ("fixed", "loads", "paths_uniform", "paths_narrow", "paths_wide",
         "neighborhood", "regional", "half", "variable")

SEEDS = (3019046082531258832, 2162975070881864884)


def test_native_scientific_controls(tmp_path):
    """Replay the common nutrient management plan across nine portable controls.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input copies and separate completed study directories.
    """
    for relative in ("equal_budget", "science/strategies", "science/controls"):
        shutil.copytree(ROOT / relative, tmp_path / relative)
    folder = tmp_path / "science" / "controls"
    records, inventories = {}, {}
    for case in CASES:
        source = folder / f"study_{case}.yaml"
        study = yaml.safe_load(source.read_bytes())
        strategies = {s["name"]: s for s in study["strategies"]}
        # Exercise the full fixed study once. Only the shared 590 plan is
        # needed to isolate each subsequent change in scientific assumptions.
        name = "uniform_matched_590"
        if case == "fixed":
            assert set(strategies) == {"uniform_matched_329", "uniform_matched_340", name,
                                       "area_budget_340", "drainage_budget_340"}
            reference = strategies
        else:
            assert strategies == ({name: reference[name]} if case in ("half", "variable") else reference)
            study["strategies"] = [strategies[name]]
            source.write_text(yaml.safe_dump(study), encoding="utf-8")
        out = tmp_path / "runs" / case
        run_study(source, out)
        run = load_retained_stream_results(out / "runs" / name)
        assert run.inventory_ids == (1,)
        inventories[case] = run.inventories[1]
        records[case] = run.records
        seeds = (None,) if case == "fixed" else SEEDS
        for record, seed in zip(run.records, seeds, strict=True):
            background = record["diagnostics"]["tables"]["background_pathways"]
            assert {r["landscape_seed"] for r in background} == {seed}
            assert len({r["pid"] for r in background}) == 309

    assert all(inventory == inventories["fixed"] for inventory in inventories.values())
    order = [p["pid"] for p in inventories["fixed"]["placements"]]
    assert len(order) == len(set(order)) == 46
    for code in (329, 340):
        other = load_retained_stream_results(tmp_path / f"runs/fixed/runs/uniform_matched_{code}")
        assert [p["pid"] for p in other.inventories[1]["placements"]] == order

    for index in range(len(SEEDS)):
        draws = {case: rows[0 if case == "fixed" else index] for case, rows in records.items()}
        tables = {case: r["diagnostics"]["tables"] for case, r in draws.items()}
        rates = {case: {r["pid"]: r["baseline_load_rate_TP_kg_ha_yr"] for r in t["parcels"]}
                 for case, t in tables.items()}
        assert rates["fixed"] == pytest.approx(dict.fromkeys(rates["fixed"], 1.3))
        assert rates["paths_uniform"] == pytest.approx(rates["fixed"])
        assert len(set(rates["regional"].values())) == 1
        assert 1 < len(set(rates["neighborhood"].values())) < len(set(rates["loads"].values()))
        for case in ("paths_narrow", "paths_wide", "half", "variable"):
            assert rates[case] == pytest.approx(rates["loads"])
            assert draws[case]["values"]["TSS_export"] == draws["loads"]["values"]["TSS_export"]

        shares = {case: {r["pid"]: r["mass_fraction"] for r in t["background_pathways"]
                         if r["pollutant"] == "TP" and r["pathway"] == "surface"}
                  for case, t in tables.items()}
        assert shares["paths_uniform"] == pytest.approx(shares["paths_wide"])
        assert pvariance(shares["paths_wide"].values()) > pvariance(shares["paths_narrow"].values()) > 0

        for case in ("half", "variable"):
            assert tables[case]["background_pathways"] == tables["loads"]["background_pathways"]
            assert draws[case]["values"]["TN_export"] == draws["loads"]["values"]["TN_export"]
            rows = tables[case]["bmp_exposure"]
            assert [r["host_pid"] for r in rows] == order
            assert {(r["pollutant"], r["pathway"], r["basis"]) for r in rows} == {
                ("TP", "shallow subsurface", "susceptible")}
            fractions = {r["fraction"] for r in rows}
            if case == "half":
                assert fractions == {.5}
            else:
                assert min(fractions) == 0 < max(fractions) < 1
            change = draws[case]["values"]["TP_export"]["1"]["change"]
            reference_change = draws["loads"]["values"]["TP_export"]["1"]["change"]
            assert change - reference_change == pytest.approx(.25 * fsum(r["unaffected_kg_yr"] for r in rows))


@pytest.fixture
def land():
    """Place the third centroid on the eastern edge of the first grid cell.

    Returns
    -------
    geopandas.GeoDataFrame
        Three one-hectare crop units.
    """
    return gpd.GeoDataFrame({"pid": [10, 11, 12]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232950)])


def test_grid_scope_and_preserved_inputs(tmp_path, land):
    """Check the grid assignment, population and every original quantile.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    land : geopandas.GeoDataFrame
        Projected crop units.
    """
    folder = tmp_path / "inputs"
    build_inputs(folder, land)
    source = folder / "parcels_stochastic.gpkg"
    saved = source.read_bytes()
    with pytest.raises(ValueError, match="projected"):
        write_neighborhoods(folder, land.to_crs(4326))
    with pytest.raises(ValueError, match="pilot parcel IDs"):
        write_neighborhoods(folder, land.iloc[:2])
    cells = write_neighborhoods(folder, land.iloc[::-1])
    pd.testing.assert_frame_equal(cells, pd.read_csv(folder / "neighborhoods.csv"))
    assert cells.pid.tolist() == [10, 11, 12]
    assert cells["group"].tolist() == ["grid_232_4335", "grid_232_4335", "grid_233_4335"]
    assert source.read_bytes() == saved
    with closing(sqlite3.connect(source)) as db:
        original = pd.read_sql_query("SELECT * FROM input_pollutant_load_rate ORDER BY id", db)
    curves = original.drop(columns=["pid", "id"])
    for case, labels in (("neighborhood", cells["group"]), ("regional", "region")):
        expected = cells[["pid"]].assign(sample_group=labels).merge(curves, how="cross")
        with closing(sqlite3.connect(folder / f"parcels_{case}.gpkg")) as db:
            actual = pd.read_sql_query("SELECT * FROM input_pollutant_load_rate ORDER BY id", db)
        pd.testing.assert_frame_equal(actual[expected.columns], expected)


def test_grouped_scientific_draws(tmp_path, land):
    """Exercise partial sharing and both endpoints using the real rate tables.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    land : geopandas.GeoDataFrame
        Projected crop units.
    """
    folder = tmp_path / "inputs"
    build_inputs(folder, land)
    write_neighborhoods(folder, land)
    strategy = BMPStrategy(dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=1,
        practices=[dict(cps=340, weight=1)],
        parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[340]) for i in land.pid]))
    inventory = strategy.generate(1, strategy.worker_seed(1))
    cfg = yaml.safe_load((folder / "formulation_loads.yaml").read_text(encoding="utf-8"))
    draws = {}
    for case, probability in (("stochastic", 1.), ("neighborhood", 0.), ("neighborhood", 1.),
                              ("neighborhood", .7), ("regional", 1.)):
        spec = dict(cfg, parcels=f"parcels_{case}.gpkg", load_group_probability=probability)
        path = folder / f"{case}_{probability}.yaml"
        path.write_text(yaml.safe_dump(spec), encoding="utf-8")
        assets = discover_evaluation_assets({"model_config": path})
        evaluate = create_evaluator({"landscape_seed": 901}, assets)
        _, _, diagnostics = evaluate.evaluate_with_diagnostics(inventory, np.random.default_rng(43))
        records = pd.DataFrame(diagnostics["tables"]["background_pathways"])
        draws[case, probability] = records.pivot_table(
            index="pid", columns="pollutant", values="load_rate_kg_ha_yr", aggfunc="sum")
    independent = draws["stochastic", 1.]
    local = draws["neighborhood", 1.]
    partial = draws["neighborhood", .7]
    pd.testing.assert_frame_equal(independent, draws["neighborhood", 0.])
    assert (independent.nunique() == 3).all()
    assert (local.iloc[0] == local.iloc[1]).all() and (local.nunique() == 2).all()
    assert (draws["regional", 1.].nunique() == 1).all()
    assert ((partial == independent) | (partial == local)).all().all()
    assert (partial == independent).any().any() and (partial == local).any().any()


@pytest.fixture
def inputs(tmp_path):
    """Write two one-hectare crop polygons inside the East Fork control domain.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.

    Returns
    -------
    pathlib.Path
        Shared geometry, rate tables and two portable model configurations.
    """
    units = gpd.GeoDataFrame({"pid": [10, 11]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205)])
    folder = tmp_path / "inputs"
    build_inputs(folder, units)
    return folder


def test_inputs_preserve_means_and_signed_uniform_ranges(inputs):
    """Check complete rate curves and signed response parameters before any draw.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated model inputs.
    """
    with closing(sqlite3.connect(inputs / "parcels_stochastic.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute("SELECT * FROM input_pollutant_load_rate")]
    assert len(rows) == 3 and all(r["pid"] is None and r["value"] is None for r in rows)
    assert {r["pollutant"]: quantile_mean(r) for r in rows} == pytest.approx(
        {"TN": 25., "TP": 1.3, "TSS": 250.})
    keys = ["cps", "pollutant", "pathway"]
    nominal = pd.read_csv(inputs / "efficiency_fixed.csv").set_index(keys).sort_index()
    effects = pd.read_csv(inputs / "efficiency_stochastic.csv").set_index(keys).sort_index()
    assert "mean" not in effects and effects.index.equals(nominal.index)
    assert len(effects) == 27
    assert effects.loc[(329, "TP", "shallow subsurface"), "min"] == pytest.approx(-.25)
    constants = effects.value.notna()
    assert constants.any() and effects.loc[constants, ["min", "max"]].isna().all().all()
    np.testing.assert_allclose(effects.value.fillna((effects["min"] + effects["max"]) / 2), nominal.value)


def test_native_draws_and_failure_retention(inputs):
    """Exercise independent parcel rates, shared response and native failure events.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated model inputs.
    """
    strategy = BMPStrategy(dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=2,
        practices=[dict(cps=340, weight=1)],
        parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[340]) for i in (10, 11)]))
    inventory = strategy.generate(1, strategy.worker_seed(1))
    fixed = discover_evaluation_assets({"model_config": inputs / "formulation_fixed.yaml"})
    values = create_evaluator({}, fixed)(inventory, np.random.default_rng(43))
    assert values["TN_export"]["1"] == pytest.approx({"baseline": 50., "scenario": 32.})

    stochastic = discover_evaluation_assets({"model_config": inputs / "formulation_stochastic.yaml"})
    evaluator = create_evaluator({"response_seed": 11}, stochastic)
    values, _, diagnostics = evaluator.evaluate_with_diagnostics(inventory, np.random.default_rng(43))
    assert values == evaluator(inventory, np.random.default_rng(43))
    assert values != evaluator(inventory, np.random.default_rng(44))
    parcels = pd.DataFrame(diagnostics["tables"]["parcels"])
    rates = parcels.baseline_load_rate_TN_kg_ha_yr
    assert rates.nunique() == 2
    ratios = parcels.final_load_rate_TN_kg_ha_yr / rates
    assert ratios.iloc[0] == pytest.approx(ratios.iloc[1])

    failed = create_evaluator({"response_seed": 11, "bmp_fail_rate": 1.}, stochastic)
    residual = failed(inventory, np.random.default_rng(43))
    for metric, result in values.items():
        pair = result["1"]
        assert residual[metric]["1"]["baseline"] == pair["baseline"]
        avoided = pair["baseline"] - pair["scenario"]
        assert pair["baseline"] - residual[metric]["1"]["scenario"] == pytest.approx(.25 * avoided)


def test_same_field_rates_with_different_practices_and_responses(inputs):
    """Changing a response, physical plan or event seed must preserve the landscape.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated study assets for two units.
    """
    maps = {}
    for case, cps, count, seed in (("loads", 329, 2, 1), ("susceptible", 590, 1, 2),
                                   ("stochastic", 340, 2, 3), ("stochastic", 590, 1, 4)):
        strategy = BMPStrategy(dict(
            schema_version=1, base_seed=42, n_realizations=1, max_placements=count,
            practices=[dict(cps=cps, weight=1)],
            parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[cps]) for i in (10, 11)]))
        inventory = strategy.generate(1, strategy.worker_seed(1))
        assets = discover_evaluation_assets({"model_config": inputs / f"formulation_{case}.yaml"})
        for level in (0, 2**64 - 1):
            params = {"landscape_seed": level}
            if case == "stochastic":
                params.update(response_seed=seed, bmp_fail_rate=.2)
            run = create_evaluator(params, assets)
            _, _, diagnostics = run.evaluate_with_diagnostics(inventory, np.random.default_rng(seed))
            # The two efficiency CSVs enumerate pathways in different orders.
            rates = sorted(diagnostics["tables"]["background_pathways"],
                           key=lambda row: (row["pid"], row["pollutant"], row["pathway"]))
            assert len(rates) == 18 and all(r["landscape_seed"] == level for r in rates)
            assert maps.setdefault(level, rates) == rates
    assert [r["mass_kg_yr"] for r in maps[0]] != [r["mass_kg_yr"] for r in maps[2**64 - 1]]


@pytest.mark.parametrize("mode", ["deterministic", "stochastic"])
def test_background_partition_preserves_nutrients_and_total_sediment(mode):
    """Compare aggregate draws and transport assignments on matched parcels.

    Parameters
    ----------
    mode : str
        Fixed or sampled East Fork statistical parameterization.
    """
    root = Path(__file__).resolve().parents[1] / "statistical"
    path = root / mode / "formulation.yaml"
    cfg = normalize_config(read_config(path))
    resolve_config_paths(cfg, path)
    log = logging.getLogger(__name__)
    data = load_and_validate_all(cfg, log)
    prepared = PreparedAnnualInputs.from_loaded(cfg, data, log)
    assert len(prepared.parcel_ids) == 2563
    assert prepared.pollutant_load_rate_is_aggregate
    # Isolate the statistical background. Direct and manure loads have separate pathways.
    prepared = replace(prepared, afo_inputs=None, feedlot_bmp_cps=())
    shared = {"surface": .3, "shallow subsurface": .4, "deep subsurface": .3}
    assert prepared.pollutant_load_rate_pathway_fractions == {
        "TN": shared, "TP": shared, "TSS": dict.fromkeys(shared, 0.) | {"surface": 1.},
    }
    previous = replace(prepared, pollutant_load_rate_pathway_fractions=shared)
    rates = []
    for inputs in (previous, prepared):
        ctx = AnnualScientificContext(cfg, inputs, log, np.random.default_rng(42), scientific_seed=42)
        state = AnnualModelRealization.initialize(ctx, log).response_state
        rates.append(state.pathway_load_rates)
    old, new = rates
    for pollutant in ("TN", "TP"):
        i = prepared.pollutants.index(pollutant)
        np.testing.assert_array_equal(old[:, i, :], new[:, i, :])
    tss = prepared.pollutants.index("TSS")
    surface = prepared.pathway_names.index("surface")
    np.testing.assert_allclose(new[:, tss, surface], old[:, tss, :].sum(axis=1), rtol=1e-14, atol=0.)
    assert not np.any(np.delete(new[:, tss, :], surface, axis=1))
    if mode == "deterministic":
        np.testing.assert_array_equal(new[:, tss, surface], 250.)
    else:
        assert np.ptp(new[:, tss, surface]) > 0.


def test_nominal_switch(tmp_path):
    """Vary only deep TN mass on identical land and recover the exact tie.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary directory for the annual inputs.
    """
    folder = tmp_path / "inputs"
    land = gpd.GeoDataFrame({"pid": [10]}, crs=32617, geometry=[box(232085, 4335522, 232185, 4335622)])
    build_inputs(folder, land)
    inventories = {}
    for cps in (340, 590):
        strategy = BMPStrategy(dict(
            schema_version=1, base_seed=42, n_realizations=1, max_placements=1,
            practices=[dict(cps=cps, weight=1)],
            parcels=[dict(pid=10, area_ha=1., perim_m=400., weight=1, eligible_cps=[cps])]))
        inventories[cps] = strategy.generate(1, strategy.worker_seed(1))
    path = folder / "test_split.yaml"
    cfg = yaml.safe_load((folder / "formulation_fixed.yaml").read_text())
    reference = create_evaluator({}, discover_evaluation_assets({"model_config": folder / "formulation_fixed.yaml"}))
    for deep, expected in ((.30, .125), (1/3, 0.), (.40, -.25)):
        cfg["pathway_uncertainty"] = {"TN": {"by_pid": {
            "10": {"surface": .3, "shallow_given_subsurface": 1 - deep / .7}}}}
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        model = create_evaluator({}, discover_evaluation_assets({"model_config": path}))
        avoided = {}
        for code, inventory in inventories.items():
            result = model(inventory, np.random.default_rng(0))
            control = reference(inventory, np.random.default_rng(0))
            pair = result["TN_export"]["1"]
            assert pair["baseline"] == pytest.approx(25.)
            for name in ("TP_export", "TSS_export"):
                assert result[name] == control[name]
            if deep == .3:
                assert pair == pytest.approx(control["TN_export"]["1"])
            avoided[code] = pair["baseline"] - pair["scenario"]
        assert avoided[340] - avoided[590] == pytest.approx(expected)


def test_empty_plan_and_failed_balance():
    """Leave a zero-mass ratio undefined and detect a changed response."""
    key = dict(case="paths_wide", rule="uniform", inventory=1, landscape_id=1, landscape_seed="0",
               limit="matched", pollutant="TN")
    data = pd.DataFrame([dict(key, cps=c, avoided_kg_yr=0.) for c in (340, 590)])
    enrolled = pd.DataFrame([dict(key, cps=340, enrolled_kg_yr=0., deep_kg_yr=0.)])
    row = _threshold(data, enrolled).iloc[0]
    assert pd.isna(row.deep_fraction) and row.winner == "no_mass"
    data.loc[0, "avoided_kg_yr"] = 1.
    with pytest.raises(ValueError, match="matched TN contrast"):
        _threshold(data, enrolled)


def test_signed_reversals():
    """Count opposite winners separately from ties and preserve exact map keys."""

    rows = []
    for case in ("fixed", "loads", "paths_uniform", "paths_wide"):
        for j, seed in enumerate(("",) if case == "fixed" else ("1", str(2**64 - 1)), 1):
            for rule in RULES:
                for limit in ("matched", "budget", "prior"):
                    for cps in ((329, 340) if limit == "prior" else (329, 340, 590)):
                        value = 1. if cps == 340 else 0.
                        if case.startswith("paths") and cps == 590:
                            value = 2. if j == 1 else 1.
                        rows.append(dict(case=case, inventory=1, parameter_set_id=j, replicate_id=1,
                                         landscape_id=j if seed else 0, landscape_seed=seed,
                                         rule=rule, limit=limit, cps=cps, pollutant="TN", evaluation_seed=j,
                                         baseline_kg_yr=3., avoided_kg_yr=value))
    data = pd.DataFrame(rows[::-1])
    results = pd.DataFrame(_paired_responses(data))
    contrast = results[(results.left == "uniform/matched/340") & (results.right == "uniform/matched/590")]
    for case, ref in (("paths_uniform", "fixed"), ("paths_wide", "loads")):
        row = contrast[contrast.case == case].iloc[0]
        assert row.reference == ref and row.n == 2 and row.strict_reversals == 1
        assert row.tie == .5 and row.mean_shift_kg_yr == -1.5
    data.loc[data.case == "paths_wide", "landscape_seed"] = "bad"
    with pytest.raises(ValueError, match="Unpaired sensitivity reference"):
        list(_paired_responses(data))


def test_sensitivity_figures():
    """Keep exact map IDs and signed differences including the one-third tie."""
    seeds = [2**64 - 1, 2**64 - 2]
    grid = product(("loads", *PATHWAYS), RULES, seeds)
    rows = pd.DataFrame([dict(case=case, rule=rule, inventory=1, landscape_seed=str(seed),
                              deep_fraction=.3 if case == "loads" else .4,
                              difference_kg_yr=10 if case == "loads" else -20,
                              winner="340" if case == "loads" else "590") for case, rule, seed in grid])
    check_thresholds(rows, [1], seeds)
    assert len(rows) == 24
    assert (rows.deep_fraction.lt(1 / 3) == rows.difference_kg_yr.gt(0)).all()
    with pytest.raises(ValueError, match="threshold"):
        check_thresholds(rows.assign(landscape_seed=str(seeds[0])), [1], seeds)


def test_empty_and_incomplete_sensitivities():
    """Keep zero-load plans out of win fractions and reject missing map pairs."""
    rows = pd.DataFrame([dict(case=case, rule=rule, inventory=1, landscape_seed="5", deep_fraction=np.nan,
                              difference_kg_yr=0., winner="no_mass") for case, rule in product(("loads", *PATHWAYS), RULES)])
    check_thresholds(rows, [1], [5])
    for invalid in (rows.iloc[:-1], rows.assign(difference_kg_yr=1.), rows.assign(winner="590")):
        with pytest.raises(ValueError, match="threshold"):
            check_thresholds(invalid, [1], [5])
