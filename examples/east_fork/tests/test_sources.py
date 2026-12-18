"""Check sources in the East Fork example."""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from math import fsum, isclose, isfinite, prod
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.analyze_inventory import analyze_strategies
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.delivery import (
    SOURCES,
    control_rates,
    footprints,
    prepare_transfer,
    references,
)
from examples.east_fork.tools.records import (
    BALANCE,
    POLLUTANTS,
    SEED,
    _close,
    prepare_balance,
    verify_case,
)
from examples.east_fork.tools.records import ROOT as records_ROOT
from utils.download_wbd_huc12 import read_initial_plet_export

MODEL = Path(__file__).resolve().parents[1] / "plet_rusle/deterministic"

WATER_POLLUTANTS = ("tn", "tp", "tss")

ROOT = Path(__file__).resolve().parents[1] / "plet_rusle"

CASES = ("stat", "stat_animals", "plet", "plet_animals", "managed")
STUDIES = {
    case: records_ROOT / ("science/sources" if case == "managed" else "livestock") / f"study_{case}.yaml"
    for case in CASES
}


@dataclass
class Baseline:
    """Retain the export, host areas and corresponding diagnostic records."""

    values: dict
    tables: dict
    areas: dict
    operations: list


def _check_water(pid, label, computed, recorded):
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
    _check_water(pid, "urban shares", fsum(c["area_fraction"] for c in categories), 1.)
    pervious = fsum(c["area_fraction"] * (1 - c["impervious_fraction"]) for c in categories)
    _check_water(pid, "pervious area", pervious, p["urban_pervious_fraction"])
    fraction = pervious * p["urban_pervious_infiltration_fraction"]
    _check_water(pid, "infiltration fraction", fraction, p["infiltration_fraction"])
    key = "cn_" + p["hsg"].lower()
    depths = [c["area_fraction"] * _event_mm(rain, c[key], p["ia_ratio"]) for c in categories]
    runoff = fsum(depths)
    fluxes = {}
    for pol in WATER_POLLUTANTS:
        fluxes[pol] = fsum(depth * c[pol + "_mg_l"] for depth, c in zip(depths, categories))
        _check_water(pid, pol + " urban flux", fluxes[pol], runoff * p[f"concentration_{pol}_mg_l"])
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
    _check_water(pid, "rainfall identity", days * rain, corrected)
    _check_water(pid, "event rainfall", rain, p["event_rainfall_in"] * 25.4)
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
    _check_water(pid, "event runoff", event, p["event_runoff_in"] * 25.4)
    _check_water(pid, "storm runoff", event * days, p["annual_storm_runoff_in"] * 25.4)
    _check_water(pid, "annual runoff", runoff, p["annual_runoff_in"] * 25.4)
    _check_water(pid, "annual infiltration", recharge, p["annual_infiltration_in"] * 25.4)
    sediment = gross * p["sdr"] * p["sediment_delivery_multiplier"]
    _check_water(pid, "sediment", sediment, p["sediment_load_rate_kg_ha_yr"])
    result = dict(pid=pid, precipitation_mm=precipitation, corrected_precipitation_mm=corrected,
                  runoff_mm=runoff, recharge_mm=recharge, residual_mm=precipitation - runoff - recharge,
                  gross_erosion_kg_yr=gross * area)
    for pol in WATER_POLLUTANTS:
        # 1 mm over 1 ha carries 10,000 L. A concentration of 1 mg/L gives 0.01 kg.
        scale = p["load_multiplier_" + pol]
        surface = fluxes[pol] * days * p["runoff_multiplier"] * 0.01 * scale
        bound = sediment * scale
        groundwater = 0.0
        if pol != "tss":
            content = p["sediment_n_pct"] if pol == "tn" else p["sediment_p_pct"]
            bound *= content * p["enrichment_ratio"] / 100
            groundwater = recharge * p[f"groundwater_concentration_{pol}_mg_l"] * 0.01 * scale
        _check_water(pid, pol + " surface", surface + bound, p[f"surface_{pol}_load_rate_kg_ha_yr"])
        _check_water(pid, pol + " subsurface", groundwater, p[f"subsurface_{pol}_load_rate_kg_ha_yr"])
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


def rain_pairs(annual, days, event):
    """Enumerate the existing rebuild grid against the workbook rain identity.

    Parameters
    ----------
    annual : float
        Annual precipitation in mm.
    days : float
        Rainy days per year.
    event : float
        Average runoff-producing event depth in mm.

    Returns
    -------
    list of tuple
        Compatible pairs of rain correction and runoff-day fraction.
    """
    if not all(np.isfinite(v) and v > 0 for v in (annual, days, event)):
        raise ValueError("Expected positive finite rainfall inputs")
    # Keep the 0.001 grid and relative event-depth tolerance of
    # utils.create_plet_model_inputs.reconstruct_rain_factors.
    pairs = [(r / 1000, d / 1000) for r in range(840, 901) for d in range(350, 501)
             if abs(annual * r / (days * d) - event) <= event * 1e-7]
    if not pairs:
        raise ValueError("No compatible rainfall pair on the reconstruction grid")
    return pairs


def climate_sensitivity(parameters, areas):
    """Compare paired reconstructions on whole hosts in their assigned HUCs.

    Parameters
    ----------
    parameters : list of dict
        Deterministic no-animal PLET load parameter diagnostic rows.
    areas : dict
        Hectares keyed by string parcel ID.

    Returns
    -------
    pandas.DataFrame
        One row per HUC and compatible factor pair. Event depth, curve
        numbers, category shares and infiltration fractions stay fixed.
    """
    book = read_initial_plet_export(ROOT / "reference/EastFork_plet_inputs.xlsx")
    with closing(sqlite3.connect((ROOT / "deterministic/parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        ids = pd.read_sql_query("SELECT CAST(pid AS TEXT) AS pid, huc_id FROM parcel_huc", db)
    frame = pd.DataFrame(parameters).merge(ids, on="pid", validate="1:1")
    frame["ha"] = frame.pid.map(areas)
    if (len(frame) != len(ids) or len(frame) != len(parameters) or set(frame.pid) != set(areas)
            or not (np.isfinite(frame.ha) & (frame.ha > 0)).all()
            or set(frame.huc_id) != set(book.huc_id) or not book.huc_id.is_unique):
        raise ValueError("Incomplete host areas or assignments in rainfall sensitivity")

    rows = []
    for huc in book.itertuples(index=False):
        group = frame.loc[frame.huc_id == huc.huc_id]
        annual = huc.annual_precip_in * 25.4
        event = huc.avg_rain_in * 25.4
        pairs = rain_pairs(annual, huc.rain_days, event)
        fixed = (group.initial_rain_correction_fraction.iloc[0], group.initial_runoff_day_fraction.iloc[0])
        expected = {"annual_precip_in": huc.annual_precip_in, "event_rainfall_in": huc.avg_rain_in,
                    "rain_days": huc.rain_days, "rain_correction_fraction": fixed[0],
                    "runoff_day_fraction": fixed[1]}
        if fixed not in pairs or any(not np.allclose(group["initial_" + key], value, rtol=1e-10, atol=0)
                                     for key, value in expected.items()):
            raise ValueError(f"Scoped forcing disagrees with the workbook or grid for {huc.huc_id}")

        # Event runoff includes category weighting on urban parcels. An inch
        # over a hectare is 254 cubic metres. Only event frequency changes.
        area = fsum(group.ha)
        event_volume = 254 * fsum(group.ha * group.initial_event_runoff_in * group.initial_runoff_multiplier)
        recharge_volume = event * 10 * fsum(
            group.ha * group.initial_infiltration_fraction * group.initial_groundwater_multiplier)
        fixed_days = huc.rain_days * fixed[1]
        for volume, depth in [(event_volume, group.initial_annual_runoff_in),
                              (recharge_volume, group.initial_annual_infiltration_in)]:
            if not isclose(volume * fixed_days, 254 * fsum(group.ha * depth), rel_tol=1e-10, abs_tol=1e-7):
                raise ValueError(f"Annual water volume mismatch for {huc.huc_id}")
        for correction, fraction in pairs:
            days = huc.rain_days * fraction
            rows.append(dict(
                huc12=huc.huc_id, selected=(correction, fraction) == fixed, candidate_count=len(pairs),
                rain_correction_fraction=correction, runoff_day_fraction=fraction,
                precipitation_mm=annual, rainy_days=huc.rain_days, event_depth_mm=event, effective_days=days,
                identity_residual_mm=event * days - annual * correction,
                host_count=len(group), host_ha=area, runoff_m3_yr=event_volume * days,
                runoff_mm=event_volume * days / (10 * area), recharge_m3_yr=recharge_volume * days,
                recharge_mm=recharge_volume * days / (10 * area),
                runoff_change_m3_yr=event_volume * (days - fixed_days),
                recharge_change_m3_yr=recharge_volume * (days - fixed_days)))
    return pd.DataFrame(rows).sort_values(["huc12", "effective_days"]).reset_index(drop=True)


def _check_animals(actual, expected, label):
    """Require closure at numerical precision.

    Parameters
    ----------
    actual : float
        Reported quantity.
    expected : float
        Reconstructed quantity in the same units.
    label : str
        Operation or parcel and quantity.
    """
    if not isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-8):
        raise ValueError(f"{label} mismatch, got {actual}, expected {expected}")


def _reference(parameters):
    """Read fixed cohort and management inputs outside the evaluator.

    Parameters
    ----------
    parameters : dict
        PLET parameters by host or an empty mapping for statistical loading.

    Returns
    -------
    tuple
        One cohort per operation, management fractions, fixed excretion
        references and statistical feedlot precipitation in mm if applicable.
    """
    mode = "plet_rusle" if parameters else "statistical"
    folder = Path(__file__).resolve().parents[1] / mode / "deterministic"
    with closing(sqlite3.connect((folder / "animal_operations.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        animals = pd.read_sql_query("SELECT * FROM afo_animals", db)
        management = pd.read_sql_query("SELECT * FROM afo_manure_management", db)
        rain = None
        if not parameters:
            ((rain,),) = db.execute("SELECT annual_precip_mm FROM afo_hydrology WHERE pid IS NULL")
    factors = pd.read_csv(folder / "excretion_factors.csv")
    return (animals.set_index("afo_id", verify_integrity=True), management.set_index("afo_id"),
            factors.pivot(index="species", columns="parameter", values="value"), rain)


def _feedlot_runoff(op, parameters, rain):
    """Calculate annual direct runoff from the fixed feedlot curve number in mm.

    Parameters
    ----------
    op : dict
        Operation with paved percentage and host ID.
    parameters : dict
        PLET parcel diagnostic records keyed by string ID.
    rain : float or None
        Statistical annual rainfall in mm, absent for PLET.

    Returns
    -------
    float
        Annual runoff in mm before the nutrient supply constraint.
    """
    # Both fixed examples have zero initial abstraction and unit runoff multiplier.
    if parameters:
        host = parameters[str(op["pid"])]
        days = host["initial_rain_days"] * host["initial_runoff_day_fraction"]
        depth = host["initial_event_rainfall_in"] * 25.4
    else:
        # Statistical teaching case in afo_hydrology uses 120 days and 90% correction.
        days = 120 * .5
        depth = rain * .90 / days
    cn = 91 + min(3, int(op["paved_pct"] // 25))
    storage = 25400 / cn - 254
    return days * depth ** 2 / (depth + storage)


def animal_budget(tables, operations, areas=None):
    """Audit Option A from excretion through direct and field surface release.

    Parameters
    ----------
    tables : dict
        Annual diagnostics from the fixed, untreated livestock control.
    operations : list of dict
        Host IDs and occupied feedlot areas for the illustrative operations.
    areas : dict or None, optional
        Gross parcel hectares by string PID for a receiver area check.

    Returns
    -------
    pandas.DataFrame
        One row per operation and nutrient. Footprints repeat by nutrient
        and a receiving field may occur in more than one operation.
    """
    parameters = {str(r["pid"]): r for r in tables.get("load_parameters", [])}
    animals, management, factors, rain = _reference(parameters)
    budgets = {r["afo_id"]: r for r in tables["afo_operation_budgets"]}
    ledger = tables["afo_mass_ledger"]
    footprints = {str(op["pid"]): op["feedlot_area_ha"] for op in operations}
    ids = {op["afo_id"] for op in operations}
    if (len(footprints) != len(operations) or len(ids) != len(operations)
            or len(ids) != len(tables["afo_operation_budgets"])
            or not ids == set(animals.index) == set(budgets) == {r["afo_id"] for r in ledger}):
        raise ValueError("Expected one fixed cohort and budget per East Fork operation")
    rows = []
    sources = defaultdict(float)
    for op in operations:
        key, host = op["afo_id"], str(op["pid"])
        animal, mgt, budget = animals.loc[key], management.loc[key], budgets[key]
        factors_row = factors.loc[animal.species]
        # The two deterministic animal tables omit animal_days, hence 365.
        exposure = animal["count"] * 365 * factors_row.representative_mass_kg / 1000
        runoff = _feedlot_runoff(op, parameters, rain)
        fields = [r for r in ledger if r["afo_id"] == key]
        pids = [str(r["receiving_pid"]) for r in fields]
        if len(set(pids)) != len(fields) or len(fields) != budget["receiver_count"]:
            raise ValueError(f"Duplicate or missing receiver for {key}")
        for pid, field in zip(pids, fields):
            if (field["host_pid"] != host or field["runoff_adjusted_export"]
                    or field.get("weight") is not None or field["eligible_area_ha"] <= 0):
                raise ValueError(f"Expected area-weighted Option A for {key}")
            if areas is not None:
                _check_animals(field["eligible_area_ha"], areas[pid] - footprints.get(pid, 0.), f"{pid} area")
        hectares = fsum(r["eligible_area_ha"] for r in fields)
        for pollutant, retention, max_mg_l in (("TN", mgt.n_retention_fraction, 1500.),
                                               ("TP", mgt.p_retention_fraction, 300.)):
            pol = pollutant.lower()
            produced = exposure * factors_row[f"{pol}_kg_1000kg_day"]
            collected = produced * mgt.collection_fraction
            offsite = collected * mgt.export_fraction
            available = (collected - offsite) * retention
            loss = collected - offsite - available
            applied = fsum(r[f"{pol}_applied_kg"] for r in fields)
            exported = fsum(r[f"{pol}_exported_kg"] for r in fields)
            for pid, field in zip(pids, fields):
                share = available * field["eligible_area_ha"] / hectares
                release = share * mgt[f"{pol}_surface_export_fraction"]
                _check_animals(field[f"{pol}_applied_kg"], share, f"{key} {pid} {pol} application")
                _check_animals(field[f"{pol}_exported_kg"], release, f"{key} {pid} {pol} export")
                sources[pid, pollutant, "manure_field"] += release
            density = animal["count"] * animal[f"factor_{pol}"] * .40468564224 / footprints[host]
            demand = runoff * footprints[host] * .01 * max_mg_l * min(density / 100, 1.)
            supply = produced - collected
            direct = min(demand, supply)
            sources[host, pollutant, "direct_feedlot"] += direct
            unused = supply - direct
            # Field runoff is a subset of application, never another destination.
            residual = produced - fsum((offsite, loss, applied, direct, unused))
            _check_animals(residual, 0., f"{key} {pol} closure")
            flows = dict(produced=produced, collected=collected, offsite=offsite,
                         handling_loss=loss, applied=applied, direct_demand=demand,
                         direct_runoff=direct, uncollected_residual=unused)
            for name, mass in {**flows, "exported": exported}.items():
                _check_animals(budget[f"{pol}_{name}_kg"], mass, f"{key} {pol} {name}")
            rows.append(dict(afo_id=key, host_pid=host, pollutant=pollutant,
                             feedlot_area_ha=footprints[host], feedlot_runoff_mm=runoff,
                             receiver_count=len(fields), receiving_area_ha=hectares,
                             receiver_pids=" ".join(pids), direct_limited=demand > supply,
                             field_export_kg_yr=exported, source_kg_yr=direct + exported,
                             closure_error_kg_yr=residual,
                             **{f"{name}_kg_yr": mass for name, mass in flows.items()}))

    _check_components(tables["afo_load_components"], sources)
    return pd.DataFrame(rows)


def _check_components(components, sources):
    """Check baseline direct and manure loads by parcel and pathway.

    Parameters
    ----------
    components : list of dict
        Per-parcel diagnostics from the annual evaluator.
    sources : dict
        Accumulated released kilograms by PID, pollutant and source.
        Entries are removed when matched.
    """
    # Aggregate overlapping receiver allocations before checking each parcel once.
    seen = set()
    for record in components:
        pair = (str(record["pid"]), record["pollutant"])
        if pair in seen:
            raise ValueError(f"Duplicate operation components on {pair}")
        seen.add(pair)
        for source in ("direct_feedlot", "manure_field"):
            expected = sources.pop((*pair, source), 0.)
            _check_animals(record[f"baseline_{source}_surface_kg_yr"], expected, f"{pair} {source}")
        for name, value in record.items():
            if name.startswith("baseline_") and "subsurface" in name:
                _check_animals(value, 0., f"{pair} {name}")
    if sources:
        raise ValueError("Missing operation components on a host or receiving parcel")


def ohio_water():
    """Sum complete Ohio field outlet years from USDA ECB-WQ daily depths.

    Returns
    -------
    pandas.DataFrame
        Separate annual precipitation and discharge depths per outlet.
    """
    daily = pd.read_csv(SOURCES / "ecb_wq_daily.csv", index_col="date", parse_dates=["date"])
    if not daily.index.equals(pd.date_range("2015-01-01", "2022-12-31")):
        raise ValueError("Incomplete or duplicated ECB-WQ calendar")
    rows = []
    for site, start in (("B", 2015), ("C", 2021)):
        # B1/B3 and C1/C3 are surface flumes. Even-numbered outlets measure tile flow.
        fields = [site + str(i) for i in range(1, 5)]
        for year, days in daily.loc[str(start):, [site, *fields]].groupby(lambda date: date.year):
            if not np.isfinite(days).all().all() or (days < 0).any().any():
                raise ValueError(f"Incomplete or invalid ECB-WQ depths for {site} {year}")
            sums = days.sum()
            for outlet in fields:
                rows.append(dict(outlet=outlet, year=year, days=len(days),
                                 water_path="surface" if outlet[-1] in "13" else "tile",
                                 precipitation_mm=sums[site], discharge_mm=sums[outlet]))
    return pd.DataFrame(rows)


def _untreated(case, output):
    """Run one zero-placement study and read its retained annual diagnostics.

    Parameters
    ----------
    case : str
        Source study suffix.
    output : pathlib.Path
        Fresh native study directory.

    Returns
    -------
    Baseline
        Saved annual metrics, diagnostic tables and physical input metadata.
    """
    run_study(STUDIES[case], output)
    run = load_retained_stream_results(output / "runs/untreated")
    record, = run.records
    tables = record["diagnostics"]["tables"]
    if run.inventories[1]["placements"] or record["bmp_count"] or record["total_cost_usd"] or tables["bmps"]:
        raise ValueError("Unexpected intervention in source study")
    areas = {row["pid"]: row["area_ha"] for row in run.strategy["parcels"]}

    # The independent accounting checks need the original delivery and feedlot assumptions.
    study = STUDIES[case]
    evaluation = study.parent / yaml.safe_load(study.read_bytes())["evaluation"]
    path = evaluation.parent / run.configuration["input_files"]["model_config"]
    cfg = read_config(path)
    parcels = (path.parent / cfg["parcels"]).resolve()
    with closing(sqlite3.connect(parcels.as_uri() + "?mode=ro", uri=True)) as db:
        for table in GPKG_DELIVERY_RATIO_TABLES.values():
            if db.execute(f"SELECT 1 FROM {table} WHERE value IS NOT 1 LIMIT 1").fetchone():
                raise ValueError("Source comparison requires unit delivery at both stages")
    operations = []
    if "animal_operations" in cfg:
        source = (path.parent / cfg["animal_operations"]).resolve()
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT afo_id, pid, feedlot_area_ha, paved_pct FROM afo_operations ORDER BY afo_id")
            operations = [dict(row) for row in rows]
    if bool(operations) != case.endswith("_animals") or bool(tables.get("afo_operation_budgets")) != bool(operations):
        raise ValueError("Unexpected animal configuration in source study")
    return Baseline(record["values"], tables, areas, operations)


def _check_case(case, pollutant, expected, areas):
    """Verify every parcel and the modeled endpoint for one constituent.

    Parameters
    ----------
    case : Baseline
        Empty inventory run.
    pollutant : str
        TN, TP or TSS.
    expected : pandas.Series
        Reconstructed mass in kg/yr by string parcel ID.
    areas : pandas.Series
        Full geometric area in hectares per host.

    Returns
    -------
    float
        Reported annual mass at the unit-delivery endpoint.
    """
    parcels = pd.DataFrame(case.tables["parcels"]).set_index("pid", verify_integrity=True)
    if (set(parcels.index) != set(areas.index) or set(case.areas) != set(areas.index)
            or not expected.index.equals(areas.index)):
        raise ValueError("Inconsistent host IDs in source comparison")
    _close(pd.Series(case.areas).reindex(areas.index), areas, "host areas")
    for when in ("baseline", "final"):
        rates = parcels[f"{when}_load_rate_{pollutant}_kg_ha_yr"].reindex(areas.index)
        _close(rates * areas, expected, f"{pollutant} {when} parcel masses")
    result = case.values[pollutant + "_export"]["1"]
    _close([result["baseline"], result["scenario"]], expected.sum(), pollutant + " export")
    _close(result["change"], 0., pollutant + " untreated change")
    return result["baseline"]


def _balances(mode, base, animal, areas, background, managed=None):
    """Check livestock sources and geographic transfer separately.

    Parameters
    ----------
    mode : str
        Formulation label.
    base : Baseline
        Full hosts without any illustrative animals.
    animal : Baseline
        Same hosts with the control operations included.
    areas : pandas.Series
        Gross hectares by parcel.
    background : dict
        Independent masses per pollutant and parcel.
    managed : tuple, optional
        Statistical transfer run and the corresponding parcel increments.

    Returns
    -------
    tuple
        Mass ledger rows and operation-level checks.
    """
    budgets = animal_budget(animal.tables, animal.operations, animal.areas)
    budgets.insert(0, "formulation", mode)
    occupied = pd.Series({str(op["pid"]): op["feedlot_area_ha"] for op in animal.operations})
    if not occupied.index.isin(areas.index).all() or not (occupied <= areas.loc[occupied.index]).all():
        raise ValueError("Feedlot footprint exceeds host")
    occupied = occupied.reindex(areas.index, fill_value=0.)
    external = pd.DataFrame(animal.tables["afo_load_components"])
    rows = []
    for pol, gross in background.items():
        inputs = external[external.pollutant == pol].set_index("pid", verify_integrity=True)
        losses = gross * occupied / areas
        direct = inputs.baseline_direct_feedlot_surface_kg_yr.reindex(areas.index, fill_value=0.)
        field = inputs.baseline_manure_field_surface_kg_yr.reindex(areas.index, fill_value=0.)
        _close((direct + field).sum(), budgets.loc[budgets.pollutant == pol, "source_kg_yr"].sum(),
               f"{pol} animal sources")
        cases = [("background", base, 0., 0., 0., 0.),
                 ("illustrative_animals", animal, losses, direct, field, 0.)]
        if managed is not None:
            case, delta = managed
            cases.append(("managed_surface", case, 0., 0., 0., delta[pol]))
        for name, run, displaced, lot, manure, shift in cases:
            mass = gross - displaced + lot + manure + shift
            reported = _check_case(run, pol, mass, areas)
            rows.append(dict(formulation=mode, case=name, pollutant=pol,
                             source_ha=areas.sum(), background_kg_yr=gross.sum(),
                             displaced_kg_yr=np.sum(displaced), feedlot_kg_yr=np.sum(lot),
                             manure_field_kg_yr=np.sum(manure), management_change_kg_yr=np.sum(shift),
                             reconstructed_kg_yr=mass.sum(), model_kg_yr=reported,
                             residual_kg_yr=reported - mass.sum()))
    return rows, budgets


def reconstruct(plet, pieces):
    """Join common geometry to the independently reconstructed water budget.

    Parameters
    ----------
    plet : Baseline
        Animal-free deterministic PLET run.
    pieces : pandas.DataFrame
        Parcel intersections with area measurements.

    Returns
    -------
    tuple
        Parcel water and chemistry ledger, plus HUC forcing cases.
    """
    parameters = plet.tables["load_parameters"]
    water = water_budget(parameters, plet.areas).set_index("pid", verify_integrity=True)
    raw = pd.DataFrame(parameters).set_index("pid")
    _close(raw.initial_sdr * raw.initial_sediment_delivery_multiplier, 1., "internal delivery")
    if (water.residual_mm < -1e-7).any():
        raise ValueError("Modeled runoff and infiltration exceed raw precipitation")
    water["land_cover"] = raw.initial_land_cover
    water["hsg"] = raw.initial_hsg
    water["area_ha"] = pd.Series(plet.areas)
    hosts = pieces.groupby("pid")
    area = hosts.source_ha.sum()
    if set(area.index) != set(water.index) or not hosts.dominant_huc12.nunique().eq(1).all():
        raise ValueError("Source hosts and mapped intersections differ")
    _close(water.area_ha, area.reindex(water.index), "mapped parcel hectares")
    water["dominant_huc12"] = hosts.dominant_huc12.first()
    water["mapped_crop_ha"] = hosts.crop_ha.sum()
    water["transfer_ha"] = hosts.transfer_ha.sum()
    climate = climate_sensitivity(parameters, plet.areas)
    chosen = climate[climate.selected].set_index("huc12", verify_integrity=True)
    for key in ("runoff", "recharge"):
        volume = (water[key + "_mm"] * water.area_ha * 10).groupby(water.dominant_huc12).sum()
        _close(chosen[key + "_m3_yr"], volume.reindex(chosen.index), "selected " + key)
    return water, climate


def source_tables(pieces, hucs, water, rates, reference):
    """Summarize class means and allocate source mass by positive area.

    Parameters
    ----------
    pieces : pandas.DataFrame
        Parcel areas split by HUC, including the transfer footprint.
    hucs : pandas.DataFrame
        Landscape reconciliation for all subwatersheds.
    water : pandas.DataFrame
        PLET component masses and parcel areas indexed by string ID.
    rates : pandas.DataFrame
        Statistical background rates by pathway.
    reference : pandas.DataFrame
        Watershed and pooled surface runoff comparisons.

    Returns
    -------
    tuple
        Geographic summaries and parcel-level expected masses by case.
    """
    keys = ["land_cover", "hsg"]
    columns = ["huc12", "huc_in_domain_ha", "source_covered_ha", "uncovered_ha",
               "uncovered_crop_ha", "uncovered_water_ha", "uncovered_other_ha"]
    stats, physics, changes = {}, {}, {}
    classes, basins, trials = [], [], []
    for pol in POLLUTANTS:
        code = pol.lower()
        rate = rates.loc[pol]
        stats[pol] = water.area_ha * rate.sum()
        components = [f"{code}_{term}_kg_yr" for term in ("runoff", "bound", "groundwater")]
        physics[pol] = water[components].sum(axis=1)
        # The historical evidence concerns total nutrients in surface runoff.
        # It supplies neither subsurface chemistry nor a TSS measurement.
        replacements = (reference[code + "_kg_ha_yr"] if pol != "TSS"
                        else pd.Series(rate.surface, index=reference.index))
        changes[pol] = water.transfer_ha * (replacements["pooled"] - rate.surface)
        for name, new in replacements.items():
            trials.append(dict(watershed=name, pollutant=pol, transfer_ha=water.transfer_ha.sum(),
                               original_surface_kg_ha_yr=rate.surface, case_surface_kg_ha_yr=new,
                               change_kg_yr=water.transfer_ha.sum() * (new - rate.surface),
                               status="held_fixed" if pol == "TSS" else "regional_sensitivity"))

        by_class = water[keys + ["area_ha", "mapped_crop_ha", "transfer_ha"]].copy()
        by_class["stat_surface_kg_yr"] = water.area_ha * rate.surface
        by_class["stat_shallow_kg_yr"] = water.area_ha * rate["shallow subsurface"]
        by_class["stat_deep_kg_yr"] = water.area_ha * rate["deep subsurface"]
        by_class["managed_surface_kg_yr"] = by_class.stat_surface_kg_yr + changes[pol]
        by_class[["plet_runoff_kg_yr", "plet_sediment_kg_yr", "plet_groundwater_kg_yr"]] = water[components]
        by_class["stat_kg_yr"] = stats[pol]
        by_class["managed_kg_yr"] = stats[pol] + changes[pol]
        by_class["plet_kg_yr"] = physics[pol]
        groups = by_class.groupby(keys).sum()
        groups["hosts"] = by_class.groupby(keys).size()
        for prefix in ("stat", "managed", "plet"):
            col = prefix + "_kg_yr"
            groups[prefix + "_kg_ha_yr"] = groups[col] / groups.area_ha
        classes.append(groups.reset_index().assign(pollutant=pol))

        splits = pieces[["huc12", "pid", "source_ha", "transfer_ha"]].copy()
        splits["stat_kg_yr"] = splits.source_ha * rate.sum()
        splits["managed_kg_yr"] = splits.stat_kg_yr + splits.transfer_ha * (replacements["pooled"] - rate.surface)
        splits["plet_kg_yr"] = splits.source_ha * splits.pid.map(physics[pol] / water.area_ha)
        basin = splits.drop(columns="pid").groupby("huc12").sum()
        basin = hucs[columns].set_index("huc12").join(basin, validate="1:1")
        _close(basin.source_ha, basin.source_covered_ha, "split area")
        for name in ("stat_kg_yr", "managed_kg_yr", "plet_kg_yr"):
            _close(basin[name].sum(), groups[name].sum(), name + " area allocation")
        basins.append(basin.drop(columns="source_ha").reset_index().assign(pollutant=pol))
    return pd.concat(classes), pd.concat(basins), pd.DataFrame(trials), stats, physics, changes


def _source_checks(hucs, pieces, cases, rates, reference):
    """Check all annual sources and keep their physical boundaries explicit.

    Parameters
    ----------
    hucs : pandas.DataFrame
        Mapped areas of represented and omitted land.
    pieces : pandas.DataFrame
        Intersected source parcels.
    cases : dict
        Deterministic evaluator results with and without illustrative sources.
    rates : pandas.DataFrame
        Uniform statistical pathway rates.
    reference : pandas.DataFrame
        Observed Ohio surface nutrient comparisons.

    Returns
    -------
    dict
        Checked CSV tables keyed by output stem.
    """
    water, climate = reconstruct(cases["plet"], pieces)
    classes, basins, trials, stats, physics, changes = source_tables(pieces, hucs, water, rates, reference)
    left, animals_left = _balances("statistical", cases["stat"], cases["stat_animals"], water.area_ha,
                                  stats, (cases["managed"], changes))
    right, animals_right = _balances("plet_rusle", cases["plet"], cases["plet_animals"], water.area_ha,
                                    physics)
    return dict(source_balance=pd.DataFrame(left + right), source_scope=pd.read_csv(SOURCES / "source_scope.csv"),
                land_classes=classes, huc_sources=basins,
                parcel_water_and_mass=water.reset_index(), rainfall_pairs=climate, ohio_outlets=ohio_water(),
                managed_comparison=trials, animal_balance=pd.concat([animals_left, animals_right]))


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    """Run the five deterministic source studies and independent checks.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Temporary output factory.

    Returns
    -------
    pathlib.Path
        Completed source report.
    """
    output = tmp_path_factory.mktemp("annual") / "sources"
    output.mkdir()
    cases = {key: _untreated(key, output / "studies" / key) for key in CASES}
    tables = _source_checks(*footprints(), cases, control_rates(), references())
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False, float_format="%.14g", mode="x")
    return output


def test_retained_source_studies(report):
    """Trace each published annual total to one detailed zero-placement record.

    Parameters
    ----------
    report : pathlib.Path
        Output containing the studies and reconstructed source ledger.
    """
    cases = {
        "stat": ("statistical", "background"),
        "stat_animals": ("statistical", "illustrative_animals"),
        "managed": ("statistical", "managed_surface"),
        "plet": ("plet_rusle", "background"),
        "plet_animals": ("plet_rusle", "illustrative_animals"),
    }
    ledger = pd.read_csv(report / "source_balance.csv").set_index(["formulation", "case", "pollutant"])
    assert {p.name for p in (report / "studies").iterdir()} == set(cases)
    for case, labels in cases.items():
        folder = report / "studies" / case
        plan, _ = load_completed_study(folder)
        assert plan["execution"]["retention"] == "detailed"
        assert (folder / "study.yaml").read_bytes() == STUDIES[case].read_bytes()
        assert yaml.safe_load((folder / "analysis.yaml").read_text(encoding="utf-8"))["analysis_mode"] == "records"
        result = load_retained_stream_results(folder / "runs/untreated")
        assert result.configuration["factory"] == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert result.configuration["diagnostics"] is True
        assert result.strategy["max_placements"] == 0 and result.inventories[1]["placements"] == []
        record, = result.records
        assert record["total_cost_usd"] == 0
        tables = record["diagnostics"]["tables"]
        assert not tables["bmps"] and len(tables["parcels"]) == 2563
        assert bool(tables.get("afo_operation_budgets")) == case.endswith("_animals")
        assert bool(tables.get("load_parameters")) == case.startswith("plet")
        for pol in ("TN", "TP", "TSS"):
            point = record["values"][pol + "_export"]["1"]
            assert point["baseline"] == point["scenario"] and point["change"] == 0
            assert ledger.at[(*labels, pol), "model_kg_yr"] == pytest.approx(point["baseline"], rel=1e-12)


@pytest.mark.parametrize("case", ["treatment", "recovery", "coverage"])
def test_livestock_programs(tmp_path, case):
    """Reconcile animal sources, paired inputs and the actual treatment footprint.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output directory for the installed annual model.
    case : str
        Direct treatment, additional collection or incomplete coverage.
    """
    output = tmp_path / case
    run_study(records_ROOT / "livestock" / f"study_{case}.yaml", output)
    coverage = case == "coverage"
    hosts = {"1": "AFO_DEMO_01", "3": "AFO_DEMO_02"}
    receivers = {"1", "3", "4"}
    plans = {"untreated": ({}, set()), "facilities": (hosts, set()),
             "fields": ({}, receivers), "combined": (hosts, receivers)}
    if coverage:
        expanded = {**hosts, "6": "AFO_EXTRA"}
        plans["combined_three_lots"] = (expanded, receivers)
        plans["all_sites"] = (expanded, receivers | {"6"})
    paired, failures, recoveries, assignments = {}, {}, {}, set()
    for name, (lots, fields) in plans.items():
        result = load_retained_stream_results(output / "runs" / name)
        placements = result.inventories[1]["placements"]
        assert len(placements) == len(lots) + len(fields)
        assert {p["pid"]: p["feature_id"] for p in placements if p["cps"] == 313} == lots
        assert {p["pid"] for p in placements if p["cps"] == 590} == fields
        assert len(result.records) == (16 if coverage else 1)
        for record in result.records:
            seed = record["evaluation_seed"]
            tables = record["diagnostics"]["tables"]
            budgets = {b["afo_id"]: b for b in tables["afo_operation_budgets"]}
            assert set(budgets) == set(hosts.values()) | ({"AFO_EXTRA"} if coverage else set())
            allocation = {(r["afo_id"], r["receiving_pid"]) for r in tables["afo_manure_assignments"]}
            if not coverage:
                assert {pid for _, pid in allocation} == receivers
            assignments.add(frozenset(allocation))
            assert allocation == paired.setdefault((seed, "receivers"), allocation)
            for bmp in tables["bmps"]:
                key = (seed, bmp["pid"], bmp["cps"])
                assert bmp["failed"] == failures.setdefault(key, bmp["failed"])
            for effect in tables.get("afo_manure_bmp_effects", []):
                fraction = effect["recovery_fraction"]
                assert fraction == recoveries.setdefault((seed, effect["afo_id"]), fraction)
            for op, b in budgets.items():
                if op not in lots.values() or case == "treatment":
                    assert b["final_collection_fraction"] == b["collection_fraction"]
                elif case == "recovery":
                    assert b["final_collection_fraction"] == pytest.approx(0.9)
                else:
                    assert b["collection_fraction"] < b["final_collection_fraction"] < 1
            assert record["values"]["TSS_export"]["1"]["scenario"] == 0
            for pol, direct, field in [("tn", .65, .30), ("tp", .60, .40)]:
                point = record["values"][pol.upper() + "_export"]["1"]
                for op, b in budgets.items():
                    for item in ("produced", "applied", "direct_runoff", "exported"):
                        v = b[f"{pol}_{item}_kg"]
                        assert v == paired.setdefault((seed, op, pol, item), v)
                    if op not in lots.values():
                        assert b[f"final_{pol}_direct_runoff_kg"] == b[f"{pol}_direct_runoff_kg"]
                    if op == "AFO_EXTRA" and "6" not in lots:
                        assert b[f"final_{pol}_exported_kg"] == pytest.approx(b[f"{pol}_exported_kg"], abs=1e-10)
                for prefix, quantity in (("", "baseline"), ("final_", "scenario")):
                    mass = fsum(b[f"{prefix}{pol}_{part}_kg"] for b in budgets.values()
                                for part in ("direct_runoff", "exported"))
                    assert point[quantity] == pytest.approx(mass, abs=1e-9)
                    assert all(abs(b[f"{prefix}{pol}_unexplained_kg"]) < 1e-9 for b in budgets.values())
                if not coverage:
                    # Both lots are supply limited. Recovery halves uncollected mass.
                    recovery = case == "recovery" and bool(lots)
                    lot_mass = fsum(b[f"{pol}_direct_runoff_kg"] for b in budgets.values())
                    field_mass = fsum(b[f"{pol}_exported_kg"] for b in budgets.values())
                    lot_mass *= (0.5 if recovery else 1) * (1 - direct if lots else 1)
                    field_mass *= (0.9 / 0.8 if recovery else 1) * (1 - field if fields else 1)
                    assert point["scenario"] == pytest.approx(lot_mass + field_mass)
                    rate, retained, exported = (.34, .75, .05) if pol == "tn" else (.092, .95, .02)
                    produced = (20 + 8) * 360 / 1000 * 365 * rate
                    baseline = produced * (.2 + .8 * .9 * retained * exported)
                    assert point["baseline"] == pytest.approx(baseline, abs=1e-9)
    assert (len(assignments) > 1) == coverage
    assert len({seed for seed, *_ in paired}) == (16 if coverage else 1)


def test_missing_herd_and_shared_receiver(tmp_path):
    """Separate omission of one herd from omission of its receiving parcel.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh study and combined report destinations.
    """
    source = records_ROOT / "livestock"
    analysis = tmp_path / "examples/east_fork/livestock/inventory_analysis.yaml"
    analysis.parent.mkdir(parents=True)
    shutil.copyfile(source / analysis.name, analysis)
    shared, inventories, production = {}, {}, {}
    passes = {}
    for case, head in (("omitted", 0), ("small", 15), ("large", 28)):
        out = tmp_path / "outputs/east_fork" / f"livestock_inventory_{case}"
        run_study(source / f"study_inventory_{case}.yaml", out)
        for plan in (["combined", "all_sites"] if head else ["combined"]):
            run = load_retained_stream_results(out / "runs" / plan)
            assert len(run.records) == 16
            assert run.inventories == inventories.setdefault(plan, run.inventories)
            local_increases = successes = 0
            for r in run.records:
                seed = r["evaluation_seed"]
                t = r["diagnostics"]["tables"]
                locations = t["afo_manure_assignments"]
                assert locations == shared.setdefault((seed, "assignment"), locations)
                budgets = {b["afo_id"]: b for b in t["afo_operation_budgets"]}
                extra = budgets["AFO_EXTRA"]
                tn, tp = (r["values"][p + "_export"] for p in ("TN", "TP"))
                successes += tn["total"]["scenario"] <= 140 and tp["total"]["scenario"] <= 35
                local_increases += tn["field_6"]["change"] > 0 or tp["field_6"]["change"] > 0
                for pol, values in (("tn", tn), ("tp", tp)):
                    mass = extra[f"{pol}_produced_kg"]
                    if head:
                        assert mass / head == pytest.approx(production.setdefault((seed, pol), mass / head))
                    else:
                        assert mass == 0
                    for boundary, when in (("baseline", "baseline"), ("scenario", "final")):
                        local = fsum(b[f"{when}_{part}_surface_kg_yr"] for b in t["afo_load_components"]
                                     if b["pid"] == "6" and b["pollutant"] == pol.upper()
                                     for part in ("direct_feedlot", "manure_field"))
                        assert values["field_6"][boundary] == pytest.approx(local, abs=1e-9)
                        prefix = "" if boundary == "baseline" else "final_"
                        total = fsum(b[f"{prefix}{pol}_{part}_kg"] for b in budgets.values()
                                     for part in ("direct_runoff", "exported"))
                        assert values["total"][boundary] == pytest.approx(total, abs=1e-9)
                    if plan == "combined":
                        # Only the extra herd's own release disappears when it is omitted.
                        missing = extra[f"{pol}_direct_runoff_kg"] + extra[f"{pol}_exported_kg"]
                        for point in ("total", "field_6"):
                            key = (seed, pol, point)
                            ref = shared.setdefault(key, values[point])
                            for quantity in ("baseline", "scenario"):
                                delta = values[point][quantity] - ref[quantity]
                                assert delta == pytest.approx(missing, abs=1e-9)
            assert local_increases == (7 if plan == "combined" else 0)
            passes[f"{case}_{plan}"] = successes
    assert len(production) == 32
    report = analyze_strategies(analysis, tmp_path / "decision_report.json")
    results = json.loads(report.read_text(encoding="utf-8"))["strategies"]
    assert {s["name"]: s["decisions"]["all_targets"]["attained"] for s in results} == passes
    assert passes["omitted_combined"] > passes["small_combined"] > passes["large_combined"]


def test_annual_export_and_animal_displacement(report):
    """Compare absolute scales and both signs of animal displacement.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    rows = pd.read_csv(report / "source_balance.csv")
    assert len(rows) == 15 and rows.residual_kg_yr.abs().max() < 1e-5
    totals = rows.pivot(index=["formulation", "case"], columns="pollutant", values="model_kg_yr")
    for key, expected in {
        ("statistical", "background"): [1230758.98, 63999.47, 12307589.83],
        ("statistical", "managed_surface"): [1244756.62, 65581.02, 12307589.83],
        ("statistical", "illustrative_animals"): [1231040.44, 64071.66, 12307564.83],
        ("plet_rusle", "background"): [960372.15, 259125.05, 362312313.16],
        ("plet_rusle", "illustrative_animals"): [960654.22, 259196.86, 362311580.04],
    }.items():
        np.testing.assert_allclose(totals.loc[key, ["TN", "TP", "TSS"]], expected, rtol=0, atol=.05)
    animals = pd.read_csv(report / "animal_balance.csv")
    assert len(animals) == 8 and animals.direct_limited.all()
    assert animals.closure_error_kg_yr.abs().max() < 1e-8
    np.testing.assert_allclose(animals.produced_kg_yr, animals.offsite_kg_yr + animals.handling_loss_kg_yr
                               + animals.applied_kg_yr + animals.uncollected_residual_kg_yr
                               + animals.direct_runoff_kg_yr)
    lots = rows[rows.case == "illustrative_animals"]
    np.testing.assert_allclose(lots.background_kg_yr - lots.displaced_kg_yr
                               + lots.feedlot_kg_yr + lots.manure_field_kg_yr, lots.model_kg_yr)
    assert lots.loc[lots.pollutant == "TSS", "displaced_kg_yr"].min() == pytest.approx(25.)


def test_class_and_subwatershed_mass(report):
    """Require complete classes, physical splits and geographically limited changes.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    groups = pd.read_csv(report / "land_classes.csv")
    basins = pd.read_csv(report / "huc_sources.csv", dtype={"huc12": str})
    assert len(groups) == 21 and len(basins) == 54
    assert not groups.duplicated(["land_cover", "hsg", "pollutant"]).any()
    np.testing.assert_allclose(groups.groupby("pollutant").hosts.sum(), 2563)
    np.testing.assert_allclose(groups.groupby("pollutant").area_ha.sum(), 49230.35933)
    np.testing.assert_allclose(groups.plet_kg_yr, groups.plet_runoff_kg_yr + groups.plet_sediment_kg_yr
                               + groups.plet_groundwater_kg_yr)
    np.testing.assert_allclose(groups.managed_kg_yr, groups.managed_surface_kg_yr + groups.stat_shallow_kg_yr
                               + groups.stat_deep_kg_yr)
    for name in ("stat_kg_yr", "managed_kg_yr", "plet_kg_yr"):
        np.testing.assert_allclose(basins.groupby("pollutant")[name].sum(), groups.groupby("pollutant")[name].sum())
    same = basins[(basins.huc12 != "050902021102") | (basins.pollutant == "TSS")]
    np.testing.assert_allclose(same.stat_kg_yr, same.managed_kg_yr)
    focus = basins[basins.huc12 == "050902021102"].set_index("pollutant")
    np.testing.assert_allclose(focus.transfer_ha, 3635.751, rtol=0, atol=.05)
    assert focus.loc["TP", "managed_kg_yr"] == pytest.approx(8233.8324, abs=.05)
    phosphorus = groups[groups.pollutant == "TP"]
    assert phosphorus.plet_sediment_kg_yr.sum() / phosphorus.plet_kg_yr.sum() == pytest.approx(.861095, abs=1e-5)


def test_annual_water_and_forcing(report):
    """Reconcile all water depths with the selected climate cases.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    water = pd.read_csv(report / "parcel_water_and_mass.csv")
    pairs = pd.read_csv(report / "rainfall_pairs.csv", dtype={"huc12": str})
    assert len(water) == water.pid.nunique() == 2563
    assert len(pairs) == 78 and pairs.selected.sum() == 18
    assert pairs.identity_residual_mm.abs().max() < 1e-8
    assert (water.residual_mm >= 0).all()
    np.testing.assert_allclose(water.precipitation_mm, water.runoff_mm + water.recharge_mm + water.residual_mm)
    for col, expected in [("runoff", 89480922.11), ("recharge", 145451694.72)]:
        assert (water[col + "_mm"] * water.area_ha).sum() * 10 == pytest.approx(expected, abs=.1)
        assert pairs.loc[pairs.selected, col + "_m3_yr"].sum() == pytest.approx(expected, abs=.1)
    for huc, low, high in [("050902021005", 167.33, 179.28), ("050902021101", 174.10, 186.54)]:
        runoff = pairs[pairs.huc12 == huc].runoff_mm
        assert len(runoff) == 31
        np.testing.assert_allclose([runoff.min(), runoff.max()], [low, high], atol=.01)


def test_managed_rates_and_partial_field(tmp_path):
    """Replace only the surface nutrient fraction within a partial host.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New formulation directory parent.
    """
    means = references()
    assert means.loc["109", "tn_kg_ha_yr"] == pytest.approx((5.9 + .5) / 2)
    assert means.loc["pooled", "tp_kg_ha_yr"] == pytest.approx(.825)
    assert means.loc["pooled", "tn_kg_ha_yr"] == pytest.approx(11.35)
    pieces = pd.DataFrame({"pid": ["1", "1", "2"], "source_ha": [3., 7., 1.], "transfer_ha": [2., 0., 0.]})
    folder = tmp_path / "case"
    rates = control_rates()
    prepare_transfer(folder, pieces, rates, means.loc["pooled"])
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db:
        overrides = db.execute("""SELECT pid, pollutant, pathway, value FROM input_pollutant_load_rate
                                   WHERE pid IS NOT NULL ORDER BY pollutant""").fetchall()
        assert db.execute("SELECT count(*) FROM input_pollutant_load_rate WHERE pid IS NULL").fetchone() == (9,)
    assert [row[:3] for row in overrides] == [(1, "TN", "surface"), (1, "TP", "surface")]
    np.testing.assert_allclose([r[3] for r in overrides], [7.5 * .8 + 11.35 * .2, .39 * .8 + .825 * .2])
    config = yaml.safe_load((folder / "formulation.yaml").read_text(encoding="utf-8"))
    assert "animal_operations" not in config and "pollutant_load_rate_pathway_fractions" not in config
    pieces.loc[0, "transfer_ha"] = 11.
    with pytest.raises(ValueError, match="transfer area"):
        prepare_transfer(tmp_path / "invalid", pieces, rates, means.loc["pooled"])


def test_independent_ohio_records():
    """Preserve complete years, field outlets, leap days and analytical boundaries."""
    data = (SOURCES / "ecb_wq_daily.csv").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == "f418194fdc83eac54f4698d99888b44cf9738040a0158de07a68c8ebda11d7e1"
    annual = ohio_water()
    assert annual.groupby("water_path").size().to_dict() == {"surface": 20, "tile": 20}
    assert annual.loc[annual.year == 2020, "days"].eq(366).all()
    assert annual.loc[annual.outlet == "C1", "year"].tolist() == [2021, 2022]
    assert annual.loc[annual.water_path == "surface", "discharge_mm"].mean() == pytest.approx(40.20871)


def test_missing_mass_and_overwrite_fail_closed(tmp_path):
    """Fail on a lost parcel contribution or a reused destination.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory which already exists.
    """
    for bad in (np.nan, np.inf, 9.):
        with pytest.raises(ValueError, match="budget mismatch"):
            _close([bad], [10.], "test")
    with pytest.raises(FileExistsError):
        prepare_transfer(tmp_path, pd.DataFrame(dict(pid=['1'], source_ha=[1.], transfer_ha=[0.])),
                         control_rates(), references().loc['pooled'])


def test_source_inventory_and_reference_records():
    """Keep explicit omissions and traceability for the external sensitivity."""
    scope = pd.read_csv(SOURCES / "source_scope.csv")
    assert scope.term.is_unique and not scope.isna().any().any()
    sources = pd.read_csv(SOURCES.parent / "evidence/source_guide.csv")
    assert {key for ids in scope.evidence for key in ids.split()} <= set(sources.id)
    unknown = set(scope.loc[scope.status == "unknown", "term"])
    assert {"Actual livestock and manure", "Permitted discharges", "Septic systems",
            "Streambanks and gullies", "Channels and lakes", "Open water"} <= unknown
    data = (SOURCES / "coshocton_surface.csv").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == "1aaba2be6f3a7a666f83864356884f55fc67891c403aab6fd62a7775150f60a4"


def test_rain_and_mass_components():
    """Close a two-hectare hand calculation with half the erosion delivered."""
    # One inch of retention and one inch of rainfall give half an inch of
    # runoff. Forty effective events yield 508 mm and 254 mm infiltration.
    p = dict(annual_precip_in=50, rain_correction_fraction=.8, rain_days=80,
             runoff_day_fraction=.5, avg_rain_in=1, event_rainfall_in=1,
             cn=1000 / 11, ia_ratio=0, event_runoff_in=.5, annual_storm_runoff_in=20,
             annual_runoff_in=20, runoff_multiplier=1, infiltration_fraction=.25,
             groundwater_multiplier=1, annual_infiltration_in=10, land_cover="cropland",
             concentration_tn_mg_l=2, concentration_tp_mg_l=.3,
             groundwater_concentration_tn_mg_l=1.5, groundwater_concentration_tp_mg_l=.1,
             # Exactly one short ton of gross erosion per hectare.
             r=10, k=.2, ls=1, c=.40468564224, p=.5, sediment_multiplier=1,
             sdr=.5, sediment_delivery_multiplier=1, sediment_load_rate_kg_ha_yr=453.59237,
             sediment_n_pct=1, sediment_p_pct=.5, enrichment_ratio=2,
             load_multiplier_tn=1, load_multiplier_tp=1, load_multiplier_tss=1,
             surface_tn_load_rate_kg_ha_yr=19.2318474, subsurface_tn_load_rate_kg_ha_yr=3.81,
             surface_tp_load_rate_kg_ha_yr=6.0599237, subsurface_tp_load_rate_kg_ha_yr=.254,
             surface_tss_load_rate_kg_ha_yr=453.59237, subsurface_tss_load_rate_kg_ha_yr=0)
    row = _reconstruct("1", p, 2, [])
    assert row["residual_mm"] == pytest.approx(508)
    assert row["gross_erosion_kg_yr"] == pytest.approx(1814.36948)
    assert row["tss_bound_kg_yr"] == pytest.approx(907.18474)
    assert row["tn_runoff_kg_yr"] == pytest.approx(20.32)
    assert row["tp_bound_kg_yr"] == pytest.approx(9.0718474)
    assert row["tn_groundwater_kg_yr"] == pytest.approx(7.62)
    with pytest.raises(ValueError, match="rainfall identity"):
        _reconstruct("1", dict(p, runoff_day_fraction=.7), 2, [])
    with pytest.raises(ValueError, match="tp surface"):
        _reconstruct("1", dict(p, sediment_p_pct=0), 2, [])


def test_category_water_weighting():
    """Contrast two equally sized urban categories with unequal flow volumes."""
    # Depths of one inch and half an inch give the first category 2/3
    # of runoff. Its 1 mg/L and the other's 4 mg/L yield 2 mg/L overall.
    categories = [
        dict(category=i, area_fraction=.5 if i < 2 else 0, impervious_fraction=i == 0,
             cn_b=100 if i == 0 else 1000 / 11, tn_mg_l=1 if i == 0 else 4,
             tp_mg_l=.1, tss_mg_l=80) for i in range(9)
    ]
    p = dict(urban_pervious_fraction=.5, urban_pervious_infiltration_fraction=.3,
             infiltration_fraction=.15, hsg="B", ia_ratio=0, concentration_tn_mg_l=2,
             concentration_tp_mg_l=.1, concentration_tss_mg_l=80)
    event, fraction, fluxes = _urban_fluxes("2", p, categories, 25.4)
    assert event == pytest.approx(19.05)
    assert fraction == pytest.approx(.15)
    assert fluxes["tn"] == pytest.approx(38.1)
    with pytest.raises(ValueError, match="tn urban flux"):
        _urban_fluxes("2", dict(p, concentration_tn_mg_l=2.5), categories, 25.4)


def test_initial_abstraction():
    """No water runs off before initial abstraction is met."""
    assert _event_mm(25.4, 50, .2) == 0
    assert _event_mm(0, 100, 0) == 0


def test_east_fork_pairs_keep_both_workbook_constraints():
    """Preserve annual precipitation and event depth for every candidate."""
    book = read_initial_plet_export(ROOT / "reference/EastFork_plet_inputs.xlsx")
    ambiguous = {"050902021005", "050902021101"}
    assert len(book) == 18 and ambiguous <= set(book.huc_id)
    for row in book.itertuples(index=False):
        annual = 25.4 * row.annual_precip_in
        event = 25.4 * row.avg_rain_in
        pairs = rain_pairs(annual, row.rain_days, event)
        if row.huc_id in ambiguous:
            assert pairs == [(2 * day / 1000, day / 1000) for day in range(420, 451)]
        else:
            assert len(pairs) == 1
        for correction, fraction in pairs:
            effective_days = row.rain_days * fraction
            assert annual * correction == pytest.approx(effective_days * event, abs=1e-8)


def test_rain_pair_search_rejects_invalid_or_incompatible_inputs():
    """Never silently fall back to an arbitrary correction pair."""
    with pytest.raises(ValueError, match="positive finite"):
        rain_pairs(1100., 0., 15.)
    with pytest.raises(ValueError, match="No compatible"):
        rain_pairs(1100., 150., 100.)


def test_feedlot_runoff_in_millimetres():
    """At event rainfall equal to storage, half the event becomes runoff."""
    storage_mm = 25400 / 91 - 254
    annual_mm = storage_mm * 60 / .9
    assert _feedlot_runoff({"paved_pct": 0}, {}, annual_mm) == pytest.approx(30 * storage_mm)


def test_application_and_export_are_nested(monkeypatch):
    """Keep uncollected mass separate and count only field release as a source.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Replace fixed control inputs with one synthetic cohort.
    """
    # One 1000 kg animal excretes 1 kg N and 0.2 kg P per day.
    cohort = pd.DataFrame([dict(species="test", count=1., factor_tn=1., factor_tp=1.)], index=["a"])
    management = pd.DataFrame([dict(collection_fraction=.8, export_fraction=.5,
                                    n_retention_fraction=.5, p_retention_fraction=1.,
                                    tn_surface_export_fraction=.1, tp_surface_export_fraction=.1)],
                              index=["a"])
    factors = pd.DataFrame([dict(representative_mass_kg=1000., tn_kg_1000kg_day=1.,
                                 tp_kg_1000kg_day=.2)], index=["test"])
    monkeypatch.setitem(animal_budget.__globals__, "_reference", lambda _: (cohort, management, factors, 0.))
    op = dict(afo_id="a", pid="4", feedlot_area_ha=.1, paved_pct=10)
    field = dict(afo_id="a", host_pid="4", receiving_pid="4", eligible_area_ha=.9,
                 runoff_adjusted_export=False, tn_applied_kg=73., tp_applied_kg=29.2,
                 tn_exported_kg=7.3, tp_exported_kg=2.92)
    budget = dict(afo_id="a", receiver_count=1, tn_produced_kg=365., tp_produced_kg=73.,
                  tn_collected_kg=292., tp_collected_kg=58.4, tn_offsite_kg=146., tp_offsite_kg=29.2,
                  tn_handling_loss_kg=73., tp_handling_loss_kg=0., tn_applied_kg=73., tp_applied_kg=29.2,
                  tn_exported_kg=7.3, tp_exported_kg=2.92, tn_direct_demand_kg=0., tp_direct_demand_kg=0.,
                  tn_direct_runoff_kg=0., tp_direct_runoff_kg=0., tn_uncollected_residual_kg=73.,
                  tp_uncollected_residual_kg=14.6)
    components = [dict(pid="4", pollutant=pol, baseline_direct_feedlot_surface_kg_yr=0.,
                       baseline_manure_field_surface_kg_yr=mass) for pol, mass in (("TN", 7.3), ("TP", 2.92))]
    tables = dict(afo_load_components=components, afo_mass_ledger=[field], afo_operation_budgets=[budget])
    result = animal_budget(tables, [op], {"4": 1.})
    assert result.source_kg_yr.tolist() == pytest.approx([7.3, 2.92])
    assert result.closure_error_kg_yr.abs().max() < 1e-8
    assert not result.direct_limited.any()
    with pytest.raises(ValueError, match="area mismatch"):
        animal_budget(tables, [op], {"4": .9})
    components[0]["baseline_manure_field_surface_kg_yr"] *= 2
    with pytest.raises(ValueError, match="manure_field mismatch"):
        animal_budget(tables, [op])


def test_matched_balance_inputs(tmp_path):
    """Preflight every relocated case and replay the deterministic statistical control.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh input and output directories.
    """
    source = tmp_path / "source"
    assert len(prepare_balance(source)) == 6
    assert not (source / "source_balance.csv").exists()
    inputs = tmp_path / "moved"
    shutil.move(source / "inputs", inputs)
    modes = ("deterministic", "stochastic")
    cases = {f"{model}_{mode}_{delivery}" for mode in modes
             for model, delivery in (("statistical", "unit_control"), ("plet_rusle", "unit_control"),
                                     ("plet_rusle", "huc_area"))}
    assert {path.parent.name for path in inputs.glob("*/study.yaml")} == cases
    for case in cases:
        folder = inputs / case
        _, _, plan, _, factory = prepare_study(folder / "study.yaml", tmp_path / case)
        assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert plan["execution"]["retention"] == "detailed"
        strategy, = plan["strategies"]
        assert Path(strategy["inventory_source"]) == inputs / "cover"
        assert strategy["inventory_ids"] == [1]
        evaluation = read_config(folder / "evaluation.yaml")
        assert evaluation["diagnostics"] and evaluation["evaluation_base_seed"] == SEED
        if case.startswith("plet_rusle"):
            with closing(sqlite3.connect(folder / "parcels.gpkg")) as db:
                values = db.execute("SELECT pid,value FROM input_sediment_delivery_ratio").fetchall()
            assert [v for pid, v in values if pid is None] == [1.]
            overrides = [v for pid, v in values if pid is not None]
            if case.endswith("huc_area"):
                assert len(set(overrides)) == 18 and .124 < min(overrides) <= max(overrides) < .164
            else:
                assert not overrides

    # Independently run the checked-in YAML and a moved, generated input directory.
    reference = load_inventory_source(inputs / 'cover').read_inventory(1)[0]
    results = []
    for name, study in (("control", BALANCE), ("replay", inputs / "statistical_deterministic_unit_control")):
        out = tmp_path / name
        run_study(study / "study.yaml", out)
        result = load_retained_stream_results(out / "runs/cover_20")
        assert result.inventories == {1: reference}
        record, = result.records
        assert len(record["diagnostics"]["tables"]["bmps"]) == 20
        assert record["evaluation_seed"] == experiment_evaluation_seed(SEED, 1, 1, 1)
        assert record["values"]["TP_export"]["1"]["change"] == pytest.approx(-89.49537645, abs=1e-5)
        results.append(record["values"])
    assert results[0] == results[1]
    # The standalone stream can be intact while the preparation used for
    # labelling it changes. Reject even a change that leaves YAML values intact.
    source = inputs / "statistical_deterministic_unit_control"
    verify_case(source / "study.yaml", tmp_path / "replay")
    with (source / "evaluation.yaml").open("a", encoding="utf-8") as stream:
        stream.write("# changed after execution\n")
    with pytest.raises(ValueError, match="identity"):
        verify_case(source / "study.yaml", tmp_path / "replay")
