"""Build and verify the offline East Fork demonstration from a repository checkout."""

import argparse
from dataclasses import asdict
from importlib.metadata import version
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import pandas as pd

from scripts.east_fork_contact import CONTACT
from scripts.east_fork_decisions import REQUIRED as DECISION_RESULTS, run as run_decisions
from scripts.east_fork_demo_models import model_comparison
from scripts.east_fork_framework_report import write_report
from scripts.east_fork_landscape import ROOT
from scripts.east_fork_pilot import STUDIES, add_design_arguments, run as run_pilot
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_wetland import run as run_wetland
from scripts.east_fork_wetland_inputs import CONTACTS as WETLAND_CASES, FIXED_CASES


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


def verify(folder):
    """Check the offline demonstration against its recorded inputs and results.

    Parameters
    ----------
    folder : pathlib.Path
        Completed review directory.
    """
    verify_review(folder, REQUIRED_RESULTS)


def run(output, design=Design(), *, study_workers=1, decision_blocks=1, all_strategies=False):
    """Build the annual studies, exposure tests, whole-host comparison and offline report.

    Parameters
    ----------
    output : pathlib.Path
        New directory for the complete review.
    design : Design
        Shared pilot size and seed settings.
    study_workers : int
        Number of independent studies to run concurrently.
    decision_blocks : int
        Independent complete repeats for the paired decision review.
    all_strategies : bool
        Extend that review to all 24 programs.
    """
    if type(decision_blocks) is not int or decision_blocks < 1:
        raise ValueError("Expected a positive number of decision blocks")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    inputs = check_inputs()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "report"
        stage.mkdir()
        print("1/5   Running the Fivemile studies and exposure tests", flush=True)
        pilot = stage / "pilot"
        run_pilot(pilot, design, study_workers=study_workers)
        settings = json.loads((pilot / "design.json").read_text(encoding="utf-8"))
        print("2/5   Comparing practice choices on paired maps and response draws", flush=True)
        run_decisions(stage / "decisions", design, blocks=decision_blocks, all_strategies=all_strategies,
                      study_workers=study_workers, pilot=pilot)
        print("3/5   Checking wetland bypass above and below the Fivemile host", flush=True)
        run_wetland(stage / "wetland", design)
        print("4/5   Evaluating the ten whole hosts using both annual models", flush=True)
        models = model_comparison(stage / "models")
        models.to_csv(stage / "models.csv", index=False)
        print("5/5   Rendering the retained results and checking the review package", flush=True)
        write_report(stage, pd.read_csv(pilot / "summary.csv"), models, design)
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
    parser.add_argument("--decision-blocks", type=int, default=1, help="independent repeats in the decision review")
    parser.add_argument("--all-strategies", action="store_true", help="include all 24 programs in the decision review")
    add_design_arguments(parser)
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
        print("Verified the inputs and recorded outputs.")
    else:
        design = Design(**{key: getattr(args, key) for key in asdict(Design())})
        run(args.output, design,
            study_workers=args.study_workers, decision_blocks=args.decision_blocks, all_strategies=args.all_strategies)
        print(f"Open {args.output / 'index.html'}")


if __name__ == "__main__":
    main()
