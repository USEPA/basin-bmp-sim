"""Check expected TP differences conditional on whole-field enrollment in Fivemile."""

from functools import lru_cache

import numpy as np
import pandas as pd

from basin_bmp_sim.analysis.attributed_response_grids import affordable_prefixes
from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_pilot_plans import RULES, candidate_table
from scripts.east_fork_practice_costs import resolve_pricing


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
