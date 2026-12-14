"""Independently reconcile the two illustrative East Fork livestock operations."""

from collections import defaultdict
from contextlib import closing
from math import fsum, isclose
from pathlib import Path
import sqlite3

import pandas as pd


def _check(actual, expected, label):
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
    folder = Path(__file__).resolve().parents[1] / "examples/east_fork" / mode / "deterministic"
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
                _check(field["eligible_area_ha"], areas[pid] - footprints.get(pid, 0.), f"{pid} area")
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
                _check(field[f"{pol}_applied_kg"], share, f"{key} {pid} {pol} application")
                _check(field[f"{pol}_exported_kg"], release, f"{key} {pid} {pol} export")
                sources[pid, pollutant, "manure_field"] += release
            density = animal["count"] * animal[f"factor_{pol}"] * .40468564224 / footprints[host]
            demand = runoff * footprints[host] * .01 * max_mg_l * min(density / 100, 1.)
            supply = produced - collected
            direct = min(demand, supply)
            sources[host, pollutant, "direct_feedlot"] += direct
            unused = supply - direct
            # Field runoff is a subset of application, never another destination.
            residual = produced - fsum((offsite, loss, applied, direct, unused))
            _check(residual, 0., f"{key} {pol} closure")
            flows = dict(produced=produced, collected=collected, offsite=offsite,
                         handling_loss=loss, applied=applied, direct_demand=demand,
                         direct_runoff=direct, uncollected_residual=unused)
            for name, mass in {**flows, "exported": exported}.items():
                _check(budget[f"{pol}_{name}_kg"], mass, f"{key} {pol} {name}")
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
            _check(record[f"baseline_{source}_surface_kg_yr"], expected, f"{pair} {source}")
        for name, value in record.items():
            if name.startswith("baseline_") and "subsurface" in name:
                _check(value, 0., f"{pair} {name}")
    if sources:
        raise ValueError("Missing operation components on a host or receiving parcel")
