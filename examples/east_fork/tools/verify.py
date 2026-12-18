"""Check published inputs, run identities and earlier review fingerprints."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from hashlib import sha256
from pathlib import Path

from basin_bmp_sim.outputs.streaming import load_streaming_summary
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.enrollment import verify_generation
from examples.east_fork.tools.records import ROOT

# Frozen file list for the last combined review. These historical names
# must not drift with the present preparation and analysis commands.
DECISION_RESULTS = ("scores.csv", "pairs.csv", "variance.csv", "evaluations.csv", "index.html", "decisions.pdf")

STUDIES = ('fixed', 'loads', 'stochastic', 'paths_uniform', 'paths_narrow', 'paths_wide', 'neighborhood', 'regional', 'half', 'susceptible', 'audit_paths_uniform', 'audit_paths_narrow', 'audit_paths_wide', 'audit_neighborhood', 'audit_regional')

CONTACT = ('none', 'full', 'half', 'beta', 'mixture')

WETLAND_CASES = ('none', 'half', 'full', 'beta', 'disconnected', 'variable')

FIXED_CASES = ('none', 'half', 'full', 'disconnected')

REQUIRED_RESULTS = (
    "index.html", "figures/east_fork.pdf", "models.csv", "pilot/summary.csv", "pilot/paired.csv",
    "pilot/evaluations.csv", "pilot/variance.csv", "pilot/crossed_variance.csv", "pilot/design.json",
    "pilot/background_pathways.csv.gz", "pilot/susceptibility.csv", "pilot/contact/contact.csv", "pilot/fields.gpkg",
    "pilot/enrolled_loads.csv", "pilot/inputs/neighborhoods.csv", "pilot/sensitivity_pathways.csv.gz",
    "pilot/sensitivity_enrolled.csv.gz", "pilot/tn_threshold.csv", "pilot/load_contact/load_contact.csv",
    "pilot/load_contact/load_contact_routes.csv", "figures/pathways.svg", "figures/dependence.svg",
    "decisions/manifest.json", *(f"decisions/{name}" for name in DECISION_RESULTS),
    "wetland/index.html", "wetland/wetland.pdf",
    *(f"wetland/{prefix}{name}.csv" for prefix in ("", "benchmark/")
      for name in ("sites", "background_pathways", "routes", "contact", "outcomes")),
    *(f"wetland/{prefix}{case}/study_manifest.json" for prefix in ("", "benchmark/")
      for case in (FIXED_CASES if prefix else WETLAND_CASES)),
    *(f"pilot/{case}/study_manifest.json" for case in STUDIES),
    *(f"pilot/inputs/study_{case}.yaml" for case in STUDIES),
    *(f"pilot/contact/{case}/study_manifest.json" for case in CONTACT),
    *(f"pilot/contact/inputs/study_{case}.yaml" for case in CONTACT),
)


def _digest(path, normalize=False):
    """Hash a file, optionally treating LF and CRLF input text as equivalent.

    Parameters
    ----------
    path : pathlib.Path
        File to fingerprint.
    normalize : bool, optional
        Normalize the specified source text formats only.

    Returns
    -------
    str
        SHA-256 hex digest.
    """
    data = path.read_bytes()
    if normalize and path.suffix in {".yaml", ".csv", ".json", ".py", ".html", ".md"}:
        data = data.replace(b"\r\n", b"\n")
    return sha256(data).hexdigest()


def check_inputs(root=ROOT):
    """Require both the original controls and the supplementary evidence files.

    Parameters
    ----------
    root : pathlib.Path, optional
        East Fork example directory.

    Returns
    -------
    dict
        Verified published input digests and the supplementary index digest.
    """
    result = {}
    for index in ("demonstration/inputs.csv", "evidence/baseline_files.csv"):
        with (root / index).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["path"]
                if key in result or _digest(root / key, normalize=True) != row["sha256"]:
                    raise ValueError(f"Unexpected demonstration input {key}")
                result[key] = row["sha256"]
    result["demonstration/inputs.csv"] = _digest(root / "demonstration/inputs.csv", normalize=True)
    return result


def _files(folder):
    """Identify the delivered result files separately from their checksum record.

    Parameters
    ----------
    folder : pathlib.Path
        Demo result directory.

    Returns
    -------
    dict
        Byte hashes keyed by portable relative paths.
    """
    return {f.relative_to(folder).as_posix(): _digest(f) for f in sorted(folder.rglob("*"))
            if f.is_file() and f != folder / "manifest.json"}


def verify_review(folder, required):
    """Confirm that every recorded artifact still matches its original bytes.

    Parameters
    ----------
    folder : pathlib.Path
        Completed output. Additional user files in the directory are ignored.
    required : sequence of str
        Results that must be recorded for this review.
    """
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest["inputs"] != check_inputs():
        # Allow only complete historical manifests. The evidence update changed
        # the register, experiment matrix and their index, leaving prices intact.
        inputs = json.dumps(manifest["inputs"], sort_keys=True, separators=(",", ":"))
        fingerprint = sha256(inputs.encode()).hexdigest()
        statewide = "2b23a6984a249e2eb2694251f14d363e5a439edc20334d957379d7760f5e6938"
        cost_01_to_03 = "8a5acbd5efe97944ff9d8dd0d56f7cc5433e64aa8ed23aed259ac58b72a6b048"
        cost_04 = "b40551d8c00e26d54f52b217645b01a6df960aeea93cdf50508d872b866e2cc4"
        before_evidence_update = "109a5e48de4573f4c4a2b2620de08f6ef40879cb6757b8c70a0e65d5fc4a8757"
        run = manifest.get("pilot", manifest)
        original = (fingerprint == statewide and "design" in run
                    and "payment_schedule" not in run["design"] and "pricing" not in run)
        if not original and fingerprint not in (cost_01_to_03, cost_04, before_evidence_update):
            raise ValueError("The installed input package differs from the saved run")
    for key in required:
        if key not in manifest["results"]:
            raise ValueError(f"Missing result record {key}")
    for key, digest in manifest["results"].items():
        file = folder / key
        if not file.resolve().is_relative_to(folder.resolve()) or not file.is_file() or _digest(file) != digest:
            raise ValueError(f"Missing or changed demonstration result {key}")


def study_index(folder):
    """Link each strategy's verified annual output to its completed study.

    Parameters
    ----------
    folder : pathlib.Path
        A study or collection of studies, including independent replications.

    Returns
    -------
    list of dict
        One row per strategy run. Replication parents are verified but not counted twice.
    """
    roots = sorted({p.parent for key in ("study_plan.json", "study_manifest.json") for p in folder.rglob(key)})
    rows = []
    for root in roots:
        plan, manifest = load_completed_study(root)
        if "independent_replications" in plan:
            continue
        study_hash = _digest(root / "study_manifest.json")
        for entry in plan["strategies"]:
            run = root / entry["directory"]
            recorded, summary, digest = load_streaming_summary(run)
            if digest != manifest["runs"][f"{entry['directory']}/run_manifest.json"]:
                raise ValueError(f"Run changed during verification at {run}")
            rows.append(dict(study=root.relative_to(folder).as_posix(), strategy=entry["name"],
                             run=run.relative_to(folder).as_posix(),
                             inventory="saved" if "inventory_source" in entry else "generated",
                             inventories=summary["n_inventories"], evaluations=summary["n_evaluations"],
                             retention=recorded["retention"], study_manifest_sha256=study_hash,
                             run_manifest_sha256=digest))
    if not rows:
        raise ValueError(f"No completed strategy runs in {folder}")
    return rows


def verify_demo(folder):
    """Check the offline demonstration against its recorded inputs and results.

    Parameters
    ----------
    folder : pathlib.Path
        Completed review directory.
    """
    verify_review(folder, REQUIRED_RESULTS)


def main():
    """Write a portable study index to standard output after all checks pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="completed study or directory of studies")
    parser.add_argument("--replay-plans", action="store_true", help="also regenerate all plans of a Fivemile pilot")
    parser.add_argument("--archived-demo", action="store_true", help="verify a historical combined demo")
    args = parser.parse_args()
    check_inputs()
    if args.archived_demo:
        verify_demo(args.folder)
        return
    if args.replay_plans:
        verify_generation(args.folder)
    rows = study_index(args.folder)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
