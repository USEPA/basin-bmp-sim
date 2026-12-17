"""Exercise the portable connected wetland studies through the standard study runner."""

from math import fsum
from pathlib import Path
import shutil

import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


WETLAND = Path(__file__).resolve().parents[1] / "examples/east_fork/science/wetland"
POLLUTANTS = ("TN", "TP", "TSS")
SEEDS = (8931848996226405986, 8952617903651973418, 11659432812254695387, 1842641037940111209)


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
        cost, seeds = 28950.84, SEEDS[:1]
    else:
        source, host, contributors = "1322", "1365", {"1322", "1341", "1348", "1365"}
        cost, seeds = 69453.51, SEEDS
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
            elif seed == SEEDS[0] and case in ("beta", "variable"):
                # The first archived landscape distinguishes the two equal-mean contact distributions.
                expected_tn = {"beta": 88.85127959850524, "variable": 93.39752236127924}
                assert -values["TN_export"]["lower"]["change"] == pytest.approx(expected_tn[case])
    assert len(inventory_hashes) == 1
