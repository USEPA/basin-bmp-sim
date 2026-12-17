"""Prepare Fivemile prices, weights and prior-use scenarios for the framework."""

from dataclasses import dataclass
from math import isfinite

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import placement_cents, usd_cents
from basin_bmp_sim.common.random_streams import scoped_seed
from scripts.east_fork_landscape import adoption_sensitivity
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


def eligibility(design, fields):
    """Draw conditional availability scenarios independently of field selection.

    Parameters
    ----------
    design : Design
        Physical seed and inventory count for this independent block.
    fields : pandas.DataFrame
        Candidate crop fields in persistent numerical order.

    Returns
    -------
    dict
        Eligible field IDs by practice and original inventory ID.
    """
    size = (design.inventories, len(fields))
    proxies = adoption_sensitivity(fields.crop_ha.sum()).query("proxy_geography == 'six_counties'").set_index("practice")
    result = {}
    for code, label in ((329, "no_till"), (340, "cover_crop")):
        available = stream(design, 1, 2, code).random(size) >= proxies.at[label, "proxy_fraction"]
        result[code] = {i: set(fields.pid[mask].astype(str)) for i, mask in enumerate(available, 1)}
    return result
