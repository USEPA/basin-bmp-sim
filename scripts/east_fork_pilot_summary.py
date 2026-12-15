"""Keep conditional cases apart and form paired differences before summarizing."""

from itertools import combinations

import numpy as np
import pandas as pd

from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import LIMITS, RULES, TARGETS
from scripts.east_fork_pilot_precision import partition, precision
from scripts.east_fork_pilot_science import CASES, integrated_rates


TOLERANCE = {"TN": 50., "TP": 2.5, "TSS": 1000.}
SHARES = ["implementation_share", "shared_share", "interaction_share", "conditional_share"]
KEY = ["pollutant", "case", "rule", "limit", "cps"]
PAIR = ["pollutant", "case", "comparison", "left", "right"]


def contrasts(grids):
    """Yield aligned pairs, changing one decision at a time within the same case.

    Parameters
    ----------
    grids : dict
        One block and pollutant, with a common ordering of all simulation axes.

    Yields
    ------
    tuple
        Comparison label and a pair of keys for direct subtraction.
    """
    for case in CASES:
        for limit in LIMITS:
            for rule in RULES:
                for a, b in combinations(CODES, 2):
                    yield "practice", (case, rule, limit, a), (case, rule, limit, b)
            for code in CODES:
                for first, second in combinations(RULES, 2):
                    yield "enrollment", (case, second, limit, code), (case, first, limit, code)
        for rule in RULES:
            for code in (329, 340):
                yield "prior_use", (case, rule, "prior", code), (case, rule, "budget", code)


def describe(block, pol, grids):
    """Compute finite decompositions and paired decisions inside a full repeat.

    Parameters
    ----------
    block : int
        One-based independent repeat.
    pol : str
        Pollutant name.
    grids : dict
        Annual reduction in kg/yr by response scenario and physical option.

    Returns
    -------
    tuple
        Flat records for the individual options and the paired comparisons.
    """
    rows, pairs = [], []
    threshold = TARGETS[pol]
    for (case, rule, limit, code), data in grids.items():
        row = dict(block=block, pollutant=pol, case=case, rule=rule, limit=limit, cps=code,
                   attainment=(data >= threshold).mean(), increase=(data < 0).mean(), **partition(data))
        for axis, name in enumerate(("inventories", "parameters", "replicates")):
            half = np.split(data, [data.shape[axis] // 2], axis=axis)[0]
            row["half_" + name] = half.mean()
        rows.append(row)
    for kind, left, right in contrasts(grids):
        a, b = grids[left], grids[right]
        difference = a - b
        pairs.append(dict(block=block, pollutant=pol, case=left[0], comparison=kind,
                          left="/".join(map(str, left[1:])), right="/".join(map(str, right[1:])),
                          **partition(difference), win=(difference > 1e-9).mean(),
                          tie=(np.abs(difference) <= 1e-9).mean(),
                          attainment_gap=(a >= threshold).mean() - (b >= threshold).mean()))
    return rows, pairs


def _errors(records, key, quantities):
    """Estimate precision using independent full runs as sampling units.

    Parameters
    ----------
    records : pandas.DataFrame
        One row per independent block and option.
    key : list
        Scientific case and comparison identifiers.
    quantities : tuple
        Estimands to check for simulation error.

    Returns
    -------
    list
        Mean estimates, Monte Carlo errors and resolution flags.
    """
    output = []
    for values, group in records.groupby(key, sort=False):
        if not np.array_equal(group.block, np.arange(1, records.block.max() + 1)):
            raise ValueError("Missing, duplicated or unordered independent block")
        entry = dict(zip(key, values))
        for quantity in quantities:
            series = group[quantity].to_numpy()
            tol = TOLERANCE[entry["pollutant"]] if quantity in ("mean", "integrated") else .02
            result = precision(series, tol)
            entry[quantity] = result["estimate"]
            entry[quantity + "_mcse"] = result["mcse"]
            entry[quantity + "_status"] = result["status"]
        var = group.variance.sum()
        entry["within_grid_variance"] = group.variance.mean()
        for col in SHARES:
            entry[col] = (group.variance * group[col]).sum() / var if var else np.nan
        if key == KEY:
            entry["target_kg_yr"] = TARGETS[entry["pollutant"]]
            for axis in ("inventories", "parameters", "replicates"):
                entry[f"half_{axis}_shift"] = group[f"half_{axis}"].mean() - entry["mean"]
        output.append(entry)
    return output


def integrate(block, pol, rows, pairs, details, settings):
    """Append analytical expectations conditional on the same physical plans.

    Parameters
    ----------
    block : int
        Current independent repeat.
    pol : str
        Pollutant.
    rows, pairs : list
        Mutable block summaries and paired contrasts for this pollutant.
    details : pandas.DataFrame
        Actual plan areas for one full block.
    settings : tuple
        Scientific inputs for this analysis.
    """
    areas = details.groupby(["rule", "limit", "cps"])[["crop_ha", "tile_ha"]].mean()
    integrated = {}
    for row in rows:
        key = row["rule"], row["limit"], row["cps"]
        base, extra = integrated_rates(settings, pol, row["case"], row["cps"])
        values = areas.loc[key]
        row["integrated"] = values.crop_ha * base + values.tile_ha * extra
        integrated[row["case"], "/".join(map(str, key))] = row["integrated"]
    for pair in pairs:
        if pair["block"] != block or pair["pollutant"] != pol:
            raise ValueError("Mismatched contrast identifiers")
        pair["integrated"] = integrated[pair["case"], pair["left"]] - integrated[pair["case"], pair["right"]]


def summarize(blocks, paired, quantiles, plans):
    """Join outcome summaries to the matching public expenditure only once per plan.

    Parameters
    ----------
    blocks, paired : pandas.DataFrame
        Complete block estimates for levels and contrasts.
    quantiles : pandas.DataFrame
        Descriptive percentiles across all equally sized repeats.
    plans : pandas.DataFrame
        One physical plan per option, block and inventory.

    Returns
    -------
    tuple
        Main summary, paired decisions and physical inventory summary.
    """
    levels = pd.DataFrame(_errors(blocks, KEY, ("mean", "integrated", "attainment", "increase")))
    contrasts_table = pd.DataFrame(_errors(paired, PAIR, ("mean", "integrated", "win", "tie", "attainment_gap")))
    prices = plans.groupby(["rule", "limit", "cps"], as_index=False)[
        ["count", "crop_ha", "tile_ha", "public_usd", "gross_usd", "producer_usd", "stress_producer_usd"]].mean()
    size = len(levels)
    levels = levels.merge(quantiles, on=KEY, validate="1:1").merge(
        prices, on=["rule", "limit", "cps"], validate="m:1")
    if len(quantiles) != size or len(levels) != size or levels[["p05", "p50", "p95", "public_usd"]].isna().any().any():
        raise ValueError("Missing percentile or plan record")
    levels["public_per_kg"] = levels.public_usd / levels.integrated.where(levels.integrated > 0)
    return levels, contrasts_table, prices
