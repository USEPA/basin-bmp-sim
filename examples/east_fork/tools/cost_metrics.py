"""Compute signed cost ratios, paired uncertainty, payment sensitivities and holdout errors."""

from __future__ import annotations

import csv
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from math import ceil, fsum, isfinite
from pathlib import Path

import numpy as np
import pandas as pd

from basin_bmp_sim.analysis.attributed_response_grids import affordable_prefixes
from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from examples.east_fork.tools.decisions import TOL, decision_errors
from examples.east_fork.tools.enrollment import candidate_table
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.rates import DEFAULT_SCHEDULE, SOURCE, resolve_pricing
from examples.east_fork.tools.records import (
    CELL,
    OPTION,
    PLAN,
    PROGRAMS,
    RULES,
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
    gaps, rankings = compare(frames, schedules)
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


def _screen_identity(folder):
    """Bind the closed-form phosphorus comparison to the reviewed crop-only assumptions.

    Parameters
    ----------
    folder : pathlib.Path
        Equal-budget source files.

    Returns
    -------
    str
        Combined SHA-256 digest with platform-independent text line endings.
    """
    digest = sha256()
    for filename in ("parcels.gpkg", "domain.gpkg", "outlets.gpkg", "evaluation.yaml",
                     "formulation.yaml", "bmp_efficiency.csv", "study.yaml"):
        data = (folder / filename).read_bytes()
        if not filename.endswith(".gpkg"):
            data = data.replace(b"\r\n", b"\n")
        digest.update(sha256(data).digest())
    return digest.hexdigest()


def screen_block(land, order, block, budget_usd, *, load_dependent=False):
    """Screen each cent of the 590 payment on the original unrestricted offer queues.

    Parameters
    ----------
    land, order : pandas.DataFrame
        Verified candidate fields and the complete ranked IDs for each offer.
    block : int
        One-based decision block.
    budget_usd : float
        Public cap for each practice, held fixed across prices.
    load_dependent : bool, optional
        Reject orders chosen from actual losses or a score related to expected treatable load.

    Returns
    -------
    pandas.DataFrame
        Hectares and conditional expectations of TP avoided by 590 minus 329
        in kg/yr, by order and price. These are separate from the annual runs.
    """
    if load_dependent or _screen_identity(SOURCE) != "5ef39920eb3de8ece25cd3844e27dacfaef59a0dc4333585e4dbddd97b9c1fad":
        raise ValueError("Analytical price screen requires the reviewed inputs and load-independent offers")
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
    # See examples/east_fork/fivemile/pilot/precision.md for the crop-only expectation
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


def estimate(values, error):
    """Check the paired block error and assess sensitivity to dropping one block.

    Parameters
    ----------
    values : pandas.Series
        One signed mean per independent block.
    error : float or None
        Framework MCSE across the same blocks.

    Returns
    -------
    dict
        Signed difference, paired uncertainty, omitted means and direction.
    """
    n = len(values)
    if not n or not values.index.is_unique or not np.isfinite(values).all():
        raise ValueError("Expected one finite contrast per independent block")
    mean = values.mean()
    sd = values.std(ddof=1)
    omitted = (values.sum() - values) / (n - 1) if n > 1 else values * np.nan
    direction = "unresolved"
    if n > 1:
        if error is None or error < 0 or not np.isclose(error, sd / np.sqrt(n), rtol=1e-10, atol=TOL):
            raise ValueError("Framework MCSE differs from the paired block means")
        if (values.max() - values.min() > TOL and abs(mean) > max(TOL, 2 * error)
                and (omitted * np.sign(mean) > TOL).all()):
            direction = "positive" if mean > 0 else "negative"
    return dict(mean_kg_yr=mean, sd_kg_yr=sd, mcse_kg_yr=error if n > 1 else None,
                loo_min_kg_yr=omitted.min(), loo_max_kg_yr=omitted.max(), direction=direction)


def _group(grid, label, schedules):
    """Compare practices within one offer rule, constraint, pollutant and scientific case.

    Parameters
    ----------
    grid : pandas.DataFrame
        Paired draws indexed by CELL with columns for schedule and practice.
    label : dict
        Identifiers common to the group.
    schedules : dict
        Price cases and associated practice rates.

    Returns
    -------
    tuple
        Signed practice differences and rank records for every schedule.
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
        # Report higher CPS minus lower CPS for each pair.
        for right, left in combinations(codes, 2):
            key = f"{name}_{left}_{right}"
            gap = values[left] - values[right]
            ref = grid[DEFAULT_SCHEDULE]
            metrics["gap_" + key] = gap
            metrics["change_" + key] = gap - (ref[left] - ref[right])

    draws = pd.DataFrame(metrics)
    errors = decision_errors(draws)
    means = draws.groupby(level="block").mean()
    contrasts, ranks = [], []
    for name, settings in schedules.items():
        rates = settings["pricing"]["rates"]
        info = dict(**label, price_case=name, payment_590_usd_ac=rates["590"]["public_usd_ac"],
                    blocks=len(means), draws=len(draws))
        wins = dict.fromkeys(codes, 0)
        for right, left in combinations(codes, 2):
            key = f"{name}_{left}_{right}"
            gap, change = "gap_" + key, "change_" + key
            result = estimate(means[gap], errors[gap])
            effect = estimate(means[change], errors[change])
            if result["direction"] != "unresolved":
                wins[left if result["direction"] == "positive" else right] += 1
            pair = dict(**info, left_cps=left, right_cps=right)
            contrasts.append(dict(**pair, **result,
                                  **{"change_" + k: v for k, v in effect.items()}))
        top, tied = choices[name]
        averages = grid[name].mean()
        for code in codes:
            best = f"best_{name}_{code}"
            ranks.append(dict(**info, cps=code, mean_avoided_kg_yr=averages[code],
                              highest_mean=averages.max() - averages[code] <= TOL,
                              unique_best_share=draws[best].mean(), best_share_mcse=errors[best],
                              tied_best_share=(top[code] & tied).mean(),
                              leads_all_pairs=wins[code] == len(codes) - 1))
    return contrasts, ranks


def compare(frames, schedules):
    """Keep the experimental axes paired across changes to public prices.

    Parameters
    ----------
    frames : dict
        Verified 24-program annual grids by payment schedule.
    schedules : dict
        County reference and payment alternatives.

    Returns
    -------
    tuple of pandas.DataFrame
        Signed practice differences and ranking diagnostics.
    """
    if set(frames) != set(schedules) or DEFAULT_SCHEDULE not in frames:
        raise ValueError("Missing payment schedule in program outcomes")
    samples = []
    for name, records in frames.items():
        if name != DEFAULT_SCHEDULE:
            check_paired_outcomes(frames[DEFAULT_SCHEDULE], records)
        samples.append(records[[*GROUP, *CELL, "cps", "avoided_kg_yr"]].assign(price_case=name))
    rows, rankings = [], []
    for key, subset in pd.concat(samples, ignore_index=True).groupby(GROUP):
        grid = subset.pivot(index=CELL, columns=["price_case", "cps"], values="avoided_kg_yr")
        label = dict(zip(GROUP, key))
        pairs, ranks = _group(grid, label, schedules)
        rows.extend(pairs)
        rankings.extend(ranks)
    return pd.DataFrame(rows), pd.DataFrame(rankings)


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
