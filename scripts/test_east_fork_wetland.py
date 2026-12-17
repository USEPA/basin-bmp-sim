"""Exercise both connected wetland experiments with the packaged annual model."""

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_wetland import _balances, _check_design, _check_routes, run
from scripts.east_fork_wetland_inputs import benchmark_network, build_inputs


@pytest.fixture(scope="module")
def review(tmp_path_factory):
    """Generate one small, complete review and move it like a downloaded ZIP.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Shared test directory factory.

    Returns
    -------
    pathlib.Path
        Portable result folder.
    """
    parent = tmp_path_factory.mktemp("wetland")
    run(parent / "run", Design(landscapes=3))
    return (parent / "run").rename(parent / "moved")


def test_hand_calculation(review):
    """Check exact source and delivered loads independent of the diagnostics.

    Parameters
    ----------
    review : pathlib.Path
        Generated studies.
    """
    frame = pd.read_csv(review / "benchmark/outcomes.csv")
    assert len(frame) == 36 and frame.cost_usd.eq(28950.84).all()
    pool = pd.read_csv(review / "benchmark/installation.csv").iloc[0]
    assert pool.quantity_ha == 1. and pool.contributing_ha == 3. and pool.scenario == 2
    assert (pool.gross_usd, pool.county_standard_usd, pool.county_hu_usd) == (28950.84, 22914.53, 27382.24)
    for pol, initial, removed in (("TN", [50, 75, 85], [0, 21, 16.8]),
                                  ("TP", [2.6, 3.9, 4.42], [0, 1.092, .8736]),
                                  ("TSS", [500, 750, 700], [0, 300, 180])):
        for case, factor in (("none", 0.), ("half", .5), ("full", 1.), ("disconnected", 2 / 3)):
            rows = frame[(frame.case == case) & (frame.pollutant == pol)].set_index("location")
            rows = rows.loc[["upper", "host", "lower"]]
            np.testing.assert_allclose(rows.baseline_kg_yr, initial)
            np.testing.assert_allclose(rows.avoided_kg_yr, np.array(removed) * factor)
            np.testing.assert_allclose(rows.scenario_kg_yr, initial - np.array(removed) * factor)


def test_fixed_design_paired_inputs_and_bypass(review):
    """Only contact changes across cases, even for an indirect contributor.

    Parameters
    ----------
    review : pathlib.Path
        Generated studies.
    """
    points = pd.read_csv(review / "outcomes.csv")
    routes = pd.read_csv(review / "routes.csv")
    assert len(points) == 6 * 3 * 3 * 3 and len(routes) == 6 * 3 * 4 * 5
    assert set(routes.landscape_seed) == set(Design(landscapes=3).landscape_seeds)
    assert set(routes.source_pid) == {1322, 1341, 1348, 1365} and routes.host_pid.eq(1365).all()
    assert routes.inventory_sha256.nunique() == 1
    pool, = pd.read_csv(review / "installation.csv").itertuples()
    assert pool.scenario == 2 and pool.cps == 656 and pool.host_pid == 1365
    assert pool.gross_usd == 69453.51 and routes.cost_usd.eq(pool.gross_usd).all()
    assert (pool.county_standard_usd, pool.county_hu_usd) == (54972.30, 65690.41)
    np.testing.assert_allclose(routes.wetland_ha, pool.quantity_ha)
    assert pool.quantity_ha < pool.contributing_ha
    assert points[points.location == "upper"].avoided_kg_yr.eq(0).all()
    assert points[points.case == "none"].avoided_kg_yr.eq(0).all()
    coordinates = ["landscape_id", "pollutant", "location"]
    assert points.groupby(coordinates).baseline_kg_yr.nunique().eq(1).all()
    assert points.groupby(["pollutant", "location"]).baseline_kg_yr.nunique().eq(3).all()
    assert routes.groupby(["landscape_id", "source_pid", "pathway", "pollutant"]).design_kg_yr.nunique().eq(1).all()
    assert routes[routes.case == "beta"].fraction.between(0., 1., inclusive="neither").all()
    mixture = routes[routes.case == "variable"]
    assert mixture.fraction.min() == 0 < mixture.fraction.max() < 1
    for case in ("beta", "variable"):
        cfg = yaml.safe_load((review / "inputs" / f"formulation_{case}.yaml").read_text(encoding="utf-8"))
        for rule in cfg["bmp_exposure"]:
            f = rule["fraction"]
            assert (1 - f["zero_probability"]) * f["mean_when_positive"] == .5
    keys = ["landscape_id", "pollutant"]
    lost = routes[(routes.source_pid == 1322) & (routes.case == "full")].groupby(keys).removed_kg_yr.sum()
    by_case = points[points.location == "host"].pivot(index=keys, columns="case", values="avoided_kg_yr")
    np.testing.assert_allclose(by_case.full - by_case.disconnected, lost.loc[by_case.index])
    downstream = points[points.location == "lower"].pivot(index=keys, columns="case", values="avoided_kg_yr")
    ratio = np.where(downstream.index.get_level_values("pollutant") == "TSS", .6, .8)
    np.testing.assert_allclose(downstream, by_case.mul(ratio, axis=0))
    assert (review / "wetland.pdf").read_bytes().startswith(b"%PDF")
    assert "1322" in (review / "index.html").read_text(encoding="utf-8")
    assert "Gross pool cost" in (review / "index.html").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        run(review)


def test_legacy_prices_preserve_routing(review, tmp_path):
    """Match both native experiments through contact, bypass and downstream export.

    Parameters
    ----------
    review : pathlib.Path
        Reference light planting review.
    tmp_path : pathlib.Path
        Directory for the archived-price rerun.
    """
    old = tmp_path / "legacy"
    run(old, Design(landscapes=3), scenario=None)
    for folder, cost in (("benchmark", 22000.), (".", 52778.33)):
        previous, current = old / folder, review / folder
        legacy, = pd.read_csv(previous / "installation.csv").itertuples()
        assert legacy.gross_usd == cost and pd.isna(legacy.county_standard_usd) and pd.isna(legacy.county_hu_usd)
        for name in ("sites", "background_pathways", "routes", "contact", "outcomes"):
            left, right = [pd.read_csv(root / f"{name}.csv") for root in (previous, current)]
            if "cost_usd" in left:
                assert left.cost_usd.eq(cost).all() and not right.cost_usd.eq(cost).any()
                assert left.inventory_sha256.iloc[0] != right.inventory_sha256.iloc[0]
                left, right = [t.drop(columns=["cost_usd", "inventory_sha256"]) for t in (left, right)]
            pd.testing.assert_frame_equal(left, right, check_exact=True)


@pytest.mark.parametrize("scenario,amount", [(1, 37199.37), (12, 16383.95)])
def test_other_pool_designs(tmp_path, scenario, amount):
    """Retain all upstream sources and reject a cost from another design.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty input directory.
    scenario : int
        FY 2025 planting alternative.
    amount : float
        Gross one-hectare cost in USD.
    """
    sites, _ = build_inputs(tmp_path, benchmark_network(), 102, [1], variable_loads=False, scenario=scenario)
    strategy = yaml.safe_load((tmp_path / "strategy.yaml").read_text(encoding="utf-8"))
    assert strategy["deterministic_design"] is False and (tmp_path / "pricing.json").exists()
    root = tmp_path / "inventory"
    _, hashes, _ = inventory_source(root)
    inv, _ = read_inventory(root, 1, hashes)
    item, = inv["placements"]
    assert _check_design(item, sites, scenario=scenario)["gross_usd"] == amount
    assert {p["pid"] for p in item["design"]["treated"]} == {"101", "102", "103"}
    with pytest.raises(ValueError):
        _check_design(item, sites, scenario=2)


def test_portable_study(review, tmp_path):
    """Replay a saved study with its original inventory in a different directory.

    Parameters
    ----------
    review : pathlib.Path
        Moved review package.
    tmp_path : pathlib.Path
        Destination for the repeated study.
    """
    run_study(review / "inputs/study_variable.yaml", tmp_path / "again")
    old, new = [load_retained_stream_results(p / "runs/wetland") for p in (review / "variable", tmp_path / "again")]
    assert list(old.records) == list(new.records)


def test_rejects_incomplete_or_misattributed_credit(review):
    """Fail on a lost branch, partial coverage, bypassed mass loss or false upper credit.

    Parameters
    ----------
    review : pathlib.Path
        Annual source and treatment diagnostics.
    """
    data = load_retained_stream_results(review / "full/runs/wetland")
    record = next(iter(data.records))
    sites = pd.read_csv(review / "sites.csv")
    seed = Design().landscape_seeds[0]
    masses, rows = _check_routes(sites, "full", record, seed)
    placement, = data.inventories[1]["placements"]
    placement["design"]["treated"][-1]["fraction"] = .75
    with pytest.raises(ValueError, match="coverage"):
        _check_design(placement, sites)
    record["values"]["TN_export"]["upper"]["change"] = -5.
    with pytest.raises(ValueError, match="TN at upper"):
        _balances(sites, record, masses, rows, {})
    rows[0]["bypassed_kg_yr"] += 1.
    with pytest.raises(ValueError, match="contact"):
        _check_routes(sites, "full", record, seed)
    rows.pop(0)
    with pytest.raises(ValueError, match="routes"):
        _check_routes(sites, "full", record, seed)
