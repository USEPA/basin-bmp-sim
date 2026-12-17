"""Separate a practice difference from the effect of changing one assumption."""

from itertools import combinations

import numpy as np
import pandas as pd

from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_stability import CELL, TOL, _check_grid, decision_errors


PAIR = ["case", "pollutant", "rule", "limit", "left_cps", "right_cps"]
TABLES = ("precision.csv", "block_pairs.csv", "response_pairs.csv")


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
