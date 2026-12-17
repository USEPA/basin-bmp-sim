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
    assert len(check_inputs()) == 71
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


def test_earlier_cost_review(tmp_path):
    """Accept the exact earlier input set and reject even one changed fingerprint.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary manifest with original reference table and index digests.
    """
    from scripts.east_fork_review import verify_review

    inputs = check_inputs()
    manifest = tmp_path / "manifest.json"
    inputs["evidence/decision_register.csv"] = "d65bf8ddd5a6032c51a28ee78b0925c0b5e30bf07538a7c4278a3d689377b544"
    inputs["evidence/experiment_matrix.csv"] = "47fe2392fa91f77f123f96755a1206509ed71a77c9c8c63c9604953e76d42766"
    inputs["demonstration/inputs.csv"] = "077ecf8d924124f50c8d628d0702140b6d16486b08c7c954a731d3990c56e069"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])
    mixed = dict(inputs)
    mixed["evidence/experiment_matrix.csv"] = check_inputs()["evidence/experiment_matrix.csv"]
    manifest.write_text(json.dumps(dict(inputs=mixed, results={})))
    with pytest.raises(ValueError, match="differs"):
        verify_review(tmp_path, [])

    for model in ("statistical", "plet_rusle"):
        inputs[f"{model}/deterministic/bmp_cost.csv"] = "66a63c652b0a572392883a73b3ea1cebd947ce702213ecbc9820abc5adebbdba"
        inputs[f"{model}/stochastic/bmp_cost.csv"] = "2db809db6337669c3b87d240f76e42b0ef0f57ec03dc4560e38e9cae0532b8d6"
    inputs["evidence/baseline_files.csv"] = "722bc00253bfd4e02d16944ad0bfe0185218e350c5954c1a0c52ca4a080bfca0"
    inputs["demonstration/inputs.csv"] = "78c81f2d67e6dbaff63a3a35bd6b8af92d2a6edb0d364895580ebad615d5672a"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])

    for mode in ("deterministic", "stochastic"):
        digest = inputs.pop(f"practices/legacy/{mode}.csv")
        for model in ("statistical", "plet_rusle"):
            inputs[f"{model}/{mode}/bmp_cost.csv"] = digest
    inputs["evidence/baseline_files.csv"] = "5553e1cf9cbfce9924f66d30b876d76b8ede8c04fc79b7382e5c7e48c5a5f871"
    inputs["evidence/decision_register.csv"] = "ff30d5022ae321fec3afe4670aaddc59bc5ba9609185bd2b99f94b9f216cd94a"
    inputs["demonstration/inputs.csv"] = "c71fb23e5586d76bab25a703588be61dda15360cfa1bd3ee54472813b46626ab"
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    verify_review(tmp_path, [])
    inputs["practices/cost_inputs.csv"] = "0" * 64
    manifest.write_text(json.dumps(dict(inputs=inputs, results={})))
    with pytest.raises(ValueError, match="differs"):
        verify_review(tmp_path, [])


def test_evidence_covers_all_design_decisions():
    """Keep every decision addressable in the review."""
    docs = Path(__file__).resolve().parents[1] / "examples/east_fork/demonstration"
    evidence = (docs / "evidence.md").read_text(encoding="utf-8")
    for i in range(1, 32):
        assert f"D{i:02} ·" in evidence
