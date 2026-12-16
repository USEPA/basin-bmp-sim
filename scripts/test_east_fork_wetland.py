"""Exercise both connected wetland experiments with the packaged annual model."""

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_wetland import _balances, _check_design, _check_routes, run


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
    assert len(frame) == 36 and frame.cost_usd.eq(22000.).all()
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
    assert routes.cost_usd.eq(52778.33).all() and routes.inventory_sha256.nunique() == 1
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
    with pytest.raises(FileExistsError):
        run(review)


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
