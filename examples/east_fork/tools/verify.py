"""Verify published inputs and index completed East Fork studies."""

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

SUPPLEMENT = "evidence/supplementary_inputs.csv"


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
    root = root.resolve()
    result = {SUPPLEMENT: _digest(root / SUPPLEMENT, normalize=True)}
    for index in (SUPPLEMENT, "evidence/baseline_files.csv"):
        with (root / index).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["path"]
                path = root / key
                if (key in result or not path.resolve().is_relative_to(root) or not path.is_file()
                        or _digest(path, normalize=True) != row["sha256"]):
                    raise ValueError(f"Missing, changed or duplicate East Fork input {key}")
                result[key] = row["sha256"]
    if "evidence/baseline_files.csv" not in result:
        raise ValueError("Missing baseline index in supplementary inputs")
    return result


def _files(folder):
    """Identify the delivered result files separately from their checksum record.

    Parameters
    ----------
    folder : pathlib.Path
        Review directory.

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
        raise ValueError("The installed input package differs from the saved run")
    for key in required:
        if key not in manifest["results"]:
            raise ValueError(f"Missing result record {key}")
    for key, digest in manifest["results"].items():
        file = folder / key
        if not file.resolve().is_relative_to(folder.resolve()) or not file.is_file() or _digest(file) != digest:
            raise ValueError(f"Missing or changed result {key}")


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


def main():
    """Write a portable study index to standard output after all checks pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="completed study or directory of studies")
    parser.add_argument("--replay-plans", action="store_true", help="also regenerate all plans of a Fivemile pilot")
    args = parser.parse_args()
    check_inputs()
    if args.replay_plans:
        verify_generation(args.folder)
    rows = study_index(args.folder)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
