"""Compare paired Fivemile choices across equally sized, independent simulation blocks."""

from itertools import combinations, product
from math import prod

import numpy as np
import pandas as pd

from basin_bmp_sim.analysis.replications import summarize_replications
from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_framework_results import OPTION, _describe
from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import LIMITS, RULES, TARGETS


CELL = ["block", "inventory", "landscape_id", "response_id", "replicate_id"]
TOL = 1e-9  # kg/yr, consistent with the pilot's paired comparisons


def _check_grid(data):
    """Check draw identities, booked physical plans and matched annual baselines.

    Parameters
    ----------
    data : pandas.DataFrame
        Complete retained evaluations across cases, plans, maps and replicates.
    """
    small = set(product(["uniform"], LIMITS, CODES))
    full = set(product(RULES, LIMITS, CODES)) | set(product(RULES, ["prior"], [329, 340]))
    options = set(data[OPTION].drop_duplicates().itertuples(index=False, name=None))
    if options not in (small, full) or set(data.case) != set(CASES) or set(data.pollutant) != set(TARGETS):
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
