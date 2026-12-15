"""Independent moment checks and integrity tests for the Fivemile demonstration."""

from itertools import product
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_demo import _digest, _files, check_inputs, run, verify
from scripts.east_fork_demo_analysis import analyze, convergence
from scripts.east_fork_demo_variance import moments
from scripts.east_fork_pilot import run as pilot
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_pilot_precision import partition
from scripts.east_fork_pilot_summary import SHARES


def test_moments_agree_with_exact_quadrature():
    """Enumerate independent two-point distributions matching the required moments."""
    center = np.array([[2., -1.], [.5, 1.], [0., 3.]])
    widths = np.array([[1., -.5], [1.2, .3], [0., .75]])
    # The two-node quadrature is exact for the first two moments of each
    # independent multiplier. Equal weights give a balanced crossed grid.
    shared = list(product((.8, 1.), (-1 / np.sqrt(3), 1 / np.sqrt(3))))
    fields = list(product((.6, 1.4), repeat=2))
    outcomes = np.array([[[p * (c + w * u) @ f for f in fields] for p, u in shared]
                         for c, w in zip(center, widths)])
    expected = partition(outcomes)
    result = moments(center, [widths], .9, .01, .16)
    assert result["expected_kg_yr"] == pytest.approx(expected["mean"])
    for name in ["variance", *SHARES]:
        assert result[name] == pytest.approx(expected[name])
    constant = moments(np.zeros_like(center), [], .9, .01, .16)
    assert constant["variance"] == 0 and all(np.isnan(constant[k]) for k in SHARES)


def test_variance_is_conditioned_on_the_same_enrolled_land(tmp_path):
    """Check analytical limits, shared draws, and the fixed-map variance identity.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated run destination.
    """
    folder = tmp_path / "trial"
    pilot(folder, Design(blocks=2, inventories=3, parameters=3, replicates=2))
    design = json.loads((folder / "design.json").read_text())["design"]
    data = analyze(folder, design)
    assert len(data["rankings"]) == 18
    assert len(data["variance"]) == 180
    assert data["convergence"].status.eq("few_blocks").all()
    frame = data["variance"]
    assert frame.loc[frame.case == "shared_load", "conditional_share"].eq(0).all()
    np.testing.assert_allclose(frame.loc[frame.variance > 0, SHARES].sum(axis=1), 1.)
    matched = frame[(frame.left_cps == 340) & frame.right_cps.isna() & (frame.pollutant == "TN")
                    & (frame.limit == "matched")].set_index("case")
    for key in ["expected_kg_yr", "variance", *SHARES]:
        assert matched.at["statistical", key] == pytest.approx(matched.at["linked_response", key])
    assert matched.at["shared_load", "variance"] > matched.at["statistical", "variance"]
    plans = pd.read_csv(folder / "plans.csv.gz")
    plans = plans.query("cps == 340 and rule == 'uniform' and limit == 'matched'")
    fields = pd.read_csv(folder / "fields.csv")
    frequency = pd.read_csv(folder / "inclusion.csv").query(
        "cps == 340 and rule == 'uniform' and limit == 'matched'").set_index("pid").frequency.loc[fields.pid]
    spatial = (fields.crop_ha.to_numpy()**2 * frequency * (1 - frequency)).sum()
    factor = 9 * .8875
    assert matched.at["statistical", "mean_load_plan_sd"] == pytest.approx(factor * plans.crop_ha.std(ddof=0))
    expected = factor * np.sqrt(plans.crop_ha.var(ddof=0) + spatial * (18 / 23))
    assert matched.at["statistical", "fixed_map_plan_rms_sd"] == pytest.approx(expected)
    with pytest.raises(ValueError, match="unordered"):
        convergence(pd.read_csv(folder / "parameters.csv").iloc[::-1], None, None, design)


def test_input_and_output_integrity(tmp_path):
    """Detect edits and missing files, allow user extras and protect previous output.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary copies and intentionally incomplete output.
    """
    assert len(check_inputs()) == 69
    demo = tmp_path / "demonstration"
    demo.mkdir()
    index = demo / "inputs.csv"
    index.write_bytes(b"path,sha256\nmissing.csv,abc\n")
    original = _digest(index, normalize=True)
    index.write_bytes(index.read_bytes().replace(b"\n", b"\r\n"))
    assert original == _digest(index, normalize=True) and original != _digest(index)
    (tmp_path / "missing.csv").write_text("wrong")
    with pytest.raises(ValueError, match="missing.csv"):
        check_inputs(tmp_path)

    folder = tmp_path / "result"
    for key in ("index.html", "pilot/summary.csv", "models.csv", "variance.csv", "rankings.csv",
                "convergence.csv", "figures/east_fork.pdf"):
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"original")
    manifest = dict(inputs=check_inputs(), results=_files(folder))
    (folder / "manifest.json").write_text(json.dumps(manifest))
    (folder / "personal_notes.txt").write_text("keep")
    verify(folder)
    with pytest.raises(FileExistsError):
        run(folder)
    (folder / "models.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="models.csv"):
        verify(folder)
    (folder / "models.csv").unlink()
    with pytest.raises(ValueError, match="models.csv"):
        verify(folder)


def test_evidence_covers_all_design_decisions():
    """Keep every decision addressable in the review."""
    docs = Path(__file__).resolve().parents[1] / "examples/east_fork/demonstration"
    evidence = (docs / "evidence.md").read_text(encoding="utf-8")
    for i in range(1, 32):
        assert f"D{i:02} ·" in evidence
