"""Check evidence capture, explicit comparison signs and publication from real studies."""
import csv
from hashlib import sha256
import json

import pytest
import yaml

from basin_bmp_sim.analysis.experiment_analysis import compare_matched_evaluations
from basin_bmp_sim.common.quality import capture, check, finding, merge_checks
from basin_bmp_sim.contracts.evaluation import MetricSpec
from basin_bmp_sim.execution import study
from basin_bmp_sim.execution.stream_workers import InventoryWorker
from basin_bmp_sim.outputs.quality import study_checks
from test_study import _study


def test_capture_merges_severity_without_retaining_each_observation():
    """Observe real maxima and the first warning, including a nested capture."""
    with capture() as a:
        check("budget", "PASS", "ok", value=2, unit="USD")
        with capture() as b:
            check("budget", "WARNING", "check", value=4, unit="USD", context={"id": 2})
        check("budget", "PASS", "ok", value=3, unit="USD")
    check("ignored", "PASS", "outside")
    merge_checks(a, json.loads(json.dumps(b)))
    assert a["budget"] == dict(code="budget", message="check", status="WARNING", count=3, unit="USD",
                               minimum=2., maximum=4., sum=9., context={"id": 2}, counts={"PASS": 2, "WARNING": 1})
    assert "ignored" not in a
    b["budget"]["unit"] = "kg"
    with pytest.raises(ValueError, match="Inconsistent"):
        merge_checks(a, b)
    with pytest.raises(ValueError, match="failure"):
        check("error", "ERROR", "failure")
    with pytest.raises(ValueError, match="finite"):
        finding("invalid", "INFO", "nonfinite", value=float("nan"))
    with pytest.raises(ValueError, match="status"):
        check("invalid", "unknown", "invalid status")
    assert study_checks({"prior": {}})["status"] == "INFO"


def test_comparison_sign_and_explicit_historical_replay():
    """Left minus right has the same sign as the replication contrast."""
    metrics = [MetricSpec("TP", "kg/yr", "outlet", ("o",), "annual", True)]
    left, right = [[dict(realization_id=1, evaluation_seed=1, inventory_sha256="a" * 64,
                         values={"TP": {"o": dict(baseline=100, scenario=x, change=x - 100)}})]
                   for x in (80, 90)]
    args = left, right, metrics, metrics
    result = compare_matched_evaluations(*args)
    assert result["contrast"] == "left_minus_right"
    assert result["metrics"]["TP"]["o"]["change"]["mean"] == -10.
    old = compare_matched_evaluations(*args, contrast="right_minus_left")
    assert old["metrics"]["TP"]["o"]["change"]["mean"] == 10.
    with pytest.raises(ValueError, match="direction"):
        compare_matched_evaluations(*args, contrast="subtract")


@pytest.mark.parametrize("repeated", [False, True])
def test_summary_reports_keep_checks_and_bind_artifacts(tmp_path, monkeypatch, repeated):
    """Collect model checks in summary mode and preserve them through reporting.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Synthetic study workspace.
    monkeypatch : pytest.MonkeyPatch
        Inject a warning without altering scientific values.
    repeated : bool
        Exercise both reporting paths.
    """
    path, spec, _ = _study(tmp_path)
    if repeated:
        spec["independent_replications"] = dict(count=2, comparisons=[dict(left="first", right="second")])
        path.write_text(yaml.safe_dump(spec), encoding="utf-8")
    original = InventoryWorker.evaluate

    def observed(self, i):
        """Supply a synthetic QA observation to the production worker.

        Parameters
        ----------
        self : InventoryWorker
            Real worker for this run.
        i : int
            Inventory identifier.

        Returns
        -------
        tuple
            Unchanged evaluation.
        """
        check("probe", "WARNING" if i == 3 else "PASS", "test", value=i, context={"id": i})
        return original(self, i)

    monkeypatch.setattr(InventoryWorker, "evaluate", observed)
    root = tmp_path / "out"
    study.run_study(path, root)
    study.run_study(path, root, resume=True)
    manifest_path = study.report_study(root)
    meta = json.loads(manifest_path.read_bytes())
    report = root / "report"
    for name, key in [("qa_findings.csv", "qa_findings_sha256"), ("qa_report.json", "qa_report_sha256")]:
        assert sha256((report / name).read_bytes()).hexdigest() == meta[key]
    raw = json.loads((report / "qa_report.json").read_bytes())
    assert raw["status"] == "WARNING" and len(raw["studies"]) == (2 if repeated else 1)
    with (report / "qa_findings.csv").open(encoding="utf-8", newline="") as stream:
        findings = list(csv.DictReader(stream))
    assert len(findings) == sum(raw["counts"].values())
    probes = [r for r in findings if r["code"] == "probe"]
    assert len(probes) == (4 if repeated else 2)
    assert all(r["count"] == "4" and r["warnings"] == "1" and json.loads(r["context"]) == {"id": 3}
               for r in probes)
    if repeated:
        with (report / "replication_estimates.csv").open(encoding="utf-8", newline="") as stream:
            assert {r["contrast"] for r in csv.DictReader(stream) if r["right"]} == {"left_minus_right"}


def test_error_rolls_back_batch_and_resume_counts_only_committed_checks(tmp_path, monkeypatch):
    """Reject a late error and resume without duplicating the earlier checks.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Synthetic study workspace.
    monkeypatch : pytest.MonkeyPatch
        Fail an evaluation in the second batch once.
    """
    path, _, _ = _study(tmp_path)
    original = InventoryWorker.evaluate
    root = tmp_path / "out"
    fail = True

    def injected(self, i):
        """Stop the first attempt at inventory seven.

        Parameters
        ----------
        self : InventoryWorker
            Active worker.
        i : int
            Inventory number.

        Returns
        -------
        tuple
            Original worker output.
        """
        check("injected", "ERROR" if fail and i == 7 else "PASS", "deliberate", value=i)
        return original(self, i)

    monkeypatch.setattr(InventoryWorker, "evaluate", injected)
    with pytest.raises(ValueError, match="deliberate"):
        study.run_study(path, root)
    assert not (root / "study_manifest.json").exists()
    assert not (root / "runs/first/run_manifest.json").exists()
    fail = False
    study.run_study(path, root, resume=True)
    row = json.loads((root / "runs/first/summary.json").read_bytes())["qa"]["checks"]["injected"]
    assert row["count"] == 4 and row["sum"] == 16.
