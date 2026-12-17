"""Reconstruct East Fork annual source budgets before new interventions."""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_landscape import ROOT
from scripts.east_fork_source_animals import animal_budget
from scripts.east_fork_source_climate import climate_sensitivity
from scripts.east_fork_source_figure import draw_sources
from scripts.east_fork_source_transfer import (
    SOURCES, control_rates, footprints, ohio_water, references,
)
from scripts.east_fork_source_water import water_budget


STUDIES = ROOT / "science/sources"
CASES = ("stat", "stat_animals", "plet", "plet_animals", "managed")
PLET = ROOT / "plet_rusle/deterministic"
POLLUTANTS = ("TN", "TP", "TSS")


@dataclass
class Baseline:
    """Retain the export, host areas and corresponding diagnostic records."""

    values: dict
    tables: dict
    areas: dict
    operations: list


def _close(actual, expected, label):
    """Reject nonfinite results and discrepancies above numerical tolerance.

    Parameters
    ----------
    actual : array_like
        Reported quantity.
    expected : array_like
        Independent reconstruction in the same units.
    label : str
        Diagnostic description.
    """
    if (not np.isfinite(actual).all() or not np.isfinite(expected).all()
            or not np.allclose(actual, expected, rtol=1e-10, atol=1e-7)):
        raise ValueError(f"Source budget mismatch for {label}")


def evaluate(case, output):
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
    run_study(STUDIES / f"study_{case}.yaml", output)
    run = load_retained_stream_results(output / "runs/untreated")
    record, = run.records
    tables = record["diagnostics"]["tables"]
    if run.inventories[1]["placements"] or record["bmp_count"] or record["total_cost_usd"] or tables["bmps"]:
        raise ValueError("Unexpected intervention in source study")
    areas = {row["pid"]: row["area_ha"] for row in run.strategy["parcels"]}

    # The independent accounting checks need the original delivery and feedlot assumptions.
    path = STUDIES / run.configuration["input_files"]["model_config"]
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


def report(hucs, pieces, cases, rates, reference):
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


def run(output):
    """Create a complete offline comparison in a new output directory.

    Parameters
    ----------
    output : pathlib.Path
        New directory for the annual source budget.
    """
    if output.exists():
        raise FileExistsError(f"Choose a fresh directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    hucs, pieces = footprints()
    rates, reference = control_rates(), references()
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "sources"
        stage.mkdir()
        cases = {}
        for case in CASES:
            print(f"Running source study {case}", flush=True)
            cases[case] = evaluate(case, stage / "studies" / case)
        tables = report(hucs, pieces, cases, rates, reference)
        draw_sources(tables, stage / "source_comparison.svg")
        for name, table in tables.items():
            table.to_csv(stage / f"{name}.csv", index=False, float_format="%.14g")
        stage.rename(output)


def main():
    """Generate the source checks without modifying any distributed study."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh report directory")
    args = parser.parse_args()
    run(args.output)
    print(f"Verified annual sources for the represented parcels in {args.output}")
    print("Whole-watershed validation remains open. See examples/east_fork/sources/readme.md.")


if __name__ == "__main__":
    main()
