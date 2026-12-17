"""Build a portable, crop-only East Fork comparison and check the saved annual results."""

from contextlib import closing
from math import fsum
import shutil
import sqlite3

import geopandas as gpd
import pandas as pd
import yaml

from basin_bmp_sim.analysis.attributed_trajectories import trajectory
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES, INPUT_SCHEMA_VERSION
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_landscape import HA, ROOT, landscape
from scripts.east_fork_matched import CODES, paired_inventories
from scripts.east_fork_source_transfer import STAT, control_rates
from scripts.east_fork_sources import PLET, POLLUTANTS, _close
from scripts.east_fork_transport_routes import drainage


CASES = ("control", "surface_only", "plet_surface")


def crop_units():
    """Recover the same ten hosts and dissolve their cultivated pieces by parent ID.

    Returns
    -------
    tuple
        Projected crop polygons and hectares on the original, cultivated and tile screens.
    """
    hosts = {tuple(int(p["pid"]) for p in inv["placements"]) for inv in paired_inventories(1)}
    if len(hosts) != 1:
        raise ValueError("Expected one common field selection")
    ids = hosts.pop()
    hucs, pieces, _, mask = landscape(all_crops=True)
    _, fields = drainage(hucs, pieces, mask)
    areas = fields.groupby("pid")[["source_ha", "candidate_ha", "tile_crop_ha"]].sum()
    areas = areas.loc[list(map(str, ids))].rename(columns={"candidate_ha": "crop_ha"})
    selected = mask.loc[mask.pid.isin(ids), ["pid", "geometry"]].dissolve("pid").loc[list(ids)]
    if not selected.is_valid.all() or (selected.area <= 0).any():
        raise ValueError("Every selected cropped unit needs a valid positive footprint")
    _close(selected.area.to_numpy() / HA, areas.crop_ha, "dissolved crop units")
    return selected.reset_index(), areas


def _geometry(folder, units):
    """Write independent in-field units and a common accounting point.

    Parameters
    ----------
    folder : pathlib.Path
        New input directory.
    units : geopandas.GeoDataFrame
        Dissolved crop geometry carrying each parent pid.
    """
    shutil.copyfile(STAT / "domain.gpkg", folder / "domain.gpkg")
    # Exclude full-domain outlet target statistics from the crop-only experiment.
    outlet = gpd.read_file(STAT / "outlets.gpkg", layer="outlets")
    outlet[["oid", "geometry"]].to_file(folder / "outlets.gpkg", layer="outlets", engine="pyogrio")
    package = folder / "parcels.gpkg"
    units.to_file(package, layer="parcels", engine="pyogrio", FID="pid", index=False)
    with closing(sqlite3.connect(package)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE model_input_schema (schema_version INTEGER NOT NULL)")
        db.execute("INSERT INTO model_input_schema VALUES (?)", (INPUT_SCHEMA_VERSION,))
        db.execute("CREATE TABLE parcel_down (id INTEGER PRIMARY KEY, pid INTEGER, pid_down INTEGER)")
        db.execute("CREATE TABLE parcel_outlets (id INTEGER PRIMARY KEY, pid INTEGER UNIQUE REFERENCES parcels(pid), "
                   "oid TEXT NOT NULL)")
        db.execute("INSERT INTO parcel_outlets(pid, oid) SELECT pid, '1' FROM parcels")
        db.execute("CREATE TABLE input_pollutant_load_rate (id INTEGER PRIMARY KEY, pid INTEGER, "
                   "pollutant TEXT, value REAL, units TEXT)")
        tables = ["parcel_down", "parcel_outlets", "input_pollutant_load_rate"]
        db.executemany("INSERT INTO input_pollutant_load_rate(pollutant, value, units) "
                       "VALUES (?, ?, 'kg/ha/year')", control_rates().sum(axis=1).items())
        for name in GPKG_DELIVERY_RATIO_TABLES.values():
            db.execute(f"CREATE TABLE {name} (id INTEGER PRIMARY KEY, pid INTEGER, oid TEXT, value REAL, units TEXT)")
            db.execute(f"INSERT INTO {name} (value, units) VALUES (1, 'fraction')")
            tables.append(name)
        db.executemany("INSERT INTO gpkg_contents(table_name, data_type, identifier) VALUES (?, 'attributes', ?)",
                       [(name, name) for name in tables])


def responses():
    """Isolate treatment pathways from changes in source loads and delivery.

    Returns
    -------
    dict
        Three signed efficiency tables in the statistical formulation's input format.
    """
    raw = pd.read_csv(STAT / "bmp_efficiency.csv")
    table = raw.loc[raw.cps.isin(CODES), ["cps", "pollutant", "pathway", "value", "units"]].copy()
    keys = ["cps", "pollutant"]
    plet = pd.read_csv(PLET / "bmp_efficiency.csv").rename(columns=str.lower)
    surface = plet[plet.pathway.str.lower() == "surface"].set_index(keys).value
    keep = table.pathway == "surface"
    single = table.copy()
    single.loc[~keep, "value"] = 0.
    transfer = single.copy()
    transfer.loc[keep, "value"] = surface.loc[pd.MultiIndex.from_frame(single.loc[keep, keys])].to_numpy()
    return dict(control=table, surface_only=single, plet_surface=transfer)


def build(folder, units, prices):
    """Create three standard study definitions that differ only in treatment response.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh destination with an existing parent directory.
    units : geopandas.GeoDataFrame
        Cultivated geometry from the matched experiment.
    prices : pandas.DataFrame
        Nominal rates by practice and cost case, including the selected public payments.

    Returns
    -------
    dict
        Response inputs by case for the independent mass calculation.
    """
    folder.mkdir()
    _geometry(folder, units)
    shutil.copyfile(ROOT / "practices/portable.txt", folder / "README.txt")
    rates = prices[prices.case == "fy25_eqip"]
    for column in ("resource", "public"):
        price = rates[["cps", f"{column}_usd_ha"]].rename(columns={f"{column}_usd_ha": "value"})
        price.assign(cost_component=f"fy25_{column}", unit="USD/ha").to_csv(
            folder / f"price_{column}.csv", index=False)

    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    for key in ("animal_operations", "feedlot_bmp_cps", "manure_loading"):
        del cfg[key]
    cfg["cps"] = list(CODES)
    # Unit exposure makes the signed pathway diagnostics available for all fields.
    cfg["bmp_exposure"] = [
        dict(cps=code, pollutant=pol, pathway=path, fraction=1.,
             efficiency_basis="conditional_on_susceptible_mass")
        for code in CODES for pol, paths in cfg["pollutant_load_rate_pathway_fractions"].items()
        for path in paths
    ]
    evaluation = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    evaluation["parameters"]["feedlot_practice_codes"] = []
    evaluation["diagnostics"] = True
    evaluation["experiment"]["inventory_ids"] = [1]
    study = yaml.safe_load((STAT / "study.yaml").read_text(encoding="utf-8"))
    study["execution"]["retention"] = "detailed"
    study["analysis"]["analysis_mode"] = "records"
    study["strategy_defaults"] = dict(schema_version=1, base_seed=42, n_realizations=1,
                                      max_placements=len(units), deterministic_design=True,
                                      cost_table="price_public.csv")
    study["strategies"] = [
        dict(name=f"cps_{code}", practices=[code],
             parcel_source=dict(path="parcels.gpkg", parcel_table="parcels", domain_path="domain.gpkg",
                                downstream_table="parcel_down", default_eligible_cps=[code]))
        for code in CODES
    ]
    tables = responses()
    for case, table in tables.items():
        cfg["bmp_efficiency"] = f"efficiency_{case}.csv"
        table.to_csv(folder / cfg["bmp_efficiency"], index=False)
        evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
        study["evaluation"] = f"evaluation_{case}.yaml"
        for key, data in (("formulation", cfg), ("evaluation", evaluation), ("study", study)):
            (folder / f"{key}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return tables


def run_response(folder, case, study, efficiency, *, exposure=None):
    """Run a fixed coefficient or exposure substitution on the original crop units.

    Parameters
    ----------
    folder : pathlib.Path
        Portable ten-unit inputs.
    case : str
        Unique suffix for the study, evaluation, formulation and efficiency table.
    study : dict
        Control study with the selected generated or saved alternatives.
    efficiency : pandas.DataFrame
        Signed efficiencies supplied to the packaged model.
    exposure : list of dict, optional
        Override unit exposure with parcel-specific susceptibility.

    Yields
    ------
    tuple
        Strategy name and verified retained results.
    """
    evaluation = read_config(folder / study["evaluation"])
    model = read_config(folder / evaluation["input_files"]["model_config"])
    if exposure is not None:
        model["bmp_exposure"] = exposure
        # The additional TP cases have no nitrogen objective.
        evaluation["targets"] = []
        evaluation.pop("trajectory", None)
        study = dict(study, analysis=dict(analysis_mode="records"))
    model["bmp_efficiency"] = f"efficiency_{case}.csv"
    efficiency.to_csv(folder / model["bmp_efficiency"], index=False)
    evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
    study = dict(study, evaluation=f"evaluation_{case}.yaml")
    for key, data in (("formulation", model), ("evaluation", evaluation), ("study", study)):
        (folder / f"{key}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    root = folder.parent / "studies" / case
    run_study(folder / f"study_{case}.yaml", root)
    for row in study["strategies"]:
        name = row["name"]
        yield name, load_retained_stream_results(root / "runs" / name)


def evaluate(folder, tables, areas):
    """Run the normal study engine and independently balance every retained placement.

    Parameters
    ----------
    folder : pathlib.Path
        Portable input directory.
    tables : dict
        Response tables keyed by study.
    areas : pandas.DataFrame
        Area of each crop unit keyed by original parcel ID.

    Returns
    -------
    tuple
        Paired results, pathway rates, physical inventories and ordered budget steps.
    """
    totals, terms, saved, prefixes = [], [], {}, []
    rates = control_rates()
    for case in CASES:
        result = folder.parent / "studies" / case
        run_study(folder / f"study_{case}.yaml", result)
        for code in CODES:
            data = load_retained_stream_results(result / "runs" / f"cps_{code}")
            record, = data.records
            inventory = data.inventories[record["realization_id"]]
            if inventory != saved.setdefault(str(code), inventory):
                raise ValueError("Price, placement or area changed across response cases")
            plans = inventory["placements"]
            if (len(plans) != len(areas) or {p["pid"] for p in plans} != set(areas.index)
                    or any(p["cps"] != code for p in plans)):
                raise ValueError("Expected one treatment per cropped unit for each practice")
            curve = trajectory(inventory, record)
            if curve["semantics"] != "sequential_model_states":
                raise ValueError("Expected retained annual states after each placement")
            hectares = 0.
            for i, cost in enumerate(curve["cost_usd"]):
                if i:
                    p = plans[i - 1]
                    _close(p["design"]["cost_quantity_ha"], areas.at[p["pid"], "crop_ha"], "priced area")
                    hectares += p["design"]["cost_quantity_ha"]
                avoided = {pol: -curve["changes"][pol + "_export"]["1"][i] for pol in POLLUTANTS}
                prefixes.append(dict(response=case, cps=str(code), count=i, crop_ha=hectares,
                                     public_usd=cost, **avoided))
            effects = tables[case].set_index(["cps", "pollutant", "pathway"]).value
            for pol in POLLUTANTS:
                key = pol + "_export"
                label = dict(response=case, cps=str(code), pollutant=pol)
                benefit = 0.
                for path, rate in rates.loc[pol].items():
                    fraction = effects.at[(code, pol, path)]
                    benefit += rate * fraction
                    observed = [r for r in record["diagnostics"]["tables"]["bmp_exposure"]
                                if r["pathway"] == path and r["pollutant"] == pol]
                    if len(observed) != len(plans):
                        raise ValueError("Missing crop pathway diagnostics")
                    supplied = fsum(r["design_kg_yr"] for r in observed) / hectares
                    removed = fsum(r["removed_kg_yr"] for r in observed) / hectares
                    _close([supplied, removed], [rate, rate * fraction], f"{key} {path}")
                    terms.append(dict(**label, pathway=path, baseline_kg_ha_yr=supplied,
                                      efficiency=fraction, avoided_kg_ha_yr=removed))
                for plan, impact in zip(plans, record["bmp_impacts"], strict=True):
                    if plan["placement_id"] != impact["placement_id"]:
                        raise ValueError("Unexpected order of placement effects")
                    _close(-impact["changes"][key]["1"], benefit * areas.at[plan["pid"], "crop_ha"], key)
                pair = record["values"][key]["1"]
                total = -pair["change"]
                _close(pair["baseline"], rates.loc[pol].sum() * areas.crop_ha.sum(), "baseline")
                _close(total, benefit * areas.crop_ha.sum(), "annual reduction")
                _close(total, avoided[pol], "final ordered reduction")
                totals.append(dict(**label, crop_ha=areas.crop_ha.sum(), baseline_kg_yr=pair["baseline"],
                                   scenario_kg_yr=pair["scenario"], avoided_kg_yr=total,
                                   booked_public_usd=inventory["total_cost_usd"]))
    if len({tuple(p["pid"] for p in inv["placements"]) for inv in saved.values()}) != 1:
        raise ValueError("Expected the same ordering of crop units across practices")
    return pd.DataFrame(totals), pd.DataFrame(terms), saved, pd.DataFrame(prefixes)
