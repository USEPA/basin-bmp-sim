"""Draw paired, ordered whole-unit plans from Fivemile's repeated crop area."""

from dataclasses import dataclass
from math import isfinite

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import placement_cents, usd_cents
from basin_bmp_sim.common.random_streams import scoped_seed
from scripts.east_fork_landscape import ACRE_HA, adoption_sensitivity
from scripts.east_fork_matched import CODES
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE, resolve_pricing, validate_selection


DEFAULT_BUDGET_USD = 87_990.
DEFAULT_AREA_ACRES = 1_400.
RULES = ("uniform", "area", "drainage")
LIMITS = ("matched", "budget")
PROGRAMS = tuple((rule, limit, code) for rule in RULES for code in CODES
                 for limit in (*LIMITS, "prior") if limit != "prior" or code in (329, 340))
# Sensitivity thresholds for simulation precision. No local regulatory interpretation.
TARGETS = {"TN": 2000., "TP": 100., "TSS": 40000.}


@dataclass(frozen=True)
class Design:
    """Paired plans, response draws per map, conditional repeats and load maps."""

    inventories: int = 8
    parameters: int = 2
    replicates: int = 2
    seed: int = 901
    landscapes: int = 4
    payment_schedule: str = DEFAULT_SCHEDULE
    public_budget_usd: float = DEFAULT_BUDGET_USD
    area_limit_acres: float = DEFAULT_AREA_ACRES
    nutrient_scenario: int = 370

    def __post_init__(self):
        """Allow a one-cell check and enforce the evaluator seed domain."""
        validate_selection(self.payment_schedule, self.nutrient_scenario)
        for amount in (self.public_budget_usd, self.area_limit_acres):
            if type(amount) not in (int, float) or not isfinite(amount) or amount <= 0:
                raise ValueError("Expected a positive finite public budget and acreage limit")
        if usd_cents(self.public_budget_usd) / 100 != self.public_budget_usd:
            raise ValueError("Public budget must be specified in whole cents")
        for key in ("seed", "inventories", "parameters", "replicates", "landscapes"):
            value = getattr(self, key)
            if type(value) is not int or value < (0 if key == "seed" else 1) or (key == "seed" and value >= 2**64):
                raise ValueError(f"Invalid {key} for the crossed comparison")

    @property
    def pricing_label(self):
        """Identify the funding case without implying a different response model.

        Returns
        -------
        str
            Payment schedule and any nutrient price sensitivity.
        """
        schedule = self.payment_schedule.replace("_", " ").replace("hu", "HU")
        extra = " · 590 price only (369)" if self.nutrient_scenario == 369 else ""
        return f"FY2025 EQIP {schedule}{extra}"

    @property
    def landscape_seeds(self):
        """Address each map independently of the enrollment and response sample sizes.

        Returns
        -------
        list of int
            Exact unsigned seeds, stable when extending the grid.
        """
        return [scoped_seed(self.seed, "parameter_set", i, "landscape_seed")
                for i in range(1, self.landscapes + 1)]


def stream(design, block, axis, *indices):
    """Keep distinct random streams even when another experimental axis grows.

    Parameters
    ----------
    design : Design
        Pilot size and root seed.
    block : int
        One-based independent repeat.
    axis : int
        Stable stream identifier.
    *indices : int
        Additional physical identifiers, such as practice code.

    Returns
    -------
    numpy.random.Generator
        A fresh generator identified by its full integer key.
    """
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(
        design.seed, spawn_key=(block, axis, *indices))))


def candidate_table(land, pricing=None, *, public_budget_usd=DEFAULT_BUDGET_USD):
    """Price each whole cropped unit once and compute initial proposal probabilities.

    Parameters
    ----------
    land : pandas.DataFrame
        Mapped units in persistent pid order with cultivated and tile hectares.
    pricing : dict, optional
        Field rates resolved before any placements are selected.
    public_budget_usd : float
        Independent dollar limit, unchanged when the payment schedule changes.

    Returns
    -------
    tuple
        Candidate table and common program budget in cents.
    """
    fields = land[["pid", "crop_ha", "tile_crop_ha"]].reset_index(drop=True).copy()
    if (fields.empty or not fields.pid.is_unique or not fields.pid.is_monotonic_increasing
            or not np.isfinite(fields).all().all() or (fields.crop_ha <= 0).any()
            or (fields.tile_crop_ha < 0).any() or fields.tile_crop_ha.sum() <= 0
            or (fields.tile_crop_ha > fields.crop_ha + 1e-8).any()):
        raise ValueError("Expected ordered unique units and nested mapped tile area")
    fields["uniform"] = 1. / len(fields)
    fields["area"] = fields.crop_ha / fields.crop_ha.sum()
    fields["drainage"] = .5 * (fields.area + fields.tile_crop_ha / fields.tile_crop_ha.sum())
    if pricing is None:
        pricing = resolve_pricing()
    for code in CODES:
        row = pricing["rates"][str(code)]
        gross = row["resource_usd_ha"]
        for key, rate in (("public", row["public_usd_ha"]), ("gross", gross),
                          ("stress", gross * pricing["stress_factor"])):
            fields[f"{key}_{code}_cents"] = [placement_cents([(rate, ha)]) for ha in fields.crop_ha]
    return fields, usd_cents(public_budget_usd)


def prefix(order, costs, cap, available=None):
    """Stop before the first unaffordable eligible unit, without substituting a smaller one.

    Parameters
    ----------
    order : numpy.ndarray
        One permutation of field positions per inventory.
    costs : numpy.ndarray
        Cost in cents or area in hectares by field.
    cap : float
        Maximum in the same units as costs.
    available : numpy.ndarray, optional
        Inventory by field mask after excluding existing practices.

    Returns
    -------
    numpy.ndarray
        Boolean inventory by field membership in original field order.
    """
    allowed = np.ones_like(order, dtype=bool) if available is None else np.take_along_axis(available, order, 1)
    taken = allowed & (np.cumsum(costs[order] * allowed, axis=1) <= cap)
    mask = np.zeros_like(order, dtype=bool)
    np.put_along_axis(mask, order, taken, axis=1)
    return mask


def draw_offers(design, block, fields):
    """Draw queues and prior-use masks once, independently of all payments.

    Parameters
    ----------
    design : Design
        Inventory count and physical seed.
    block : int
        Within-pilot stream index. Each independent decision block uses one.
    fields : pandas.DataFrame
        Persistent candidate order and proposal weights.

    Returns
    -------
    tuple
        Field position permutations by offer rule and availability by practice.
    """
    size = (design.inventories, len(fields))
    clocks = stream(design, block, 1).exponential(size=size)
    area = fields.crop_ha.to_numpy()
    proxies = adoption_sensitivity(area.sum()).query("proxy_geography == 'six_counties'").set_index("practice")
    eligibility = {code: stream(design, block, 2, code).random(size) >= proxies.at[label, "proxy_fraction"]
                   for code, label in ((329, "no_till"), (340, "cover_crop"))}
    queues = {rule: np.argsort(clocks / fields[rule].to_numpy(), axis=1, kind="stable") for rule in RULES}
    return queues, eligibility


def plans(design, block, fields, budget, *, offers=None):
    """Hold underlying draws fixed across enrollment rules, practice choices and caps.

    Parameters
    ----------
    design : Design
        Pilot design.
    block : int
        Independent repeat number.
    fields : pandas.DataFrame
        Priced units with initial proposal probabilities.
    budget : int
        Common spending cap in cents.
    offers : tuple, optional
        Original queues and availability masks for this exact candidate order.

    Returns
    -------
    tuple
        Physical plan details, ranked candidate lists and inclusion counts.
    """
    queues, eligibility = draw_offers(design, block, fields) if offers is None else offers
    area, tile = fields.crop_ha.to_numpy(), fields.tile_crop_ha.to_numpy()
    pid = fields.pid.to_numpy()
    details, ranks, frequencies = [], [], []
    for rule in RULES:
        order = queues[rule]
        for i, ranking in enumerate(order, 1):
            ranks.append(dict(block=block, inventory=i, rule=rule, ordered_pids=" ".join(map(str, pid[ranking]))))
        fixed = prefix(order, area, design.area_limit_acres * ACRE_HA)
        for code in CODES:
            price = fields[f"public_{code}_cents"].to_numpy()
            gross = fields[f"gross_{code}_cents"].to_numpy()
            stress = fields[f"stress_{code}_cents"].to_numpy()
            cases = {"matched": fixed, "budget": prefix(order, price, budget)}
            if code in eligibility:
                cases["prior"] = prefix(order, price, budget, eligibility[code])
            for limit, mask in cases.items():
                cost = mask @ price
                if limit != "matched" and (cost > budget).any():
                    raise ValueError("Spending exceeds the public limit")
                base = dict(block=block, rule=rule, limit=limit, cps=code)
                for j, n in enumerate(mask.sum(axis=0)):
                    frequencies.append(dict(**base, pid=pid[j], included=n))
                for i, flags in enumerate(mask):
                    # The prior-use alternative can skip existing participants.
                    chosen = pid[order[i][flags[order[i]]]]
                    eligible = eligibility[code][i].sum() if limit == "prior" else len(fields)
                    reason = "placement_limit" if limit == "matched" else "budget_limit"
                    if len(chosen) == eligible:
                        reason = "eligibility_exhausted"
                    details.append(dict(**base, inventory=i + 1, stop_reason=reason,
                                        count=len(chosen), crop_ha=area[flags].sum(),
                                        tile_ha=tile[flags].sum(), public_usd=cost[i] / 100,
                                        gross_usd=gross[flags].sum() / 100,
                                        benchmark_residual_usd=(gross[flags].sum() - cost[i]) / 100,
                                        stress_benchmark_residual_usd=(stress[flags].sum() - cost[i]) / 100,
                                        net_farm_usd=np.nan,
                                        ordered_pids=" ".join(map(str, chosen))))
    return pd.DataFrame(details), pd.DataFrame(ranks), pd.DataFrame(frequencies)
