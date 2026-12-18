"""Pool aligned programs within independent blocks and quantify paired uncertainty."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict, deque
from itertools import combinations, product
from math import fsum, isclose, prod
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.analysis import streaming_summary
from basin_bmp_sim.analysis.decision_support import decision_summary
from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.config.experiments import parse_experiment
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.enrollment import Design, saved_block_design
from examples.east_fork.tools.rates import (
    DEFAULT_BUDGET_USD,
    STATEWIDE,
    resolve_pricing,
)
from examples.east_fork.tools.records import (
    CASES,
    CELL,
    CODES,
    LIMITS,
    OPTION,
    PROGRAMS,
    RULES,
    TARGETS,
    _close,
    _describe,
    scientific_draws,
)
from examples.east_fork.tools.verify import _digest, _files, verify_review

PAIR = ["case", "pollutant", "rule", "limit", "left_cps", "right_cps"]

TABLES = ("precision.csv", "block_pairs.csv", "response_pairs.csv")

CROSSED_COMPONENTS = (
    "between_inventories", "between_factor", "between_response", "factor_inventory_interaction",
    "factor_response_interaction", "response_inventory_interaction",
    "factor_response_inventory_interaction", "within_combination",
)

TOL = 1e-9  # kg/yr, consistent with the pilot's paired comparisons

REQUIRED = ("scores.csv", "pairs.csv", "variance.csv", "evaluations.csv", "index.html", "decisions.pdf")


def _averages(values, levels):
    """Retain paired effects, group sizes and the effect of omitting each group.

    Parameters
    ----------
    values : pandas.DataFrame
        Left minus right reduction and its adjacent change on a balanced grid.
    levels : list of str
        Identifiers defining a block or a shared response within a block.

    Returns
    -------
    pandas.DataFrame
        One row per group. The omission statistic is descriptive only.
    """
    grouped = values.groupby(level=levels)
    means = grouped.mean()
    means["n"] = grouped.size()
    if len(means) > 1:
        means["without_kg_yr"] = (means["mean"].sum() - means["mean"]) / (len(means) - 1)
    else:
        means["without_kg_yr"] = np.nan
    return means.reset_index()


def precision(data):
    """Track the change in each signed practice contrast between adjacent cases.

    Parameters
    ----------
    data : pandas.DataFrame
        Paired annual records with the original integer or text seed identities.

    Returns
    -------
    tuple of pandas.DataFrame
        Contrast summaries, independent block means and descriptive response
        profile means. Only complete independent blocks estimate numerical error.
    """
    _check_grid(data)
    summaries, repeats, profiles = [], [], []
    seeds = data[["block", "response_id", "response_seed", "bmp_fail_rate"]].drop_duplicates()
    for (pol, rule, limit), group in data.groupby(["pollutant", "rule", "limit"]):
        grid = group.pivot(index=CELL, columns=["cps", "case"], values="avoided_kg_yr")
        for left, right in combinations(sorted(group.cps.unique()), 2):
            gaps = (grid[left] - grid[right]).loc[:, list(CASES)]
            previous = None
            for case in CASES:
                label = dict(case=case, pollutant=pol, rule=rule, limit=limit,
                             left_cps=left, right_cps=right, previous=previous)
                gap = gaps[case]
                values = gap.to_frame("mean")
                reversals = np.nan
                if previous is None:
                    values["step_kg_yr"] = np.nan
                else:
                    before = gaps[previous]
                    # Subtract on the full paired grid before estimating error.
                    values["step_kg_yr"] = gap - before
                    reversals = int((((gap > TOL) & (before < -TOL)) |
                                     ((gap < -TOL) & (before > TOL))).sum())
                blocks = _averages(values, ["block"])
                responses = _averages(values, ["block", "response_id"])
                repeats.append(blocks.assign(**label))
                profiles.append(responses.assign(**label))
                error = decision_errors(values.dropna(axis=1, how="all"))
                summaries.append(dict(
                    **label, n=len(gap), blocks=len(blocks), response_profiles=len(responses),
                    mean=blocks["mean"].mean(), mcse_kg_yr=error["mean"],
                    min_block_kg_yr=blocks["mean"].min(), max_block_kg_yr=blocks["mean"].max(),
                    loo_min_kg_yr=blocks.without_kg_yr.min(), loo_max_kg_yr=blocks.without_kg_yr.max(),
                    step_kg_yr=blocks.step_kg_yr.mean(), step_mcse_kg_yr=error.get("step_kg_yr", np.nan),
                    step_reversals=reversals, step_reversal_rate=reversals / len(gap)))
                previous = case
    blocks = pd.concat(repeats, ignore_index=True)
    responses = pd.concat(profiles, ignore_index=True).merge(
        seeds, on=["block", "response_id"], validate="many_to_one")
    labels = PAIR + ["previous", "block"]
    stats = ["n", "mean", "step_kg_yr", "without_kg_yr"]
    profile = ["response_id", "response_seed", "bmp_fail_rate"]
    return pd.DataFrame(summaries), blocks[labels + stats], responses[labels + profile + stats]


def write_precision(folder, data, pairs):
    """Reconcile the independent block calculations with the paired report.

    Parameters
    ----------
    folder : pathlib.Path
        New review directory.
    data, pairs : pandas.DataFrame
        Complete annual records and the ordinary practice contrast summary.
    """
    tables = precision(data)
    actual, expected = [frame.set_index(PAIR, verify_integrity=True).sort_index() for frame in (tables[0], pairs)]
    names = ["n", "blocks", "mean", "mcse_kg_yr"]
    if (not actual.index.equals(expected.index) or not np.allclose(
            actual[names], expected[names], rtol=1e-10, atol=1e-7, equal_nan=True)):
        raise ValueError("Block means or standard errors disagree with the paired comparison")
    for name, table in zip(TABLES, tables):
        table.to_csv(folder / name, index=False)


def variance_shares(variance, blocks):
    """Average each contribution over independent blocks before forming shares.

    Parameters
    ----------
    variance : pandas.DataFrame
        Detailed per-block variance components in squared kg/yr.
    blocks : int
        Number of equally weighted complete independent grids.

    Returns
    -------
    pandas.DataFrame
        Mean component variances and shares, with undefined shares left blank.
    """
    keys = ["case", "rule", "limit", "cps", "pollutant"]
    crossed = set(variance.levels) != {1}
    names = CROSSED_COMPONENTS if crossed else (
        "between_inventories", "between_parameter_sets", "parameter_inventory_interaction", "within_combination")
    values = variance.pivot(index=keys + ["block"], columns="component", values="variance")
    if (set(values.columns) != set(names) or variance.levels.nunique() != 1 or variance.levels.min() < 1
            or set(variance.block) != set(range(1, blocks + 1)) or not np.isfinite(values).all().all()
            or values.lt(0).any().any() or not values.groupby(level=keys).size().eq(blocks).all()):
        raise ValueError("Expected complete variance components for each block")
    means = values.groupby(level=keys).mean()
    total = means.sum(axis=1)
    result = means.stack().rename("variance").reset_index()
    result["fraction"] = result.variance / result.groupby(keys).variance.transform("sum").replace(0, np.nan)
    if crossed:
        expected = means.between_inventories + means.factor_inventory_interaction
        actual = variance.rms_within_factor_inventory_sd.pow(2).groupby([variance[k] for k in keys]).mean()
        if not np.allclose(actual.reindex(expected.index), expected, atol=1e-7, rtol=1e-10):
            raise ValueError("Inconsistent within-map plan spread")
        spread = expected.where(total > 0).pow(.5).rename("rms_within_factor_inventory_sd")
        result = result.join(spread, on=keys)
    return result


def check_tables(folder):
    """Check the signed practice contrasts, aligned case changes and their precision.

    Parameters
    ----------
    folder : pathlib.Path
        Directory of newly written scores, pairs and optional precision tables.
    """
    scores, pairs = (pd.read_csv(folder / f"{name}.csv") for name in ("scores", "pairs"))
    groups = ["case", "pollutant", "rule", "limit"]
    means = scores.set_index(groups + ["cps"], verify_integrity=True)["mean"]
    actual = pairs.set_index(PAIR, verify_integrity=True)
    required = pd.MultiIndex.from_product([CASES, ["TN", "TP", "TSS"], ["uniform"], ["matched", "budget"],
                                            [329, 340, 590]])
    if (not required.isin(means.index).all() or len(pairs) != sum(n * (n - 1) // 2 for n in scores.groupby(groups).size())
            or not scores.groupby(groups).choice.any().all()
            or not np.isfinite(scores[["mean", "crop_ha", "public_usd", "regret_kg_yr", "p95_regret_kg_yr"]]).all().all()
            or not scores.change_rate.between(0, 1).all() or not scores.best.between(0, 1).all()
            or not pairs.win.between(0, 1).all() or not pairs.strict_reversals.between(0, pairs.n).all()
            or (pairs.p05 > pairs.p95).any() or not np.isfinite(pairs[["mean", "p05", "p95"]]).all().all()
            or pairs.n.nunique() != 1 or not scores.n.eq(pairs.n.iloc[0]).all() or pairs.blocks.nunique() != 1
            or not (pairs.n >= pairs.blocks).all() or (pairs.blocks < 1).any()
            or not np.isfinite(pairs.mcse_kg_yr[pairs.blocks > 1]).all() or pairs.stable_sign[pairs.blocks > 1].isna().any()):
        raise ValueError("Incomplete or invalid paired results")
    left, right = (means.reindex(pd.MultiIndex.from_frame(pairs[groups + [key]])).to_numpy()
                   for key in ("left_cps", "right_cps"))
    if not np.allclose(pairs["mean"], left - right, atol=1e-7, rtol=1e-10):
        raise ValueError("Paired differences disagree with practice scores")
    path = folder / TABLES[0]
    if not path.is_file():
        return
    steps = pd.read_csv(path).set_index(PAIR, verify_integrity=True).reindex(actual.index)
    previous = dict(zip(CASES, ["", *CASES[:-1]]))
    values = actual["mean"].unstack("case")[list(CASES)]
    expected = values.diff(axis=1).stack().reorder_levels(PAIR).reindex(actual.index)
    if (not steps.previous.fillna("").eq(actual.index.get_level_values("case").map(previous)).all()
            or not np.allclose(steps["mean"], actual["mean"], atol=1e-7, rtol=1e-10)
            or not np.allclose(steps.step_kg_yr, expected, atol=1e-7, rtol=1e-10, equal_nan=True)
            or not steps.blocks.eq(actual.blocks).all() or not steps.n.eq(actual.n).all()
            or not steps.response_profiles.between(steps.blocks, steps.n).all()
            or (steps.response_profiles % steps.blocks).any() or (steps.n % steps.response_profiles).any()
            or (steps.loo_min_kg_yr > steps.loo_max_kg_yr).any()):
        raise ValueError("Invalid paired changes or precision")
    for key in ("mcse_kg_yr", "step_mcse_kg_yr", "loo_min_kg_yr", "loo_max_kg_yr"):
        needed = steps.blocks.gt(1)
        if key == "step_mcse_kg_yr":
            needed &= expected.notna()
        if (not np.isfinite(steps.loc[needed, key]).all() or not steps.loc[~needed, key].isna().all()
                or ("mcse" in key and steps[key].lt(0).any())):
            raise ValueError(f"Invalid precision in {key}")


def _check_grid(data):
    """Check draw identities, booked physical plans and matched annual baselines.

    Parameters
    ----------
    data : pandas.DataFrame
        Complete retained evaluations across cases, plans, maps and replicates.
    """
    small = set(product(["uniform"], LIMITS, CODES))
    options = set(data[OPTION].drop_duplicates().itertuples(index=False, name=None))
    if options not in (small, set(PROGRAMS)) or set(data.case) != set(CASES) or set(data.pollutant) != set(TARGETS):
        raise ValueError("Incomplete decision cases, strategies or pollutants")
    counts = data[CELL].nunique()
    key = [*CELL, *OPTION, "case", "pollutant"]
    if (data.isna().any().any() or any(data[k].dtype.kind not in "iu" for k in CELL)
            or not data[CELL].min().eq(1).all() or not data[CELL].max().eq(counts).all()
            or len(data) != prod(counts) * len(options) * len(TARGETS) * len(CASES)
            or data.duplicated(key).any()
            or not data.parameter_set_id.eq((data.landscape_id - 1) * counts.response_id + data.response_id).all()):
        raise ValueError("Expected a complete balanced decision grid")
    for keys, seed, extra in ((["block", "landscape_id"], "landscape_seed", []),
                               (["block", "response_id"], "response_seed", ["bmp_fail_rate"]),
                               (CELL, "evaluation_seed", [])):
        # Keep seeds exact even above 2**53. Reject rounded floats and repeated
        # streams masquerading as independent levels or blocks.
        draws = data[[*keys, seed, *extra]].drop_duplicates()
        if (draws.duplicated(keys).any() or draws[seed].duplicated().any()
                or any(not str(v).isdecimal() or not 0 <= int(v) < 2**64 for v in draws[seed])):
            raise ValueError(f"Unpaired or repeated {seed}")
    plans = data[["block", "inventory", *OPTION, "inventory_sha256", "public_usd", "crop_ha"]].drop_duplicates()
    matched = plans[plans.limit == "matched"]
    if (plans.duplicated(["block", "inventory", *OPTION]).any()
            or matched.groupby(["block", "inventory", "rule"]).crop_ha.nunique().gt(1).any()):
        raise ValueError("Physical plan, area or price changed within the decision grid")
    # Spatial sharing can change total load. Pathway splits and treatment cannot.
    shared = data.case.isin(("clustered", "susceptible"))
    baseline = data.groupby(["block", "landscape_id", "pollutant", shared]).baseline_kg_yr
    values = data[["public_usd", "crop_ha", "bmp_fail_rate", "baseline_kg_yr", "scenario_kg_yr", "avoided_kg_yr"]]
    if (not np.isfinite(values).all().all() or not data.bmp_fail_rate.between(0, 1).all()
            or (baseline.max() - baseline.min()).gt(1e-7).any()
            or not np.allclose(data.baseline_kg_yr - data.scenario_kg_yr, data.avoided_kg_yr, atol=1e-7, rtol=1e-10)):
        raise ValueError("Unpaired baseline or invalid annual decision result")


def decision_errors(values):
    """Send matched decision metrics to the framework for replication analysis.

    Parameters
    ----------
    values : pandas.DataFrame
        Verified CELL grid of signed effects in kg/yr and Boolean indicators.
        Differences are formed before aggregation to keep the pairing.

    Returns
    -------
    pandas.Series
        Monte Carlo standard error by metric, undefined for a single block.
    """
    schema = [dict(name=key, unit="1" if values[key].dtype.kind == "b" else "kg/yr",
                   spatial_support="crop source", location_ids=["Fivemile"], temporal_support="annual")
              for key in values]
    # Regret, rank changes and differences across cases require the aligned
    # records. Supply the same counts and parameter groups as the annual runs.
    groups = []
    for _, block in values.groupby(level="block"):
        sets = block.groupby(level=["landscape_id", "response_id"])
        means, counts = sets.mean(), sets.size().tolist()
        sizes = {str(i): {"n_evaluations": n} for i, n in enumerate(counts, 1)}
        metrics = {}
        for key, average in block.mean().items():
            by_set = {str(i): dict(n=n, mean=m) for i, (n, m) in enumerate(zip(counts, means[key]), 1)}
            cell = dict(pooled=dict(n=len(block), mean=average), by_parameter_set=by_set)
            metrics[key] = {"Fivemile": {"scenario": cell}}
        groups.append({"decision": dict(n_evaluations=len(block),
                                        n_inventories=block.index.get_level_values("inventory").nunique(),
                                        metrics_schema=schema, metrics=metrics, decisions_by_parameter_set=sizes)})
    report = summarize_replications(groups, comparisons=[])
    return pd.Series({row["metric"]: row["mcse"] for row in report["estimates"]}, dtype=float)


def _pair(delta, original):
    """Compare matched differences against the same draws under the reference.

    Parameters
    ----------
    delta, original : pandas.Series
        Left minus right avoided mass in the case and stochastic reference.

    Returns
    -------
    dict
        Contrast summary with standard errors based on independent block means.
    """
    reverse = ((delta > TOL) & (original < -TOL)) | ((delta < -TOL) & (original > TOL))
    means = delta.groupby(level="block").mean()
    errors = decision_errors(pd.DataFrame(dict(delta=delta, reverse=reverse)))
    same = (means > TOL).all() or (means < -TOL).all()
    return dict(**_describe(delta), win=(delta > TOL).mean(), tie=(delta.abs() <= TOL).mean(),
                strict_reversals=int(reverse.sum()), reversal_rate=reverse.mean(), reversal_mcse=errors.reverse,
                blocks=len(means), precision_available=len(means) > 1, mcse_kg_yr=errors.delta,
                stable_sign=bool(same) if len(means) > 1 else None)


def stability(data):
    """Compare practices within each pollutant, enrollment rule and program limit.

    Parameters
    ----------
    data : pandas.DataFrame
        Annual evaluation records with one-based independent block IDs. An
        equally weighted draw is one block, plan, map, response and replicate.

    Returns
    -------
    tuple of pandas.DataFrame
        Practice scores and lower-code minus higher-code paired contrasts.
        Regret measures the gap to the best practice in each realized draw.
        Reference loss instead measures the mean penalty of keeping the
        reference's single best-by-mean practice, with ties left unresolved.
    """
    _check_grid(data)
    scores, pairs = [], []
    groups = ["pollutant", "rule", "limit"]
    for (pol, rule, limit), group in data.groupby(groups):
        grid = group.pivot(index=CELL, columns=["case", "cps"], values="avoided_kg_yr")
        plans = group.groupby("cps")[["crop_ha", "public_usd"]].mean()
        reference = grid["stochastic"]
        ref_top = reference.rsub(reference.max(axis=1), axis=0).le(TOL)
        ref_choice = reference.mean().max() - reference.mean() <= TOL
        for case in CASES:
            label = dict(case=case, pollutant=pol, rule=rule, limit=limit)
            values = grid[case]
            gap = values.rsub(values.max(axis=1), axis=0)
            top = gap.le(TOL)
            unique = top.sum(axis=1) == 1
            changed = unique & ref_top.sum(axis=1).eq(1) & top.ne(ref_top).any(axis=1)
            mean_gap = values.mean().max() - values.mean()
            loss = mean_gap[ref_choice].item() if ref_choice.sum() == 1 else np.nan
            for code in values:
                v = values[code]
                hits = v >= TARGETS[pol]
                best = top[code] & unique
                errors = decision_errors(pd.DataFrame(dict(reduction=v, hit=hits, best=best, regret=gap[code])))
                scores.append(dict(**label, cps=code, blocks=v.index.get_level_values("block").nunique(),
                                   **_describe(v), **plans.loc[code].to_dict(),
                                   increase=(v < 0).mean(), attainment=hits.mean(), mcse_kg_yr=errors.reduction,
                                   attainment_mcse=errors.hit, best_mcse=errors.best, regret_mcse_kg_yr=errors.regret,
                                   best=best.mean(), tied_best=(top[code] & ~unique).mean(),
                                   regret_kg_yr=gap[code].mean(), p95_regret_kg_yr=gap[code].quantile(.95),
                                   choice=mean_gap[code] <= TOL, reference_choice=ref_choice[code],
                                   change_rate=changed.mean(), reference_loss_kg_yr=loss))
            for left, right in combinations(sorted(values), 2):
                delta = values[left] - values[right]
                original = reference[left] - reference[right]
                pairs.append(dict(**label, left_cps=left, right_cps=right, **_pair(delta, original)))
    return pd.DataFrame(scores), pd.DataFrame(pairs)


def enrollment_comparisons(data):
    """Contrast enrollment rules within a limit and prior use against the public cap.

    Parameters
    ----------
    data : pandas.DataFrame
        Evaluation grid accepted by the practice stability comparison.

    Returns
    -------
    pandas.DataFrame
        Signed left minus right kg/yr contrasts and precision. The six-strategy
        check offers no enrollment contrasts and returns only column headers.
    """
    _check_grid(data)
    rows = []
    for (pol, code), group in data.groupby(["pollutant", "cps"]):
        grid = group.pivot(index=CELL, columns=["case", "rule", "limit"], values="avoided_kg_yr")
        reference = grid["stochastic"]
        limits = [*LIMITS, "prior"] if code in (329, 340) else LIMITS
        comparisons = [("enrollment", (b, limit), (a, limit))
                       for limit in limits for a, b in combinations(RULES, 2)]
        if "prior" in limits:
            comparisons.extend(("prior_use", (rule, "prior"), (rule, "budget")) for rule in RULES)
        for kind, left, right in comparisons:
            if left not in reference:
                continue
            original = reference[left] - reference[right]
            for case in CASES:
                delta = grid[(case, *left)] - grid[(case, *right)]
                rows.append(dict(case=case, pollutant=pol, cps=code, comparison=kind,
                                 left_rule=left[0], left_limit=left[1], right_rule=right[0], right_limit=right[1],
                                 **_pair(delta, original)))
    return pd.DataFrame(rows, columns=[
        "case", "pollutant", "cps", "comparison", "left_rule", "left_limit", "right_rule", "right_limit",
        "n", "mean", "p05", "p50", "p95", "win", "tie", "strict_reversals", "reversal_rate", "reversal_mcse",
        "blocks", "precision_available", "mcse_kg_yr", "stable_sign"])


def decision_rows(case, block, strategy, data):
    """Read outlet reductions once for ranking and cost analysis on identical axes.

    Parameters
    ----------
    case, strategy : str
        Scientific assumption and named enrollment option.
    block : int
        Independent replication number.
    data : RetainedStreamResults
        Verified detailed annual run.

    Yields
    ------
    dict
        One record per pollutant and evaluation, with exact seed identities.
    """
    rule, limit, code = strategy.split("_")
    spec = data.configuration["experiment"]
    maps = spec["parameter_draws"]["landscape_seed"]["values"]
    draws = scientific_draws(data, maps, spec["parameter_sets"] // len(maps))
    areas = {rid: fsum(p["design"]["cost_quantity_ha"] for p in inv["placements"])
             for rid, inv in data.inventories.items()}
    digests = {}
    for record in data.records:
        rid = record["realization_id"]
        digest, cost = record["inventory_sha256"], record["total_cost_usd"]
        if cost != data.inventories[rid]["total_cost_usd"] or digest != digests.setdefault(rid, digest):
            raise ValueError("Annual result does not belong to its booking")
        key = record["parameter_set_id"]
        common = dict(block=block, rule=rule, limit=limit, cps=int(code), inventory=rid,
                      case=case, parameter_set_id=key, replicate_id=record["replicate_id"],
                      **draws[key], evaluation_seed=str(record["evaluation_seed"]),
                      inventory_seed=str(record["inventory_seed"]), inventory_sha256=digest,
                      public_usd=cost, crop_ha=areas[rid], run_manifest_sha256=data.manifest_sha256)
        for pol in TARGETS:
            pair = record["values"][pol + "_export"]["1"]
            yield dict(**common, pollutant=pol, baseline_kg_yr=pair["baseline"],
                       scenario_kg_yr=pair["scenario"], avoided_kg_yr=-pair["change"])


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
    if "_matched_" in name:
        for rid, inventory in data.inventories.items():
            ordered = tuple(p["pid"] for p in inventory["placements"])
            if checks.setdefault(("matched", block, name.split("_")[0], rid), ordered) != ordered:
                raise ValueError("Matched plans must use the same field order")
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
                   levels=variance["levels"], response_sets=variance["response_sets"],
                   rms_within_factor_inventory_sd=variance["rms_within_factor_inventory_sd"],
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


def compare_programs(output, budget, enrollment=None, *, budget_usd=DEFAULT_BUDGET_USD, cases=CASES, on_run=None, ranks=False):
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
    ranks : bool, optional
        Compare the full four-case grid across practices and enrollment rules.

    Returns
    -------
    tuple
        Block metrics and independent replication estimates as data frames.
    """
    if output.exists():
        raise FileExistsError(output)
    if not cases or len(set(cases)) != len(cases) or not set(cases).issubset(CASES):
        raise ValueError("Expected distinct East Fork scientific cases")
    if ranks and (enrollment is None or set(cases) != set(CASES)):
        raise ValueError("Rankings require the four paired budget and enrollment cases")
    checks, rows, estimates, reports = {}, [], [], {}
    annual = []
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
                if ranks:
                    for study in studies:
                        annual.extend(decision_rows(case, seeds["index"], name, study))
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
        if ranks:

            data = pd.DataFrame(annual)
            if any((metrics.loc[metrics.pollutant == pol, "target_kg_yr"] != target).any()
                   for pol, target in TARGETS.items()):
                raise ValueError("Ranking targets differ from prepared decision studies")
            base = ["case", "block", "pollutant", "levels", "response_sets", "rms_within_factor_inventory_sd",
                    "population_variance"]
            work = metrics.copy()
            work[["rule", "limit", "cps"]] = work.strategy.str.split("_", expand=True)
            work["cps"] = work.cps.astype(int)

            components = CROSSED_COMPONENTS
            variance = work.melt(id_vars=[*base, "rule", "limit", "cps"], value_vars=components,
                                 var_name="component", value_name="variance")
            variance["fraction"] = variance.variance / variance.pop("population_variance").replace(0, float("nan"))
            _summarize(stage, [(data, variance)], all_strategies=data.rule.nunique() > 1)
        metrics.to_csv(stage / "block_metrics.csv", index=False)
        paired.to_csv(stage / "estimates.csv", index=False)
        for case, report in reports.items():
            (stage / f"{case}.json").write_text(json.dumps(report, allow_nan=False) + "\n", encoding="utf-8")
        stage.rename(output)
    return metrics, paired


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


def _summarize(stage, results, *, all_strategies):
    """Publish paired practice scores, contrasts and block-specific variance components.

    Parameters
    ----------
    stage : pathlib.Path
        Staging directory for the review.
    results : list of tuple
        Matched records and framework variance components for each repeat.
    all_strategies : bool
        Also compare alternative offer rules and prior-use exclusions.
    """
    data, variance = (pd.concat(parts, ignore_index=True) for parts in zip(*results))
    scores, pairs = stability(data)
    _check_contrasts(data)
    write_precision(stage, data, pairs)
    if all_strategies:
        enrollment_comparisons(data).to_csv(stage / "enrollment.csv", index=False)
    for name, table in (("evaluations", data), ("scores", scores), ("pairs", pairs), ("variance", variance)):
        table.to_csv(stage / f"{name}.csv", index=False)
    check_tables(stage)
    variance_shares(variance, data.block.nunique()).to_csv(stage / "variance_shares.csv", index=False)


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
    version = metadata.get("decision_format", 1)
    required = [*REQUIRED[:-2], "variance_shares.csv"] if version == 3 else list(REQUIRED)
    # Existing reviews retain their original manifest and can be reanalyzed.
    if version in (2, 3):
        required.extend(TABLES)
    elif "decision_format" in metadata:
        raise ValueError("Unknown decision review format")
    if metadata["all_strategies"]:
        required.append("enrollment.csv")
    if "summary_of" in metadata:
        if version not in (2, 3):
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
    manifest = dict(decision_format=3, **settings, results=_files(stage),
                    scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("*.py"))})
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    verify(stage)
    stage.rename(output)


def reanalyze(source, output):
    """Rebuild the decision tables from an intact saved review.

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
        _summarize(stage, [(data, variance)], all_strategies=saved["all_strategies"])
        settings = {k: saved[k] for k in ("inputs", "design", "blocks", "all_strategies", "reference_from_pilot")}
        if "seed_policy" in saved:
            settings["seed_policy"] = saved["seed_policy"]
        if "pricing" in saved:
            settings["pricing"] = saved["pricing"]
        _publish(stage, output, summary_of=_digest(path), **settings)


def main():
    """Read split native studies or verify and reanalyze an archived review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--budget", type=Path, help="completed budget studies grouped by case")
    mode.add_argument("--verify", action="store_true", help="check an archived review")
    mode.add_argument("--from-review", type=Path, help="rebuild tables from a verified archive")
    parser.add_argument("--enrollment", type=Path, help="completed studies split by block and inventory ID")
    parser.add_argument("--budget-usd", type=float)
    parser.add_argument("--cases", nargs="+", choices=CASES)
    args = parser.parse_args()
    if args.budget is not None:
        cap = DEFAULT_BUDGET_USD if args.budget_usd is None else args.budget_usd
        cases = args.cases or CASES
        compare_programs(args.output, args.budget, args.enrollment, budget_usd=cap, cases=cases,
            ranks=args.enrollment is not None and set(cases) == set(CASES))
    elif any(v is not None for v in (args.cases, args.enrollment, args.budget_usd)):
        parser.error("Only native studies accept enrollment, case or budget settings")
    elif args.verify:
        verify(args.output)
    else:
        reanalyze(args.from_review, args.output)


if __name__ == "__main__":
    main()
