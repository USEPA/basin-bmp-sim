"""Check contact in the East Fork example."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from math import fsum
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.config.parcel_geometry import read_parcel_layer
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools import contact as network
from examples.east_fork.tools.contact import (
    CASES,
    _assign,
    _balances,
    _check_design,
    _check_routes,
    _inputs,
    benchmark_network,
    build_inputs,
    check_contact,
    collect_contact,
    collect_load_contact,
    collect_wetland,
    prepare_contact,
    prepare_load_contact,
    prepare_ranked,
    prepare_wetland,
    wetland_summary,
)
from examples.east_fork.tools.delivery import STAT
from examples.east_fork.tools.enrollment import Design
from examples.east_fork.tools.land import ACRE_HA, CRS, HA

ROOT = Path(__file__).resolve().parents[1]

# Contact fractions from the three-landscape review, keyed by landscape seed.
# Changes in installation prices must leave the contact draws and masses intact.
SEEDS = (8931848996226405986, 8952617903651973418, 11659432812254695387)

CONTACT = {
    "none": (0., 0., 0.),
    "full": (1., 1., 1.),
    "half": (.5, .5, .5),
    "beta": (.5820110904273248, .3457165544522044, .5540220985715092),
    "mixture": (.7177864073662952, .47047738278368495, .6600620356586879),
}

# Annual TSS avoided in the first map of the three-landscape comparison.
AVOIDED = {"independent": 907.50094867, "high_bypass": 341.85789926, "low_bypass": 1715.73279411}

WETLAND = Path(__file__).resolve().parents[1] / "science/wetland"

POLLUTANTS = ("TN", "TP", "TSS")

WETLAND_SEEDS = (8931848996226405986, 8952617903651973418, 11659432812254695387, 1842641037940111209)


def test_waterway_contact_studies(tmp_path):
    """Run five portable configurations and reconcile TSS through the common design.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh input tree and separate destinations for all five studies.
    """
    shared = tmp_path / "equal_budget"
    shared.mkdir()
    for name in ("domain.gpkg", "outlets.gpkg"):
        shutil.copyfile(ROOT / "equal_budget" / name, shared / name)
    studies = tmp_path / "science" / "waterway"
    shutil.copytree(ROOT / "science" / "waterway", studies)
    fingerprints = set()
    for case, fractions in CONTACT.items():
        destination = tmp_path / "results" / case
        run_study(studies / f"study_{case}.yaml", destination)
        run = load_retained_stream_results(destination / "runs" / "waterway")
        assert run.inventory_ids == (1,)
        inventory = run.inventories[1]
        placement, = inventory["placements"]
        assert placement["pid"] == "1553" and placement["cps"] == 412
        assert placement["design"]["cost_quantity_ha"] == pytest.approx(.3711275752)
        assert placement["cost_usd"] == inventory["total_cost_usd"] == 3617.62

        expected = dict(zip(SEEDS, fractions, strict=True))
        for record in run.records:
            fingerprints.add(record["inventory_sha256"])
            tables = record["diagnostics"]["tables"]
            source, = (r for r in tables["background_pathways"] if r["pathway"] == "surface")
            exposure, = tables["bmp_exposure"]
            assert exposure["basis"] == "contact" and exposure["pathway"] == "surface"
            assert exposure["source_pid"] == exposure["host_pid"] == source["pid"] == "1553"
            fraction = expected.pop(source["landscape_seed"])
            assert exposure["fraction"] == pytest.approx(fraction, abs=1e-12)
            pair = record["values"]["TSS_export"]["1"]
            assert pair["baseline"] == pytest.approx(2222.05624283)
            assert source["mass_kg_yr"] == pytest.approx(pair["baseline"])
            design = exposure["design_kg_yr"]
            exposed = exposure["exposed_kg_yr"]
            removed = exposure["removed_kg_yr"]
            assert design == pytest.approx(.25 * pair["baseline"])
            assert exposure["outside_design_kg_yr"] + design == pytest.approx(pair["baseline"])
            assert exposed == pytest.approx(design * fraction)
            assert exposed + exposure["bypassed_kg_yr"] == pytest.approx(design)
            assert removed == pytest.approx(.4 * exposed)
            assert pair["change"] == pytest.approx(-removed)
            assert pair["scenario"] == pytest.approx(exposure["residual_kg_yr"])
            assert pair["scenario"] + removed == pytest.approx(pair["baseline"])
        assert not expected
    assert len(fingerprints) == 1


def test_waterway_mass_balance_and_persistent_contact(tmp_path):
    """Compare hydraulic contact assumptions on one fixed, priced installation.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh location for a small crossed study and a single-map replay.
    """
    land = gpd.GeoDataFrame({"pid": [10, 1553, 2000]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232325)])
    out = tmp_path / "contact"
    seeds = [0, 1, 2**64 - 1]
    for source, destination in prepare_contact(out, land.iloc[::-1], seeds):
        run_study(source, destination)
    rows = collect_contact(out)
    with pytest.raises(ValueError, match="Incomplete Fivemile waterway"):
        check_contact(rows.iloc[1:], seeds)
    small = rows[rows.landscape_seed.isin(seeds[:2])]
    check_contact(small, seeds[:2])
    assert len(small) == 10
    assert len(rows) == 5 * len(seeds)
    assert set(pd.read_csv(out / "contact.csv").landscape_seed) == set(seeds)
    assert rows.source_pid.eq("1553").all() and rows.inventory_sha256.nunique() == 1
    np.testing.assert_allclose(rows.buffer_area_ha, .10668)
    np.testing.assert_allclose(rows.cost_usd, 1039.88)
    booked = pd.read_csv(out / "installation.csv")
    assert len(booked) == 1 and booked.scenario.item() == 2
    assert booked.gross_usd.item() == 1039.88 and booked.county_standard_usd.item() == 848.60
    np.testing.assert_allclose(booked.linear_length_m * booked.width_m / 10000, booked.quantity_ha)
    np.testing.assert_allclose(booked.portion_treated, .25)
    alternate = tmp_path / "checks"
    for source, destination in prepare_contact(alternate, land, seeds, scenario=5):
        run_study(source, destination)
    checked = collect_contact(alternate, scenario=5)
    assert checked.cost_usd.eq(1747.61).all()
    assert not checked.inventory_sha256.equals(rows.inventory_sha256)
    keep = rows.columns.difference(["cost_usd", "inventory_sha256"])
    pd.testing.assert_frame_equal(rows[keep], checked[keep], check_exact=True)
    np.testing.assert_allclose(rows.contributing_area_ha, .25)
    np.testing.assert_allclose(rows.outside_design_kg_yr, 187.5)
    np.testing.assert_allclose(rows.bypassed_kg_yr + rows.exposed_kg_yr, 62.5)
    np.testing.assert_allclose(rows.removed_kg_yr + rows.residual_kg_yr, 250.)
    net = rows.pivot(index="landscape_seed", columns="case", values="removed_kg_yr")
    np.testing.assert_allclose(net["none"], 0.)
    np.testing.assert_allclose(net["full"], 25.)
    np.testing.assert_allclose(net["half"], 12.5)
    assert net.beta.between(0., 25., inclusive="neither").all()
    assert net.mixture.min() == 0. < net.mixture.max() < 25.
    for case in ("beta", "mixture"):
        cfg = yaml.safe_load((out / "inputs" / f"formulation_{case}.yaml").read_text(encoding="utf-8"))
        fraction = cfg["bmp_exposure"][0]["fraction"]
        assert (1. - fraction["zero_probability"]) * fraction["mean_when_positive"] == .5

    # Changing the position in the experiment grid must leave contact unchanged.
    inputs = tmp_path / "standalone"
    inputs.mkdir()
    _inputs(inputs, land, [seeds[-1]])
    moved = inputs.rename(tmp_path / "moved")
    run_study(moved / "study_mixture.yaml", tmp_path / "replay")
    record, = load_retained_stream_results(tmp_path / "replay/runs/waterway").records
    assert record["values"]["TSS_export"]["1"]["change"] == pytest.approx(-net.mixture.iloc[-1])
    # Reuse only when the recorded setup matches the run.
    config = out / "inputs/formulation_none.yaml"
    config.write_bytes(config.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Changed input"):
        collect_contact(out)


@pytest.mark.parametrize("seeds", [[], [1, 1]])
def test_distinct_maps(tmp_path, seeds):
    """Reject missing or repeated landscape seeds before writing inputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty workspace.
    seeds : list of int
        Invalid landscape levels.
    """
    with pytest.raises(ValueError, match="distinct landscape"):
        prepare_contact(tmp_path / "contact", None, seeds)
    assert not (tmp_path / "contact").exists()


def test_waterway_load_contact_alignment(tmp_path):
    """Verify ranked contact fractions, unchanged design supply and retained removals.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary standalone inputs and separate study outputs.
    """
    for folder, names in (("equal_budget", ("domain.gpkg", "outlets.gpkg")),
                          ("science/waterway", ("bmp_cost.csv", "conditional.csv"))):
        (tmp_path / folder).mkdir(parents=True)
        for name in names:
            shutil.copyfile(ROOT / folder / name, tmp_path / folder / name)
    studies = tmp_path / "science" / "load_contact"
    shutil.copytree(ROOT / "science" / "load_contact", studies)

    fingerprints = set()
    design = {}
    grid = [k / 11 for k in range(12)]
    for case, expected in AVOIDED.items():
        destination = tmp_path / "results" / case
        run_study(studies / f"study_{case}.yaml", destination)
        run = load_retained_stream_results(destination / "runs" / "waterway")
        record, = run.records
        fingerprints.add(record["inventory_sha256"])
        assert record["total_cost_usd"] == 61711.86
        installed = run.inventories[1]["placements"]
        assert len(installed) == 12 and {p["cps"] for p in installed} == {412}
        tables = record["diagnostics"]["tables"]
        assert {s["landscape_seed"] for s in tables["background_pathways"]} == {8931848996226405986}
        rows = tables["bmp_exposure"]
        mass = {r["source_pid"]: r["design_kg_yr"] for r in rows}
        assert len(rows) == len(mass) == 12
        assert set(mass) == {p["pid"] for p in installed}
        if case == "independent":
            design = mass
        assert mass == design
        for row in rows:
            assert row["host_pid"] == row["source_pid"]
            assert row["exposed_kg_yr"] + row["bypassed_kg_yr"] == pytest.approx(row["design_kg_yr"])
            assert row["removed_kg_yr"] == pytest.approx(.4 * row["exposed_kg_yr"])
        ranked = sorted(rows, key=lambda r: (design[r["source_pid"]], int(r["source_pid"])))
        contacts = [row["fraction"] for row in ranked]
        assert sorted(contacts) == pytest.approx(grid)
        if case != "independent":
            assert contacts == pytest.approx(grid[::-1] if case == "high_bypass" else grid)

        pair = record["values"]["TSS_export"]["1"]
        assert pair["baseline"] == pytest.approx(20575.90693369)
        assert pair["scenario"] == pytest.approx(fsum(r["residual_kg_yr"] for r in rows))
        assert -pair["change"] == pytest.approx(fsum(r["removed_kg_yr"] for r in rows))
        assert -pair["change"] == pytest.approx(expected, abs=1e-7)
    assert len(fingerprints) == 1


def test_two_route_ordering():
    """Recover the 90 kg and 10 kg source example, including the endpoints."""
    pids = ["10", "20"]
    mass = {"10": 90., "20": 10.}
    assert _assign("high_bypass", 0, pids, mass) == {"10": 0., "20": 1.}
    assert _assign("low_bypass", 0, pids, mass) == {"10": 1., "20": 0.}
    # The permutation does not inspect the ranked input.
    assert _assign("independent", 42, pids, mass) == _assign("independent", 42, pids, {})
    assert all(_assign(case, 0, ["10"], mass) == {"10": .5} for case in CASES)


def test_paired_waterway_loads(tmp_path):
    """Reconcile design, contact, export and booked dollars for three local installations.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary destination for the standard studies and their source ledgers.
    """
    land = gpd.GeoDataFrame({"pid": [10, 1553, 2000]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232325)])
    out = tmp_path / "joint"
    seeds = [0, 2**64 - 1]
    initial = prepare_load_contact(out, land.iloc[::-1], seeds)
    assert len(initial) == len(seeds)
    assert not list((out / "inputs").glob("study_high_bypass_*.yaml"))
    with pytest.raises(FileNotFoundError):
        prepare_ranked(out)
    for source, destination in initial:
        run_study(source, destination)
    extremes = prepare_ranked(out)
    assert len(extremes) == 2 * len(seeds)
    for source, destination in extremes:
        run_study(source, destination)
    summary = collect_load_contact(out)
    assert len(summary) == len(CASES) * len(seeds)
    assert set(pd.read_csv(out / "load_contact.csv").landscape_seed) == set(seeds)
    assert summary.inventory_sha256.nunique() == 1
    np.testing.assert_allclose(summary.cost_usd, 3 * 1039.88)
    prices = pd.read_csv(out / "installation.csv")
    assert len(prices) == 3 and prices.host_pid.is_unique
    np.testing.assert_allclose(prices.gross_usd.sum(), summary.cost_usd)
    other = tmp_path / "checks"
    for source, destination in prepare_load_contact(other, land, seeds, scenario=10):
        run_study(source, destination)
    for source, destination in prepare_ranked(other):
        run_study(source, destination)
    alternate = collect_load_contact(other, scenario=10)
    np.testing.assert_allclose(alternate.cost_usd, 3 * 1981.92)
    changed = pd.read_csv(tmp_path / "checks/load_contact_routes.csv")
    original = pd.read_csv(out / "load_contact_routes.csv")
    keep = original.columns.difference(["cost_usd", "inventory_sha256"])
    pd.testing.assert_frame_equal(changed[keep], original[keep], check_exact=True)
    np.testing.assert_allclose(summary.mean_contact, .5)
    np.testing.assert_allclose(summary.permutation_mean_removed_kg_yr, .2 * summary.design_kg_yr)
    np.testing.assert_allclose(summary.design_kg_yr, .25 * summary.eligible_kg_yr)
    np.testing.assert_allclose(summary.design_kg_yr, summary.exposed_kg_yr + summary.bypassed_kg_yr)
    np.testing.assert_allclose(summary.fraction, summary.exposed_kg_yr / summary.design_kg_yr)
    np.testing.assert_allclose(summary.removed_kg_yr, .4 * summary.exposed_kg_yr)
    np.testing.assert_allclose(summary.eligible_kg_yr, summary.removed_kg_yr + summary.residual_kg_yr)
    routes = pd.read_csv(out / "load_contact_routes.csv")
    assert len(routes) == 3 * len(summary)
    assert routes.groupby(["source_pid", "landscape_seed"]).design_kg_yr.nunique().eq(1).all()
    assert routes.groupby("source_pid").design_kg_yr.nunique().eq(2).all()
    for (_, case), group in routes.groupby(["landscape_seed", "case"]):
        fractions = group.sort_values("design_kg_yr").fraction.tolist()
        assert sorted(fractions) == [0., .5, 1.]
        if case == "high_bypass":
            assert fractions == [1., .5, 0.]
        elif case == "low_bypass":
            assert fractions == [0., .5, 1.]
    paired = summary.pivot(index="landscape_seed", columns="case", values="fraction")
    assert paired.independent.between(paired.high_bypass, paired.low_bypass).all()
    assert (paired.high_bypass < .5).all() and (paired.low_bypass > .5).all()
    np.testing.assert_allclose(paired.high_bypass + paired.low_bypass, 1.)


@pytest.mark.parametrize("seeds", [[], [2, 2]])
def test_require_distinct_maps(tmp_path, seeds):
    """Reject unidentifiable load maps before preparing any sites.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty workspace.
    seeds : list of int
        Invalid map keys.
    """
    with pytest.raises(ValueError, match="distinct landscape"):
        prepare_load_contact(tmp_path / "joint", None, seeds)


@pytest.mark.parametrize("network", ["benchmark", "fivemile"])
def test_native_connected_wetland(tmp_path, network):
    """Check physical pairing, source contact and all three reporting points.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Standalone study inputs and fresh destinations.
    network : str
        Four synthetic hectares or the seven Fivemile parcels.
    """
    inputs = tmp_path / "inputs"
    shutil.copytree(WETLAND / network, inputs)
    cases = ["full", "none", "half", "disconnected"]
    if network == "benchmark":
        source, host, contributors = "101", "103", {"101", "102", "103"}
        cost, seeds = 28950.84, WETLAND_SEEDS[:1]
    else:
        source, host, contributors = "1322", "1365", {"1322", "1341", "1348", "1365"}
        cost, seeds = 69453.51, WETLAND_SEEDS
        cases.extend(["beta", "variable"])

    inventory_hashes, backgrounds, baselines = set(), {}, {}
    for case in cases:
        result = tmp_path / case
        run_study(inputs / f"study_{case}.yaml", result)
        run = load_retained_stream_results(result / "runs/wetland")
        assert run.inventory_ids == (1,)
        placement, = run.inventories[1]["placements"]
        assert placement["pid"] == host and placement["cps"] == 656
        assert placement["cost_usd"] == cost
        assert {r["pid"]: r["fraction"] for r in placement["design"]["treated"]} == dict.fromkeys(contributors, 1.)
        assert sorted(r["parameter_set_id"] for r in run.records) == list(range(1, len(seeds) + 1))
        for record in run.records:
            inventory_hashes.add(record["inventory_sha256"])
            assert record["total_cost_usd"] == cost
            seed = seeds[record["parameter_set_id"] - 1]
            tables = record["diagnostics"]["tables"]
            background = tables["background_pathways"]
            assert {r["landscape_seed"] for r in background} == {seed}
            assert background == backgrounds.setdefault(seed, background)
            routes = tables["bmp_exposure"]
            assert len(routes) == 5 * len(contributors)
            assert {r["source_pid"] for r in routes} == contributors
            for row in routes:
                assert row["host_pid"] == host and row["pathway"] in {"surface", "shallow subsurface"}
                fraction = row["fraction"]
                if case == "disconnected":
                    assert fraction == (0. if row["source_pid"] == source else 1.)
                elif case in ("none", "half", "full"):
                    assert fraction == {"none": 0., "half": .5, "full": 1.}[case]
                else:
                    assert 0 <= fraction <= 1
                assert row["exposed_kg_yr"] + row["bypassed_kg_yr"] == pytest.approx(row["design_kg_yr"])
                assert row["removed_kg_yr"] == pytest.approx(.4 * row["exposed_kg_yr"])

            values = record["values"]
            for pol, delivery in zip(POLLUTANTS, (.8, .8, .6)):
                points = values[f"{pol}_export"]
                assert set(points) == {"upper", "host", "lower"}
                for location, pair in points.items():
                    key = (seed, pol, location)
                    assert pair["baseline"] == baselines.setdefault(key, pair["baseline"])
                    assert pair["scenario"] - pair["baseline"] == pytest.approx(pair["change"])
                assert points["upper"]["change"] == 0
                removed = fsum(r["removed_kg_yr"] for r in routes if r["pollutant"] == pol)
                assert -points["host"]["change"] == pytest.approx(removed)
                assert -points["lower"]["change"] == pytest.approx(removed * delivery)

            if network == "benchmark":
                expected = {"full": (16.8, .8736, 180.), "half": (8.4, .4368, 90.),
                            "none": (0., 0., 0.), "disconnected": (11.2, .5824, 120.)}
                lower = [values[f"{pol}_export"]["lower"] for pol in POLLUTANTS]
                assert [p["baseline"] for p in lower] == pytest.approx((85., 4.42, 700.))
                assert [-p["change"] for p in lower] == pytest.approx(expected[case])
            elif seed == WETLAND_SEEDS[0] and case in ("beta", "variable"):
                # The first landscape distinguishes the two equal-mean contact distributions.
                expected_tn = {"beta": 88.85127959850524, "variable": 93.39752236127924}
                assert -values["TN_export"]["lower"]["change"] == pytest.approx(expected_tn[case])
    assert len(inventory_hashes) == 1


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
    studies = prepare_wetland(parent / "run", Design(landscapes=3))
    assert len(studies) == 10
    for source, destination in studies:
        run_study(source, destination)
    collect_wetland(parent / "run")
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
    summary = pd.read_csv(review / "paired_contact.csv").set_index(["case", "pollutant"])
    assert len(summary) == 18 and summary.landscapes.eq(3).all()
    assert summary.loc[("half", "TN"), "contact_share"] == pytest.approx(.5)
    with pytest.raises(FileExistsError):
        prepare_wetland(review)


def test_planting_prices_preserve_routing(review, tmp_path):
    """Compare dense and light planting through contact, bypass and downstream export.

    Parameters
    ----------
    review : pathlib.Path
        Reference light planting review.
    tmp_path : pathlib.Path
        Directory for the dense planting rerun.
    """
    dense = tmp_path / "dense"
    for source, destination in prepare_wetland(dense, Design(landscapes=3), scenario=1):
        run_study(source, destination)
    collect_wetland(dense, scenario=1)
    for folder in ("benchmark", "."):
        alternate, current = dense / folder, review / folder
        pool, = pd.read_csv(alternate / "installation.csv").itertuples()
        assert pool.scenario == 1
        cost, standard, hu = [round(rate * pool.quantity_ha / ACRE_HA, 2)
                              for rate in (15054.05, 11898.64, 14231.77)]
        assert (pool.gross_usd, pool.county_standard_usd, pool.county_hu_usd) == (cost, standard, hu)
        for name in ("sites", "background_pathways", "routes", "contact", "outcomes"):
            left, right = [pd.read_csv(root / f"{name}.csv") for root in (alternate, current)]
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


def test_whole_parcels_and_complete_branches():
    """Independently trace both contributing areas in the original GeoPackage."""
    land, host, report = network.east_fork_network()
    assert (host, report) == (1365, 1374)
    assert land.pid.is_unique and land.pid.dtype == "int64" and land.pid_down.dtype == "Int64"
    assert land.crs.to_epsg() == CRS
    source = STAT / "parcels.gpkg"
    trace = """
        WITH RECURSIVE contributors(pid) AS (
            SELECT ?
            UNION
            SELECT d.pid FROM parcel_down d JOIN contributors c ON d.pid_down = c.pid
        )
        SELECT pid, pid_down FROM parcel_down JOIN contributors USING (pid)
    """
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        treated = dict(db.execute(trace, (host,)))
        total = dict(db.execute(trace, (report,)))
    assert treated == {1322: 1341, 1341: host, 1348: host, host: report}
    assert total == {**treated, 1358: report, 1367: report, report: 1389}
    assert land.pid.tolist() == sorted(total)
    assert land.loc[land.pid_down.isna(), "pid"].tolist() == [report]
    assert land.dropna(subset=["pid_down"]).set_index("pid").pid_down.to_dict() == {
        pid: target for pid, target in total.items() if pid != report}

    original = read_parcel_layer(source, "parcels").set_index("pid").loc[land.pid].to_crs(CRS)
    assert land.geometry.to_wkb().tolist() == original.geometry.to_wkb().tolist()
    area = land.set_index("pid").area / HA
    assert area[host] == pytest.approx(10.044045, abs=1e-6)
    assert area.loc[list(treated)].sum() == pytest.approx(45.850810, abs=1e-6)
    assert area.sum() == pytest.approx(106.114975, abs=1e-6)


@pytest.mark.parametrize(("change", "error"), [
    ("DELETE FROM parcel_down WHERE pid=1322", "network changed"),
    ("UPDATE parcel_down SET pid_down=1322 WHERE pid=1", "network changed"),
    ("UPDATE parcel_down SET pid_down=1322 WHERE pid=1374", "cycle"),
    ("DELETE FROM field_eligibility_cover WHERE pid=1358", "crop-dominant"),
    (None, "AFO"),
])
def test_changed_control_is_rejected(tmp_path, monkeypatch, change, error):
    """Ensure a graph or eligibility change cannot silently alter the example.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary copy destination.
    monkeypatch : pytest.MonkeyPatch
        Redirect reads to temporary inputs.
    change : str or None
        SQL statement introducing the change, or None to enable livestock inputs.
    error : str
        Expected validation failure.
    """
    for name in ("parcels.gpkg", "formulation.yaml"):
        shutil.copyfile(STAT / name, tmp_path / name)
    monkeypatch.setattr(network, "STAT", tmp_path)
    if change is None:
        with (tmp_path / "formulation.yaml").open("a", encoding="utf-8") as fp:
            fp.write("\nanimal_operations: unexpected.gpkg\n")
    else:
        with closing(sqlite3.connect(tmp_path / "parcels.gpkg")) as db:
            db.execute(change)
            db.commit()
    with pytest.raises(ValueError, match=error):
        network.east_fork_network()


@pytest.fixture
def experiment(tmp_path):
    """Write two matched landscapes with distinct eligible masses.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary output folder.

    Returns
    -------
    pathlib.Path
        Ledger directory.
    """
    sites = pd.DataFrame({"pid": [1322, 1341, 1348, 1358, 1365, 1367, 1374],
                          "pid_down": [1341, 1365, 1365, 1374, 1374, 1374, None]})
    sites.to_csv(tmp_path / "sites.csv", index=False)
    contact, outcomes = [], []
    for i, mass in enumerate([100., 300.]):
        for case, share in (("none", 0), ("half", .5), ("full", 1),
                            ("beta", .3 + .4 * i), ("variable", .4 * i), ("disconnected", .75)):
            for pollutant, factor in (("TN", 1), ("TP", .1), ("TSS", 100)):
                keys = dict(inventory_sha256="b" * 64, landscape_id=i, landscape_seed=31 + i, case=case, pollutant=pollutant)
                eligible = mass * factor
                exposed = eligible * share
                removed = exposed * .4
                contact.append(dict(**keys, wetland_ha=1.25, contributing_ha=89.,
                                    design_kg_yr=eligible, exposed_kg_yr=exposed,
                                    bypassed_kg_yr=eligible - exposed, deep_kg_yr=0., removed_kg_yr=removed))
                passage = .6 if pollutant == "TSS" else .8
                for point, baseline, avoided in (("upper", eligible / 2, 0), ("host", eligible, removed),
                                                 ("lower", eligible * 2, passage * removed)):
                    outcomes.append(dict(**keys, location=point, baseline_kg_yr=baseline,
                                         scenario_kg_yr=baseline - avoided, avoided_kg_yr=avoided,
                                         cost_usd=12500.))
    pd.DataFrame(contact).to_csv(tmp_path / "contact.csv", index=False)
    pd.DataFrame(outcomes).to_csv(tmp_path / "outcomes.csv", index=False)
    return tmp_path


def test_paired_wetland_summary(experiment):
    """Check mass-weighted contact and routed pollutant values.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    data = wetland_summary(experiment).set_index(["case", "pollutant"])
    assert data.landscapes.eq(2).all() and len(data) == 18
    assert data.loc[("beta", "TN"), "contact_share"] == pytest.approx(.60)
    assert data.loc[("variable", "TN"), "contact_share"] == pytest.approx(.30)
    assert data.loc[("beta", "TN"), "lower_avoided_kg_yr"] == pytest.approx(38.40)
    for pol, value in (("TN", 64.), ("TP", 6.4), ("TSS", 4800.)):
        assert data.loc[("full", pol), "lower_avoided_kg_yr"] == pytest.approx(value)


def test_missing_paired_result(experiment):
    """Avoid silently averaging unequal landscape sets.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    path = experiment / "outcomes.csv"
    pd.read_csv(path).iloc[1:].to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        wetland_summary(experiment)


def test_single_landscape_and_inventory(experiment):
    """Keep one observation per landscape and reject mixed designs.

    Parameters
    ----------
    experiment : pathlib.Path
        Synthetic CSV inputs.
    """
    for name in ("outcomes", "contact"):
        path = experiment / f"{name}.csv"
        frame = pd.read_csv(path).query("landscape_id == 0")
        if name == "outcomes":
            frame.loc[frame.avoided_kg_yr == 0, "avoided_kg_yr"] = -1e-13
        frame.to_csv(path, index=False)
    result = wetland_summary(experiment)
    assert result.landscapes.eq(1).all()
    assert result[result.case == "none"].lower_avoided_kg_yr.tolist() == pytest.approx([0., 0., 0.])
    frame.loc[0, "inventory_sha256"] = "a" * 64
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="shared wetland inventory"):
        wetland_summary(experiment)


def test_relabelled_landscape(experiment):
    """A duplicate seed cannot create another independent landscape.

    Parameters
    ----------
    experiment : pathlib.Path
        Two maps with distinct IDs.
    """
    for name in ("outcomes", "contact"):
        path = experiment / f"{name}.csv"
        pd.read_csv(path).assign(landscape_seed=31).to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        wetland_summary(experiment)


def test_cell_response_and_conversion(review):
    """Check pooled area, displaced source mass, signed response and lower delivery.

    Parameters
    ----------
    review : pathlib.Path
        Reconciled Fivemile studies, including the hydraulic screen.
    """
    frame = pd.read_csv(review / "cell_screen.csv")
    assert len(frame) == 3 * 3 * 2 * 2
    assert not frame.duplicated(["landscape_id", "pollutant", "pool_ha", "record_year"]).any()
    assert set(frame.landscape_seed) == set(SEEDS)
    assert frame.system_ha.eq(.8).all()
    assert frame.groupby("pool_ha").gross_usd.first().to_dict() == {.4: 11580.34, .8: 23160.67}
    np.testing.assert_allclose(frame.nominal_days_at_half_m * frame.cell_water_m3_yr, frame.pool_ha * 5000 * 365)
    np.testing.assert_allclose(frame.cell_after_conversion_kg_yr,
                               (frame.inlet_kg_yr - frame.displaced_kg_yr) * frame.contact * frame.conditional_removal)
    np.testing.assert_allclose(frame.converted_avoided_kg_yr, frame.displaced_kg_yr + frame.cell_after_conversion_kg_yr)
    np.testing.assert_allclose(frame.lower_converted_avoided_kg_yr,
                               frame.converted_avoided_kg_yr * np.where(frame.pollutant == "TSS", .6, .8))
    # Test 2015's fitted fraction against the next full year before
    # examining the 2016 release as a separate retrospective sensitivity.
    tp = frame[frame.pollutant == "TP"]
    fitted = tp[tp.record_year == 2015].conditional_removal.unique().item()
    holdout = tp[tp.record_year == 2016]
    assert (holdout.unchanged_avoided_kg_yr < 0).all()
    observed = pd.read_csv(ROOT / "empirical/response/cell_balance.csv", dtype={"period": str})
    year = observed[(observed.period == "2016") & (observed.quantity == "TP")].iloc[0]
    assert year.cell_in_kg * fitted == pytest.approx(.70427928)
    np.testing.assert_allclose(holdout.conditional_removal * year.cell_in_kg, year.cell_in_kg - year.cell_out_kg)
    np.testing.assert_allclose(holdout.contact * year.system_in_kg, year.cell_in_kg)
