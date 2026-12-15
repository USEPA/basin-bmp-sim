"""Reconcile independent analytical calculations with the saved Fivemile experiments."""

import numpy as np
import pandas as pd

from scripts.east_fork_demo_ranks import ranks
from scripts.east_fork_demo_variance import variance_table
from scripts.east_fork_pilot_precision import precision
from scripts.east_fork_pilot_summary import SHARES


def convergence(parameters, rates, exact, design):
    """Measure sampling error in matched rankings over nested prefixes of each block.

    Parameters
    ----------
    parameters, rates : pandas.DataFrame
        Shared parameter rows and annual rates indexed by constituent.
    exact : pandas.DataFrame
        Analytical probabilities for comparable full-pathway alternatives.
    design : dict
        Block count and parameter sets per block.

    Returns
    -------
    pandas.DataFrame
        One check per pollutant, pair, dependence case and prefix size.
    """
    blocks, n = design["blocks"], design["parameters"]
    keys = pd.MultiIndex.from_product([range(1, blocks + 1), range(1, n + 1)])
    if not parameters.set_index(["block", "parameter"]).index.equals(keys):
        raise ValueError("Incomplete or unordered parameter draws")
    sizes = sorted({n, *(k for k in (6, 12, 24, 48) if k < n)})
    rows = []
    for item in exact.itertuples():
        prefix = "linked" if item.case == "linked_response" else "e"
        coefficients = []
        for code in (item.left_cps, item.right_cps):
            columns = [f"{prefix}_{code}_{item.pollutant}_{j}" for j in range(3)]
            coefficients.append(parameters[columns].to_numpy() @ rates.loc[item.pollutant].to_numpy())
        wins = (coefficients[0] > coefficients[1]).reshape(blocks, n)
        for size in sizes:
            result = precision(wins[:, :size].mean(axis=1), .02)
            rows.append(dict(pollutant=item.pollutant, case=item.case, left_cps=item.left_cps,
                             right_cps=item.right_cps, parameters_per_block=size, draws=blocks * size,
                             exact_win=item.exact_win, simulated_win=result["estimate"],
                             error=result["estimate"] - item.exact_win, mcse=result["mcse"], status=result["status"]))
    return pd.DataFrame(rows)


def analyze(folder, design):
    """Check mass, ranking, cost and agreement of estimated and integrated effects.

    Parameters
    ----------
    folder : pathlib.Path
        Completed pilot directory.
    design : dict
        Recorded counts and seed.

    Returns
    -------
    dict
        Main results, independent calculations and ranking precision.
    """
    summary = pd.read_csv(folder / "summary.csv")
    pairs = pd.read_csv(folder / "paired.csv")
    fields = pd.read_csv(folder / "fields.csv")
    plans = pd.read_csv(folder / "plans.csv.gz", dtype={"ordered_pids": str}, keep_default_na=False)
    parameters = pd.read_csv(folder / "parameters.csv")
    replay = pd.read_csv(folder / "replay.csv")
    rates = pd.read_csv(folder / "rates.csv", index_col="pollutant")
    if (len(fields) != 309 or len(replay) != 92 or len(summary) != 369 or len(pairs) != 630
            or len(plans) != 24 * design["blocks"] * design["inventories"]
            or plans.duplicated(["rule", "limit", "cps", "block", "inventory"]).any()):
        raise ValueError("Unexpected pilot coverage")
    for col in ("avoided_kg_yr", "attributed_kg_yr"):
        if not np.allclose(replay[col], replay.grid_kg_yr, atol=1e-7, rtol=0):
            raise ValueError("Evaluator replay failed")
    if not np.allclose(plans.gross_usd, plans.producer_usd + plans.public_usd, rtol=0, atol=1e-7):
        raise ValueError("Producer and public costs disagree")
    if (plans.query("limit == 'matched'")["count"] == 0).any():
        raise ValueError("The analytical ranking needs positive matched areas")

    observed = summary[summary.rule == "uniform"].set_index(["pollutant", "case", "limit", "cps"])
    contrasts = pairs.set_index(["pollutant", "case", "left", "right"])
    integrated = variance_table(plans, fields)
    checks = []
    for row in integrated.itertuples():
        if pd.isna(row.right_cps):
            check = observed.loc[(row.pollutant, row.case, row.limit, row.left_cps)]
        else:
            base = f"uniform/{row.limit}/"
            check = contrasts.loc[(row.pollutant, row.case, base + str(row.left_cps), base + str(row.right_cps))]
        if not np.isclose(row.expected_kg_yr, check.integrated, rtol=0, atol=1e-7):
            raise ValueError("Analytical and recorded program means disagree")
        checks.append(check[SHARES + ["within_grid_variance"]].to_dict())
    integrated = integrated.join(pd.DataFrame(checks).add_prefix("grid_"))
    exact = ranks()
    stability = convergence(parameters, rates, exact, design)
    full = stability[stability.parameters_per_block == design["parameters"]]
    wins = []
    for item in full.itertuples():
        pair = contrasts.loc[(item.pollutant, item.case, f"uniform/matched/{item.left_cps}",
                              f"uniform/matched/{item.right_cps}")]
        wins.append(pair.win)
    if not np.allclose(full.simulated_win, wins, atol=1e-12, rtol=0):
        raise ValueError("A matched grid rank disagrees with the sign of the shared response contrast")
    exact = exact.merge(full.drop(columns=["exact_win"]), on=["pollutant", "case", "left_cps", "right_cps"],
                        validate="1:1")
    return dict(summary=summary, paired=pairs, variance=integrated, rankings=exact, convergence=stability)
