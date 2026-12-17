"""Publish a Fivemile cost comparison from completed, paired program evaluations."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pandas as pd

from scripts.east_fork_cost_checks import check_accounts
from scripts.east_fork_cost_effectiveness import effectiveness
from scripts.east_fork_cost_figures import write_figures
from scripts.east_fork_cost_validation import COLUMNS, validate_costs
from scripts.east_fork_cost_view import render
from scripts.east_fork_pilot_plans import TARGETS
from scripts.east_fork_precision_inputs import load_programs
from scripts.east_fork_programs import program_cases, program_draws
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review


OUTPUTS = ("cost_effectiveness.csv", "practice_gaps.csv", "block_means.csv", "plan_accounts.csv",
           "schedules.json", "holdout_template.csv", "validation.csv", "index.html", "report.pdf")


def verify(folder):
    """Check the saved report, selected schedules and accounting identities.

    Parameters
    ----------
    folder : pathlib.Path
        Completed cost-effectiveness report.
    """
    folder = Path(folder)
    verify_review(folder, OUTPUTS)
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    rates = json.loads((folder / "schedules.json").read_text(encoding="utf-8"))
    design = meta["design"]
    if meta["cost_report_format"] != 1 or rates != program_cases(design["public_budget_usd"]):
        raise ValueError("Unexpected cost report format or program rates")
    accounts = pd.read_csv(folder / "plan_accounts.csv", float_precision="round_trip", dtype={"ordered_pids": str})
    check_accounts(accounts, design, rates)
    scores = pd.read_csv(folder / "validation.csv")
    if (scores.n.sum() != meta["holdout_records"]
            or meta["validation_status"] != ("scored" if len(scores) else "pending")):
        raise ValueError("Inconsistent count of external cost observations")


def run(output, source, *, holdout=None):
    """Check, summarize and publish the program study without new annual evaluations.

    Parameters
    ----------
    output : pathlib.Path
        New directory outside the saved study.
    source : pathlib.Path
        Full all-program review or complete extracted program tables.
    holdout : pathlib.Path, optional
        External predictions and comparable, independently held-out costs.
    """
    output, source = Path(output).resolve(), Path(source).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    if output.is_relative_to(source):
        raise ValueError("Choose a directory outside the saved program review")
    evidence, validation = validate_costs(holdout)
    meta, accounts, annual = load_programs(source)
    design, rates = meta["design"], meta["cases"]
    check_accounts(accounts, design, rates)
    frames = program_draws(accounts, annual, SimpleNamespace(**design), meta["blocks"])
    table, gaps, blocks = effectiveness(accounts, frames, rates)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "report"
        stage.mkdir()
        for name, data in (("cost_effectiveness", table), ("practice_gaps", gaps), ("block_means", blocks),
                           ("plan_accounts", accounts), ("validation", validation),
                           ("holdout_template", pd.DataFrame(columns=COLUMNS))):
            data.to_csv(stage / f"{name}.csv", index=False)
        (stage / "schedules.json").write_text(json.dumps(rates, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        write_figures(stage / "report.pdf", table, gaps, design, len(evidence))
        (stage / "index.html").write_text(render(table, gaps, design, len(evidence)), encoding="utf-8")
        manifest = dict(cost_report_format=1, design=design, blocks=meta["blocks"],
                        source_kind=meta["source_kind"], source_sha256=meta["source_sha256"],
                        source_seed_policy=meta["source_seed_policy"],
                        retained_annual_evaluations=len(annual) // len(TARGETS),
                        holdout_sha256=_digest(Path(holdout)) if holdout is not None else None,
                        holdout_records=len(evidence), validation_status="scored" if len(evidence) else "pending",
                        price_year=2025, outcome="annual kg avoided at crop source",
                        cost_basis="mean re-enrolled public payment or gross resource benchmark per mean kg",
                        uncertainty="paired independent block means and first-order ratio MCSE",
                        inputs=check_inputs(), results=_files(stage),
                        packages={p: version(p) for p in ("numpy", "pandas", "matplotlib")},
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Create or verify a payer-specific East Fork program report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--from-review", type=Path, help="Completed all-program review or extracted program tables")
    action.add_argument("--verify", action="store_true")
    parser.add_argument("--holdout", type=Path, help="Optional CSV of held-out external predictions and observations")
    args = parser.parse_args()
    if args.verify:
        if args.holdout is not None:
            parser.error("To score new evidence, create a new report")
        verify(args.output)
        print("Verified the saved report and program accounts.")
    else:
        run(args.output, args.from_review, holdout=args.holdout)
        print(f"Open {args.output / 'index.html'} or {args.output / 'report.pdf'}")


if __name__ == "__main__":
    main()
