"""Prepare crop polygons and portable, single-constituent annual delivery studies."""

from contextlib import closing
import shutil
import sqlite3

import geopandas as gpd
import pandas as pd
import yaml
from shapely import get_parts, union_all

from basin_bmp_sim.config.annual.geopackage_schema import INPUT_SCHEMA_VERSION
from scripts.east_fork_landscape import HA
from scripts.east_fork_matched import CODES
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_sources import _close


LEVELS = ("low_v", "central", "high_v")


def crop_partition(fields, mask, tiled):
    """Partition actual crop polygons at HUC and predicted drainage boundaries.

    Parameters
    ----------
    fields : pandas.DataFrame
        Selected host pieces with their original row IDs as index.
    mask, tiled : geopandas.GeoDataFrame
        Crop pixels and their intersection with the tile map.

    Returns
    -------
    geopandas.GeoDataFrame
        Positive, mutually exclusive in-field units with traceable host IDs.
    """
    rows = []
    crop = mask[mask.row_id.isin(fields.index)].dissolve("row_id")
    flagged = tiled[tiled.row_id.isin(fields.index)].dissolve("row_id")
    for key, field in fields.iterrows():
        if field.candidate_ha == 0:
            continue
        footprint = crop.at[key, "geometry"]
        overlap = flagged.at[key, "geometry"] if key in flagged.index else union_all([])
        parts = [(False, footprint.difference(overlap)), (True, overlap)]
        for tile, geom in parts:
            if not geom.area:
                continue
            geom = union_all([g for g in get_parts(geom) if g.area])
            if not geom.is_valid:
                raise ValueError("Invalid crop intersection")
            rows.append(dict(pid=len(rows) + 1, host_pid=field.pid, huc12=field.huc12,
                             harsha_screen=field.harsha_screen, tiled=tile, geometry=geom))
        _close(overlap.area / HA, field.tile_crop_ha, "tile partition")
    units = gpd.GeoDataFrame(rows, crs=mask.crs)
    _close(units.area.sum() / HA, fields.candidate_ha.sum(), "crop partition")
    _close(union_all(units.geometry).area / HA, fields.candidate_ha.sum(), "nonoverlapping crop")
    return units


def _outlets(screen, factors, control):
    """Specify parallel outlet links, with exactly one delivery factor on each.

    Parameters
    ----------
    screen : str
        Upstream, mixed or bypass location of the crop unit.
    factors : pandas.Series
        Fixed fractions for the single study pollutant.
    control : bool
        Include the lake alternatives only for the original source split.

    Returns
    -------
    dict
        Passage by accounting outlet. A zero excludes this unit from that outlet.
    """
    links = dict(field=1., regional=float(factors.ceap_ratio), reach=float(factors.one_day_passage))
    if control:
        for via in (0, 1):
            through = screen == "upstream" or (screen == "mixed" and via == 1)
            links[f"inlet_{via}"] = float(through)
            links[f"bypass_{via}"] = float(not through)
            for level in LEVELS:
                passage = float(factors[level])
                links[f"dam_{level}_{via}"] = passage if through else 0.
                links[f"downstream_{level}_{via}"] = passage if through else 1.
    if not all(0 <= value <= 1 for value in links.values()):
        raise ValueError("Invalid outlet passage")
    return links


def _package(path, units, pol, rates, links):
    """Write parcel inputs with explicit pathway rates and parallel reporting points.

    Parameters
    ----------
    path : pathlib.Path
        Fresh parcel package destination.
    units : geopandas.GeoDataFrame
        Selected disjoint crop areas.
    pol : str
        Single pollutant because the two nutrients share a delivery factor.
    rates, links : list
        Fixed pathway loads and passage rows keyed to the study units.
    """
    units.to_file(path, layer="parcels", engine="pyogrio", FID="pid", index=False)
    ratio = "input_sdr_s_to_o" if pol == "TSS" else "input_ndr_s_to_o"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE model_input_schema (schema_version INTEGER NOT NULL)")
        db.execute("INSERT INTO model_input_schema VALUES (?)", (INPUT_SCHEMA_VERSION,))
        db.execute("CREATE TABLE parcel_down (id INTEGER PRIMARY KEY, pid INTEGER, pid_down INTEGER)")
        db.execute("CREATE TABLE parcel_outlets (id INTEGER PRIMARY KEY, pid INTEGER, oid TEXT, UNIQUE(pid,oid))")
        db.executemany("INSERT INTO parcel_outlets(pid,oid) VALUES (?,?)", [(p, o) for p, o, v in links])
        db.execute("CREATE TABLE input_pollutant_load_rate (id INTEGER PRIMARY KEY, pid INTEGER, "
                   "pollutant TEXT, pathway TEXT, value REAL, units TEXT)")
        db.executemany("INSERT INTO input_pollutant_load_rate(pid,pollutant,pathway,value,units) "
                       "VALUES (?,?,?,?,'kg/ha/year')", rates)
        db.execute(f"CREATE TABLE {ratio} (id INTEGER PRIMARY KEY, pid INTEGER, oid TEXT, value REAL, units TEXT)")
        db.executemany(f"INSERT INTO {ratio}(pid,oid,value,units) VALUES (?,?,?,'fraction')", links)
        tables = ("parcel_down", "parcel_outlets", "input_pollutant_load_rate", ratio)
        db.executemany("INSERT INTO gpkg_contents(table_name,data_type,identifier) VALUES (?,'attributes',?)",
                       [(name, name) for name in tables])


def prepare(folder, units, paths, coefficients):
    """Write complete study inputs including mapped-tile and zero-deep-response tests.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh inputs directory.
    units : geopandas.GeoDataFrame
        Split crop polygons with integer IDs.
    paths, coefficients : pandas.DataFrame
        Fixed source rates and independent delivery hypotheses by constituent.

    Returns
    -------
    dict
        Study name to the original case, pollutant and response variant.
    """
    folder.mkdir(parents=True)
    shutil.copyfile(STAT / "domain.gpkg", folder / "domain.gpkg")
    # All virtual reporting points share the original accounting point, not monitoring sites.
    anchor = gpd.read_file(STAT / "outlets.gpkg", layer="outlets")
    raw = pd.read_csv(STAT / "bmp_efficiency.csv")
    studies = {}
    for (case, pol), rows in paths.groupby(["case", "pollutant"], sort=False):
        name = f"{pol}_{case}"
        full = case == "control"
        point_file = "outlets_control.gpkg" if full else "outlets.gpkg"
        oids = list(_outlets("upstream", coefficients.loc[pol], full))
        if not (folder / point_file).exists():
            points = gpd.GeoDataFrame(dict(oid=oids), geometry=[anchor.geometry.iloc[0]] * len(oids), crs=anchor.crs)
            points.to_file(folder / point_file, layer="outlets", index=False, engine="pyogrio")
        base = paths[(paths.case == "control") & (paths.pollutant == pol)]
        for suffix in (["", "_no_deep", "_mapped"] if case.startswith("tile_") else ["", "_no_deep"]):
            key = name + suffix
            studies[key] = case, pol, suffix
            package = f"parcels_{key if suffix == '_mapped' else name}.gpkg"
            if suffix != "_no_deep":
                rates, links = [], []
                for unit in units.itertuples():
                    source = base if suffix == "_mapped" and not unit.tiled else rows
                    rates.extend((unit.pid, pol, r.pathway, r.rate_kg_ha_yr) for r in source.itertuples())
                    reach = _outlets(unit.harsha_screen, coefficients.loc[pol], full)
                    links.extend((unit.pid, oid, ratio) for oid, ratio in reach.items())
                _package(folder / package, units, pol, rates, links)
            efficiency = f"efficiency_{pol}{'_no_deep' if suffix == '_no_deep' else ''}.csv"
            if not (folder / efficiency).exists():
                table = raw.loc[raw.cps.isin(CODES) & (raw.pollutant == pol),
                                ["cps", "pollutant", "pathway", "value", "units"]].copy()
                if suffix == "_no_deep":
                    table.loc[table.pathway == "deep subsurface", "value"] = 0.
                table.to_csv(folder / efficiency, index=False)
            formulation = dict(domain="domain.gpkg", outlets=point_file, parcels=package,
                               bmp_efficiency=efficiency, pollutants=[pol], cps=list(CODES),
                               load_generation=dict(mode="statistical"), bmp_fail_rate=0., bmp_fail_reduction=0.)
            evaluation = dict(schema_version=1, factory="basin_bmp_sim.science.annual.evaluator:create_evaluator",
                              evaluation_base_seed=1234, input_files=dict(model_config=f"formulation_{key}.yaml"),
                              experiment=dict(parameter_sets=1, replicates=1), diagnostics=True,
                              metrics=[dict(name=f"{pol}_export", unit="kg/yr", spatial_support="outlet",
                                            location_ids=oids, temporal_support="annual", paired_baseline=True)])
            study = dict(schema_version=1, evaluation=f"evaluation_{key}.yaml",
                         execution=dict(retention="detailed", workers=1), analysis=dict(analysis_mode="records"),
                         strategy_defaults=dict(schema_version=1, base_seed=1234, n_realizations=1,
                                                max_placements=len(units), deterministic_design=True),
                         strategies=[dict(name=f"cps_{code}", practices=[code],
                                          parcel_source=dict(path=package, domain_path="domain.gpkg",
                                                             downstream_table="parcel_down",
                                                             default_eligible_cps=[code])) for code in CODES])
            for stem, content in (("formulation", formulation), ("evaluation", evaluation), ("study", study)):
                (folder / f"{stem}_{key}.yaml").write_text(yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
    return studies
