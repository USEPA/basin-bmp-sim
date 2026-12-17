"""Compare Fivemile practice choices across paired annual experiments."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from scripts.east_fork_decision_inputs import CASES, SEED_POLICY, block_design, prepare_cases, saved_block_design
from scripts.east_fork_decision_report import write_decision_report
from scripts.east_fork_framework_plans import SELECTION
from scripts.east_fork_framework_results import OPTION, read_cases
from scripts.east_fork_pilot import _prepare, _run_case, add_design_arguments
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_practice_costs import STATEWIDE, resolve_pricing
from scripts.east_fork_precision import TABLES, write_precision
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_sources import _close
from scripts.east_fork_stability import CELL, enrollment_comparisons, stability


PREVIEW = Design(inventories=2, landscapes=2, parameters=2, replicates=2)
REQUIRED = ("scores.csv", "pairs.csv", "variance.csv", "evaluations.csv", "index.html", "decisions.pdf")


def _booked(folder, source, strategies, design, block, *, shared_reference):
    """Save the actual cohort and study dimensions for a single decision block.

    Parameters
    ----------
    folder, source : pathlib.Path
        New block directory and corresponding pilot directory.
    strategies : list of dict
        Physical inventories included in this comparison.
    design : Design
        Draw counts and seed for this independent block.
    block : int
        Repeat identifier across independently seeded pilot designs.
    shared_reference : bool
        Read the existing pilot's reference results in the integrated demo.

    Returns
    -------
    dict
        Field price selection used by this block.
    """
    info = json.loads((source / "design.json").read_text(encoding="utf-8"))
    if info.get("selector") != SELECTION:
        raise ValueError("New decision blocks require a BMPStrategy pilot. Reanalyze older reviews separately.")
    if info["design"] != asdict(design) or info["landscape_seeds"] != design.landscape_seeds:
        raise ValueError("Pilot and decision designs do not match")
    settings = {k: info[k] for k in ("design", "landscape_seeds", "area_limit_ha", "public_limit_usd", "pricing",
                                     "reference", "thresholds_kg_yr", "candidate_units")}
    names = [entry["name"] for entry in strategies]
    settings.update(block=block, strategies=names, studies=list(CASES), reference_from_pilot=shared_reference,
                    selector=SELECTION)
    (folder / "design.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(source / "fields.csv", folder / "fields.csv")
    orders = pd.read_csv(source / "orders.csv.gz", keep_default_na=False, dtype={"ordered_pids": str})
    orders.assign(block=block).to_csv(folder / "orders.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    details = pd.read_csv(source / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                          float_precision="round_trip")
    selected = details[OPTION].astype(str).agg("_".join, axis=1).isin(names)
    details = details.loc[selected].assign(block=block)
    matched = details[details.limit == "matched"]
    if (len(details) != len(names) * design.inventories
            or not matched.groupby(["rule", "inventory"]).ordered_pids.nunique().eq(1).all()):
        raise ValueError("Incomplete or unmatched decision inventories")
    details.to_csv(folder / "plans.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return info["pricing"]


def _read_block(folder, block, *, pilot=None):
    """Check the packaged variance partition against retained paired reductions.

    Parameters
    ----------
    folder : pathlib.Path
        Completed study block.
    block : int
        Independent repeat identifier.
    pilot : pathlib.Path, optional
        Source of the stochastic reference in the integrated demonstration.

    Returns
    -------
    tuple
        Evaluation rows and the finest available variance partition.
    """
    settings = json.loads((folder / "design.json").read_text(encoding="utf-8"))
    design = Design(**settings["design"])
    strategies = [dict(name=s) for s in settings["strategies"]]
    plans = pd.read_csv(folder / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                        float_precision="round_trip")
    if settings["block"] != block or not plans.block.eq(block).all():
        raise ValueError("Physical plan and decision block identifiers differ")
    data, ordinary, crossed = read_cases(folder, CASES, strategies, plans, response_cases=CASES, pilot=pilot)
    if (data.inventory.nunique() != design.inventories or data.replicate_id.nunique() != design.replicates
            or data.landscape_id.nunique() != design.landscapes or data.response_id.nunique() != design.parameters):
        raise ValueError("Decision results differ from the requested grid")
    keys = ["case", *OPTION, "pollutant"]
    variance = crossed if design.landscapes > 1 else ordinary.assign(
        levels=1, response_sets=design.parameters, rms_within_factor_inventory_sd=np.nan)
    total = data.groupby(keys).avoided_kg_yr.var(ddof=0)
    _close(variance.groupby(keys).variance.sum().reindex(total.index), total, "decision variance")
    if design.landscapes > 1:
        # A map's inventory spread is computed after averaging response and failure draws.
        means = data.groupby([*keys, "landscape_id", "inventory"]).avoided_kg_yr.mean()
        rms = means.groupby(level=[*keys, "landscape_id"]).var(ddof=0).groupby(level=keys).mean().pow(.5)
        _close(variance.groupby(keys).rms_within_factor_inventory_sd.first().reindex(rms.index), rms,
               "inventory spread on a fixed map")
    # Separate blocks may have signed or unsigned native dtypes. Never promote a seed to float.
    return data.astype({"evaluation_seed": "uint64"}).assign(block=block), variance.assign(block=block)


def _check_contrasts(data):
    """Detect treatment credit leaking to an unchanged pathway or practice.

    Parameters
    ----------
    data : pandas.DataFrame
        Aligned multi-block annual records.
    """
    grid = data.pivot(index=[*CELL, *OPTION, "pollutant"], columns="case", values="avoided_kg_yr")
    pol = grid.index.get_level_values("pollutant")
    affected = (pol == "TP") & (grid.index.get_level_values("cps") == 590)
    _close(grid.loc[pol == "TSS", "combined"], grid.loc[pol == "TSS", "stochastic"], "surface sediment")
    _close(grid.loc[~affected, "susceptible"], grid.loc[~affected, "clustered"], "unaffected outcomes")
    # The bundled shallow TP coefficient is strictly positive throughout its range.
    if (grid.loc[affected, "susceptible"] > grid.loc[affected, "clustered"] + 1e-7).any():
        raise ValueError("Reduced shallow TP susceptibility increased removal")


def _summarize(stage, results, *, all_strategies, design):
    """Publish paired practice scores, contrasts and block-specific variance components.

    Parameters
    ----------
    stage : pathlib.Path
        Staging directory for the review.
    results : list of tuple
        Matched records and framework variance components for each repeat.
    all_strategies : bool
        Also compare alternative offer rules and prior-use exclusions.
    design : Design
        Actual funding and acreage limits for the report.
    """
    data, variance = (pd.concat(parts, ignore_index=True) for parts in zip(*results))
    scores, pairs = stability(data)
    _check_contrasts(data)
    write_precision(stage, data, pairs)
    if all_strategies:
        enrollment_comparisons(data).to_csv(stage / "enrollment.csv", index=False)
    for name, table in (("evaluations", data), ("scores", scores), ("pairs", pairs), ("variance", variance)):
        table.to_csv(stage / f"{name}.csv", index=False)
    write_decision_report(stage, design)


def verify(folder):
    """Check scientific inputs and every recorded decision artifact.

    Parameters
    ----------
    folder : pathlib.Path
        Completed decision review.
    """
    folder = Path(folder)
    metadata = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if "payment_schedule" in metadata["design"] or "pricing" in metadata:
        design = Design(**metadata["design"])
        if metadata.get("pricing") != resolve_pricing(design.payment_schedule, design.nutrient_scenario):
            raise ValueError("Recorded decision prices disagree with the selected FY2025 schedule")
    required = list(REQUIRED)
    # Existing reviews retain their original manifest and can be reanalyzed.
    if metadata.get("decision_format", 1) == 2:
        required.extend(TABLES)
    elif "decision_format" in metadata:
        raise ValueError("Unknown decision review format")
    if metadata["all_strategies"]:
        required.append("enrollment.csv")
    if "summary_of" in metadata:
        if metadata.get("decision_format") != 2:
            raise ValueError("Missing summary format")
        verify_review(folder, required)
        return
    for block in range(1, metadata["blocks"] + 1):
        prefix = f"block_{block}/"
        required.extend(prefix + name for name in ("plans.csv.gz", "design.json", "fields.csv", "orders.csv.gz"))
        for case in CASES:
            required.append(prefix + f"inputs/study_{case}.yaml")
            if not (block == 1 and case == "stochastic" and metadata["reference_from_pilot"]):
                required.append(prefix + f"{case}/study_manifest.json")
    verify_review(folder, required)


def _publish(stage, output, **settings):
    """Record portable review checksums before publishing the new directory.

    Parameters
    ----------
    stage, output : pathlib.Path
        Temporary review and its new destination.
    **settings : dict
        Source and design metadata for the simulated or reanalyzed review.
    """
    manifest = dict(decision_format=2, **settings, results=_files(stage),
                    scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    verify(stage)
    stage.rename(output)


def reanalyze(source, output):
    """Rebuild the decision tables and plots from an intact saved review.

    Parameters
    ----------
    source : pathlib.Path
        Original decision review, including its manifest and retained tables.
    output : pathlib.Path
        New compact review. Native studies remain at the source.
    """
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    if output.is_relative_to(source):
        raise ValueError("Choose a directory outside the source review")
    verify(source)
    path = source / "manifest.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    seeds = {key: str for key in ("evaluation_seed", "response_seed", "landscape_seed")}
    data = pd.read_csv(source / "evaluations.csv", dtype=seeds, float_precision="round_trip")
    variance = pd.read_csv(source / "variance.csv", float_precision="round_trip")
    # Earlier reviews always used the statewide payment list.
    design = Design(**{"payment_schedule": STATEWIDE, **saved["design"]})
    sizes = [saved["blocks"], design.inventories, design.landscapes, design.parameters, design.replicates]
    if (list(data[CELL].nunique()) != sizes or saved["all_strategies"] != (data.rule.nunique() > 1)):
        raise ValueError("Saved design differs from the evaluation grid")
    expected = {(b, i, str(seed)) for b in range(1, saved["blocks"] + 1)
                for i, seed in enumerate(saved_block_design(design, b, saved).landscape_seeds, 1)}
    maps = data[["block", "landscape_id", "landscape_seed"]].drop_duplicates()
    if set(maps.itertuples(index=False, name=None)) != expected:
        raise ValueError("Saved root seed disagrees with the landscape draws")
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "summary"
        stage.mkdir()
        _summarize(stage, [(data, variance)], all_strategies=saved["all_strategies"], design=design)
        settings = {k: saved[k] for k in ("inputs", "design", "blocks", "all_strategies", "reference_from_pilot")}
        if "seed_policy" in saved:
            settings["seed_policy"] = saved["seed_policy"]
        if "pricing" in saved:
            settings["pricing"] = saved["pricing"]
        _publish(stage, output, summary_of=_digest(path), **settings)


def _studies(folder, cases, workers):
    """Execute independent studies after freezing the shared physical inputs.

    Parameters
    ----------
    folder : pathlib.Path
        Block containing portable inputs.
    cases : sequence of str
        Study names to execute.
    workers : int
        Maximum simultaneous single-worker framework studies.
    """
    if workers == 1:
        for case in cases:
            _run_case(folder, case)
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(cases))) as pool:
            jobs = [pool.submit(_run_case, folder, case) for case in cases]
            for job in jobs:
                job.result()


def run(output, design=PREVIEW, *, blocks=2, all_strategies=False, study_workers=1, pilot=None):
    """Run paired annual comparisons and keep independent repeats separate.

    Parameters
    ----------
    output : pathlib.Path
        New output directory.
    design : Design
        Inventory, map, response and replicate counts per block.
    blocks : int
        Number of independently seeded complete repeats.
    all_strategies : bool
        Include all 24 programs instead of the six uniform offer cases.
    study_workers : int
        Number of studies to run concurrently.
    pilot : pathlib.Path, optional
        Freshly completed integrated pilot with the same block-one design.
    """
    if any(type(n) is not int or n < 1 for n in (blocks, study_workers)):
        raise ValueError("Expected positive block and study worker counts")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    inputs = check_inputs()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "decisions"
        results = []
        pricing = None
        for block in range(1, blocks + 1):
            spec = block_design(design, block)
            reference = pilot if block == 1 else None
            print(f"Decision block {block}/{blocks}, root seed {spec.seed}", flush=True)
            folder = stage / f"block_{block}"
            folder.mkdir(parents=True)
            with TemporaryDirectory(dir=temp) as work:
                source = reference or Path(work)
                if reference is None:
                    _prepare(source, spec)
                selected = prepare_cases(source / "inputs", folder / "inputs", all_strategies=all_strategies)
                rates = _booked(folder, source, selected, spec, block, shared_reference=reference is not None)
                if rates["sha256"] != inputs[rates["source"]] or (pricing is not None and pricing != rates):
                    raise ValueError("Inconsistent field prices across decision blocks")
                pricing = rates
            _studies(folder, CASES if reference is None else CASES[1:], study_workers)
            results.append(_read_block(folder, block, pilot=reference))
        _summarize(stage, results, all_strategies=all_strategies, design=design)
        _publish(stage, output, inputs=inputs, design=asdict(design), pricing=pricing, blocks=blocks,
                 seed_policy=SEED_POLICY, all_strategies=all_strategies, reference_from_pilot=pilot is not None)


def main():
    """Generate or verify a standalone decision review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="check an existing review without rerunning studies")
    mode.add_argument("--from-review", type=Path, help="reanalyze a saved decision review without new evaluations")
    new = parser.add_argument_group("New simulations")
    new.add_argument("--all-strategies", action="store_true", help="include all 24 enrollment alternatives")
    new.add_argument("--blocks", type=int, help="independent complete repeats")
    add_design_arguments(new, defaults=False)
    args = parser.parse_args()
    settings = {k: getattr(args, k) for k in asdict(PREVIEW) if getattr(args, k) is not None}
    if ((args.from_review or args.verify)
            and (args.all_strategies or args.blocks is not None or args.study_workers is not None or settings)):
        parser.error("Simulation options cannot change an existing review")
    if args.verify:
        verify(args.output)
        print("Verified decision inputs and recorded results.")
        return
    if args.from_review:
        reanalyze(args.from_review, args.output)
    else:
        run(args.output, Design(**{**asdict(PREVIEW), **settings}), blocks=2 if args.blocks is None else args.blocks,
            all_strategies=args.all_strategies, study_workers=1 if args.study_workers is None else args.study_workers)
    print(f"Open {args.output / 'index.html'}")


if __name__ == "__main__":
    main()
