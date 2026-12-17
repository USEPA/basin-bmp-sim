"""Check precision and plan fresh blocks from the retained Fivemile program comparison."""

import argparse
import json
from math import isfinite, prod
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pandas as pd

from scripts.east_fork_cost_comparison import SEEDS
from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_pilot_plans import PROGRAMS, RULES, TARGETS
from scripts.east_fork_precision_inputs import load_programs
from scripts.east_fork_program_precision import compare
from scripts.east_fork_programs import program_cases, program_draws
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_stability import CELL


TABLES = ("primary_tp.csv", "contrasts.csv", "block_contrasts.csv", "rankings.csv", "seeds.csv", "plan.json")


def _settings(targets, maximum):
    """Allow only positive, explicit precision goals and evaluation limits.

    Parameters
    ----------
    targets : dict
        MCSE goals by pollutant, in kg/yr.
    maximum : int or None
        Optional maximum number of new annual model evaluations.
    """
    if (not set(targets).issubset(TARGETS)
            or any(type(x) not in (int, float) or not isfinite(x) or x <= 0 for x in targets.values())):
        raise ValueError("Set a finite positive MCSE for each selected pollutant in kg/yr")
    if maximum is not None and (type(maximum) is not int or maximum < 1 or not targets):
        raise ValueError("A positive evaluation limit requires at least one MCSE target")


def _joint(rows, ceiling, maximum):
    """Size a shared design to the largest individual requirement.

    Parameters
    ----------
    rows : pandas.DataFrame
        Designated absolute practice differences.
    ceiling : int
        Maximum annual calls in a complete price comparison block.
    maximum : int or None
        Available annual evaluations.

    Returns
    -------
    dict
        Shared block count and workload only if all requirements are estimable.
    """
    result = dict(contrasts=len(rows), fresh_blocks=None, full_evaluations_upper=None,
                  within_limit_at_upper_bound=None)
    if len(rows) and rows.fresh_blocks.notna().all():
        blocks = int(rows.fresh_blocks.max())
        result.update(fresh_blocks=blocks, full_evaluations_upper=blocks * ceiling,
                      within_limit_at_upper_bound=None if maximum is None else blocks * ceiling <= maximum)
    return result


def workload(contrasts, design, schedules, maximum):
    """Translate MCSE targets into evaluations without counting pollutant columns as runs.

    Parameters
    ----------
    contrasts : pandas.DataFrame
        Signed practice comparisons and estimated fresh block counts.
    design : dict
        Verified original within-block dimensions.
    schedules : dict
        One county program grid and two changes to the 590 payment.
    maximum : int or None
        Upper bound for a new production experiment.

    Returns
    -------
    tuple
        All pair workloads, the primary phosphorus comparisons and a shared plan.
    """
    draws = prod(design[k] for k in ("inventories", "landscapes", "parameters", "replicates"))
    pair = 2 * draws
    county = len(PROGRAMS) * len(CASES) * draws
    # Only the three unrestricted 590 budget strategies can require new evaluations.
    extra = (len(schedules) - 1) * len(RULES) * len(CASES) * draws
    upper = county + extra
    table = contrasts.copy()
    for label, count in (("pair_evaluations", pair), ("full_evaluations_upper", upper)):
        # Use Python integers for projections that exceed machine integer limits.
        table[label] = pd.Series([None if pd.isna(n) else int(n) * count for n in table.fresh_blocks],
                                 index=table.index, dtype=object)
    if maximum is not None:
        table["pair_within_limit"] = table.fresh_blocks.le(maximum // pair)
        table["full_within_limit_at_upper_bound"] = table.fresh_blocks.le(maximum // upper)
    budget = table.loc[table.pollutant.eq("TP") & table.limit.eq("budget")
                       & table.left_cps.eq(590) & table.right_cps.eq(329)]
    primary = budget.loc[budget.case.eq("susceptible")].sort_values(["payment_590_usd_ac", "rule"])
    plan = dict(draws_per_program_case_block=draws, pair_per_block=pair, county_per_block=county,
                full_per_block_upper=upper, primary_tp=_joint(primary, upper, maximum),
                budget_tp_all_scientific_cases=_joint(budget, upper, maximum))
    return table, primary, plan


def verify(folder):
    """Verify the completed analysis and its saved assumptions without running an annual model.

    Parameters
    ----------
    folder : pathlib.Path
        Saved cost precision review.
    """
    folder = Path(folder)
    verify_review(folder, TABLES)
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    _settings(plan["target_mcse_kg_yr"], plan["max_evaluations"])
    if (meta["cost_precision_format"] != 1 or plan["source_sha256"] != meta["source_sha256"]
            or plan["cases"] != program_cases(plan["design"]["public_budget_usd"])):
        raise ValueError("Unexpected precision source or price schedule")


def run(output, source, *, targets=None, maximum=None):
    """Analyze verified annual results while leaving the original review unchanged.

    Parameters
    ----------
    output, source : pathlib.Path
        Fresh analysis destination and completed program review or tables archive.
    targets : dict, optional
        Desired MCSE in kg/yr for each selected pollutant. No default tolerance.
    maximum : int, optional
        Maximum annual evaluations available for fresh blocks.
    """
    targets = {} if targets is None else targets
    _settings(targets, maximum)
    output, source = Path(output).resolve(), Path(source).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    if output.is_relative_to(source):
        raise ValueError("Choose a directory outside the saved results")
    meta, ledger, annual = load_programs(source)
    blocks, design, schedules = meta["blocks"], meta["design"], meta["cases"]
    frames = program_draws(ledger, annual, SimpleNamespace(**design), blocks)
    contrasts, contributions, rankings = compare(frames, schedules, targets)
    table, primary, sizing = workload(contrasts, design, schedules, maximum)
    seeds = annual[[*CELL, *SEEDS, "bmp_fail_rate"]].drop_duplicates().sort_values(CELL)
    if len(seeds) != sizing["draws_per_program_case_block"] * blocks or seeds.duplicated(CELL).any():
        raise ValueError("Expected one science and implementation draw per paired cell")
    plan = dict(source_kind=meta["source_kind"], source_sha256=meta["source_sha256"],
                source_seed_policy=meta["source_seed_policy"], design=design, cases=schedules,
                pilot_blocks=blocks, retained_annual_evaluations=len(annual) // len(TARGETS),
                target_mcse_kg_yr=targets, max_evaluations=maximum,
                contrast="left minus right annual kg avoided at crop source",
                change="paired difference from county standard within the same draw",
                direction="absolute gap above two MCSE and same sign after every single block omission",
                sizing="fresh independent blocks at fixed dimensions, minimum two, rounded up",
                **sizing)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "precision"
        stage.mkdir()
        for file, data in zip(TABLES[:-1], (primary, table, contributions, rankings, seeds), strict=True):
            data.to_csv(stage / file, index=False)
        (stage / "plan.json").write_text(json.dumps(plan, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        manifest = dict(cost_precision_format=1, inputs=check_inputs(), source_sha256=meta["source_sha256"],
                        results=_files(stage),
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Read a completed program comparison or verify the saved precision report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--from-review", type=Path, help="Cost 06a review or extracted tables folder")
    action.add_argument("--verify", action="store_true")
    for pol in TARGETS:
        parser.add_argument(f"--{pol.lower()}-mcse", type=float, help=f"target MCSE in kg {pol}/yr")
    parser.add_argument("--max-evaluations", type=int, help="optional annual evaluation limit for a fresh run")
    args = parser.parse_args()
    targets = {p: value for p in TARGETS if (value := getattr(args, p.lower() + "_mcse")) is not None}
    if args.verify:
        if targets or args.max_evaluations is not None:
            parser.error("Verification cannot change precision settings")
        verify(args.output)
        print("Verified the cost precision review.")
    else:
        run(args.output, args.from_review, targets=targets, maximum=args.max_evaluations)
        print(f"Open {args.output / 'primary_tp.csv'} and {args.output / 'plan.json'}")


if __name__ == "__main__":
    main()
