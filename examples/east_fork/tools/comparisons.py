"""Compare paired East Fork exports and summarize annual target attainment."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from hashlib import sha256
from itertools import product
from math import isclose, sqrt
from pathlib import Path

import numpy as np

from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools.enrollment import BASE_SEED
from examples.east_fork.tools.records import (
    CODES,
    POLLUTANTS,
    STUDIES,
    footprint,
)

MATCHED = {"statistical": ("fixed", "variable", "mean_loads", "vary_loads_only"),
           "plet_rusle": ("fixed", "variable")}

AXES = ("inventory_id", "parameter_set_id", "replicate_id")

PHYSICAL = ("placements", "unique_area_ha", "placement_area_ha", "cost_usd")

RANKS = ("TN_reduction", "target_estimate", "joint_estimate")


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
        A single parameter set is treated as fixed. Both sampled axes must
        be independent and exchangeable. For shared landscape and response
        factors, use independent blocks instead of resampling crossed cells.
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


def attainment(results, *, inventory=None, tss=None):
    """Count joint targets on retained outcomes and on conditional means.

    Parameters
    ----------
    results : RetainedStreamResults
        One verified detailed strategy run with upper bounds on changes.
    inventory : int, optional
        Restrict the comparison to an original inventory ID, e.g. EF-2.
    tss : float, optional
        Also require this much sediment reduction at the same location.
        Keep the original joint nutrient count in a separate row.

    Returns
    -------
    list of dict
        Counts by endpoint. No independence assumption is made.
    """
    targets = results.configuration.get("targets", [])
    if not targets or any(t["quantity"] != "change" or t["operator"] != "<=" for t in targets):
        raise ValueError("Expected upper bounds on annual export changes")
    places = {t["location"] for t in targets}
    if len(places) != 1:
        raise ValueError("Select targets at one reporting location")
    location = places.pop()
    metrics = [t["metric"] for t in targets]
    limits = [t["threshold"] for t in targets]
    sizes = [len(metrics)]
    if tss is not None:
        if set(metrics) != {"TN_export", "TP_export"} or not np.isfinite(tss) or tss < 0:
            raise ValueError("Supply a nonnegative reduction alongside TN and TP only")
        metrics.append("TSS_export")
        limits.append(-tss)
        sizes.append(len(metrics))

    chosen = [r for r in results.records if inventory is None or r["realization_id"] == inventory]
    if not chosen:
        raise ValueError("No retained outcomes for that inventory")
    # The retained reader verifies the complete grid. Group by original IDs,
    # preserving any selected inventory IDs and the original repeat count.
    groups = defaultdict(list)
    for i, row in enumerate(chosen):
        groups[row["realization_id"], row["parameter_set_id"]].append(i)
    changes = np.array([[r["values"][m][location]["change"] for m in metrics] for r in chosen])
    if not np.isfinite(changes).all():
        raise ValueError("Expected finite changes")
    means = np.array([changes[ix].mean(axis=0) for ix in groups.values()])
    budget = results.summary["decisions"].get("budget_usd")
    if budget is not None:
        costs = np.array([r["total_cost_usd"] for r in chosen], dtype=float)
        if not np.isfinite(costs).all() or (costs < 0).any():
            raise ValueError("Affordability requires complete nonnegative costs")
        affordable = costs <= budget
        affordable_cells = np.array([affordable[ix[0]] for ix in groups.values()])

    counts = []
    for n in sizes:
        hits = (changes[:, :n] <= limits[:n]).all(axis=1)
        mean_hits = (means[:, :n] <= limits[:n]).all(axis=1)
        counts.append(dict(location=location, inventory_id=inventory if inventory is not None else "all",
                           targets=" + ".join(metrics[:n]), max_change_kg_yr=limits[:n],
                           evaluations=len(chosen), hits=int(hits.sum()),
                           conditional_means=len(means), mean_hits=int(mean_hits.sum()),
                           budget_usd=budget,
                           affordable_hits=int((hits & affordable).sum()) if budget is not None else None,
                           affordable_mean_hits=int((mean_hits & affordable_cells).sum())
                           if budget is not None else None))
    return counts


def _attainment(args):
    """Read one completed strategy without starting a new simulation.

    Parameters
    ----------
    args : argparse.Namespace
        Run directory and optional target filters.
    """
    results = load_retained_stream_results(args.run)
    print(json.dumps(attainment(results, inventory=args.inventory, tss=args.tss), indent=2))


def main():
    """Compare paired exports."""

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    revisions = commands.add_parser("revisions", help="compare detailed exports from two revisions")
    revisions.add_argument("before", type=Path)
    revisions.add_argument("after", type=Path)
    revisions.add_argument("output", type=Path)
    revisions.add_argument("--only", choices=("matched", "studies"))
    revisions.set_defaults(action=compare_revisions)
    targets = commands.add_parser("attainment", help="compare individual and conditional target counts")
    targets.add_argument("run", type=Path, help="retained runs/STRATEGY directory in one block")
    targets.add_argument("--inventory", type=int, help="one original inventory ID")
    targets.add_argument("--tss", type=float, help="also test a sediment reduction in kg/yr")
    targets.set_defaults(action=_attainment)
    args = parser.parse_args()
    args.action(args)


if __name__ == "__main__":
    main()
