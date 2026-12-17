"""Run native East Fork price studies and publish separate accounting and annual results."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from basin_bmp_sim.execution.study import report_study, run_study
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.east_fork_cost_figures import write_figures
from scripts.east_fork_cost_validation import COLUMNS, validate_costs
from scripts.east_fork_cost_view import render
from scripts.east_fork_pilot_plans import DEFAULT_AREA_ACRES, TARGETS
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_price_inputs import prepare_prices, price_settings
from scripts.east_fork_price_results import collect
from scripts.east_fork_program_precision import _blocks
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_stability import TOL
from scripts.prepare_east_fork_blocks import CASES


REQUIRED = ("fixed_treatment.csv", "reenrollment.csv", "annual.csv.gz", "block_means.csv",
            "practice_gaps.csv", "cost_effectiveness.csv", "schedules.json", "primary_tp.csv")


def _execute(source, destination):
    """Run one prepared study and publish the parent replication report when present.

    Parameters
    ----------
    source, destination : pathlib.Path
        Portable YAML and corresponding fresh study directory.
    """
    run_study(source, destination)
    if source.parent.name == "budget":
        report_study(destination)


def execute(inputs, output, study_workers=1):
    """Execute the supplied studies in separate directories using the installed runner.

    Parameters
    ----------
    inputs : pathlib.Path
        Prepared schedules, scientific cases and replicated strategies.
    output : pathlib.Path
        Fresh directory for completed studies.
    study_workers : int, optional
        Maximum number of concurrent independent studies.
    """
    if type(study_workers) is not int or study_workers < 1:
        raise ValueError("Expected a positive number of study workers")
    sources = sorted(inputs.glob("*/budget/study_*.yaml")) + sorted(inputs.glob("*/enrollment/block_*/study_*.yaml"))
    if not sources:
        raise ValueError("No prepared East Fork studies")
    output.mkdir()
    jobs = [(s, output / s.parent.relative_to(inputs) / s.stem.removeprefix("study_")) for s in sources]
    if study_workers == 1:
        for source, destination in jobs:
            _execute(source, destination)
    else:
        with ProcessPoolExecutor(max_workers=min(study_workers, len(jobs))) as pool:
            futures = [pool.submit(_execute, *job) for job in jobs]
            for future in futures:
                future.result()


def _mode(schedules):
    """Recognize the entire funding design, including the unrounded per-acre rates.

    Parameters
    ----------
    schedules : dict
        Exact payment and resource settings stored with the prepared studies.

    Returns
    -------
    str
        Name of the selected experiment.
    """
    for name, options in (("all_programs", dict(all_programs=True)),
                          ("nutrient_prices", dict(nutrient_prices=True)), ("funding", {})):
        if schedules == price_settings(**options):
            return name
    raise ValueError("The saved prices differ from the East Fork schedules")


def _study_inputs(plan, relative, prepared):
    """Match portable input files to the hashes actually consumed by the native studies.

    Parameters
    ----------
    plan : dict
        Verified framework study plan.
    relative : pathlib.Path
        Top-level study directory within the completed run tree.
    prepared : dict
        Digests indexed by path within the prepared input tree.
    """
    files = list(plan["configuration_sha256"].items())
    files.extend((a["path"], a["sha256"]) for group in plan["assets"].values() for a in group)
    for source, digest in files:
        # Each prepared study keeps all inputs in a single portable directory.
        filename = source.replace("\\", "/").split("/")[-1]
        key = (relative.parent / filename).as_posix()
        if prepared.get(key) != digest:
            raise ValueError(f"Study differs from the prepared input {key}")


def _studies(runs, decisions, schedules, prepared):
    """Check each parent report against the joined analysis and bind the study manifests.

    Parameters
    ----------
    runs, decisions : pathlib.Path
        Completed native studies and summaries containing all alternatives.
    schedules, prepared : dict
        Applied payments by name and digests of the prepared inputs.

    Returns
    -------
    dict
        Digests of completed studies and their replication reports.
    """
    digests = {}
    for name in schedules:
        for case in CASES:
            root = runs / name / "budget" / case
            report = root / "report"
            combined = json.loads((decisions / name / f"{case}.json").read_bytes())
            source = json.loads((report / "replication_summary.json").read_bytes())
            subset = [r for r in combined["estimates"] if "_budget_" in r["left"]]
            if subset != source["estimates"]:
                raise ValueError("Budget estimates differ from the native replication report")
            manifest = json.loads((report / "report_manifest.json").read_bytes())
            for key, path in (("study_manifest", root / "study_manifest.json"),
                              ("replication_summary", report / "replication_summary.json"),
                              ("replication_estimates", report / "replication_estimates.csv")):
                if manifest[key + "_sha256"] != _digest(path):
                    raise ValueError("Changed budget report")
            marker = report / "report_manifest.json"
            digests[marker.relative_to(runs).as_posix()] = _digest(marker)
    for path in runs.rglob("study_manifest.json"):
        plan, _ = load_completed_study(path.parent)
        relative = path.parent.relative_to(runs)
        if "replications" not in relative.parts:
            _study_inputs(plan, relative, prepared)
        digests[path.relative_to(runs).as_posix()] = _digest(path)
    return digests


def _publish(folder, schedules, mode, prepared, ledger, frames, table, gaps, blocks, *, studies):
    """Keep annual observations separate from price-only accounting and signed ratios.

    Parameters
    ----------
    folder : pathlib.Path
        Temporary report directory containing the completed decision summaries.
    schedules : dict
        Price settings used in the studies.
    mode : str
        Funding, nutrient payment or expanded comparison.
    prepared, studies : dict
        Digests of the inputs and completed study manifests.
    ledger, table, gaps, blocks : pandas.DataFrame
        Plan accounts, cost estimates, paired contrasts and block means.
    frames : dict
        Checked annual records for each independently executed price schedule.
    """
    annual = pd.concat([frame.assign(price_case=name) for name, frame in frames.items()], ignore_index=True)
    annual.to_csv(folder / "annual.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    primary = gaps.query("case == 'susceptible' and pollutant == 'TP' and limit == 'budget' "
                         "and left_cps == 590 and right_cps == 329")
    for name, frame in (("fixed_treatment", ledger[ledger.experiment == "same_treatment"]),
                        ("reenrollment", ledger[ledger.experiment == "reenroll"]),
                        ("cost_effectiveness", table), ("practice_gaps", gaps),
                        ("block_means", blocks), ("primary_tp", primary)):
        frame.to_csv(folder / f"{name}.csv", index=False)
    (folder / "schedules.json").write_text(json.dumps(schedules, indent=2) + "\n", encoding="utf-8")
    if mode == "all_programs":
        design = dict(public_budget_usd=schedules[DEFAULT_SCHEDULE]["budget_usd"],
                      area_limit_acres=DEFAULT_AREA_ACRES)
        _, validation = validate_costs()
        validation.to_csv(folder / "validation.csv", index=False)
        pd.DataFrame(columns=COLUMNS).to_csv(folder / "holdout_template.csv", index=False)
        write_figures(folder / "report.pdf", table, gaps, design, 0, native=True)
        page = render(table, gaps, design, 0, native=True)
        (folder / "index.html").write_text(page, encoding="utf-8")
    meta = dict(source="native East Fork studies", mode=mode, reference=DEFAULT_SCHEDULE, prepared=prepared,
                studies=studies, packages={p: version(p) for p in ("numpy", "pandas", "matplotlib")},
                blocks=int(annual.block.nunique()), inventories_per_block=int(annual.inventory.nunique()),
                evaluations=len(annual) // len(TARGETS), validation_status="pending",
                annual_unit="kg/yr at crop source", positive_gap="more mass avoided by the left practice",
                cost_basis="mean dollars divided by mean signed avoided mass", inputs=check_inputs(),
                results=_files(folder))
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def report(root, study_workers=1):
    """Publish a new report from completed runs without selecting fields or re-evaluating.

    Parameters
    ----------
    root : pathlib.Path
        Experiment with the original inputs and completed runs.
    study_workers : int, optional
        Upper bound on independent schedule readers.
    """
    destination = root / "report"
    if destination.exists():
        raise FileExistsError(destination)
    prepared = _files(root / "inputs")
    settings = json.loads((root / "inputs/rates.json").read_bytes())
    mode = _mode(settings)
    with TemporaryDirectory(dir=root) as scratch:
        stage = Path(scratch) / "report"
        values = collect(root / "runs", stage / "decisions", settings, all_programs=mode == "all_programs",
                         study_workers=study_workers)
        studies = _studies(root / "runs", stage / "decisions", settings, prepared)
        if prepared != _files(root / "inputs"):
            raise ValueError("Prepared inputs changed during reporting")
        _publish(stage, settings, mode, prepared, *values, studies=studies)
        verify_review(stage, REQUIRED)
        stage.rename(destination)


def verify(root):
    """Verify the report and the identity of every contributing strategy run.

    Parameters
    ----------
    root : pathlib.Path
        Complete saved native experiment.
    """
    folder = root / "report"
    verify_review(folder, REQUIRED)
    meta = json.loads((folder / "manifest.json").read_bytes())
    if meta["prepared"] != _files(root / "inputs"):
        raise ValueError("Changed prepared inputs")
    schedules = json.loads((folder / "schedules.json").read_bytes())
    if schedules != json.loads((root / "inputs/rates.json").read_bytes()):
        raise ValueError("Prepared and reported price schedules differ")
    if (_mode(schedules) != meta["mode"]
            or meta["studies"] != _studies(root / "runs", folder / "decisions", schedules, meta["prepared"])):
        raise ValueError("Changed study or payment design")
    index = pd.read_csv(folder / "annual.csv.gz", usecols=["run", "run_manifest_sha256"]).drop_duplicates()
    runs = (root / "runs").resolve()
    for row in index.itertuples(index=False):
        path = (runs / row.run).resolve()
        if not path.is_relative_to(runs):
            raise ValueError("Unexpected East Fork run path")
        _, _, digest = load_streaming_summary(path)
        if digest != row.run_manifest_sha256:
            raise ValueError("Changed East Fork run")


def sizing(gaps, pollutant, target):
    """Estimate the number of fresh independent blocks for a selected absolute MCSE.

    Parameters
    ----------
    gaps : pandas.DataFrame
        Verified paired practice gaps with independent-block standard deviations.
    pollutant : str
        One of TN, TP or TSS.
    target : float
        Requested MCSE in kg/yr, for planning only.

    Returns
    -------
    pandas.DataFrame
        Paired projections at unchanged block dimensions. No extrapolation from zero spread.
    """
    if pollutant not in TARGETS or not isfinite(target) or target <= 0:
        raise ValueError("Choose TN, TP or TSS and a positive finite MCSE in kg/yr")
    keys = ["price_case", "case", "pollutant", "rule", "limit", "left_cps", "right_cps",
            "blocks", "draws", "sd_kg_yr", "mcse_kg_yr"]
    rows = gaps.loc[gaps.pollutant.eq(pollutant), keys].copy()
    rows["target_mcse_kg_yr"] = target
    counts = [_blocks(sd ** 2, target) if sd > TOL else None for sd in rows.sd_kg_yr]
    rows["fresh_blocks"] = pd.array(counts, dtype="Int64")
    rows["pair_evaluations"] = pd.array(
        [None if n is None else n * 2 * (d // b) for n, d, b in zip(counts, rows.draws, rows.blocks)], dtype=object)
    return rows


def main():
    """Run a fresh comparison or read a previous native experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all-programs", action="store_true", help="24 programs and three 590 payments")
    group.add_argument("--nutrient-prices", action="store_true", help="six uniform programs and six 590 payments")
    group.add_argument("--report-only", action="store_true", help="summarize completed inputs/ and runs/")
    group.add_argument("--verify", action="store_true", help="check published tables and underlying databases")
    group.add_argument("--plan", nargs=2, metavar=("POLLUTANT", "MCSE"),
                       help="print fresh paired block projections in CSV for a target MCSE in kg/yr")
    parser.add_argument("--reduced", action="store_true", help="one response profile and one replicate per map")
    parser.add_argument("--study-workers", type=int, default=1)
    args = parser.parse_args()
    root = args.output.resolve()
    if args.study_workers < 1 or ((args.verify or args.plan) and args.study_workers != 1):
        parser.error("Use a positive worker count only when running studies or preparing reports")
    if args.reduced and (args.verify or args.plan or args.report_only):
        parser.error("Use --reduced only with fresh runs")
    if args.verify or args.plan:
        verify(root)
        if args.plan:
            gaps = pd.read_csv(root / "report/practice_gaps.csv", float_precision="round_trip")
            print(sizing(gaps, args.plan[0], float(args.plan[1])).to_csv(index=False), end="")
        else:
            print("Verified the report and its annual result databases.")
        return
    if not args.report_only:
        root.mkdir(parents=True)
        prepare_prices(root / "inputs", all_programs=args.all_programs, nutrient_prices=args.nutrient_prices,
                       reduced=args.reduced)
        execute(root / "inputs", root / "runs", args.study_workers)
    report(root, args.study_workers)
    print(f"Open {root / 'report' / 'primary_tp.csv'}")


if __name__ == "__main__":
    main()
