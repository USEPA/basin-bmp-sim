"""Relate Fivemile enrollment accounts to avoided mass and paired program differences."""

import numpy as np
import pandas as pd

from scripts.east_fork_framework_results import OPTION
from scripts.east_fork_program_precision import GROUP, compare
from scripts.east_fork_stability import CELL, TOL


PROGRAM = ["price_case", *OPTION]
CHOICE = ["price_case", *GROUP]
KEY = [*CHOICE, "cps"]
BASES = ("public", "gross")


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
