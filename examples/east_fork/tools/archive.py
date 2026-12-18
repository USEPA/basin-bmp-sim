"""Verify frozen cost archives and compare paired exports across revisions."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from itertools import product
from math import isclose, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.outputs.streaming import (
    iter_retained_evaluations,
    iter_retained_inventories,
)
from examples.east_fork.tools.cost_metrics import (
    COLUMNS,
    _settings,
    check_program_tables,
    effectiveness,
    program_draws,
    read_program_tables,
    validate_costs,
    verify_programs,
    workload,
)
from examples.east_fork.tools.cost_metrics import compare as cost_metrics_compare
from examples.east_fork.tools.decisions import _check_grid, verify
from examples.east_fork.tools.enrollment import (
    BASE_SEED,
    SELECTION,
    Design,
    candidate_table,
    generate_plans,
    saved_block_design,
)
from examples.east_fork.tools.ledgers import (
    account,
    check_accounts,
    physical_record,
    read_bookings,
)
from examples.east_fork.tools.rates import (
    DEFAULT_SCHEDULE,
    STATEWIDE,
    nutrient_cases,
    price_cases,
    program_cases,
    resolve_pricing,
)
from examples.east_fork.tools.records import (
    CASES,
    CELL,
    CODES,
    OPTION,
    PLAN,
    POLLUTANTS,
    SEEDS,
    STUDIES,
    TARGETS,
    footprint,
)
from examples.east_fork.tools.verify import _digest, _files, check_inputs, verify_review

# These exact historical deliveries are a fixed regression fixture.
ARCHIVES = {
    "east_fork_cost_06a_results.zip": "5f3c478b3e30ed119bfce63facab0b2046376a0523bdf3427b8bef310fb9b5d3",
    "east_fork_cost_06b_results.zip": "7b08f1c97d61ee9a04bbe55df54ae8801f1ca23be6bbfdd5e31b5c65c9726057",
    "east_fork_cost_06c_results.zip": "7b2bdf60e3b3fa6b16c5832971d7d4dbc4d220fcef8dad2dc1a877787def8d61",
}

RUN_FILES = ("run_manifest.json", "strategy.yaml", "evaluation.yaml", "resolved_strategy.yaml",
             "summary.json", "stream.sqlite")

KEY = ["price_case", "case", "pollutant", "rule", "limit", "cps"]

MATCHED = {"statistical": ("fixed", "variable", "mean_loads", "vary_loads_only"),
           "plet_rusle": ("fixed", "variable")}

AXES = ("inventory_id", "parameter_set_id", "replicate_id")

PHYSICAL = ("placements", "unique_area_ha", "placement_area_ha", "cost_usd")

RANKS = ("TN_reduction", "target_estimate", "joint_estimate")

BOOKING_KEY = [*PLAN, "physical_sha256"]

TABLES = ("primary_tp.csv", "contrasts.csv", "block_contrasts.csv", "rankings.csv", "seeds.csv", "plan.json")

OUTPUTS = ("cost_effectiveness.csv", "practice_gaps.csv", "block_means.csv", "plan_accounts.csv",
           "schedules.json", "holdout_template.csv", "validation.csv", "index.html", "report.pdf")


def _bookings(folder, rates, plans):
    """Check each price against the actual fields of the evaluated first-case inventory.

    Parameters
    ----------
    folder : pathlib.Path
        Temporary copy of a single archived run.
    rates : dict
        Price schedules in the Cost 06a manifest.
    plans : dict
        Re-enrolled accounts by inventory ID, including unchanged treatments.
    """
    for inv in iter_retained_inventories(folder):
        rows = plans[inv["realization_id"]]
        physical = json.dumps(physical_record(inv), sort_keys=True, separators=(",", ":"))
        digest = sha256(physical.encode()).hexdigest()
        for row in rows:
            rate = rates[row.price_case]["pricing"]["rates"][str(row.cps)]["public_usd_ha"]
            cents = sum(placement_cents([(rate, p["design"]["cost_quantity_ha"])]) for p in inv["placements"])
            if row.physical_sha256 != digest or row.public_usd != cents_usd(cents):
                raise ValueError("Archived plan differs from the evaluated treatment or payment")


def _endpoints(archive, folder):
    """Use the framework's completed-stream readers on the saved 06a runs.

    Parameters
    ----------
    archive : zipfile.ZipFile
        Original Cost 06a results.
    folder : pathlib.Path
        Temporary storage for one run at a time.

    Returns
    -------
    pandas.DataFrame
        Signed outlet reductions and schedule-specific payments for re-enrolled plans.
    """
    meta = json.loads(archive.read("review/manifest.json"))
    accounts = pd.read_csv(BytesIO(archive.read("review/accounting.csv")), float_precision="round_trip")
    check_accounts(accounts, meta["design"], meta["cases"])
    enrolled = accounts[accounts.experiment == "reenroll"]
    plans = {}
    for row in enrolled.itertuples(index=False):
        key = row.evaluation_source, row.block, row.rule, row.limit, row.cps
        plans.setdefault(key, {}).setdefault(row.inventory, []).append(row)

    rows = []
    for name in archive.namelist():
        if not name.endswith("/stream.sqlite"):
            continue
        root = name.removesuffix("stream.sqlite")
        _, source, block, case, _, strategy, _ = root.split("/")
        rule, limit, code = strategy.split("_")
        group = plans[source, int(block.removeprefix("block_")), rule, limit, int(code)]
        for file in RUN_FILES:
            (folder / file).write_bytes(archive.read(root + file))
        if case == "clustered":
            _bookings(folder, meta["cases"], group)
        for record in iter_retained_evaluations(folder):
            for plan in group[record["realization_id"]]:
                if record["inventory_sha256"] != plan.evaluated_inventory_sha256:
                    raise ValueError("Annual result belongs to another physical inventory")
                for pollutant in ("TN", "TP", "TSS"):
                    pair = record["values"][pollutant + "_export"]["1"]
                    if abs(pair["baseline"] - pair["scenario"] + pair["change"]) > 1e-7:
                        raise ValueError("Annual outlet pair does not reconcile")
                    rows.append((plan.price_case, case, pollutant, rule, limit, plan.cps, plan.block,
                                 plan.inventory, record["parameter_set_id"], record["replicate_id"],
                                 plan.public_usd, -pair["change"]))
    data = pd.DataFrame(rows, columns=[*KEY, "block", "inventory", "parameter", "replicate", "usd", "kg"])
    if (len(data) != 864 * 128 or data.duplicated(KEY + ["block", "inventory", "parameter", "replicate"]).any()
            or not data.groupby(KEY + ["block", "inventory"]).size().eq(8).all()):
        raise ValueError("Incomplete Cost 06a evaluation grid")
    return data


def _estimates(data):
    """Independently reconstruct the historical estimates, retaining adverse draws.

    Parameters
    ----------
    data : pandas.DataFrame
        Paired re-enrollment results with one payment per plan.

    Returns
    -------
    tuple
        Primary TP comparisons and public cost estimates indexed by program.
    """
    plans = data.groupby([*KEY, "block", "inventory"]).agg(usd=("usd", "first"), kg=("kg", "mean"))
    blocks = plans.groupby([*KEY, "block"]).mean()
    mean = blocks.groupby(KEY).mean()
    ratios = (mean.usd / mean.kg.where(mean.kg > 1e-9)).rename("public_usd_kg").to_frame()
    primary = blocks.xs(("susceptible", "TP", "budget"), level=["case", "pollutant", "limit"])
    paired = primary.kg.unstack("cps")
    gaps = (paired[590] - paired[329]).groupby(["price_case", "rule"]).agg(mean_kg_yr="mean", mcse_kg_yr="sem")
    return gaps, ratios


def _compare(estimates, reference, size):
    """Require every frozen comparison key and a tight absolute agreement.

    Parameters
    ----------
    estimates, reference : pandas.DataFrame
        Indexed estimates and the archived table for the same endpoint.
    size : int
        Expected number of distinct comparisons.

    Returns
    -------
    pandas.DataFrame
        Both values and their signed differences on the original scale.
    """
    expected = reference.set_index(estimates.index.names, verify_integrity=True)[estimates.columns]
    if len(estimates) != size or not estimates.index.equals(expected.sort_index().index):
        raise ValueError("Unexpected historical comparison grid")
    delta = estimates - expected
    if not np.isfinite(delta).all().all() or delta.abs().gt(1e-9).any().any():
        raise ValueError("Historical endpoint differs from the frozen reference")
    return estimates.join(expected.add_prefix("archived_")).join(delta.add_prefix("difference_"))


def check_frozen_costs(archives, output):
    """Verify the archived study without executing a simulation or changing the ZIPs.

    Parameters
    ----------
    archives : pathlib.Path
        Directory containing the three original Cost 06 ZIPs.
    output : pathlib.Path
        Fresh directory for the two checks and their provenance.
    """
    if output.exists():
        raise FileExistsError(output)
    for name, digest in ARCHIVES.items():
        with (archives / name).open("rb") as stream:
            checksum = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != digest:
            raise ValueError(f"Unexpected frozen archive {name}")
    source, precision, report = [archives / name for name in ARCHIVES]
    with TemporaryDirectory() as temp, ZipFile(source) as original:
        gaps, ratios = _estimates(_endpoints(original, Path(temp)))
    with ZipFile(precision) as archive:
        reference = pd.read_csv(BytesIO(archive.read("review/primary_tp.csv")), float_precision="round_trip")
        gaps = _compare(gaps, reference, 9)
    with ZipFile(report) as archive:
        reference = pd.read_csv(BytesIO(archive.read("review/cost_effectiveness.csv")), float_precision="round_trip")
        ratios = _compare(ratios, reference, 864)
    output.mkdir(parents=True)
    gaps.to_csv(output / "primary_tp.csv")
    ratios.to_csv(output / "public_cost_ratios.csv")
    checks = "".join(f"{digest}  {name}\n" for name, digest in ARCHIVES.items())
    (output / "archive_sha256.txt").write_text(checks, encoding="utf-8")


def add_cost_commands(subparsers):
    """Register the read-only cost review and paired precision commands.

    Parameters
    ----------
    subparsers : argparse._SubParsersAction
        Archive parser receiving the cost commands.
    """

    frozen = subparsers.add_parser("cost", help="reconstruct frozen Cost 06a–c endpoints")
    frozen.add_argument("output", type=Path)
    frozen.add_argument("--archives", required=True, type=Path)
    frozen.set_defaults(action=lambda args: check_frozen_costs(args.archives, args.output))

    check = subparsers.add_parser("cost-check", help="check a historical review in its original format")
    check.add_argument("review", type=Path)
    checks = dict(cohort=verify_cohort, funding=verify_costs, precision=verify_precision, report=verify_summary)
    check.add_argument("--kind", choices=checks, required=True)
    check.set_defaults(action=lambda args: checks[args.kind](args.review))

    summary = subparsers.add_parser("cost-summary", help="price an archived 24-program review or tables extract")
    summary.add_argument("review", type=Path)
    summary.add_argument("output", type=Path)
    summary.add_argument("--holdout", type=Path)
    summary.set_defaults(action=lambda args: summarize_costs(args.output, args.review, holdout=args.holdout))

    precision = subparsers.add_parser("cost-precision", help="size a repeat of the historical 24-program design")
    precision.add_argument("review", type=Path)
    precision.add_argument("output", type=Path)
    precision.add_argument("--max-evaluations", type=int)
    for key in ("tn", "tp", "tss"):
        precision.add_argument(f"--{key}-mcse", type=float)
    precision.set_defaults(action=lambda args: analyze_precision(
        args.output, args.review, maximum=args.max_evaluations,
        targets={k.upper(): getattr(args, k + "_mcse") for k in ("tp", "tn", "tss")
                 if getattr(args, k + "_mcse") is not None}))


def grid(rows, shape):
    """Require complete one-based axes, aligned seeds and invariant physical designs.

    Parameters
    ----------
    rows : list of dict
        CSV records from one model, case and strategy.
    shape : tuple
        Expected counts of inventories, parameter sets and conditional replicates.

    Returns
    -------
    list of dict
        Fully crossed records in canonical order.
    """
    cells = {}
    designs = {}
    for row in rows:
        key = tuple(int(row[k]) for k in AXES)
        i, j, k = key
        identity = tuple(row[x] for x in ("inventory_sha256", "host_ids", *PHYSICAL))
        if key in cells or designs.setdefault(i, identity) != identity:
            raise ValueError("Duplicate simulation coordinate or inconsistent inventory")
        if int(row["seed"]) != experiment_evaluation_seed(BASE_SEED, j, i, k):
            raise ValueError("Evaluation seeds are misaligned")
        cells[key] = row
    expected = list(product(*(range(1, count + 1) for count in shape)))
    if not expected or cells.keys() != set(expected):
        raise ValueError("Incomplete or unexpected evaluation grid")
    return [cells[key] for key in expected]


def summarize(rows, shape, target, budget):
    """Summarize an equally weighted verified grid in native annual units.

    Parameters
    ----------
    rows : list of dict
        Ordered simulation records.
    shape : tuple
        Three axis lengths in canonical order.
    target : float
        Minimum delivered TN reduction in kg per year.
    budget : float
        Inclusive comparison budget in US dollars.

    Returns
    -------
    tuple
        Descriptive measures and paired decision indicators.
    """
    metrics = {}
    for key in PHYSICAL:
        values = np.array([float(row[key]) for row in rows]).reshape(shape)
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError("All costs and footprints must be known and nonnegative")
        metrics[key] = values[:, 0, 0].mean()
    for pol in POLLUTANTS:
        pair = np.array([[row[pol + "_baseline"], row[pol + "_scenario"]] for row in rows],
                        dtype=float)
        if not np.isfinite(pair).all():
            raise ValueError("Missing or invalid annual export")
        reduction = pair[:, 0] - pair[:, 1]
        metrics[pol + "_baseline"] = pair[:, 0].mean()
        metrics[pol + "_scenario"] = pair[:, 1].mean()
        metrics[pol + "_reduction"] = reduction.mean()
        metrics[pol + "_reduction_sd"] = reduction.std(ddof=1) if len(pair) > 1 else None
        if pol == "TN":
            hits = (reduction >= target).reshape(shape)
    within = np.array([float(row["cost_usd"]) <= budget for row in rows]).reshape(shape)
    events = {"target": hits, "affordable": within, "joint": hits & within}
    for event, indicators in events.items():
        metrics[event + "_hits"] = int(indicators.sum())
        metrics.update({event + "_" + k: v for k, v in interval(indicators).items()})
    return metrics, events


def _read_exports(path):
    """Group a scalar export by model, case and strategy without coercing 64-bit seeds.

    Parameters
    ----------
    path : pathlib.Path
        CSV export with simulation coordinates.

    Returns
    -------
    dict
        Groups of rows as strings.
    """
    groups = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            groups[(row["model"], row["case"], row["strategy"])].append(row)
    return groups


def _matched(root):
    """Check all matched alternatives against their saved physical inventories.

    Parameters
    ----------
    root : pathlib.Path
        Matched experiment output directory.

    Returns
    -------
    tuple
        Ordered cases for each strategy and the shared grid dimensions.
    """
    inventories = json.loads((root / "inventories.json").read_text(encoding="utf-8"))
    shape = (len(inventories) // len(CODES), 1, 1)
    designs, hosts = {}, {}
    for inv in inventories:
        i = inv["realization_id"]
        codes = {p["cps"] for p in inv["placements"]}
        if len(codes) != 1 or not codes.issubset(CODES):
            raise ValueError("Expected one matched practice")
        code = str(codes.pop())
        fields = footprint(inv)
        common = (fields["host_ids"], fields["unique_area_ha"])
        if (fields["placements"] != 10 or len(common[0].split("|")) != 10
                or hosts.setdefault(i, common) != common or (i, code) in designs):
            raise ValueError("Unpaired host set or duplicate inventory")
        fields["cost_usd"] = inv["total_cost_usd"]
        fields["inventory_sha256"] = sha256(json.dumps(inv, sort_keys=True).encode()).hexdigest()
        designs[i, code] = {k: str(v) for k, v in fields.items()}
    expected = set(product(range(1, shape[0] + 1), map(str, CODES)))
    if not expected or designs.keys() != expected:
        raise ValueError("Incomplete set of physical alternatives")
    result = {}
    for model, cases in MATCHED.items():
        grouped = _read_exports(root / (model + ".csv"))
        if grouped.keys() != set(product([model], cases, map(str, CODES))):
            raise ValueError("Missing or extra matched alternatives")
        baselines = {}
        for key, records in grouped.items():
            _, case, code = key
            ordered = grid(records, shape)
            for i, row in enumerate(ordered, 1):
                if any(row[k] != v for k, v in designs[i, code].items()):
                    raise ValueError("Payload differs from the replayed inventory")
                for pol in POLLUTANTS:
                    value = float(row[pol + "_baseline"])
                    reference = baselines.setdefault((case, i, pol), value)
                    if not isclose(value, reference, abs_tol=1e-8, rel_tol=1e-12):
                        raise ValueError("Intervention altered its paired no-BMP control")
            result[key] = ordered
    return result, shape


def compare(before, after, shape, *, large=False, matched=False):
    """Compute before, after and paired changes within each decision problem.

    Parameters
    ----------
    before, after : dict
        Aligned model, case and strategy keys mapped to ordered records.
    shape : tuple
        Inventory, parameter and replicate counts.
    large : bool
        Use the larger statistical study thresholds.
    matched : bool
        Require identical physical records across revisions.

    Returns
    -------
    list of dict
        Annual means, decision probabilities, precision and within-case ranks.
    """
    if not before or before.keys() != after.keys():
        raise ValueError("The revisions must cover the same alternatives")
    target, budget = (42000, 600000) if large else (100, 20000)
    output = []
    for key in sorted(before):
        model, case, strategy = key
        left, right = before[key], after[key]
        for old, new in zip(left, right, strict=True):
            aligned = (*AXES, "seed", "inventory_sha256") if matched else (*AXES, "seed", "inventory_seed")
            if any(old[k] != new[k] for k in aligned):
                raise ValueError("Cross-revision pairing failed")
        info = dict(model=model, case=case, strategy=strategy, target_kg_TN_yr=target,
                    budget_usd=budget, inventories=shape[0], parameter_sets=shape[1],
                    replicates=shape[2], evaluations=len(left))
        first, x = summarize(left, shape, target, budget)
        last, y = summarize(right, shape, target, budget)
        change = {k: last[k] - v for k, v in first.items()
                  if k in PHYSICAL or k.endswith(("_baseline", "_scenario", "_reduction", "_hits"))}
        for event in x:
            contrast = interval(y[event].astype(int) - x[event].astype(int))
            change.update({event + "_" + k: v for k, v in contrast.items()})
        for stage, values in (("before", first), ("after", last), ("change", change)):
            output.append(dict(**info, stage=stage, **values))
    groups = defaultdict(list)
    for row in output:
        groups[row["model"], row["case"], row["stage"]].append(row)
    for (model, case, stage), rows in groups.items():
        if stage == "change" or len(rows) == 1:
            continue
        for rank in RANKS:
            for row in rows:
                row[rank + "_rank"] = 1 + sum(other[rank] > row[rank] for other in rows)
    for i in range(0, len(output), 3):
        old, new, delta = output[i:i + 3]
        for rank in RANKS:
            field = rank + "_rank"
            if field in old:
                delta[field] = new[field] - old[field]
    return output


def study_records(root, name):
    """Load the expected strategies and grid of one published design.

    Parameters
    ----------
    root : pathlib.Path
        Folder containing exported records.
    name : str
        Published study identifier.

    Returns
    -------
    dict
        Ordered evaluation records by strategy.
    """
    source, shape, strategies = STUDIES[name]
    groups = _read_exports(root / (name + ".csv"))
    if groups.keys() != {(*source.split("/"), strategy) for strategy in strategies}:
        raise ValueError("Missing or extra strategy in a published study")
    return {key: grid(values, shape) for key, values in groups.items()}


def compare_revisions(args):
    """Compare retained records without reassigning their simulation coordinates.

    Parameters
    ----------
    args : argparse.Namespace
        Before and after directories, optional subset and new output directory.
    """
    tables = {}
    if args.only != "matched":
        rows = []
        for name, (_, shape, _) in STUDIES.items():
            rows.extend(compare(study_records(args.before, name), study_records(args.after, name),
                                shape, large=name == "full"))
        tables["study_comparison.csv"] = rows
    if args.only != "studies":
        before, shape = _matched(args.before / "matched")
        after, other = _matched(args.after / "matched")
        if shape != other:
            raise ValueError("Mismatched numbers of inventories")
        tables["matched_comparison.csv"] = compare(before, after, shape, matched=True)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        with (args.output / name).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def interval(hits, *, seed=42, draws=8192):
    """Estimate an attainment probability or paired contrast by cluster bootstrap.

    Parameters
    ----------
    hits : array-like
        Inventory × parameter set × conditional replicate. Supply complete
        binary indicators or signed differences of aligned pairs of indicators.
        A single parameter set is treated as fixed.
    seed : int, optional
        Nonnegative bootstrap seed independent of the simulation state.
    draws : int, optional
        Number of bootstrap means for the percentile limits.

    Returns
    -------
    dict
        Estimate, exact standard deviation of the empirical bootstrap means
        (mcse), approximate percentile limits (lower_95, upper_95) and status.
        Unavailable precision fields are None. See the East Fork Monte Carlo
        notes for assumptions and small-sample limitations.
    """
    grid = np.asarray(hits)
    if grid.ndim != 3 or not all(grid.shape):
        raise ValueError("Provide a nonempty inventory × parameter set × replicate grid")
    if (np.ma.is_masked(hits) or grid.dtype.kind not in "biuf"
            or not np.isin(grid, (-1, 0, 1)).all()):
        raise ValueError("Expected complete binary indicators or signed paired differences")
    for name, value, minimum in (("seed", seed, 0), ("draws", draws, 2)):
        if (isinstance(value, bool) or not isinstance(value, (int, np.integer))
                or value < minimum):
            raise ValueError(f"{name} must be an integer of at least {minimum}")

    n, m, r = grid.shape
    counts = grid.sum(axis=2, dtype=np.int64)
    size = n * m * r
    result = dict(estimate=int(counts.sum()) / size, mcse=None,
                  lower_95=None, upper_95=None, status="single_inventory")
    if n == 1:
        return result
    if counts.max() == counts.min():
        result["status"] = "constant_cells"
        return result

    # Exact variance under independent empirical draws of rows and columns.
    # Each double-centered interaction has zero conditional mean along either
    # axis, so only identical row/column draw pairs contribute its covariance.
    centered = counts / r - result["estimate"]
    row = centered.mean(axis=1, keepdims=True)
    col = centered.mean(axis=0, keepdims=True)
    interaction = centered - row - col
    result["mcse"] = sqrt(np.mean(row**2) / n + np.mean(col**2) / m
                          + np.mean(interaction**2) / (n * m))
    if n < 5 or 1 < m < 5:
        result["status"] = "few_levels"
        return result

    # Multiplicities reproduce every chosen inventory across the same sampled
    # parameter sets. Each cell keeps its full block of conditional replicates.
    rng = np.random.default_rng(seed)
    means = np.empty(draws)
    for start in range(0, draws, 256):
        batch = means[start:start + 256]
        rows = rng.multinomial(n, np.full(n, 1 / n), size=len(batch))
        cols = rng.multinomial(m, np.full(m, 1 / m), size=len(batch))
        batch[:] = ((rows @ counts) * cols).sum(axis=1) / size
    lo, hi = np.percentile(means, [2.5, 97.5])
    if lo == hi:
        result["status"] = "unresolved_limits"
        return result
    result.update(lower_95=float(lo), upper_95=float(hi),
                  status="fixed_parameter" if m == 1 else "crossed")
    return result


def _read_review(path):
    """Read a recorded design or manifest.

    Parameters
    ----------
    path : pathlib.Path
        UTF-8 JSON file.

    Returns
    -------
    dict
        Saved settings.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def _reference(source):
    """Accept complete decision reviews, including the historical statewide review.

    Parameters
    ----------
    source : pathlib.Path
        Original saved decision study.

    Returns
    -------
    tuple
        Manifest, design and validated annual records.
    """
    verify(source)
    meta = _read_review(source / "manifest.json")
    if "summary_of" in meta:
        raise ValueError("Use a complete decision review with saved inventories, not a compact summary")
    design = Design(**{"payment_schedule": STATEWIDE, **meta["design"]})
    data = pd.read_csv(source / "evaluations.csv", dtype=dict.fromkeys(SEEDS, str), float_precision="round_trip")
    _check_grid(data)
    sizes = [meta["blocks"], design.inventories, design.landscapes, design.parameters, design.replicates]
    if list(data[CELL].nunique()) != sizes or meta["all_strategies"] != (data.rule.nunique() > 1):
        raise ValueError("Saved Fivemile design disagrees with the evaluation grid")
    return meta, design, data


def _cohort(source, spec, block, reference):
    """Recover the same candidates, queues and prior-use masks once per independent block.

    Parameters
    ----------
    source : pathlib.Path
        Saved block directory.
    spec : Design
        Independently seeded decision design for this block.
    block : int
        One-based independent repeat.
    reference : pandas.DataFrame
        Annual results for the original selections.

    Returns
    -------
    tuple
        Candidate units, verified field orders, bookings and program names.
    """
    saved = _read_review(source / "design.json")
    if (saved["block"] != block or Design(**{"payment_schedule": STATEWIDE, **saved["design"]}) != spec
            or saved["landscape_seeds"] != spec.landscape_seeds
            or saved["public_limit_usd"] != spec.public_budget_usd):
        raise ValueError("Wrong saved design or physical seed for this block")
    land = pd.read_csv(source / "fields.csv", float_precision="round_trip")
    pricing = resolve_pricing(spec.payment_schedule, spec.nutrient_scenario)
    fields, _ = candidate_table(land, pricing, public_budget_usd=spec.public_budget_usd)
    if saved.get("selector") != SELECTION:
        raise ValueError("Re-enrollment requires a new BMPStrategy decision review. "
                         "Use the historical review checker for earlier results.")
    names = saved["strategies"]
    _, details, order, _ = generate_plans(source / "inputs", spec, fields, pricing, include=names, publish=False)
    order["block"] = block
    recorded = pd.read_csv(source / "orders.csv.gz", dtype=str, keep_default_na=False)
    if not order.astype(str).equals(recorded):
        raise ValueError("Reconstructed orders or eligibility differ from the saved review")
    expected = details.assign(block=block).set_index(PLAN).sort_index()
    actual = pd.read_csv(source / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                         float_precision="round_trip")
    cols = ["ordered_pids", "count", "public_usd", "stop_reason"]
    if not expected[cols].equals(actual.set_index(PLAN).sort_index()[cols]):
        raise ValueError("Saved enrollment disagrees with the original offers, eligibility or prices")
    bookings = read_bookings(source, actual, pricing)
    ids = reference.set_index(PLAN)
    if (set(ids.index) != bookings.keys() or len(names) != len(reference[OPTION].drop_duplicates())
            or reference.landscape_seed.nunique() != spec.landscapes
            or set(reference.landscape_seed) != set(map(str, spec.landscape_seeds))):
        raise ValueError("Saved physical or landscape grid differs from the annual studies")
    return land, order, bookings, names


def _bind(data, ledger, label):
    """Match actual booked inventory hashes before comparing draws across prices.

    Parameters
    ----------
    data : pandas.DataFrame
        Complete evaluations for one or more strategies.
    ledger : pandas.DataFrame
        Bookings for the corresponding funding case.
    label : str
        Run that produced the annual records.

    Returns
    -------
    pandas.DataFrame
        Native results identified by physical treatment and evaluation source.
    """
    joined = data.merge(ledger[[*BOOKING_KEY, "inventory_sha256", "booked_usd", "crop_ha"]],
                        on=PLAN, how="left", validate="many_to_one", suffixes=("", "_booked"))
    if (not joined.inventory_sha256.eq(joined.inventory_sha256_booked).all()
            or not joined.public_usd.eq(joined.booked_usd).all()
            or not np.allclose(joined.crop_ha, joined.crop_ha_booked, rtol=1e-9, atol=1e-9)):
        raise ValueError("Annual results differ from the booked inventory hash, area or payment")
    return data.assign(physical_sha256=joined.physical_sha256.to_numpy(), evaluation_source=label)


def verify_costs(folder):
    """Check saved comparison tables and all retained study artifacts.

    Parameters
    ----------
    folder : pathlib.Path
        Completed comparison directory.

    Returns
    -------
    tuple or None
        Verified accounts and annual observations for a 24-program price review.
        Earlier review formats only check the recorded artifacts.
    """
    folder = Path(folder)
    meta = _read_review(folder / "manifest.json")
    required = ["accounting.csv", "summary.csv", "annual.csv.gz", "offers.csv.gz"]
    if not meta["plans_only"]:
        required.append("reductions.csv")
    budget = Design(**meta["design"]).public_budget_usd
    if meta["cost_format"] == 3:
        cases = program_cases(budget)
        if (not meta["all_strategies"] or meta.get("experiment") != "all_programs"
                or meta.get("reference_case") != DEFAULT_SCHEDULE):
            raise ValueError("Expected all 24 programs under the county reference")
        required.extend(["programs.csv", "price_screen.csv.gz", "crossings.csv"])
        if not meta["plans_only"]:
            required.append("program_blocks.csv")
    elif meta["cost_format"] == 2:
        required.extend(["price_screen.csv.gz", "crossings.csv"])
        if not meta["plans_only"]:
            required.extend(["tp_block_contrasts.csv", "tp_contrasts.csv"])
        cases = nutrient_cases(budget)
        if meta["all_strategies"] or meta.get("experiment") != "nutrient_prices":
            raise ValueError("Expected six uniform programs for the nutrient price comparison")
    elif meta["cost_format"] == 1:
        cases = price_cases(budget)
    else:
        raise ValueError("Unknown cost comparison format")
    if meta["cases"] != cases:
        raise ValueError("Unexpected cost comparison format or price settings")
    verify_review(folder, required)
    if meta["cost_format"] == 3:
        return verify_programs(folder, meta)


def verify_cohort(source):
    """Match each archived BMPStrategy decision cohort to its own draws and field payments.

    Parameters
    ----------
    source : pathlib.Path
        Complete saved decision review, including its plans and retained physical inputs.
    """
    meta, design, annual = _reference(source)
    for block in range(1, meta["blocks"] + 1):
        spec = saved_block_design(design, block, meta)
        rows = annual[annual.block == block]
        _, _, original, _ = _cohort(source / f"block_{block}", spec, block, rows)
        settings = dict(pricing=resolve_pricing(spec.payment_schedule, spec.nutrient_scenario),
                        budget_usd=spec.public_budget_usd, gross_factor=1.)
        plans = account(original, original, "source", settings, "reenroll", spec.area_limit_acres)
        _bind(rows, plans, "source")


def _tables(root):
    """Verify the small companion archive and infer its retained grid.

    Parameters
    ----------
    root : pathlib.Path
        Extracted tables archive with checksums, rates and review files.

    Returns
    -------
    tuple
        Observable design metadata, accounts and distinct annual records.
    """
    checks = root / "SHA256SUMS.txt"
    required = {"rates.json", "review/accounting.csv", "review/annual.csv.gz",
                "review/programs.csv", "review/program_blocks.csv"}
    seen = set()
    for line in checks.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        path = root / name
        if (not name or name in seen or not path.resolve().is_relative_to(root)
                or not path.is_file() or _digest(path) != digest):
            raise ValueError(f"Invalid file or checksum in the program tables archive for {name}")
        seen.add(name)
    if not required.issubset(seen):
        raise ValueError("Incomplete checksums for program tables and rates")
    folder = root / "review"
    ledger, annual = read_program_tables(folder)
    matched = ledger.limit.eq("matched")
    if (annual.empty or not ledger.budget_usd.isna().equals(matched)
            or not ledger.area_limit_acres.isna().equals(~matched)):
        raise ValueError("Expected annual outcomes and distinct funding and area limits")
    blocks, inventories, landscapes, parameters, replicates = map(int, annual[CELL].nunique())
    design = Design(inventories=inventories, landscapes=landscapes, parameters=parameters, replicates=replicates,
                    public_budget_usd=float(ledger.budget_usd.dropna().unique().item()),
                    area_limit_acres=float(ledger.area_limit_acres.dropna().unique().item()))
    cases = program_cases(design.public_budget_usd)
    if json.loads((root / "rates.json").read_text(encoding="utf-8")) != cases:
        raise ValueError("Unexpected program prices or public limit")
    check_program_tables(folder, ledger, annual, design, blocks, cases)
    # Only the observed draw identities survive in this export. Never report
    # the Design constructor's default seed as the original root.
    meta = dict(blocks=blocks, design=dict(asdict(design), seed=None), cases=cases, source_seed_policy=None,
                source_kind="tables", source_sha256=_digest(checks))
    return meta, ledger, annual


def load_programs(source):
    """Verify a completed 24-program comparison before using its independent blocks.

    Parameters
    ----------
    source : pathlib.Path
        Full review folder or the root of the extracted tables archive.

    Returns
    -------
    tuple
        Run metadata, plan accounts and distinct annual observations. The root
        seed and its generation policy are unknown for the tables archive.
    """
    root = Path(source).resolve()
    if not (root / "manifest.json").is_file() and (root / "review/manifest.json").is_file():
        root = root / "review"
    manifest = root / "manifest.json"
    if manifest.is_file():
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        if (meta.get("cost_format") != 3 or meta.get("experiment") != "all_programs"
                or meta.get("plans_only") is not False):
            raise ValueError("Use a completed --all-programs comparison with annual results")
        ledger, annual = verify_costs(root)
        meta.update(source_kind="review", source_sha256=_digest(manifest))
    elif (root / "SHA256SUMS.txt").is_file():
        meta, ledger, annual = _tables(root)
    else:
        raise ValueError("Supply the full program review or the root of its extracted tables archive")

    # The per-price checks validate the rows matched to each plan. Also
    # reject stray observations which would inflate the reported workload.
    design = meta["design"]
    distinct = ledger.loc[ledger.experiment.eq("reenroll"), BOOKING_KEY].drop_duplicates()
    per_plan = design["landscapes"] * design["parameters"] * design["replicates"] * len(CASES) * len(TARGETS)
    if len(annual) != len(distinct) * per_plan:
        raise ValueError("Unexpected number of annual results for distinct physical plans")
    return meta, ledger, annual


def verify_precision(folder):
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


def analyze_precision(output, source, *, targets=None, maximum=None):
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
    contrasts, contributions, rankings = cost_metrics_compare(frames, schedules, targets)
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
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify_precision(stage)
        stage.rename(output)


def verify_summary(folder):
    """Check the saved report, selected schedules and accounting identities.

    Parameters
    ----------
    folder : pathlib.Path
        Completed cost-effectiveness report.
    """
    folder = Path(folder)
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    verify_review(folder, OUTPUTS if meta["cost_report_format"] == 1 else OUTPUTS[:-2])
    rates = json.loads((folder / "schedules.json").read_text(encoding="utf-8"))
    design = meta["design"]
    if meta["cost_report_format"] not in (1, 2) or rates != program_cases(design["public_budget_usd"]):
        raise ValueError("Unexpected cost report format or program rates")
    accounts = pd.read_csv(folder / "plan_accounts.csv", float_precision="round_trip", dtype={"ordered_pids": str})
    check_accounts(accounts, design, rates)
    scores = pd.read_csv(folder / "validation.csv")
    if (scores.n.sum() != meta["holdout_records"]
            or meta["validation_status"] != ("scored" if len(scores) else "pending")):
        raise ValueError("Inconsistent count of external cost observations")


def summarize_costs(output, source, *, holdout=None):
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
        manifest = dict(cost_report_format=2, design=design, blocks=meta["blocks"],
                        source_kind=meta["source_kind"], source_sha256=meta["source_sha256"],
                        source_seed_policy=meta["source_seed_policy"],
                        retained_annual_evaluations=len(annual) // len(TARGETS),
                        holdout_sha256=_digest(Path(holdout)) if holdout is not None else None,
                        holdout_records=len(evidence), validation_status="scored" if len(evidence) else "pending",
                        price_year=2025, outcome="annual kg avoided at crop source",
                        cost_basis="mean re-enrolled public payment or gross resource benchmark per mean kg",
                        uncertainty="paired independent block means and first-order ratio MCSE",
                        inputs=check_inputs(), results=_files(stage),
                        packages={p: version(p) for p in ("numpy", "pandas")},
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("*.py"))})
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        verify_summary(stage)
        stage.rename(output)


def main():
    """Check archived costs or compare paired historical exports."""

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    add_cost_commands(commands)
    revisions = commands.add_parser("revisions", help="compare detailed exports from two revisions")
    revisions.add_argument("before", type=Path)
    revisions.add_argument("after", type=Path)
    revisions.add_argument("output", type=Path)
    revisions.add_argument("--only", choices=("matched", "studies"))
    revisions.set_defaults(action=compare_revisions)
    args = parser.parse_args()
    args.action(args)


if __name__ == "__main__":
    main()
