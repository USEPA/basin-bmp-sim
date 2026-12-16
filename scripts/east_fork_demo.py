"""Build and verify the offline East Fork demonstration from a repository checkout."""

import argparse
import csv
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import pandas as pd

from scripts.east_fork_contact import CONTACT
from scripts.east_fork_demo_models import model_comparison
from scripts.east_fork_framework_report import write_report
from scripts.east_fork_landscape import ROOT
from scripts.east_fork_pilot import STUDIES, add_design_arguments, run as run_pilot
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_wetland import run as run_wetland
from scripts.east_fork_wetland_inputs import CONTACTS as WETLAND_CASES, FIXED_CASES


REQUIRED_RESULTS = (
    "index.html", "figures/east_fork.pdf", "models.csv", "pilot/summary.csv", "pilot/paired.csv",
    "pilot/evaluations.csv", "pilot/variance.csv", "pilot/crossed_variance.csv", "pilot/design.json",
    "pilot/background_pathways.csv.gz", "pilot/susceptibility.csv", "pilot/contact/contact.csv", "pilot/fields.gpkg",
    "pilot/enrolled_loads.csv", "pilot/inputs/neighborhoods.csv", "pilot/sensitivity_pathways.csv.gz",
    "pilot/sensitivity_enrolled.csv.gz", "pilot/tn_threshold.csv", "pilot/load_contact/load_contact.csv",
    "pilot/load_contact/load_contact_routes.csv", "figures/pathways.svg", "figures/dependence.svg",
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


def verify(folder):
    """Confirm that every recorded artifact still matches its original bytes.

    Parameters
    ----------
    folder : pathlib.Path
        Completed output. Additional user files in the directory are ignored.
    """
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest["inputs"] != check_inputs():
        raise ValueError("The installed input package differs from the saved run")
    for key in REQUIRED_RESULTS:
        if key not in manifest["results"]:
            raise ValueError(f"Missing result record {key}")
    for key, digest in manifest["results"].items():
        file = folder / key
        if not file.resolve().is_relative_to(folder.resolve()) or not file.is_file() or _digest(file) != digest:
            raise ValueError(f"Missing or changed demonstration result {key}")


def run(output, design=Design(), *, study_workers=1):
    """Build the annual studies, exposure tests, whole-host comparison and offline report.

    Parameters
    ----------
    output : pathlib.Path
        New directory for the complete review.
    design : Design
        Shared pilot size and seed settings.
    study_workers : int
        Number of independent studies to run concurrently.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    inputs = check_inputs()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "report"
        stage.mkdir()
        print("1/4   Running the Fivemile studies and exposure tests", flush=True)
        pilot = stage / "pilot"
        run_pilot(pilot, design, study_workers=study_workers)
        settings = json.loads((pilot / "design.json").read_text(encoding="utf-8"))
        print("2/4   Checking wetland bypass above and below the Fivemile host", flush=True)
        run_wetland(stage / "wetland", design)
        print("3/4   Evaluating the ten whole hosts using both annual models", flush=True)
        models = model_comparison()
        models.to_csv(stage / "models.csv", index=False)
        print("4/4   Rendering the retained results and checking the review package", flush=True)
        write_report(stage, pd.read_csv(pilot / "summary.csv"), models)
        (stage / "evidence").mkdir()
        for key in ("source_guide", "decision_register", "experiment_matrix"):
            shutil.copyfile(ROOT / "evidence" / f"{key}.csv", stage / "evidence" / f"{key}.csv")
        packages = ("numpy", "pandas", "matplotlib", "geopandas", "shapely", "rasterio", "pyogrio", "pyproj")
        manifest = dict(inputs=inputs, pilot=settings, packages={p: version(p) for p in packages},
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))},
                        results=_files(stage))
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Build a new review or check a completed one."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true", help="check existing output without rerunning the models")
    add_design_arguments(parser)
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
        print("Verified the inputs and recorded outputs.")
    else:
        run(args.output, Design(inventories=args.inventories, parameters=args.parameters,
                                replicates=args.replicates, seed=args.seed, landscapes=args.landscapes),
            study_workers=args.study_workers)
        print(f"Open {args.output / 'index.html'}")


if __name__ == "__main__":
    main()
