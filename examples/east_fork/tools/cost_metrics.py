"""Compute signed cost ratios, workload, payment sensitivities and holdout errors."""

from __future__ import annotations

import csv
from dataclasses import replace
from functools import lru_cache
from itertools import combinations
from math import ceil, fsum, isfinite, prod
from pathlib import Path

import numpy as np
import pandas as pd

from basin_bmp_sim.analysis.attributed_response_grids import affordable_prefixes
from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from examples.east_fork.tools.decisions import TOL, _check_grid, decision_errors
from examples.east_fork.tools.enrollment import Design, candidate_table
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.rates import DEFAULT_SCHEDULE, resolve_pricing
from examples.east_fork.tools.records import (
    CASES,
    CELL,
    OPTION,
    PLAN,
    PROGRAMS,
    RULES,
    TARGETS,
    check_paired_outcomes,
)

PROGRAM = ["price_case", *OPTION]

BASES = ("public", "gross")

STRATA = ["holdout_unit", "cps", "price_year", "evidence", "cost_basis", "scope"]

INTERVAL = ["nominal_coverage", "lower_usd", "upper_usd"]

COLUMNS = ["evaluation_id", "holdout_unit", "holdout_id", "held_out", *STRATA[1:],
           "predicted_usd", "observed_usd", *INTERVAL]

SUMMARY = [*STRATA, "n", "predicted_usd", "observed_usd", "bias_usd", "median_error_usd",
           "median_absolute_error_usd", "n_intervals", "nominal_coverage", "coverage"]

GROUP = ["case", "pollutant", "rule", "limit"]

PROGRAM_NAMES = tuple(f"{rule}_{limit}_{code}" for rule, limit, code in PROGRAMS)

CHOICE = ["price_case", *GROUP]

KEY = [*CHOICE, "cps"]


def _block_means(ledger, frames):
    """Average costs once per inventory and effects once per paired draw.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Verified plan accounts for both pricing experiments.
    frames : dict
        Verified annual treatment outcomes by schedule.

    Returns
    -------
    pandas.DataFrame
        Independent block means. The applied price comes from the ledger
        even for a reused evaluation originally booked at a different price.
    """
    by = [*PROGRAM, "block"]
    columns = ["acres", "public_usd", "gross_usd", "benchmark_residual_usd", "unspent_usd"]
    enrolled = ledger[ledger.experiment == "reenroll"]
    costs = enrolled.groupby(by)[columns].mean().rename(columns={"benchmark_residual_usd": "residual_usd"})
    fixed = ledger[ledger.experiment == "same_treatment"]
    fixed = fixed.groupby(by)[["public_usd", "overrun_usd"]].mean().add_prefix("fixed_")
    costs = costs.join(fixed, validate="one_to_one")
    chunks = []
    for name, frame in frames.items():
        annual = frame[[*GROUP, *CELL, "cps", "avoided_kg_yr"]].copy()
        mass = annual.avoided_kg_yr
        annual["adverse_share"] = mass < -TOL
        annual["zero_share"] = mass.abs() <= TOL
        annual["regret_kg_yr"] = annual.groupby([*GROUP, *CELL]).avoided_kg_yr.transform("max") - mass
        measures = ["avoided_kg_yr", "adverse_share", "zero_share", "regret_kg_yr"]
        means = annual.groupby([*GROUP, "cps", "block"])[measures].mean().reset_index()
        chunks.append(means.assign(price_case=name))
    result = pd.concat(chunks, ignore_index=True).join(costs, on=by, validate="many_to_one")
    if result[["public_usd", "gross_usd", "fixed_public_usd"]].isna().any().any():
        raise ValueError("Missing program cost for an annual block")
    return result.sort_values([*KEY, "block"], ignore_index=True)


def _ratios(blocks):
    """Estimate ratios of means and preserve paired variation in their numerators and denominators.

    Parameters
    ----------
    blocks : pandas.DataFrame
        One row per program, case, pollutant and block.

    Returns
    -------
    tuple of pandas.DataFrame
        Program summaries and centered first-order contributions for paired MCSEs.
    """
    grouped = blocks.groupby(KEY)
    means = grouped.mean(numeric_only=True).drop(columns="block")
    mass = means.avoided_kg_yr
    keep = mass > TOL
    se = grouped.avoided_kg_yr.sem()
    status = np.select([mass < -TOL, ~keep, se.isna(), mass <= 2 * se],
                       ["adverse", "near_zero", "one_block", "uncertain"], default="positive")
    summary = means.rename(columns={k: "mean_" + k for k in means if not k.endswith("_share")})
    summary["mcse_kg_yr"] = se
    summary["ratio_status"] = status
    summary["nonpositive_share"] = means.zero_share + means.adverse_share
    summary["forgone_kg_yr"] = mass.groupby(level=CHOICE).transform("max") - mass
    summary["mean_net_farm_usd"] = np.nan
    summary["net_farm_usd_kg"] = np.nan
    contributions = blocks[[*KEY, "block"]].copy()
    denom = grouped.avoided_kg_yr.transform("mean")
    denom = denom.where(denom > TOL)
    for basis in BASES:
        cost = basis + "_usd"
        summary[basis + "_usd_kg"] = means[cost] / mass.where(keep)
        ratio = grouped[cost].transform("mean") / denom
        # The delta method uses the covariance of cost and effect in each
        # independent repeat. Never divide by an individual draw's effect.
        contributions[basis] = (blocks[cost] - ratio * blocks.avoided_kg_yr) / denom
        summary[basis + "_mcse_usd_kg"] = contributions.groupby(KEY)[basis].sem()
    return summary.reset_index(), contributions


def _paired_ratios(gaps, table, contributions):
    """Pair cost-per-kg differences across the same independent blocks.

    Parameters
    ----------
    gaps : pandas.DataFrame
        Signed left-minus-right mass comparisons from the precision analysis.
    table : pandas.DataFrame
        Cost ratios for each program.
    contributions : pandas.DataFrame
        Centered first-order terms with common block identifiers.

    Returns
    -------
    pandas.DataFrame
        Practice gaps and paired MCSEs for each cost perspective.
    """
    gap_key = [*CHOICE, "left_cps", "right_cps"]
    rows = gaps[gap_key]
    columns = [basis + "_usd_kg" for basis in BASES]
    result = gaps.copy()
    for side in ("left", "right"):
        code = side + "_cps"
        values = table[[*KEY, *columns]].rename(columns={"cps": code, **{c: side + "_" + c for c in columns}})
        result = result.merge(values, on=[*CHOICE, code], validate="many_to_one")
        terms = contributions.rename(columns={"cps": code, **{b: side + "_" + b for b in BASES}})
        keys = [*CHOICE, code]
        if side == "left":
            rows = rows.merge(terms, on=keys, how="left")
        else:
            rows = rows.merge(terms, on=[*keys, "block"], how="left", validate="many_to_one")
    for basis in BASES:
        left, right = "left_" + basis, "right_" + basis
        result[basis + "_gap_usd_kg"] = result.pop(left + "_usd_kg") - result.pop(right + "_usd_kg")
        rows[basis + "_gap_mcse_usd_kg"] = rows[left] - rows[right]
    errors = rows.groupby(gap_key)[[b + "_gap_mcse_usd_kg" for b in BASES]].sem()
    return result.join(errors, on=gap_key, validate="one_to_one")


def comparison_tables(ledger, frames, schedules):
    """Prepare signed contrasts, rank checks and block costs before attaching ratios.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Reconciled fixed and re-enrolled accounts.
    frames : dict
        Balanced physical outcomes for each re-enrollment schedule.
    schedules : dict
        Selected payment and gross resource rates.

    Returns
    -------
    tuple of pandas.DataFrame
        Rankings, practice contrasts and block means for independent checks.
    """
    gaps, _, rankings = compare(frames, schedules, {})
    gaps = gaps.drop(columns=[c for c in gaps if c.endswith(("fresh_blocks", "precision_status", "target_mcse_kg_yr"))])
    return rankings, gaps, _block_means(ledger, frames)


def cost_tables(rankings, gaps, blocks, schedules):
    """Compute ratios and their paired errors from the supplied independent blocks.

    Parameters
    ----------
    rankings, gaps, blocks : pandas.DataFrame
        Rankings and contrasts with separate costs and signed effects by block.
    schedules : dict
        Selected payment and gross resource rates.

    Returns
    -------
    tuple
        Program costs, paired gaps and the independent blocks used in both.
    """
    summary, terms = _ratios(blocks)
    table = rankings.merge(summary, on=KEY, validate="one_to_one", suffixes=("", "_check"))
    if len(table) != len(rankings) or not np.allclose(table.mean_avoided_kg_yr,
                                                      table.pop("mean_avoided_kg_yr_check"), rtol=1e-10, atol=TOL):
        raise ValueError("Ranking and cost estimates use different mean reductions")
    rates = [schedules[r.price_case]["pricing"]["rates"][str(r.cps)] for r in table.itertuples()]
    table["payment_usd_ac"] = [r["public_usd_ac"] for r in rates]
    table["gross_usd_ac"] = [r["resource_usd_ac"] for r in rates]
    return table, _paired_ratios(gaps, table, terms), blocks


def effectiveness(ledger, frames, schedules):
    """Summarize a saved review using its historical block costs and outcomes.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Reconciled fixed and re-enrolled accounts.
    frames : dict
        Verified historical annual observations for each schedule.
    schedules : dict
        Selected payment and gross resource rates.

    Returns
    -------
    tuple
        Program estimates, practice contrasts and block-level audit trail.
    """
    return cost_tables(*comparison_tables(ledger, frames, schedules), schedules)


def _records(path):
    """Read one comparable pair of dollar totals per held-out group and scope.

    Parameters
    ----------
    path : pathlib.Path
        CSV containing predictions frozen before observing the held-out totals.

    Returns
    -------
    pandas.DataFrame
        Checked inputs with identifiers preserved as text.
    """
    rows = []
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if sorted(header) != sorted(COLUMNS):
            raise ValueError(f"Expected holdout columns {', '.join(COLUMNS)}")
        for fields in reader:
            row = dict(zip(header, (v.strip() for v in fields), strict=True))
            if any(not row[k] for k in COLUMNS if k not in INTERVAL):
                raise ValueError("Missing holdout group, scope or cost")
            if row["holdout_unit"] not in ("farm", "year", "project") or row["held_out"].lower() != "true":
                raise ValueError("Confirm the entire farm, year or project was held out")
            if row["holdout_unit"] == "year" and not _year(row["holdout_id"]):
                raise ValueError("Expected a four-digit held-out year")
            if row["cps"] not in ("329", "340", "590", "412", "656") or not _year(row["price_year"]):
                raise ValueError("Expected an East Fork practice and a common dollar year")
            basis = {"obligation": "public", "bid": "gross", "invoice": "gross"}
            if basis.get(row["evidence"]) != row["cost_basis"]:
                raise ValueError("Compare public obligations, gross bids and gross invoices separately")
            row.update(held_out=True, cps=int(row["cps"]), price_year=int(row["price_year"]))
            for key in ("predicted_usd", "observed_usd", *INTERVAL):
                value = float(row[key]) if row[key] else None
                if value is not None and (not isfinite(value) or value < 0):
                    raise ValueError(f"Expected finite nonnegative {key}")
                row[key] = value
            level, low, high = (row[k] for k in INTERVAL)
            if any(row[k] is not None for k in INTERVAL):
                if None in (level, low, high) or not 0 < level < 1 or low > high:
                    raise ValueError("Supply a probability and both ordered limits or leave all three blank")
            rows.append(row)

    data = pd.DataFrame(rows, columns=COLUMNS)
    if data.evaluation_id.duplicated().any() or data.duplicated([*STRATA, "holdout_id"]).any():
        raise ValueError("Use unique evaluations and one total per held-out group within each scope")
    return data


def _year(value):
    """Check a year label before normalization.

    Parameters
    ----------
    value : str
        Either the common price basis or a held-out year.

    Returns
    -------
    bool
        Whether the label is a four-digit year.
    """
    return len(value) == 4 and value.isascii() and value.isdecimal() and value[0] != "0"


def validate_costs(path=None):
    """Score independent predictions without fitting costs or treating a bid as a paid expense.

    Parameters
    ----------
    path : pathlib.Path, optional
        Pairs of predicted and observed expenditures in common dollars for the same work.
        The supplier attests to holding out each whole group. The calibration data stay external.

    Returns
    -------
    tuple of pandas.DataFrame
        Normalized input and stratum summaries, both empty without evidence. Signed errors
        are predicted minus observed. Coverage includes endpoints and only scored intervals.
    """
    data = _records(path) if path is not None else pd.DataFrame(columns=COLUMNS)
    scores = []
    for key, group in data.groupby(STRATA):
        intervals = group.dropna(subset=INTERVAL)
        if intervals.nominal_coverage.nunique() > 1:
            raise ValueError("Use one nominal interval probability per stratum")
        coverage = level = None
        if len(intervals):
            level = intervals.nominal_coverage.iloc[0]
            coverage = intervals.observed_usd.between(intervals.lower_usd, intervals.upper_usd).mean()
        errors = group.predicted_usd - group.observed_usd
        scores.append(dict(**dict(zip(STRATA, key)), n=len(group),
                           predicted_usd=fsum(group.predicted_usd), observed_usd=fsum(group.observed_usd),
                           bias_usd=fsum(errors), median_error_usd=errors.median(),
                           median_absolute_error_usd=errors.abs().median(), n_intervals=len(intervals),
                           nominal_coverage=level, coverage=coverage))
    return data, pd.DataFrame(scores, columns=SUMMARY)


def _affordable_area(queues, charges, area, budget_usd):
    """Read hectares at the framework's affordable point on each recorded order.

    Parameters
    ----------
    queues : numpy.ndarray
        Validated field orders, as indices into the candidate table.
    charges : numpy.ndarray
        Per-field public payments in integer cents.
    area : numpy.ndarray
        Hectares for each candidate.
    budget_usd : float
        Dollar limit for the analytical price screen.

    Returns
    -------
    numpy.ndarray
        One area per order. This diagnostic never issues a physical plan.
    """
    values = []
    for queue in queues:
        costs = [0., *(np.cumsum(charges[queue]) / 100).tolist()]
        count, = affordable_prefixes(costs, [budget_usd])
        values.append(area[queue[:count]].sum())
    return np.asarray(values)


def _grid(county):
    """Span both FY 2025 county-standard payments for CPS 590.

    Parameters
    ----------
    county : dict
        County schedule with the synthetic-only design.

    Returns
    -------
    range
        Inclusive cent grid from design 370 to the price of design 369.
    """
    first = usd_cents(county["rates"]["590"]["public_usd_ac"])
    last = usd_cents(resolve_pricing(nutrient_scenario=369)["rates"]["590"]["public_usd_ac"])
    return range(first, last + 1)


@lru_cache(maxsize=1)
def _charges(areas, prices):
    """Share the exact placement charges across blocks with the same field areas.

    Parameters
    ----------
    areas : tuple of float
        Hectares in candidate order.
    prices : range
        Nutrient payments in cents per acre.

    Returns
    -------
    numpy.ndarray
        Integer cents for each price and field, using the pilot's unit conversion.
    """
    rates = (cents_usd(p) / ACRE_HA for p in prices)
    return np.array([[placement_cents([(rate, ha)]) for ha in areas] for rate in rates], dtype=np.int64)


def screen_block(land, order, block, budget_usd):
    """Screen each cent of the 590 payment on the original unrestricted offer queues.

    Parameters
    ----------
    land, order : pandas.DataFrame
        Verified candidate fields and the complete ranked IDs for each offer.
    block : int
        One-based decision block.
    budget_usd : float
        Public cap for each practice, held fixed across prices.

    Returns
    -------
    pandas.DataFrame
        Hectares and conditional expectations of TP avoided by 590 minus 329
        in kg/yr, by order and price. These are separate from the annual runs.
    """
    county = resolve_pricing()
    prices = _grid(county)
    fields, _ = candidate_table(land, county, public_budget_usd=budget_usd)
    ids = pd.Index(fields.pid.astype(str))
    keys = ["block", "rule", "inventory"]
    if (not order.block.eq(block).all() or set(order.rule) != set(RULES) or order.duplicated(keys).any()
            or not order.groupby("inventory").size().eq(len(RULES)).all()):
        raise ValueError("Expected one offer queue per rule and inventory in the decision block")
    queues = np.array([ids.get_indexer(s.split()) for s in order.ordered_pids])
    if not np.array_equal(np.sort(queues, axis=1), np.tile(np.arange(len(fields)), (len(order), 1))):
        raise ValueError("Each offer must order every candidate field exactly once")

    area = fields.crop_ha.to_numpy()
    no_till = _affordable_area(queues, fields.public_329_cents.to_numpy(), area, budget_usd)
    charges = _charges(tuple(area), prices)
    nutrient = np.column_stack([_affordable_area(queues, costs, area, budget_usd) for costs in charges])
    result = order[keys].iloc[np.repeat(np.arange(len(order)), len(charges))].reset_index(drop=True)
    result["price_cents"] = np.tile(prices, len(order))
    result["ha_329"] = np.repeat(no_till, len(charges))
    result["ha_590"] = nutrient.ravel()
    # See examples/east_fork/pilot/precision.md for the crop-only expectation
    # under unit delivery and enrollment independent of the realized load map.
    for name, share in (("full", 1.), ("partial", .5)):
        result[f"{name}_kg_yr"] = 1.3 * .8875 * ((.165 + .10 * share) * result.ha_590 - .136 * result.ha_329)
    return result


def crossings(screen):
    """Find the first strictly negative mean and the range of order-specific thresholds.

    Parameters
    ----------
    screen : pandas.DataFrame
        Combined outputs of screen_block over all independent blocks.

    Returns
    -------
    pandas.DataFrame
        One row per rule and susceptibility. Missing thresholds indicate
        no negative value in the tested range. Ties favor neither practice.
    """
    prices = pd.RangeIndex(_grid(resolve_pricing()))
    n = screen.block.nunique() * screen.inventory.nunique()
    if set(screen.rule) != set(RULES) or len(screen) != len(RULES) * n * len(prices):
        raise ValueError("Incomplete analytical price screen")
    rows = []
    for rule, group in screen.groupby("rule"):
        for name in ("full", "partial"):
            gaps = group.pivot(index="price_cents", columns=["block", "inventory"], values=f"{name}_kg_yr")
            if not gaps.index.equals(prices) or len(gaps.columns) != n or gaps.isna().any().any():
                raise ValueError("Incomplete analytical price screen")
            # Average signed effects before testing the sign. Averaging the
            # individual thresholds need not recover this price.
            first = gaps.index[gaps.mean(axis=1) < 0]
            negative = gaps.lt(0)
            thresholds = negative.loc[:, negative.any()].idxmax()
            rows.append(dict(rule=rule, susceptibility=name, orders=gaps.shape[1],
                             crossed_orders=len(thresholds), first_mean_negative_cents=first.min(),
                             min_first_negative_cents=thresholds.min(), max_first_negative_cents=thresholds.max(),
                             favor_590_at_2864=(gaps.loc[2864] > 0).sum()))
    result = pd.DataFrame(rows)
    return result.astype({key: "Int64" for key in result if key.endswith("_cents")})


def _blocks(variance, target):
    """Round up to at least two independent repeats for the new run.

    Parameters
    ----------
    variance : float
        Sample variance of the paired block means.
    target : float
        Positive target MCSE in kg/yr.

    Returns
    -------
    int
        Number of fresh blocks at the original dimensions.
    """
    count = float(variance) / target / target
    if not isfinite(count) or count >= 2**63:
        raise ValueError("MCSE target requires too many blocks to report")
    return max(2, ceil(count))


def estimate(values, error, target):
    """Assess a signed difference over independent blocks at a fixed block design.

    Parameters
    ----------
    values : pandas.Series
        One signed mean per block, after pairing.
    error : float or None
        Framework MCSE across the same blocks.
    target : float or None
        Requested MCSE in kg/yr for a separate production run.

    Returns
    -------
    tuple
        Estimate, descriptive sign check and planning fields, plus each
        leave-one-block-out mean in the original block order.
    """
    n = len(values)
    if not n or not values.index.is_unique or not np.isfinite(values).all():
        raise ValueError("Expected one finite contrast per independent block")
    if target is not None and (isinstance(target, bool) or not isfinite(target) or target <= 0):
        raise ValueError("Expected a finite positive MCSE in kg/yr")
    mean = values.mean()
    variance = values.var(ddof=1)
    sd = np.sqrt(variance)
    low = high = None
    omitted = (values.sum() - values) / (n - 1) if n > 1 else values * np.nan
    status, direction, fresh = "insufficient_blocks", "unresolved", None
    if n > 1:
        if error is None or error < 0 or not np.isclose(error, sd / np.sqrt(n), rtol=1e-10, atol=TOL):
            raise ValueError("Framework MCSE differs from the paired block means")
        status = "no_observed_spread"
        if values.max() - values.min() > TOL:
            if abs(mean) > max(TOL, 2 * error) and (omitted * np.sign(mean) > TOL).all():
                direction = "positive" if mean > 0 else "negative"
            status = "no_target"
            if target is not None:
                status = "met" if error <= target else "above_target"
                fresh = _blocks(variance, target)
                if n > 2:
                    # Delete each observation from the centered sum of squares.
                    total = (n - 1) * variance
                    remaining = total - (values - mean) ** 2 * n / (n - 1)
                    # Withhold the range if any omission loses all measurable spread.
                    if remaining.min() > max(TOL**2, 1e-12 * total):
                        low = _blocks(remaining.min() / (n - 2), target)
                        high = _blocks(remaining.max() / (n - 2), target)
    return dict(mean_kg_yr=mean, sd_kg_yr=sd, mcse_kg_yr=error if n > 1 else None,
                loo_min_kg_yr=omitted.min(), loo_max_kg_yr=omitted.max(), direction=direction,
                precision_status=status, fresh_blocks=fresh,
                loo_min_fresh_blocks=low, loo_max_fresh_blocks=high), omitted


def _group(grid, label, schedules, target):
    """Compare practices within one offer rule, constraint, pollutant and scientific case.

    Parameters
    ----------
    grid : pandas.DataFrame
        Paired draws indexed by CELL with columns for schedule and practice.
    label : dict
        Identifiers common to the group.
    schedules : dict
        Price cases and associated practice rates.
    target : float or None
        User-selected MCSE in kg/yr for this pollutant.

    Returns
    -------
    tuple
        Contrast, independent block and rank records for every schedule.
    """
    metrics, choices = {}, {}
    codes = sorted(grid[DEFAULT_SCHEDULE])
    if (set(grid.columns) != {(name, code) for name in schedules for code in codes}
            or not np.isfinite(grid.to_numpy()).all()):
        raise ValueError("Incomplete paired program grid")
    for name in schedules:
        values = grid[name]
        top = values.rsub(values.max(axis=1), axis=0).le(TOL)
        tied = top.sum(axis=1) > 1
        choices[name] = top, tied
        for code in codes:
            metrics[f"best_{name}_{code}"] = top[code] & ~tied
        # Use 590 minus 329 to preserve the sign convention of Cost 03.
        for right, left in combinations(codes, 2):
            key = f"{name}_{left}_{right}"
            gap = values[left] - values[right]
            ref = grid[DEFAULT_SCHEDULE]
            metrics["gap_" + key] = gap
            metrics["change_" + key] = gap - (ref[left] - ref[right])

    draws = pd.DataFrame(metrics)
    errors = decision_errors(draws)
    means = draws.groupby(level="block").mean()
    contrasts, blocks, ranks = [], [], []
    for name, settings in schedules.items():
        rates = settings["pricing"]["rates"]
        info = dict(**label, price_case=name, payment_590_usd_ac=rates["590"]["public_usd_ac"],
                    blocks=len(means), draws=len(draws))
        wins = dict.fromkeys(codes, 0)
        for right, left in combinations(codes, 2):
            key = f"{name}_{left}_{right}"
            gap, change = "gap_" + key, "change_" + key
            result, omitted = estimate(means[gap], errors[gap], target)
            effect, omitted_effect = estimate(means[change], errors[change], target)
            if result["direction"] != "unresolved":
                wins[left if result["direction"] == "positive" else right] += 1
            pair = dict(**info, left_cps=left, right_cps=right)
            contrasts.append(dict(**pair, **result, target_mcse_kg_yr=target,
                                  **{"change_" + k: v for k, v in effect.items()}))
            for block, row in means.iterrows():
                blocks.append(dict(**pair, block=block, gap_kg_yr=row[gap], without_kg_yr=omitted[block],
                                   change_kg_yr=row[change], change_without_kg_yr=omitted_effect[block]))

        top, tied = choices[name]
        averages = grid[name].mean()
        for code in codes:
            best = f"best_{name}_{code}"
            ranks.append(dict(**info, cps=code, mean_avoided_kg_yr=averages[code],
                              highest_mean=averages.max() - averages[code] <= TOL,
                              unique_best_share=draws[best].mean(), best_share_mcse=errors[best],
                              tied_best_share=(top[code] & tied).mean(),
                              leads_all_pairs=wins[code] == len(codes) - 1))
    return contrasts, blocks, ranks


def compare(frames, schedules, targets):
    """Keep the experimental axes paired across changes to public prices.

    Parameters
    ----------
    frames : dict
        Verified 24-program annual grids by payment schedule.
    schedules : dict
        County reference and payment alternatives.
    targets : dict
        Optional budget for Monte Carlo error by pollutant, in kg/yr.

    Returns
    -------
    tuple of pandas.DataFrame
        Signed practice differences, block contributions and ranking diagnostics.
    """
    if set(frames) != set(schedules) or DEFAULT_SCHEDULE not in frames:
        raise ValueError("Missing payment schedule in program outcomes")
    samples = []
    for name, records in frames.items():
        if name != DEFAULT_SCHEDULE:
            check_paired_outcomes(frames[DEFAULT_SCHEDULE], records)
        samples.append(records[[*GROUP, *CELL, "cps", "avoided_kg_yr"]].assign(price_case=name))
    rows, contributions, rankings = [], [], []
    for key, subset in pd.concat(samples, ignore_index=True).groupby(GROUP):
        grid = subset.pivot(index=CELL, columns=["price_case", "cps"], values="avoided_kg_yr")
        label = dict(zip(GROUP, key))
        pairs, blocks, ranks = _group(grid, label, schedules, targets.get(label["pollutant"]))
        rows.extend(pairs)
        contributions.extend(blocks)
        rankings.extend(ranks)
    estimates = pd.DataFrame(rows)
    estimates = estimates.astype({k: "Int64" for k in estimates if k.endswith("fresh_blocks")})
    return estimates, pd.DataFrame(contributions), pd.DataFrame(rankings)


def program_summary(ledger, cases, blocks, inventories):
    """Require all 24 options under both accounting experiments at every price.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Bookings checked against inventory files and physical treatment identities.
    cases : dict
        Selected price cases in the order presented.
    blocks, inventories : int
        Number of independent blocks and plans per program in each block.

    Returns
    -------
    pandas.DataFrame
        One enrollment summary per schedule and option, counted before response draws.
    """
    keys = ["price_case", "experiment", *PLAN]
    options = set(ledger[OPTION].drop_duplicates().itertuples(index=False, name=None))
    if (len(ledger) != len(cases) * 2 * blocks * len(PROGRAMS) * inventories
            or ledger.duplicated(keys).any() or options != set(PROGRAMS)
            or set(ledger.price_case) != set(cases) or set(ledger.experiment) != {"same_treatment", "reenroll"}
            or set(ledger.block) != set(range(1, blocks + 1))
            or set(ledger.inventory) != set(range(1, inventories + 1))):
        raise ValueError("Incomplete 24-program price or enrollment grid")
    fixed = ledger.experiment.eq("same_treatment")
    sensitive = ledger.limit.eq("budget") & ledger.cps.eq(590) & ~ledger.price_case.eq(DEFAULT_SCHEDULE)
    if (ledger.loc[fixed | ~sensitive, "changed_from_county"].any()
            or not ledger.changed_treatment.equals(ledger.changed_from_county)):
        raise ValueError("Only budget-limited 590 can change treatment from the county reference")
    data = ledger.loc[~fixed].copy()
    matched = data.limit.eq("matched")
    stops = data.stop_reason
    if (not stops.isin(["eligibility_exhausted", "budget_limit", "placement_limit"]).all()
            or (matched & stops.eq("budget_limit")).any() or (~matched & stops.eq("placement_limit")).any()
            or not data.loc[~matched, "overrun_usd"].eq(0).all()
            or data.loc[matched, "unspent_usd"].notna().any()):
        raise ValueError("Unexpected program stop or funding balance")
    data["exhausted"] = stops.eq("eligibility_exhausted")
    data["budget_stop"] = stops.eq("budget_limit")
    data["area_stop"] = stops.eq("placement_limit")
    keys = ["price_case", *OPTION]
    table = data.groupby(keys, sort=False).agg(
        plans=("inventory", "size"), changed_plans=("changed_from_county", "sum"),
        exhausted_eligible=("exhausted", "sum"), stopped_at_budget=("budget_stop", "sum"),
        stopped_at_area=("area_stop", "sum"), mean_fields=("count", "mean"), mean_acres=("acres", "mean"),
        mean_acre_change=("acre_change_from_county", "mean"), mean_public_usd=("public_usd", "mean"),
        mean_gross_usd=("gross_usd", "mean"), mean_residual_usd=("benchmark_residual_usd", "mean"),
        mean_unspent_usd=("unspent_usd", "mean")).reset_index()
    rates = [cases[r.price_case]["pricing"]["rates"][str(r.cps)] for r in table.itertuples()]
    table.insert(4, "payment_usd_ac", [r["public_usd_ac"] for r in rates])
    table.insert(5, "gross_usd_ac", [r["resource_usd_ac"] for r in rates])
    return table


def program_draws(ledger, annual, design, blocks):
    """Recover the balanced physical outcomes behind each payment schedule.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Checked accounts and native annual observations.
    design : Design
        Original inventory and scientific grid dimensions.
    blocks : int
        Number of independent decision blocks.

    Returns
    -------
    dict
        One verified annual grid per schedule. The evaluated inventory's price
        may differ from the current payment, which remains in the ledger.
    """
    # Costs on reused records belong to the study that evaluated them. Use
    # the physical hash to join, then check that the recorded study agrees.
    keys = [*PLAN, "physical_sha256", "evaluation_source"]
    selected = ledger.loc[ledger.experiment.eq("reenroll"), [*keys, "price_case", "evaluated_inventory_sha256"]]
    observations = annual.rename(columns={"inventory_sha256": "evaluated_inventory_sha256"})
    sizes = [blocks, design.inventories, design.landscapes, design.parameters, design.replicates]
    frames = {}
    for name, plans in selected.groupby("price_case", sort=False):
        data = plans.merge(observations, on=[*keys, "evaluated_inventory_sha256"], how="left",
                           validate="one_to_many").rename(columns={"evaluated_inventory_sha256": "inventory_sha256"})
        if data.isna().any().any() or list(data[CELL].nunique()) != sizes:
            raise ValueError("Missing paired annual records for the expanded comparison")
        _check_grid(data)
        frames[name] = data
    return frames


def program_blocks(ledger, annual, design, blocks):
    """Pair each booked plan with its own native outcome or an identical treatment.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Plan accounts and deduplicated annual observations including evaluated hashes.
    design : Design
        Original inventory and scientific grid dimensions.
    blocks : int
        Number of independent decision blocks.

    Returns
    -------
    pandas.DataFrame
        Block means and paired differences from the county program within each
        rule, limit, practice, scientific case and pollutant.
    """
    by = ["block", *OPTION, "case", "pollutant"]
    records = []
    for name, data in program_draws(ledger, annual, design, blocks).items():
        block = data.groupby(by, sort=False).avoided_kg_yr.agg(draws="size", mean_avoided_kg_yr="mean")
        records.append(block.reset_index().assign(price_case=name))
    result = pd.concat(records, ignore_index=True)
    base = result.loc[result.price_case.eq(DEFAULT_SCHEDULE), [*by, "mean_avoided_kg_yr"]]
    result = result.merge(base.rename(columns={"mean_avoided_kg_yr": "county_avoided_kg_yr"}),
                          on=by, how="left", validate="many_to_one")
    result["change_from_county_kg_yr"] = result.mean_avoided_kg_yr - result.county_avoided_kg_yr
    if not np.isfinite(result.change_from_county_kg_yr).all():
        raise ValueError("Missing county counterpart for a program block")
    return result[["price_case", *by, "draws", "mean_avoided_kg_yr", "county_avoided_kg_yr",
                   "change_from_county_kg_yr"]]


def read_program_tables(folder):
    """Load the booking and annual records without rounding unsigned seeds.

    Parameters
    ----------
    folder : pathlib.Path
        Folder containing the exported 24-program tables.

    Returns
    -------
    tuple
        Account table and distinct annual records.
    """
    ledger = pd.read_csv(folder / "accounting.csv", float_precision="round_trip")
    seeds = dict.fromkeys(["landscape_seed", "response_seed", "evaluation_seed"], str)
    annual = pd.read_csv(folder / "annual.csv.gz", dtype=seeds, float_precision="round_trip")
    return ledger, annual


def check_program_tables(folder, ledger, annual, design, blocks, cases, *, plans_only=False):
    """Recompute program coverage and block means from the exported records.

    Parameters
    ----------
    folder : pathlib.Path
        Directory with the cost tables.
    ledger, annual : pandas.DataFrame
        Bookings and retained annual observations.
    design : Design
        Scientific grid dimensions.
    blocks : int
        Independent complete repeats.
    cases : dict
        Verified pricing schedules.
    plans_only : bool
        Check an enrollment-only run without outcomes.
    """
    expected = {"programs.csv": program_summary(ledger, cases, blocks, design.inventories)}
    if plans_only:
        if not annual.empty or ledger.evaluation_source.notna().any():
            raise ValueError("Enrollment-only review cannot claim annual results")
    else:
        expected["program_blocks.csv"] = program_blocks(ledger, annual, design, blocks)
    for name, table in expected.items():
        try:
            pd.testing.assert_frame_equal(pd.read_csv(folder / name), table, check_dtype=False,
                                          rtol=1e-12, atol=1e-10)
        except AssertionError as exc:
            raise ValueError(f"Unexpected program results in {name}") from exc


def verify_programs(folder, meta):
    """Recheck each program's coverage and means against the exported records.

    Parameters
    ----------
    folder : pathlib.Path
        Cost review with verified file digests.
    meta : dict
        Saved grid, funding case and original decision settings.

    Returns
    -------
    tuple
        Verified plan accounts and retained annual observations.
    """
    design = Design(**meta["design"])
    original = Design(**meta["source_design"])
    if design != replace(original, payment_schedule=DEFAULT_SCHEDULE, nutrient_scenario=370):
        raise ValueError("The county reference must keep the original limits and simulation grid")
    ledger, annual = read_program_tables(folder)
    check_program_tables(folder, ledger, annual, design, meta["blocks"], meta["cases"], plans_only=meta["plans_only"])
    return ledger, annual


def _check_areas(screen, ledger, cases):
    """Reconcile the analytical screen against independently booked, whole-field plans.

    Parameters
    ----------
    screen, ledger : pandas.DataFrame
        All cent-by-cent enrollments and verified accounts at the selected rates.
    cases : dict
        Selected county and sensitivity payments.
    """
    fixed = ledger.limit.eq("matched") | ledger.cps.ne(590)
    if ledger.loc[fixed, "changed_from_county"].any():
        raise ValueError("A nutrient payment changed a matched plan or another practice")
    budget = ledger.loc[ledger.experiment.eq("reenroll") & ledger.limit.eq("budget")]
    keys = ["rule", "block", "inventory"]
    areas = budget.pivot(index=["price_case", *keys], columns="cps", values="crop_ha")
    grid = screen.loc[screen.rule.isin(budget.rule)].set_index(["price_cents", *keys])
    for name, settings in cases.items():
        if name == "fivemile_ratio":
            continue  # The ratio is deliberately off the integer-cent grid.
        cents = usd_cents(settings["pricing"]["rates"]["590"]["public_usd_ac"])
        actual = areas.loc[name, [329, 590]].sort_index()
        expected = grid.loc[cents, ["ha_329", "ha_590"]].sort_index()
        if not actual.index.equals(expected.index) or not np.allclose(actual, expected, rtol=0, atol=1e-8):
            raise ValueError(f"Analytical area differs from booked enrollment for {name}")


def _direction(contrast, mcse, blocks):
    """Flag a fragile sign without treating a screening rule as a significance test.

    Parameters
    ----------
    contrast, mcse : float
        Mean paired 590 minus 329 difference and between-block Monte Carlo error.
    blocks : pandas.Series
        One mean gap per independent block.

    Returns
    -------
    str
        Descriptive direction only when the gap clears two errors and keeps
        its sign after omitting any single block.
    """
    if len(blocks) < 2 or not np.isfinite(mcse) or abs(contrast) <= max(TOL, 2 * mcse):
        return "unresolved"
    omitted = (blocks.sum() - blocks) / (len(blocks) - 1)
    if (omitted * np.sign(contrast) <= TOL).any():
        return "unresolved"
    return "favors_590" if contrast > 0 else "favors_329"


def tp_contrasts(ledger, annual, cases, design):
    """Pair avoided TP within each draw and changes in that gap against county standard.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Accounts and deduplicated, verified retained evaluations.
    cases : dict
        Selected payment settings.
    design : Design
        Source design with its original rates and dimensions.

    Returns
    -------
    tuple of pandas.DataFrame
        Overall comparisons and their independent block observations. The
        source is a separate check because its other practices can also differ.
    """
    keys = [*PLAN, "physical_sha256"]
    plans = ledger.loc[ledger.limit.eq("budget") & ledger.cps.isin([329, 590])]
    source = plans.loc[plans.price_case.eq(DEFAULT_SCHEDULE) & plans.experiment.eq("same_treatment")]
    selected = pd.concat([source.assign(price_case="source"), plans.loc[plans.experiment.eq("reenroll")]])
    tp = annual.loc[annual.pollutant.eq("TP") & annual.limit.eq("budget") & annual.cps.isin([329, 590])]
    samples = selected[["price_case", *keys]].merge(tp, how="left", on=keys)
    grid = samples.pivot(index=[*CELL, "case"], columns=["price_case", "cps"], values="avoided_kg_yr")
    rates = {"source": resolve_pricing(design.payment_schedule, design.nutrient_scenario)}
    rates.update({name: settings["pricing"] for name, settings in cases.items()})
    counts = [ledger.block.nunique(), design.inventories, design.landscapes, design.parameters, design.replicates]
    if (list(grid.index.to_frame(index=False)[CELL].nunique()) != counts or len(grid) != np.prod(counts) * len(CASES)
            or set(grid.index.get_level_values("case")) != set(CASES)
            or set(grid.columns) != {(name, cps) for name in rates for cps in (329, 590)}
            or not np.isfinite(grid.to_numpy()).all()):
        raise ValueError("Incomplete paired TP grid for the selected payments")
    gaps = grid.xs(590, axis=1, level="cps") - grid.xs(329, axis=1, level="cps")
    rows, observations = [], []
    for case in CASES:
        paired = gaps.xs(case, level="case")
        for name, pricing in rates.items():
            labels = dict(case=case, price_case=name,
                          public_590_usd_ac=pricing["rates"]["590"]["public_usd_ac"],
                          public_329_usd_ac=pricing["rates"]["329"]["public_usd_ac"])
            values = pd.DataFrame(dict(gap_kg_yr=paired[name], change_kg_yr=paired[name] - paired[DEFAULT_SCHEDULE]))
            errors = decision_errors(values)
            blocks = values.groupby(level="block").mean()
            observations.append(blocks.reset_index().assign(**labels))
            mean = blocks.gap_kg_yr.mean()
            rows.append(dict(**labels, blocks=len(blocks), draws=len(values), gap_kg_yr=mean,
                             mcse_kg_yr=errors.gap_kg_yr,
                             direction=_direction(mean, errors.gap_kg_yr, blocks.gap_kg_yr),
                             change_kg_yr=blocks.change_kg_yr.mean(), change_mcse_kg_yr=errors.change_kg_yr))
    return pd.DataFrame(rows), pd.concat(observations, ignore_index=True)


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
