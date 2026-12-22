"""Validate payment schedules, rates, units and payment scenarios."""

from __future__ import annotations

import csv
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from math import fsum, isfinite
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.records import ROOT

SCHEDULES = ("county_standard", "county_hu", "statewide_standard")

DEFAULT_SCHEDULE = "county_standard"

STATEWIDE = "statewide_standard"

STRESS_FACTOR = 1.10

DEFAULT_BUDGET_USD = 87_990.

DEFAULT_AREA_ACRES = 1_400.

SOURCE = Path(__file__).resolve().parents[1] / "equal_budget"

STRESS = "gross_stress"


def validate_selection(payment_schedule, nutrient_scenario):
    """Reject unknown or unavailable combinations before any physical draws.

    Parameters
    ----------
    payment_schedule : str
        Requested FY2025 public payment list.
    nutrient_scenario : int
        Ohio CPS 590 design number.
    """
    if payment_schedule not in SCHEDULES:
        raise ValueError(f"Unknown EQIP payment schedule {payment_schedule!r}")
    if type(nutrient_scenario) is not int or nutrient_scenario not in (370, 369):
        raise ValueError("Choose nutrient scenario 370 or 369")
    if payment_schedule == STATEWIDE and nutrient_scenario != 370:
        raise ValueError("The statewide reproduction requires nutrient scenario 370")


def design_table():
    """Load and validate the shared field and structural design schedule.

    Returns
    -------
    tuple
        Example-relative source path, newline-normalized bytes and checked table.
    """
    source = "practices/cost_inputs.csv"
    raw = (ROOT / source).read_bytes().replace(b"\r\n", b"\n")
    text_fields = ("design", "quantity", "s46_page", "brown_page", "clermont_page")
    table = pd.read_csv(BytesIO(raw), dtype={key: "string" for key in text_fields})
    cols = ["version", "year", "cps", "scenario", "design", "quantity", "typical_ac", "typical_usd",
            "resource_usd_ac", "s45_page", "s46_page", "brown_page", "clermont_page", *SCHEDULES]
    if set(cols) != set(table.columns):
        raise ValueError("Incomplete Ohio scenarios table")
    required = table[cols].drop(columns=[STATEWIDE, "s46_page"])
    expected_unit = table.cps.map({329: "field ac", 340: "field ac", 590: "field ac",
                                   412: "installed ac", 656: "pool ac"})
    if (table.empty or required.isna().any().any() or table.duplicated(["cps", "scenario"]).any()
            or not table.version.eq(2).all() or not table.year.eq(2025).all()
            or not table.quantity.eq(expected_unit).all() or not table.design.str.strip().ne("").all()
            or not table[STATEWIDE].isna().equals(table.s46_page.isna())):
        raise ValueError("Check Ohio scenarios, design keys, units and sources")
    for key in ("s45_page", "s46_page", "brown_page", "clermont_page"):
        if not table[key].dropna().astype(str).str.fullmatch(r"[1-9]\d*(-[1-9]\d*)?").all():
            raise ValueError(f"Invalid source page in {key}")
    for key in ("typical_ac", "typical_usd", "resource_usd_ac", *SCHEDULES):
        values = pd.to_numeric(table[key], errors="raise")
        if not np.isfinite(values.dropna()).all() or (values <= 0).any():
            raise ValueError(f"Invalid Ohio scenarios quantity or rate in {key}")
        table[key] = values
    if ((table.county_hu < table.county_standard).any()
            or table[list(SCHEDULES)].gt(table.resource_usd_ac, axis=0).any().any()
            or not np.allclose(table.typical_usd / table.typical_ac, table.resource_usd_ac, rtol=0, atol=.005)):
        raise ValueError("Check Ohio scenarios, typical totals and FY2025 rates")
    return source, raw, table


def resolve_pricing(payment_schedule=DEFAULT_SCHEDULE, nutrient_scenario=370):
    """Read one versioned cost table and select the three field designs.

    Parameters
    ----------
    payment_schedule : str
        FY2025 EQIP rate column. The historical statewide series covers only
        the original three designs.
    nutrient_scenario : int
        370 for synthetic fertilizer or 369 for a price-only sensitivity.

    Returns
    -------
    dict
        JSON-ready rates and source information shared by field selection,
        inventory publication and the saved run description.
    """
    validate_selection(payment_schedule, nutrient_scenario)
    source, raw, table = design_table()
    rates = {}
    for cps, scenario in ((329, 1), (340, 1), (590, nutrient_scenario)):
        rows = table[(table.cps == cps) & (table.scenario == scenario)]
        if len(rows) != 1 or rows[payment_schedule].isna().any():
            raise ValueError(f"Missing {payment_schedule} payment for CPS {cps}, scenario {scenario}")
        row = rows.iloc[0]
        gross, payment = float(row.resource_usd_ac), float(row[payment_schedule])
        pages = ({"statewide": row.s46_page} if payment_schedule == STATEWIDE else
                 {"Brown": row.brown_page, "Clermont": row.clermont_page})
        rates[str(cps)] = dict(scenario=scenario, design=row.design, quantity=row.quantity,
                               s45_page=int(row.s45_page), s46_pages=pages,
                               resource_usd_ac=gross, public_usd_ac=payment,
                               resource_usd_ha=gross / ACRE_HA, public_usd_ha=payment / ACRE_HA)
    return dict(version=2, year=2025, source=source, sha256=sha256(raw).hexdigest(),
                payment_schedule=payment_schedule, tier="HU" if payment_schedule == "county_hu" else "standard",
                public_basis="Ohio EQIP S46", resource_basis="Ohio statewide practice scenarios S45",
                nutrient_price_only=nutrient_scenario == 369, rates=rates, stress_factor=STRESS_FACTOR,
                net_farm_usd=None)


def costs(pricing=None):
    """Compare unassisted, EQIP and higher resource costs on one FY 2025 schedule.

    Parameters
    ----------
    pricing : dict, optional
        Resolved field prices. The separate ten-host study retains its original
        statewide schedule unless the caller requests a county comparison.

    Returns
    -------
    pandas.DataFrame
        Public, resource and residual USD/ha. Net farm expense remains unknown.
    """
    if pricing is None:
        pricing = resolve_pricing(STATEWIDE)
    rows = []
    for code, rate in pricing["rates"].items():
        gross = rate["resource_usd_ha"]
        payment = rate["public_usd_ha"]
        for case, resource, public in (
            ("fy25_unassisted", gross, 0.),
            ("fy25_eqip", gross, payment),
            ("fy25_cost_up", gross * pricing["stress_factor"], payment),
        ):
            if not np.isfinite(resource) or resource <= 0 or not np.isfinite(public) or public < 0:
                raise ValueError(f"Missing or invalid price for {code}, {case}")
            rows.append(dict(cps=code, case=case, resource_usd_ha=resource, public_usd_ha=public,
                             benchmark_residual_usd_ha=resource - public, net_farm_usd_ha=np.nan))
    return pd.DataFrame(rows)


def reprice(prices, inventories):
    """Book each price case once per placement on the identical crop geometry.

    Parameters
    ----------
    prices : pandas.DataFrame
        Gross and public rates in USD per hectare.
    inventories : dict
        Actual physical inventories keyed by practice code as text.

    Returns
    -------
    pandas.DataFrame
        Implementation totals per plan, with the benchmark residual calculated in cents.
    """
    rows = []
    for rate in prices.itertuples(index=False):
        inventory = inventories[rate.cps]
        gross = public = 0
        for p in inventory["placements"]:
            area = p["design"]["cost_quantity_ha"]
            gross += placement_cents([(rate.resource_usd_ha, area)])
            payment = placement_cents([(rate.public_usd_ha, area)])
            if rate.case == "fy25_eqip" and payment != usd_cents(p["cost_usd"]):
                raise ValueError("Payment disagrees with the physical inventory")
            public += payment
        if rate.case == "fy25_eqip" and public != usd_cents(inventory["total_cost_usd"]):
            raise ValueError("Program total disagrees with the physical inventory")
        rows.append(dict(cps=rate.cps, case=rate.case, resource_usd=cents_usd(gross),
                         public_usd=cents_usd(public),
                         benchmark_residual_usd=cents_usd(gross - public),
                         net_farm_usd=np.nan))
    return pd.DataFrame(rows)


def watershed_gross_costs(inventories):
    """Reprice the same watershed field placements at the common 10% increase.

    Parameters
    ----------
    inventories : dict
        Verified native physical records for one EF-1 or EF-3 strategy.

    Returns
    -------
    dict
        Original inventory IDs mapped to the booked and alternative USD totals.
    """
    source = ROOT / "statistical/stochastic/bmp_cost.csv"
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rates = {int(r["cps"]): float(r["value"]) for r in csv.DictReader(stream)
                 if r["unit"] == "USD/ha" and int(r["cps"]) in (329, 340, 590)}
    totals = {}
    for rid, plan in inventories.items():
        base = stress = 0
        for placement in plan["placements"]:
            rate = rates[placement["cps"]]
            area = placement["design"]["cost_quantity_ha"]
            cost = placement_cents([(rate, area)])
            if cost != usd_cents(placement["cost_usd"]):
                raise ValueError("Expected gross watershed rates on the booked hectares")
            base += cost
            stress += placement_cents([(STRESS_FACTOR * rate, area)])
        if base != usd_cents(plan["total_cost_usd"]):
            raise ValueError("Recorded gross cost does not equal the placement sum")
        totals[rid] = (cents_usd(base), cents_usd(stress))
    if not totals:
        raise ValueError("Gross repricing requires retained physical inventories")
    return totals


def quantile_mean(row):
    """Integrate the example's piecewise linear quantile function exactly.

    Parameters
    ----------
    row : mapping
        One stochastic component with endpoints and optional pNN ordinates.

    Returns
    -------
    float
        Expected rate in the original units.
    """
    points = [(0., float(row["min"])), (1., float(row["max"]))]
    for k, v in row.items():
        if k.startswith("p") and k[1:].isdigit() and v not in (None, ""):
            points.append((int(k[1:]) / 100., float(v)))
    points.sort()
    if (not all(isfinite(v) for _, v in points)
            or any(u >= v or a > b for (u, a), (v, b) in zip(points, points[1:]))):
        raise ValueError("Expected ordered percentile inputs")
    return fsum((v - u) * (a + b) / 2 for (u, a), (v, b) in zip(points, points[1:]))


def price_settings(*, all_programs=False, nutrient_prices=False):
    """Resolve the payment schedules against the distributed county cap.

    Parameters
    ----------
    all_programs : bool, optional
        Use the three prices for all 24 programs.
    nutrient_prices : bool, optional
        Use six 590 prices for the six uniform programs.

    Returns
    -------
    dict
        Pricing, resource factor and cap by schedule in study order.
    """
    if all_programs and nutrient_prices:
        raise ValueError("Select only one price experiment")
    budget = yaml.safe_load((SOURCE / "study.yaml").read_bytes())["strategy_defaults"]["budget_usd"]
    factory = program_cases if all_programs else nutrient_cases if nutrient_prices else price_cases
    return factory(budget)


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


def program_cases(budget):
    """Keep the county reference, the $28.64 crossover sensitivity and the high payment.

    Parameters
    ----------
    budget : float
        Public dollars per independently constrained program.

    Returns
    -------
    dict
        Three price settings with the same gross costs and response assumptions.
    """
    rates = nutrient_cases(budget)
    return {key: rates[key] for key in (DEFAULT_SCHEDULE, "price_2864", "nutrient_369")}


def nutrient_cases(budget):
    """Vary the 590 public payment while retaining county 329, 340 and synthetic-only costs.

    Parameters
    ----------
    budget : float
        Same public limit for every budget program.

    Returns
    -------
    dict
        County reference and five single-rate sensitivities with their payment basis.
    """
    county = resolve_pricing()
    alternative = resolve_pricing(DEFAULT_SCHEDULE, 369)["rates"]["590"]
    # Ohio EPA draft East Fork TMDL, Table 29, HUC12 050902021102.
    # Keep the pooled obligation ratio unrounded until each placement is booked.
    history = dict(obligated_usd=264227, acres=8260.8, huc12="050902021102")
    rates = [
        ("price_2800", 28., "illustrative", {}),
        ("price_2864", 28.64, "analytical crossover sensitivity", {}),
        ("price_2900", 29., "illustrative", {}),
        ("fivemile_ratio", history["obligated_usd"] / history["acres"], "Ohio EPA draft TMDL Table 29", history),
        ("nutrient_369", alternative["public_usd_ac"], "Ohio EQIP S46 scenario 369",
         dict(s46_pages=alternative["s46_pages"])),
    ]
    cases = {DEFAULT_SCHEDULE: dict(pricing=county, budget_usd=budget, gross_factor=1.)}
    for name, rate, basis, evidence in rates:
        pricing = deepcopy(county)
        pricing.update(nutrient_price_only=True, public_basis="County standard with 590 payment override")
        row = pricing["rates"]["590"]
        row.pop("s46_pages")
        row.update(public_usd_ac=rate, public_usd_ha=rate / ACRE_HA,
                   payment_override=dict(basis=basis, **evidence))
        cases[name] = dict(pricing=pricing, budget_usd=budget, gross_factor=1.)
    return cases
