"""Check the five packaged annual studies of grassed waterway contact in Fivemile."""

from pathlib import Path
import shutil

import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


ROOT = Path(__file__).resolve().parents[1] / "examples" / "east_fork"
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
