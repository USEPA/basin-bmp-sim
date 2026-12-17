"""Compare booked public payments with separate accounts for fixed and rebuilt Fivemile plans."""

from hashlib import sha256
import json
from math import fsum, isclose

import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from scripts.east_fork_framework_results import OPTION
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_pilot_plans import DEFAULT_AREA_ACRES
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE, STATEWIDE, STRESS_FACTOR, resolve_pricing


PLAN = ["block", *OPTION, "inventory"]
STRESS = "gross_stress"


def price_cases(budget):
    """Keep program payments, gross resource costs and coverage funding distinct.

    Parameters
    ----------
    budget : float
        Reference dollars per budget-constrained program.

    Returns
    -------
    dict
        Six named sensitivities with their sources and applied rates.
    """
    county = resolve_pricing()
    cover = county["rates"]["340"]["public_usd_ac"]
    target = cents_usd(placement_cents([(cover, DEFAULT_AREA_ACRES)]))
    nutrient = resolve_pricing(DEFAULT_SCHEDULE, 369)
    # Borrow only the payment. A different gross rate would also change
    # the implementation benchmark in this one-factor sensitivity.
    row = nutrient["rates"]["590"]
    base = county["rates"]["590"]
    row.update(resource_scenario=base["scenario"], resource_s45_page=base["s45_page"],
               resource_usd_ha=base["resource_usd_ha"], resource_usd_ac=base["resource_usd_ac"])
    cases = {}
    for name, prices in ((STATEWIDE, resolve_pricing(STATEWIDE)), (DEFAULT_SCHEDULE, county),
                         ("county_hu", resolve_pricing("county_hu")), ("nutrient_369", nutrient),
                         ("coverage_target", county), (STRESS, county)):
        cases[name] = dict(pricing=prices, budget_usd=target if name == "coverage_target" else budget,
                           gross_factor=STRESS_FACTOR if name == STRESS else 1.)
    return cases


def physical_record(inventory):
    """Keep the landscape, ordered designs, quantities, connections and treatment fractions.

    Parameters
    ----------
    inventory : dict
        Verified framework inventory.

    Returns
    -------
    dict
        Physical content only. Price, accounting totals and stop metadata are excluded.
    """
    return dict(landscape_sha256=inventory["landscape_sha256"],
                placements=[{k: v for k, v in p.items() if k != "cost_usd"} for p in inventory["placements"]])


def read_bookings(folder, plans, pricing):
    """Bind each plan to its complete booked inventory before any counterfactual.

    Parameters
    ----------
    folder : pathlib.Path
        Block with standalone inventory sources inside inputs.
    plans : pandas.DataFrame
        Expected selections in order, including empty plans.
    pricing : dict
        Schedule used to book the inventory.

    Returns
    -------
    dict
        Original inventories, full hashes and price-independent fingerprints by plan.
    """
    records = {}
    for (rule, limit, cps), group in plans.groupby(OPTION, sort=False):
        root = folder / "inputs" / "inventories" / f"{rule}_{limit}_{cps}"
        n, hashes, _ = inventory_source(root)
        if sorted(group.inventory) != list(range(1, n + 1)):
            raise ValueError("Incomplete Fivemile inventory cohort")
        rate = pricing["rates"][str(cps)]["public_usd_ha"]
        for row in group.itertuples(index=False):
            inv, digest = read_inventory(root, row.inventory, hashes)
            validate_inventory(inv)
            items = inv["placements"]
            area = fsum(p["design"]["cost_quantity_ha"] for p in items)
            if (len(items) != row.count or [p["pid"] for p in items] != row.ordered_pids.split()
                    or not isclose(area, row.crop_ha, rel_tol=1e-9, abs_tol=1e-9)
                    or inv["stop_reason"] != row.stop_reason or inv["total_cost_usd"] != row.public_usd
                    or any(p["cps"] != cps or usd_cents(p["cost_usd"]) != placement_cents(
                        [(rate, p["design"]["cost_quantity_ha"])]) for p in items)):
                raise ValueError("Inventory differs from the expected Fivemile plan or public price")
            raw = json.dumps(physical_record(inv), sort_keys=True, separators=(",", ":"))
            records[row.block, rule, limit, cps, row.inventory] = inv, digest, sha256(raw.encode()).hexdigest()
    return records


def account(bookings, original, name, settings, experiment, area_limit):
    """Extend each per-hectare rate once per saved placement, rounding at the placement.

    Parameters
    ----------
    bookings, original : dict
        Booked inventories for this cohort and the source decision study.
    name : str
        Price case identifier.
    settings : dict
        Rates and independent budget for this price case.
    experiment : str
        Same treatment or re-enrollment.
    area_limit : float
        Independent acreage limit for the matched experiment.

    Returns
    -------
    pandas.DataFrame
        One cost record per plan, independent of response draws and pollutants.
    """
    if bookings.keys() != original.keys() or experiment not in ("same_treatment", "reenroll"):
        raise ValueError("Expected paired Fivemile cost experiments")
    rows = []
    for key, (inv, digest, physical) in bookings.items():
        _, _, limit, code, _ = key
        source, original_digest, original_physical = original[key]
        same = physical == original_physical
        if not same:
            a, b = physical_record(source), physical_record(inv)
            n = min(len(a["placements"]), len(b["placements"]))
            if (experiment == "same_treatment" or limit == "matched"
                    or a["landscape_sha256"] != b["landscape_sha256"]
                    or a["placements"][:n] != b["placements"][:n]):
                raise ValueError("Changed Fivemile treatment, landscape or common eligible prefix")
        rates = settings["pricing"]["rates"][str(code)]
        gross_rate = rates["resource_usd_ha"] * settings["gross_factor"]
        quantities = [p["design"]["cost_quantity_ha"] for p in inv["placements"]]
        public = sum(placement_cents([(rates["public_usd_ha"], ha)]) for ha in quantities)
        gross = sum(placement_cents([(gross_rate, ha)]) for ha in quantities)
        area = fsum(quantities)
        matched = limit == "matched"
        balance = usd_cents(settings["budget_usd"]) - public
        if matched and area > area_limit * ACRE_HA + 1e-9:
            raise ValueError("Matched treatment exceeds the acreage limit")
        if experiment == "reenroll" and (cents_usd(public) != inv["total_cost_usd"]
                                         or (not matched and balance < 0)):
            raise ValueError("Rebuilt public payment exceeds its cap or differs from booked cost")
        rows.append(dict(price_case=name, experiment=experiment, **dict(zip(PLAN, key)),
                         stop_reason=inv["stop_reason"], count=len(quantities), crop_ha=area, acres=area / ACRE_HA,
                         budget_usd=None if matched else settings["budget_usd"],
                         area_limit_acres=area_limit if matched else None,
                         booked_usd=inv["total_cost_usd"], public_usd=cents_usd(public), gross_usd=cents_usd(gross),
                         benchmark_residual_usd=cents_usd(gross - public), net_farm_usd=None,
                         unspent_usd=None if matched else cents_usd(max(0, balance)),
                         overrun_usd=None if matched else cents_usd(max(0, -balance)),
                         original_inventory_sha256=original_digest, inventory_sha256=digest,
                         physical_sha256=physical, changed_treatment=not same,
                         ordered_pids=" ".join(p["pid"] for p in inv["placements"])))
    return pd.DataFrame(rows)
