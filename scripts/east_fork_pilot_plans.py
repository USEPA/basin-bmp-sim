"""Draw paired, ordered whole-unit plans from Fivemile's repeated crop area."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import placement_cents
from basin_bmp_sim.common.random_streams import scoped_seed
from scripts.east_fork_landscape import ACRE_HA, adoption_sensitivity
from scripts.east_fork_matched import CODES
from scripts.east_fork_practice_costs import costs


AREA_HA = 1400 * ACRE_HA
RULES = ("uniform", "area", "drainage")
LIMITS = ("matched", "budget")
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

    def __post_init__(self):
        """Allow a one-cell check and enforce the evaluator seed domain."""
        for key, value in vars(self).items():
            if type(value) is not int or value < (0 if key == "seed" else 1) or (key == "seed" and value >= 2**64):
                raise ValueError(f"Invalid {key} for the crossed comparison")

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


def candidate_table(land):
    """Price each whole cropped unit once and compute initial proposal probabilities.

    Parameters
    ----------
    land : pandas.DataFrame
        Mapped units in persistent pid order with cultivated and tile hectares.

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
    price = costs().set_index(["case", "cps"])
    for code in CODES:
        for key, case, payer in (("public", "fy25_eqip", "public"), ("gross", "fy25_eqip", "resource"),
                                 ("stress", "fy25_cost_up", "resource")):
            rate = price.at[(case, str(code)), payer + "_usd_ha"]
            fields[f"{key}_{code}_cents"] = [placement_cents([(rate, ha)]) for ha in fields.crop_ha]
    budget = placement_cents([(price.at[("fy25_eqip", "340"), "public_usd_ha"], AREA_HA)])
    return fields, budget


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


def plans(design, block, fields, budget):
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

    Returns
    -------
    tuple
        Physical plan details, ranked candidate lists and inclusion counts.
    """
    size = (design.inventories, len(fields))
    clocks = stream(design, block, 1).exponential(size=size)
    area, tile = fields.crop_ha.to_numpy(), fields.tile_crop_ha.to_numpy()
    proxies = adoption_sensitivity(area.sum()).query("proxy_geography == 'six_counties'").set_index("practice")
    eligibility = {code: stream(design, block, 2, code).random(size) >= proxies.at[label, "proxy_fraction"]
                   for code, label in ((329, "no_till"), (340, "cover_crop"))}
    pid = fields.pid.to_numpy()
    details, ranks, frequencies = [], [], []
    for rule in RULES:
        order = np.argsort(clocks / fields[rule].to_numpy(), axis=1, kind="stable")
        for i, ranking in enumerate(order, 1):
            ranks.append(dict(block=block, inventory=i, rule=rule, ordered_pids=" ".join(map(str, pid[ranking]))))
        fixed = prefix(order, area, AREA_HA)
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
                                        producer_usd=(gross[flags].sum() - cost[i]) / 100,
                                        stress_producer_usd=(stress[flags].sum() - cost[i]) / 100,
                                        ordered_pids=" ".join(map(str, chosen))))
    return pd.DataFrame(details), pd.DataFrame(ranks), pd.DataFrame(frequencies)
