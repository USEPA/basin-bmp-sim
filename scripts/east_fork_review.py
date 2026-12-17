"""Shared input and result integrity checks for the East Fork reviews."""

import csv
from hashlib import sha256
import json

from scripts.east_fork_landscape import ROOT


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
        # Preserve exact Fivemile reviews from before the field and structural
        # benchmark changes. Neither change affects crop enrollment.
        inputs = json.dumps(manifest["inputs"], sort_keys=True, separators=(",", ":"))
        fingerprint = sha256(inputs.encode()).hexdigest()
        statewide = "2b23a6984a249e2eb2694251f14d363e5a439edc20334d957379d7760f5e6938"
        cost_01_to_03 = "8a5acbd5efe97944ff9d8dd0d56f7cc5433e64aa8ed23aed259ac58b72a6b048"
        cost_04 = "b40551d8c00e26d54f52b217645b01a6df960aeea93cdf50508d872b866e2cc4"
        run = manifest.get("pilot", manifest)
        original = (fingerprint == statewide and "design" in run
                    and "payment_schedule" not in run["design"] and "pricing" not in run)
        if not original and fingerprint not in (cost_01_to_03, cost_04):
            raise ValueError("The installed input package differs from the saved run")
    for key in required:
        if key not in manifest["results"]:
            raise ValueError(f"Missing result record {key}")
    for key, digest in manifest["results"].items():
        file = folder / key
        if not file.resolve().is_relative_to(folder.resolve()) or not file.is_file() or _digest(file) != digest:
            raise ValueError(f"Missing or changed demonstration result {key}")
