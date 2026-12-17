"""Book one FY 2025 structural design on installed area, independent of treatment extent."""

import csv
from hashlib import sha256
from io import StringIO
import json
from math import isclose, isfinite

from basin_bmp_sim.common.money import cents_usd, placement_cents
from basin_bmp_sim.common.units import FT_TO_M
from scripts.east_fork_landscape import ACRE_HA, HA, ROOT
from scripts.east_fork_practice_costs import design_table


SCENARIOS = {412: (2, 5, 9, 10), 656: (12, 2, 1)}
QUANTITY = {412: "installed ac", 656: "pool ac"}


def prices(cps, scenario):
    """Resolve one gross rate and both public tiers, or the archived component prices.

    Parameters
    ----------
    cps : int
        Grassed waterway (412) or constructed wetland (656).
    scenario : int or None
        FY 2025 Ohio design number. None selects the legacy fixed components.

    Returns
    -------
    dict
        Selected rates per hectare with their measured scope and source fingerprint.
    """
    if type(cps) is not int or cps not in SCENARIOS:
        raise ValueError("Only CPS 412 and 656 have structural prices")
    if scenario is None:
        source = "practices/legacy/deterministic.csv"
        raw = (ROOT / source).read_bytes().replace(b"\r\n", b"\n")
        rows = [r for r in csv.DictReader(StringIO(raw.decode())) if r["cps"] == str(cps)]
        amounts = {r["cost_component"]: float(r["value"]) for r in rows}
        if (len(amounts) != len(rows) or len(rows) != 2 or any(r["unit"] != "USD/ha" for r in rows)
                or any(not isfinite(v) or v <= 0 for v in amounts.values())):
            raise ValueError("Invalid legacy structural components")
        return dict(cps=cps, scenario=None, design="Legacy fixed components", quantity=QUANTITY[cps],
                    components_usd_ha=amounts, source=source, sha256=sha256(raw).hexdigest())
    if type(scenario) is not int or scenario not in SCENARIOS[cps]:
        raise ValueError(f"Unsupported Ohio scenario for CPS {cps}")
    source, raw, table = design_table()
    selected = table[(table.cps == cps) & (table.scenario == scenario)]
    if len(selected) != 1:
        raise ValueError(f"Missing Ohio scenario {scenario} for CPS {cps}")
    row = selected.iloc[0]
    fields = ("resource_usd_ac", "county_standard", "county_hu")
    gross, standard, hu = (float(row[k]) / ACRE_HA for k in fields)
    return dict(cps=cps, scenario=scenario, design=row.design, quantity=row.quantity,
                components_usd_ha={f"fy25_s45_scenario_{scenario}": gross},
                county_standard_usd_ha=standard, county_hu_usd_ha=hu, year=2025,
                s45_page=int(row.s45_page), brown_page=row.brown_page, clermont_page=row.clermont_page,
                source=source, sha256=sha256(raw).hexdigest())


def write_prices(folder, cps, scenario):
    """Stage only the chosen gross cost in the portable strategy's cost table.

    Parameters
    ----------
    folder : pathlib.Path
        Study inputs folder.
    cps : int
        Structural practice.
    scenario : int or None
        Selected Ohio design or historical reproduction.
    """
    selected = prices(cps, scenario)
    (folder / "pricing.json").write_text(json.dumps(selected, indent=2) + "\n", encoding="utf-8")
    name = "Grassed Waterway" if cps == 412 else "Constructed Wetland"
    with (folder / "bmp_cost.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["cps", "cps_name", "cost_component", "unit", "value"])
        for component, rate in selected["components_usd_ha"].items():
            writer.writerow([cps, name, component, "USD/ha", rate])


def extend_price(selected, area_ha):
    """Apply each alternative payer rate once and round each installation to cents.

    Parameters
    ----------
    selected : dict
        One structural price selection.
    area_ha : float
        Measured top-bank area or treatment pool in hectares.

    Returns
    -------
    dict
        Gross cost and two alternative public payments on the same area.
    """
    if isinstance(area_ha, bool) or not isfinite(area_ha) or area_ha <= 0:
        raise ValueError("Expected a positive finite installation area")
    gross = placement_cents((rate, area_ha) for rate in selected["components_usd_ha"].values())
    row = dict(cps=selected["cps"], scenario=selected["scenario"], quantity_ha=area_ha,
               quantity_ac=area_ha / ACRE_HA, gross_usd=cents_usd(gross))
    for tier in ("county_standard_usd", "county_hu_usd"):
        rate = selected.get(tier + "_ha")
        row[tier] = None if rate is None else cents_usd(placement_cents([(rate, area_ha)]))
    return row


def waterway_area(length_m, width_m):
    """Measure the installed area for a 35 to 55 ft average top width.

    Parameters
    ----------
    length_m, width_m : float
        Channel length and average top width in metres.

    Returns
    -------
    float
        Installed hectares independent of the fraction of load treated.
    """
    # Allow the last bit of roundoff when a width was entered in metres.
    if (isinstance(length_m, bool) or not isfinite(length_m) or length_m <= 0
            or not 35 - 1e-12 <= width_m / FT_TO_M <= 55 + 1e-12):
        raise ValueError("Expected a positive length and a 35 to 55 ft waterway width")
    return length_m * width_m / HA


def check_price(placement, scenario):
    """Reconcile gross placement dollars with the independently measured footprint.

    Parameters
    ----------
    placement : dict
        Generated installation from the packaged strategy.
    scenario : int or None
        Selected cost case.

    Returns
    -------
    dict
        Audited amounts, counted just once per physical placement.
    """
    selected = prices(placement["cps"], scenario)
    design = placement["design"]
    meta = design["metadata"]
    if placement["cps"] == 412 and design["family"] == "grassed":
        area = waterway_area(meta["linear_length_m"], meta["width_m"])
        if not isclose(meta["buffer_area_ha"], area, rel_tol=1e-12):
            raise ValueError("Incorrect waterway footprint")
    elif placement["cps"] == 656 and design["family"] == "wetland":
        area = meta["wetland_area_ha"]
    else:
        raise ValueError("Structural practice and design disagree")
    if not isclose(design["cost_quantity_ha"], area, rel_tol=1e-12):
        raise ValueError("Installation area disagrees with cost quantity")
    row = extend_price(selected, area)
    if row["gross_usd"] != placement["cost_usd"]:
        raise ValueError("Booked cost differs from the selected structural design")
    return row
