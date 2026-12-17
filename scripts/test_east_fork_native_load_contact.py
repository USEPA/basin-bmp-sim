"""Check site-level sediment contact and the limits for one shared Fivemile map."""

from math import fsum
from pathlib import Path
import shutil

import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


ROOT = Path(__file__).resolve().parents[1] / "examples" / "east_fork"
# Annual TSS avoided in the first map of the three-landscape comparison.
AVOIDED = {"independent": 907.50094867, "high_bypass": 341.85789926, "low_bypass": 1715.73279411}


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
