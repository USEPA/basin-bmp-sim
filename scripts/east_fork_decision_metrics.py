"""Summarize complete East Fork studies and paired independent blocks with the package."""

import argparse
from collections import defaultdict, deque
from itertools import combinations
import json
from math import fsum, isclose
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from basin_bmp_sim.analysis import streaming_summary
from basin_bmp_sim.analysis.decision_support import decision_summary
from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.config.experiments import parse_experiment
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.prepare_east_fork_blocks import CASES


def _pool(runs, budget):
    """Rejoin the inventory-specific studies within one independent block.

    Parameters
    ----------
    runs : list
        Verified retained runs, in physical inventory order.
    budget : float or None
        Public affordability test for this program, absent for matched area.

    Returns
    -------
    dict
        Package summary for the whole balanced block.
    """
    first = runs[0]
    targets = first.manifest["targets"]
    if len(runs) == 1:
        summary = first.summary
        # An earlier run can have an enrollment cap but no analysis threshold.
        if summary["decisions"].get("budget_usd") != budget:
            summary = dict(summary, decisions=decision_summary(first.records, targets, budget))
        return summary
    ids = [rid for run in runs for rid in run.inventory_ids]
    spec = dict(first.configuration["experiment"], inventory_ids=ids)
    experiment = parse_experiment(spec, first.configuration.get("parameters", {}))
    state = streaming_summary.new_state()
    for run in runs:
        rid, = run.inventory_ids
        codes = [p["cps"] for p in run.strategy["practices"]]
        streaming_summary.update(state, run.inventories[rid], run.records, first.metrics, targets,
                                 budget, False, codes, experiment=experiment)
    # Each ID may have a different eligibility table or acreage-derived count.
    # No spatial frequencies can be inferred across those distinct strategies.
    summary = streaming_summary.report(state, first.strategy, first.metrics, targets, budget, False, experiment)
    summary["metrics_schema"] = first.summary["metrics_schema"]
    return summary


def _check_pairing(data, name, seeds, checks):
    """Require common draws within each block and identical treatment across cases.

    Parameters
    ----------
    data : RetainedStreamResults
        Completed strategy records and resolved scientific and physical inputs.
    name : str
        Strategy identifier, shared across scientific cases.
    seeds : dict
        Parent replication schedule for this block.
    checks : dict
        Shared seed, physical identity and design checks across all cases.
    """
    block = seeds["index"]
    physical, = set(seeds["strategy_base_seeds"].values())
    spec = dict(data.configuration["experiment"])
    spec.pop("inventory_ids", None)
    if (data.strategy["base_seed"] != physical
            or data.configuration["evaluation_base_seed"] != seeds["evaluation_base_seed"]
            or spec["parameter_draws"]["landscape_seed"]["values"] != seeds["crossed_values"]["landscape_seed"]):
        raise ValueError(f"Unpaired block seeds for {name}")
    design = (spec, data.metrics, data.manifest["sampled_parameters"])
    if (design != checks.setdefault(("design", block), design)
            or data.manifest["targets"] != checks.setdefault("targets", data.manifest["targets"])):
        raise ValueError("Unequal experiment grids, draws or targets")
    for r in data.records:
        inv = r["realization_id"]
        grid = ("grid", block, inv, r["parameter_set_id"], r["replicate_id"])
        pair = r["inventory_seed"], r["evaluation_seed"]
        if checks.setdefault(grid, pair) != pair:
            raise ValueError("Mismatched inventory or scientific draw")
        if checks.setdefault(("plan", block, name, inv), r["inventory_sha256"]) != r["inventory_sha256"]:
            raise ValueError("Physical inventory changed across scientific cases")


def _block(case, root, enrollment, seeds, checks, on_run):
    """Gather native budget and optional enrollment runs for a single block.

    Parameters
    ----------
    case : str
        Scientific comparison.
    root : pathlib.Path
        Completed replication parent for the budget studies.
    enrollment : pathlib.Path, optional
        Separate matched or prior-use studies, one per physical ID.
    seeds : dict
        Expected independent replication schedule for this block.
    checks : dict
        Validation references across cases.
    on_run : callable, optional
        Read-only callback for the same verified records.

    Returns
    -------
    dict
        Retained runs by strategy, in the native inventory order.
    """
    block = seeds["index"]
    grouped = defaultdict(list)
    studies = deque([(root / "replications" / str(block), None)])
    ids = None
    while studies:
        folder, expected = studies.popleft()
        plan, manifest = load_completed_study(folder)
        names = set()
        for strategy in plan["strategies"]:
            name = strategy["name"]
            path = folder / strategy["directory"]
            data = load_retained_stream_results(path)
            if data.manifest_sha256 != manifest["runs"][strategy["directory"] + "/run_manifest.json"]:
                raise ValueError("Strategy changed during reporting")
            if expected is None and ids is None:
                ids = checks.setdefault("inventory_ids", data.inventory_ids)
                if enrollment is not None:
                    for rid in ids:
                        extra = enrollment / f"block_{block}" / f"{case}_{rid}"
                        if not extra.exists():
                            extra = enrollment / f"{case}_b{block}_i{rid}"
                        studies.append((extra, (rid,)))
            # Patch 3 uses the original equal-budget formulation for susceptibility.
            model = data.configuration["input_files"]["model_config"].replace("\\", "/").split("/")[-1]
            if model != f"formulation_{case}.yaml" and (case, model) != ("susceptible", "formulation.yaml"):
                raise ValueError("Scientific case does not match the retained formulation")
            if data.inventory_ids != (ids if expected is None else expected):
                raise ValueError("Study does not contain its assigned physical IDs")
            if (expected is None) != ("_budget_" in name) or name in names:
                raise ValueError("Duplicate or misplaced program")
            names.add(name)
            _check_pairing(data, name, seeds, checks)
            grouped[name].append(data)
            if on_run is not None:
                on_run(case, block, name, path, data)
        if names != checks.setdefault(("strategies", expected is None), names):
            raise ValueError("Inconsistent program lists across inventories, cases or blocks")
    return grouped


def _metrics(case, block, name, summary, targets):
    """Extract attainment bounds, affordability and crossed variance from the package.

    Parameters
    ----------
    case, name : str
        Scientific case and program name.
    block : int
        Independent block number.
    summary : dict
        Verified original or pooled framework summary.
    targets : list
        Common annual reduction targets.

    Yields
    ------
    dict
        One row per constituent at outlet 1.
    """
    decisions = summary["decisions"]
    costs = summary["total_cost_usd"]
    if costs["unknown"]:
        raise ValueError("Missing public payment for an enrolled inventory")
    for target in targets:
        metric = target["metric"]
        if (target["location"], target["quantity"], target["operator"]) != ("1", "change", "<="):
            raise ValueError("Expected an annual reduction target at outlet 1")
        change = summary["metrics"][metric]["1"]["change"]
        variance = change["crossed_factor_variance"]
        if not isclose(fsum(variance["components"].values()), variance["population_variance"],
                       rel_tol=1e-10, abs_tol=1e-7):
            raise ValueError("Incomplete crossed variance decomposition")
        hit = decisions["targets"][target["name"]]
        within = decisions.get("within_budget", {})
        joint = decisions.get("joint_budget_targets", {}).get(target["name"], {})
        yield dict(case=case, block=block, strategy=name, pollutant=metric.removesuffix("_export"),
                   n_inventories=summary["n_inventories"], n_evaluations=summary["n_evaluations"],
                   mean_public_usd=costs["known_cost_statistics"]["mean"],
                   mean_avoided_kg_yr=-change["pooled"]["mean"], target_kg_yr=-target["threshold"],
                   target_fraction=hit["fraction_lower"], budget_usd=decisions.get("budget_usd"),
                   affordable_fraction=within.get("fraction_lower"), joint_fraction=joint.get("fraction_lower"),
                   population_variance=variance["population_variance"], **variance["components"])


def _estimates(case, report):
    """Orient both individual changes and native left-minus-right pairs as avoided mass.

    Parameters
    ----------
    case : str
        Scientific case name.
    report : dict
        Standard replication result, including per-block means.

    Yields
    ------
    dict
        Signed estimates and their original Monte Carlo standard errors.
    """
    for row in report["estimates"]:
        if row["quantity"] == "change":
            yield dict(case=case, left=row["left"], right=row["right"] or "",
                       pollutant=row["metric"].removesuffix("_export"),
                       n_replications=report["n_replications"], mean_avoided_kg_yr=-row["mean"],
                       mcse_kg_yr=row["mcse"])


def run(output, budget, enrollment=None, *, budget_usd=87990., cases=CASES, on_run=None):
    """Report verified annual endpoints without changing the original studies.

    Parameters
    ----------
    output : pathlib.Path
        Fresh summary directory.
    budget : pathlib.Path
        Parent of one replicated budget study per case.
    enrollment : pathlib.Path, optional
        Parent of the additional studies split by inventory ID.
    budget_usd : float, optional
        Public cap for budget and prior-use programs.
    cases : sequence of str, optional
        Ordered scientific cases to read.
    on_run : callable, optional
        Receives case, block, strategy, run directory and retained results once
        per study strategy. Consumers must leave all records unchanged.

    Returns
    -------
    tuple
        Block metrics and independent replication estimates as data frames.
    """
    if output.exists():
        raise FileExistsError(output)
    if not cases or len(set(cases)) != len(cases) or not set(cases).issubset(CASES):
        raise ValueError("Expected distinct East Fork scientific cases")
    checks, rows, estimates, reports = {}, [], [], {}
    for case in cases:
        root = budget / case
        plan, manifest = load_completed_study(root)
        if "replication_seeds" not in plan or plan["independent_replications"]["redraw_crossed_seed"] != "landscape_seed":
            raise ValueError("Expected independent budget studies with fresh landscape seeds")
        schedule = plan["replication_seeds"]
        if schedule != checks.setdefault("schedule", schedule):
            raise ValueError("Different replication schedules across cases")
        blocks = []
        for seeds in schedule:
            runs = _block(case, root, enrollment, seeds, checks, on_run)
            group = {}
            for name, studies in runs.items():
                cap = None if "_matched_" in name else budget_usd
                if any(data.strategy.get("budget_usd") != cap for data in studies):
                    raise ValueError(f"Unexpected enrollment cap for {name}")
                group[name] = _pool(studies, cap)
                rows.extend(_metrics(case, seeds["index"], name, group[name], checks["targets"]))
            blocks.append(group)
        pairs = list(plan["independent_replications"]["comparisons"])
        for left, right in combinations(sorted(blocks[0]), 2):
            if "_budget_" not in left and left.rsplit("_", 1)[0] == right.rsplit("_", 1)[0]:
                pairs.append(dict(left=left, right=right))
        reports[case] = summarize_replications(blocks, pairs)
        estimates.extend(_estimates(case, reports[case]))
        if load_completed_study(root) != (plan, manifest):
            raise ValueError("Study changed during reporting")
    metrics, paired = pd.DataFrame(rows), pd.DataFrame(estimates)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "results"
        stage.mkdir()
        metrics.to_csv(stage / "block_metrics.csv", index=False)
        paired.to_csv(stage / "estimates.csv", index=False)
        for case, report in reports.items():
            (stage / f"{case}.json").write_text(json.dumps(report, allow_nan=False) + "\n", encoding="utf-8")
        stage.rename(output)
    return metrics, paired


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=Path, required=True)
    parser.add_argument("--enrollment", type=Path)
    parser.add_argument("--budget-usd", type=float, default=87990.)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    args = parser.parse_args()
    run(args.output, args.budget, args.enrollment, budget_usd=args.budget_usd, cases=args.cases)
