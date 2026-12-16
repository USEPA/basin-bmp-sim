"""Check published Fivemile files and traceability of the scientific decisions."""

import json
from pathlib import Path

import pytest

from scripts.east_fork_demo import REQUIRED_RESULTS, _digest, _files, check_inputs, run, verify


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
    for key in REQUIRED_RESULTS:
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
