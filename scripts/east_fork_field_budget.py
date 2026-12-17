"""Itemize annual field expense changes separately from FY2025 policy and design costs."""

import json
from math import isfinite

from scripts.east_fork_landscape import ROOT


TEMPLATE = ROOT / "practices/farm_2026.json"


def load_farm(path=TEMPLATE):
    """Check nominal 2026 assumptions, keeping unknown costs distinct from explicit zeroes.

    Parameters
    ----------
    path : pathlib.Path
        Farm scenario using the keys in the supplied example.

    Returns
    -------
    dict
        Checked scenario for all three practices.
    """
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    farm = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(farm, dict) or farm.keys() != template.keys() or farm["price_year"] != 2026:
        raise ValueError("Expected the 2026 farm template and price year")
    for code in ("329", "340", "590"):
        row = farm[code]
        if not isinstance(row, dict) or row.keys() != template[code].keys():
            raise ValueError(f"Unexpected or missing inputs for {code}")
        for name, value in row.items():
            if value is None:
                continue
            signed = "_change_" in name or name == "margin_loss_usd_ac"
            if (type(value) not in (float, int) or not isfinite(value) or (not signed and value < 0)
                    or (name in ("benefiting_acres", "pure_live_lb_ac", "pure_live_fraction") and value == 0)
                    or (name == "pure_live_fraction" and value > 1)
                    or (name == "benefit_years" and (type(value) is not int or value < 1))):
                raise ValueError(f"Invalid {code} farm input {name}")
    n = farm["590"]
    if (n["old_pass_usd_ac"] is None) != (n["new_pass_usd_ac"] is None):
        raise ValueError("Supply both prices in a matched replacement quote")
    return farm


def _allocation(row, key):
    """Spread start-up expense over the acres and years that benefit from it.

    Parameters
    ----------
    row : dict
        Farm assumptions for the practice.
    key : str
        One-time expense in dollars.

    Returns
    -------
    float or None
        Dollars per acre-year, unknown if the allocation is incomplete.
    """
    if row[key] == 0:
        return 0.
    if None in (row[key], row["benefiting_acres"], row["benefit_years"]):
        return None
    return row[key] / row["benefiting_acres"] / row["benefit_years"]


def budgets(farm, rates):
    """Construct mutually exclusive annual operating scenarios in 2026 USD/ac.

    Parameters
    ----------
    farm : dict
        One checked set of farm assumptions.
    rates : dict
        Ohio service price summaries.

    Returns
    -------
    dict
        By practice and case, a dictionary of signed fixed items and another
        of signed service quantities. A missing fixed item blocks a complete total.
    """
    till, cover, nutrient = (farm[key] for key in ("329", "340", "590"))
    conversion = dict(conversion=_allocation(till, "conversion_usd"),
                      planting=till["planting_change_usd_ac"],
                      unshared_herbicide=till["unshared_herbicide_change_usd_ac"])
    owned = till["owned_chisel_avoidable_usd_ac"]
    no_till = {
        "no_pass_displaced": (conversion, {}),
        "hired_chisel_displaced": (conversion, {"chisel": -1}),
        "owned_chisel_displaced": (dict(conversion, avoided_owned_pass=None if owned is None else -owned), {}),
    }
    seed = None
    if None not in (cover["pure_live_lb_ac"], cover["pure_live_fraction"], cover["delivered_usd_lb"]):
        seed = cover["pure_live_lb_ac"] / cover["pure_live_fraction"] * cover["delivered_usd_lb"]
    rye = {
        "unchanged_spring": (dict(seed=seed, termination=0.), {"drill_cover": 1}),
        "changed_mix": (dict(seed=seed, product_change=cover["mix_change_usd_ac"]), {"drill_cover": 1}),
        "dedicated_spray": (dict(seed=seed, product=cover["dedicated_product_usd_ac"]),
                            {"drill_cover": 1, "spray_self_propelled": 1}),
    }
    delta, unit = nutrient["fertilizer_change_lb_ac"], nutrient["fertilizer_usd_lb"]
    fertilizer = None if None in (delta, unit) else delta * unit
    common = dict(initial_plan=_allocation(nutrient, "initial_plan_usd"), records=nutrient["records_usd_ac"],
                  fertilizer=0. if delta == 0 else fertilizer)
    # Survey marginals do not identify the variance of a paired price difference.
    if nutrient["old_pass_usd_ac"] is None:
        difference = rates["variable_rate"]["mean_usd_ac"] - rates["dry_fixed_rate"]["mean_usd_ac"]
        replacement = dict(survey_mean_difference=difference)
    else:
        replacement = dict(paired_difference=nutrient["new_pass_usd_ac"] - nutrient["old_pass_usd_ac"])
    event = rates["sample_grid"]["mean_usd_ac"]
    nutrients = {}
    for testing, cost in (("unchanged", 0.), ("3yr", event / 3), ("4yr", event / 4)):
        items = dict(common, incremental_testing=cost)
        nutrients[f"test_{testing}_same_pass"] = (dict(items, application=0.), {})
        nutrients[f"test_{testing}_replace"] = (dict(items, **replacement), {})
        nutrients[f"test_{testing}_additional"] = (items, {"variable_rate": 1})
    return {329: no_till, 340: rye, 590: nutrients}
