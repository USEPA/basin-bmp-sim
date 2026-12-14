"""Reconstruct annual PLET field fluxes independently of the process kernels."""

from collections import defaultdict
from contextlib import closing
from math import fsum, isclose, isfinite, prod
from pathlib import Path
import sqlite3

import pandas as pd


MODEL = Path(__file__).resolve().parents[1] / "examples/east_fork/plet_rusle/deterministic"
POLLUTANTS = ("tn", "tp", "tss")


def _check(pid, label, computed, recorded):
    """Compare a reconstructed flux or input with its diagnostic value.

    Parameters
    ----------
    pid : str
        Parcel identifier.
    label : str
        Quantity to report on failure.
    computed : float
        Independent estimate.
    recorded : float
        Expected value in the same units.
    """
    if not isfinite(computed) or not isclose(computed, recorded, rel_tol=1e-10, abs_tol=1e-9):
        raise ValueError(f"Parcel {pid} {label} mismatch, calculated {computed}, recorded {recorded}")


def _urban_inputs():
    """Read the category mixtures absent from the scalar urban diagnostics.

    Returns
    -------
    tuple
        Parcel assignments and category rows indexed by dominant HUC.
    """
    with closing(sqlite3.connect((MODEL / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        assignments = dict(db.execute("SELECT CAST(pid AS TEXT), huc_id FROM parcel_huc"))
    mixtures = defaultdict(list)
    with closing(sqlite3.connect((MODEL / "huc_parameters.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM plet_urban_categories"):
            mixtures[row["huc_id"]].append(row)
    return assignments, mixtures


def _event_mm(depth, cn, abstraction):
    """Compute a single curve-number runoff depth in metric units.

    Parameters
    ----------
    depth : float
        Representative event precipitation in mm.
    cn : float
        Curve number for the applicable class and soil group.
    abstraction : float
        Ratio of initial abstraction to potential retention.

    Returns
    -------
    float
        Event runoff in mm.
    """
    storage = 25400.0 / cn - 254.0
    excess = depth - abstraction * storage
    return excess ** 2 / (excess + storage) if excess > 0 else 0.0


def _urban_fluxes(pid, p, categories, rain):
    """Compute runoff and pollutant fluxes before combining urban categories.

    Parameters
    ----------
    pid : str
        Parcel identifier.
    p : dict
        Realized initial scalar parameters.
    categories : list
        Urban category rows for the assigned HUC.
    rain : float
        Representative event precipitation in mm.

    Returns
    -------
    tuple
        Event runoff in mm, whole-parcel infiltration fraction and
        area-weighted products of event runoff (mm) and chemistry (mg/L).
    """
    if len({c["category"] for c in categories}) != 9 or len(categories) != 9:
        raise ValueError(f"Expected nine urban categories for parcel {pid}")
    _check(pid, "urban shares", fsum(c["area_fraction"] for c in categories), 1.)
    pervious = fsum(c["area_fraction"] * (1 - c["impervious_fraction"]) for c in categories)
    _check(pid, "pervious area", pervious, p["urban_pervious_fraction"])
    fraction = pervious * p["urban_pervious_infiltration_fraction"]
    _check(pid, "infiltration fraction", fraction, p["infiltration_fraction"])
    key = "cn_" + p["hsg"].lower()
    depths = [c["area_fraction"] * _event_mm(rain, c[key], p["ia_ratio"]) for c in categories]
    runoff = fsum(depths)
    fluxes = {}
    for pol in POLLUTANTS:
        fluxes[pol] = fsum(depth * c[pol + "_mg_l"] for depth, c in zip(depths, categories))
        _check(pid, pol + " urban flux", fluxes[pol], runoff * p[f"concentration_{pol}_mg_l"])
    return runoff, fraction, fluxes


def _reconstruct(pid, p, area, categories):
    """Evaluate a single background parcel without a separate manure source.

    Parameters
    ----------
    pid : str
        Parcel identifier.
    p : dict
        Input parameters and diagnostics with the initial prefix removed.
    area : float
        Field area in hectares.
    categories : list
        Assigned urban category records, empty for nonurban parcels.

    Returns
    -------
    dict
        Annual water depths in mm and component masses in kg.
    """
    precipitation = p["annual_precip_in"] * 25.4
    corrected = precipitation * p["rain_correction_fraction"]
    days = p["rain_days"] * p["runoff_day_fraction"]
    rain = p["avg_rain_in"] * 25.4
    _check(pid, "rainfall identity", days * rain, corrected)
    _check(pid, "event rainfall", rain, p["event_rainfall_in"] * 25.4)
    if p["land_cover"] == "urban":
        event, fraction, fluxes = _urban_fluxes(pid, p, categories, rain)
        gross = 0.0  # Urban particulate material is included in runoff chemistry.
    else:
        event = _event_mm(rain, p["cn"], p["ia_ratio"])
        fraction = p["infiltration_fraction"]
        fluxes = {pol: event * p[f"concentration_{pol}_mg_l"] for pol in ("tn", "tp")}
        fluxes["tss"] = 0.0  # RUSLE provides sediment instead of an event concentration.
        tons_per_acre = prod(p[k] for k in ("r", "k", "ls", "c", "p"))
        gross = tons_per_acre * (907.18474 / 0.40468564224) * p["sediment_multiplier"]

    runoff = event * days * p["runoff_multiplier"]
    recharge = corrected * fraction * p["groundwater_multiplier"]
    _check(pid, "event runoff", event, p["event_runoff_in"] * 25.4)
    _check(pid, "storm runoff", event * days, p["annual_storm_runoff_in"] * 25.4)
    _check(pid, "annual runoff", runoff, p["annual_runoff_in"] * 25.4)
    _check(pid, "annual infiltration", recharge, p["annual_infiltration_in"] * 25.4)
    sediment = gross * p["sdr"] * p["sediment_delivery_multiplier"]
    _check(pid, "sediment", sediment, p["sediment_load_rate_kg_ha_yr"])
    result = dict(pid=pid, precipitation_mm=precipitation, corrected_precipitation_mm=corrected,
                  runoff_mm=runoff, recharge_mm=recharge, residual_mm=precipitation - runoff - recharge,
                  gross_erosion_kg_yr=gross * area)
    for pol in POLLUTANTS:
        # 1 mm over 1 ha carries 10,000 L. A concentration of 1 mg/L gives 0.01 kg.
        scale = p["load_multiplier_" + pol]
        surface = fluxes[pol] * days * p["runoff_multiplier"] * 0.01 * scale
        bound = sediment * scale
        groundwater = 0.0
        if pol != "tss":
            content = p["sediment_n_pct"] if pol == "tn" else p["sediment_p_pct"]
            bound *= content * p["enrichment_ratio"] / 100
            groundwater = recharge * p[f"groundwater_concentration_{pol}_mg_l"] * 0.01 * scale
        _check(pid, pol + " surface", surface + bound, p[f"surface_{pol}_load_rate_kg_ha_yr"])
        _check(pid, pol + " subsurface", groundwater, p[f"subsurface_{pol}_load_rate_kg_ha_yr"])
        result[pol + "_runoff_kg_yr"] = surface * area
        result[pol + "_bound_kg_yr"] = bound * area
        result[pol + "_groundwater_kg_yr"] = groundwater * area
    return result


def water_budget(parameters, areas):
    """Reconstruct deterministic East Fork background water and mass fluxes.

    Parameters
    ----------
    parameters : list of dict
        PLET/RUSLE load parameter diagnostics for one animal-free evaluation.
    areas : dict
        Modeled hectares keyed by string parcel ID.

    Returns
    -------
    pandas.DataFrame
        One row per parcel. Recharge denotes modeled infiltration. Residual
        retains the signed, unallocated portion of total precipitation.
        The bound component is transported sediment for TSS and nutrient
        associated with that sediment for TN and TP.
    """
    if not areas or len(parameters) != len(areas) or {r["pid"] for r in parameters} != areas.keys():
        raise ValueError("Expected one PLET parameter record per modeled parcel")
    assignments, mixtures = _urban_inputs()
    results = []
    for row in parameters:
        pid = row["pid"]
        if not isfinite(areas[pid]) or areas[pid] <= 0:
            raise ValueError(f"Invalid area for parcel {pid}")
        p = {k.removeprefix("initial_"): v for k, v in row.items() if k.startswith("initial_")}
        categories = mixtures[assignments[pid]] if p["land_cover"] == "urban" else []
        results.append(_reconstruct(pid, p, areas[pid], categories))
    return pd.DataFrame(results)
