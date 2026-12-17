"""Paired differences, rankings and block influence in the expanded Fivemile experiment."""

from itertools import combinations
from math import ceil, isfinite

import numpy as np
import pandas as pd

from scripts.east_fork_cost_comparison import _paired
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_stability import CELL, TOL, decision_errors


GROUP = ["case", "pollutant", "rule", "limit"]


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
            _paired(frames[DEFAULT_SCHEDULE], records)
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
