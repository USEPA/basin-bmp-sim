"""Prepare paired inventories and reconcile transport across model formulations."""

from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from itertools import product
from math import exp, fsum
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml
from shapely import get_parts, union_all

from basin_bmp_sim.config.annual.geopackage_schema import (
    GPKG_DELIVERY_RATIO_TABLES,
    INPUT_SCHEMA_VERSION,
)
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools.enrollment import MATCHED, _index, paired_inventories
from examples.east_fork.tools.land import (
    ACRE_HA,
    FIVEMILE,
    HA,
    TRANSPORT,
    _overlay,
    crop_history,
    drainage,
    landscape,
)
from examples.east_fork.tools.rates import quantile_mean
from examples.east_fork.tools.records import (
    CODES,
    PLET,
    POLLUTANTS,
    ROOT,
    _close,
    huc_delivery,
    sensitivity_copy,
    verify_case,
)

SOURCES = ROOT / "sources"

STAT = ROOT / "statistical/deterministic"

KEYS = ["formulation", "case", "cps", "pollutant"]

LEVELS = ("low_v", "central", "high_v")

STUDIES = ROOT / "science" / "transport"

CASES = ("statistical", "statistical_surface", "plet_surface", "plet_rusle")

STOCHASTIC = STAT.parent / "stochastic"


def footprints():
    """Measure the crop history inside positive parcel and HUC intersections.

    Returns
    -------
    tuple
        HUC coverage and positive host pieces, with only the in-scope crop area marked.
    """
    hucs, pieces, _, mask = landscape()
    history = crop_history(mask, hucs.loc[hucs.huc12 == FIVEMILE].geometry.item())
    repeated = history[history.all_three_years]
    area = repeated.area.groupby(repeated.pid).sum() / HA
    pieces = pieces.drop(columns="geometry").copy()
    pieces["transfer_ha"] = pieces.pid.map(area).fillna(0).where(pieces.huc12 == FIVEMILE, 0.)
    if (pieces.transfer_ha > pieces.candidate_ha + 1e-8).any() or not np.isclose(
            pieces.transfer_ha.sum(), area.sum(), rtol=0, atol=1e-8):
        raise ValueError("The managed crop screen must be nested within Fivemile candidate areas")
    pieces["pid"] = pieces.pid.astype(str)
    return hucs.drop(columns="geometry"), pieces


def references():
    """Give each sampled watershed one balanced two-crop rotation.

    Returns
    -------
    pandas.DataFrame
        Four field means and the equally weighted sensitivity case.
    """
    records = pd.read_csv(SOURCES / "coshocton_surface.csv", dtype={"watershed": str})
    columns = ["runoff_mm", "tn_kg_ha_yr", "tp_kg_ha_yr", "soil_loss_kg_ha_yr"]
    if (len(records) != 8 or set(records.record_id) != set(range(391, 399))
            or not records.years.eq(8).all() or not records.cover_after_soybean.eq("cereal rye").all()
            or not np.isfinite(records[columns]).all().all() or (records[columns] < 0).any().any()
            or set(records.watershed) != {"109", "113", "118", "123"}
            or not records.groupby("watershed").crop.agg(set).map(lambda s: s == {"corn", "soybean"}).all()):
        raise ValueError("Expected two managed crop phases per Coshocton watershed")
    means = records.groupby("watershed")[columns].mean()
    means.loc["pooled"] = means.mean()
    return means


def control_rates():
    """Expand the three uniform rates using the control pathway fractions.

    Returns
    -------
    pandas.DataFrame
        Surface, shallow and deep background rates in kg/ha/yr by pollutant.
    """
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    fractions = pd.DataFrame.from_dict(cfg["pollutant_load_rate_pathway_fractions"], orient="index")
    with closing(sqlite3.connect((STAT / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        rates = pd.read_sql_query("SELECT pid, pollutant, value, units FROM input_pollutant_load_rate", db)
    if (not rates.pid.isna().all() or not rates.units.eq("kg/ha/year").all() or len(rates) != 3
            or set(rates.pollutant) != {"TN", "TP", "TSS"} or set(rates.pollutant) != set(fractions.index)
            or not np.isfinite(fractions).all().all() or (fractions < 0).any().any()
            or not np.allclose(fractions.sum(axis=1), 1, rtol=0, atol=1e-12)):
        raise ValueError("Expected the three uniform statistical background rates and complete splits")
    return fractions.mul(rates.set_index("pollutant").value, axis=0)


def prepare_transfer(folder, pieces, rates, pooled):
    """Build a separate statistical formulation with explicit pathway rates.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh directory in the report.
    pieces : pandas.DataFrame
        Source areas and nested managed hectares by parcel and HUC.
    rates : pandas.DataFrame
        Uniform reference rates by pathway.
    pooled : pandas.Series
        Surface-only nutrient means for the managed rotation.
    """
    hosts = pieces.groupby("pid")[["source_ha", "transfer_ha"]].sum()
    if (not np.isfinite(hosts).all().all() or (hosts.source_ha <= 0).any()
            or (hosts.transfer_ha < 0).any() or (hosts.transfer_ha > hosts.source_ha + 1e-8).any()):
        raise ValueError("Invalid transfer area")
    folder.mkdir()
    for asset in ("domain.gpkg", "outlets.gpkg", "parcels.gpkg", "bmp_efficiency.csv"):
        shutil.copyfile(STAT / asset, folder / asset)
    config = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    del config["pollutant_load_rate_pathway_fractions"]
    (folder / "formulation.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    rows = [(None, pol, path, float(value), "D11 control rate")
            for pol, values in rates.iterrows() for path, value in values.items()]
    for pid, host in hosts[hosts.transfer_ha > 0].iterrows():
        share = host.transfer_ha / host.source_ha
        for pol in ("TN", "TP"):
            blended = (1 - share) * rates.loc[pol, "surface"] + share * pooled[pol.lower() + "_kg_ha_yr"]
            rows.append((int(pid), pol, "surface", float(blended), "D10 managed rotation sensitivity"))
    _pathway_rates(folder / "parcels.gpkg", rows)


def _pathway_rates(package, rows):
    """Replace aggregate values with default and parcel-specific pathway rates.

    Parameters
    ----------
    package : pathlib.Path
        Scratch copy of the original aggregate parcel GeoPackage.
    rows : list of tuple
        Optional PID, pollutant, pathway, rate in kg/ha/year and provenance.
    """
    # The original (pid, pollutant) key cannot represent multiple pathways.
    with closing(sqlite3.connect(package)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DROP TABLE input_pollutant_load_rate")
        db.execute("""CREATE TABLE input_pollutant_load_rate (
            id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), pollutant TEXT NOT NULL,
            pathway TEXT NOT NULL, value REAL NOT NULL CHECK(value >= 0),
            units TEXT NOT NULL DEFAULT 'kg/ha/year', notes TEXT,
            UNIQUE(pid, pollutant, pathway))""")
        db.execute("""CREATE UNIQUE INDEX ux_load_default ON input_pollutant_load_rate
                      (pollutant, pathway) WHERE pid IS NULL""")
        db.executemany("""INSERT INTO input_pollutant_load_rate (pid, pollutant, pathway, value, notes)
                          VALUES (?, ?, ?, ?, ?)""", rows)
        db.execute("""UPDATE gpkg_contents SET last_change=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                      WHERE table_name='input_pollutant_load_rate'""")


def factors():
    """Derive separate transfer factors for three distinct spatial comparisons.

    Returns
    -------
    pandas.DataFrame
        Regional reduction ratios, one-day reach factors and Harsha passage.
    """
    table = pd.read_csv(TRANSPORT / "transport_inputs.csv").set_index("pollutant")
    if not table.index.is_unique or set(table.index) != set(POLLUTANTS):
        raise ValueError("Expected one transport record per pollutant")
    # S39 historical Harsha geometry and annual inflow as an outflow proxy.
    table["hydraulic_m_yr"] = 264460 * .3048 / 2160
    table["ceap_ratio"] = table.huc8_reduction / table.field_reduction
    table["one_day_passage"] = table.stream_k_day_inv.map(lambda k: exp(-k))
    for level, col in (("low_v", "lake_v_low_m_yr"), ("central", "lake_v_m_yr"),
                       ("high_v", "lake_v_high_m_yr")):
        table[level] = 1 / (1 + table[col] / table.hydraulic_m_yr)
    fractions = table[["ceap_ratio", "one_day_passage", "low_v", "central", "high_v"]]
    if (not np.isfinite(table.select_dtypes("number")).all().all() or (fractions < 0).any().any()
            or (fractions > 1).any().any() or (table.low_v < table.central).any()
            or (table.central < table.high_v).any()):
        raise ValueError("Invalid transport factors")
    return table


def _retained(output, fields):
    """Read delivered changes and source-unit impacts from complete native runs.

    Parameters
    ----------
    output : pathlib.Path
        Parent directory for study inputs and completed runs.
    fields : pandas.DataFrame
        Mapped host pieces that must match the saved crop partition.

    Returns
    -------
    tuple
        Field impacts by HUC and retained changes by accounting point.
    """
    inputs = output / "inputs"
    units = gpd.read_file(inputs / "parcels_TP_control.gpkg", layer="parcels", engine="pyogrio",
                          fid_as_index=True)
    selected = fields.loc[fields.candidate_ha > 0]
    expected = selected.groupby(["pid", "huc12"]).candidate_ha.sum()
    measured = units.area.groupby([units.host_pid, units.huc12]).sum() / HA
    if set(measured.index) != set(expected.index):
        raise ValueError("Inconsistent crop study and host piece identifiers")
    _close(measured.reindex(expected.index), expected, "crop piece hectares")
    indexed = units.set_index(units.index.astype(str))
    hashes, results, impacts = {}, {}, []
    for study in sorted(inputs.glob("study_*.yaml")):
        key = study.stem.removeprefix("study_")
        pol, name = key.split("_", 1)
        variant = next((s for s in ("_no_deep", "_mapped") if name.endswith(s)), "")
        case = name.removesuffix(variant)
        run = output / "runs" / key
        for code in CODES:
            data = load_retained_stream_results(run / "runs" / f"cps_{code}")
            record, = data.records
            plans = data.inventories[1]["placements"]
            if (record["inventory_sha256"] != hashes.setdefault(code, record["inventory_sha256"])
                    or len(plans) != len(units) or {p["pid"] for p in plans} != set(indexed.index)):
                raise ValueError("Crop footprint changed across delivery studies")
            metric = f"{pol}_export"
            points = record["values"][metric]
            saved = {oid: -pair["change"] for oid, pair in points.items()}
            results[case, pol, code, variant] = saved
            total = 0.
            for plan, impact in zip(plans, record["bmp_impacts"], strict=True):
                if plan["cps"] != code or plan["placement_id"] != impact["placement_id"]:
                    raise ValueError("Unexpected crop placement or impact order")
                unit = indexed.loc[plan["pid"]]
                _close(plan["design"]["cost_quantity_ha"], unit.geometry.area / HA, "crop placement")
                reduction = -impact["changes"][metric]["field"]
                total += reduction
                if variant != "_mapped":
                    impacts.append(dict(formulation="statistical", case=case, cps=code, pollutant=pol,
                                        huc12=unit.huc12, harsha_screen=unit.harsha_screen,
                                        crop_kg_yr=reduction if not variant else 0.,
                                        tile_crop_kg_yr=reduction if not variant and unit.tiled else 0.,
                                        no_deep_kg_yr=reduction if variant == "_no_deep" else 0.))
            _close(total, saved["field"], "crop impacts")
    return pd.DataFrame(impacts), results


def prepare_delivery(hosts, hucs, pieces, mask, *, paths, output):
    """Prepare crop study inputs for the same ten hosts before any annual runs.

    Parameters
    ----------
    hosts : tuple of str
        Ordered IDs selected by the physical strategy.
    hucs, pieces, mask : geopandas.GeoDataFrame
        HUC polygons, parcel pieces and eligible cultivated footprints.
    paths : pandas.DataFrame
        Rates for the fixed source allocations.
    output : pathlib.Path
        Destination for the portable crop studies.

    Returns
    -------
    tuple
        Watershed screen, intersected host pieces and prepared cases.
    """
    areas, fields, overlap = _overlay(hucs, pieces, mask)
    fields = fields[fields.pid.isin(hosts)].copy()
    if set(fields.pid) != set(hosts) or (fields.host_ha <= 0).any():
        raise ValueError("Expected all selected whole hosts in the crop overlay")
    units = crop_partition(fields, mask, overlap)
    return areas, fields, prepare_crop_delivery(output / "inputs", units, paths, factors())


def read_delivery(impacts, areas, fields, output):
    """Join retained crop sensitivities to the spatial overlay of whole-host impacts.

    Parameters
    ----------
    impacts : pandas.DataFrame
        Retained reductions for each case, host, pollutant and practice.
    areas, fields : pandas.DataFrame
        Watershed screen and host piece areas from the same landscape.
    output : pathlib.Path
        Root of the completed crop studies.

    Returns
    -------
    dict
        Reporting tables with annual changes in kg per year.
    """
    impacts = impacts.assign(pid=impacts.pid.astype(str))
    fields = fields.assign(pid=fields.pid.astype(str))
    if set(fields.pid) != set(impacts.pid) or impacts.duplicated(KEYS + ["pid"]).any():
        raise ValueError("Expected one whole-host impact per case and mapped parcel")
    coefficients = factors()
    native, saved = _retained(output, fields)
    # Host attribution is descriptive. PLET uses its original whole-host forcing
    # and internal SDR only, without an additional downstream transfer.
    split = impacts.merge(fields, on="pid", validate="m:m")
    split["host_piece_kg_yr"] = split.reduction_kg_yr * split.source_ha / split.host_ha
    _close(split.groupby(KEYS).host_piece_kg_yr.sum(), impacts.groupby(KEYS).reduction_kg_yr.sum(),
           "parcel pieces")
    group = KEYS + ["huc12", "harsha_screen"]
    by_huc = split.groupby(group).host_piece_kg_yr.sum().to_frame()
    plet = split.loc[split.formulation == "plet_rusle", group + ["reduction_kg_yr", "host_ha",
                                                                "candidate_ha", "tile_crop_ha"]].copy()
    plet["crop_kg_yr"] = plet.reduction_kg_yr * plet.candidate_ha / plet.host_ha
    plet["tile_crop_kg_yr"] = plet.reduction_kg_yr * plet.tile_crop_ha / plet.host_ha
    plet["no_deep_kg_yr"] = plet.crop_kg_yr  # PLET has no statistical deep path.
    cols = ["crop_kg_yr", "tile_crop_kg_yr", "no_deep_kg_yr"]
    combined = pd.concat([native[group + cols], plet[group + cols]], ignore_index=True)
    by_huc = by_huc.join(combined.groupby(group)[cols].sum()).fillna(0.).reset_index()
    totals = by_huc.groupby(KEYS, as_index=False)[["host_piece_kg_yr", *cols]].sum()
    stats = totals[totals.formulation == "statistical"].copy()
    rows, screen = [], []
    for i, row in stats.iterrows():
        case, pol, code = row.case, row.pollutant, row.cps
        result = saved[case, pol, code, ""]
        _close(row.crop_kg_yr, result["field"], "HUC crop sum")
        _close(row.no_deep_kg_yr, saved[case, pol, code, "_no_deep"]["field"], "HUC deep exclusion")
        _close(result["regional"], result["field"] * coefficients.at[pol, "ceap_ratio"], "regional link")
        _close(result["reach"], result["field"] * coefficients.at[pol, "one_day_passage"], "stream link")
        stats.at[i, "ceap_huc8_kg_yr"] = result["regional"]
        stats.at[i, "one_day_kg_yr"] = result["reach"]
        if case.startswith("tile_"):
            screen.append(dict(case=case, cps=code, control_kg_yr=saved["control", pol, code, ""]["field"],
                               all_crop_as_tiled_kg_yr=result["field"],
                               mapped_kg_yr=saved[case, pol, code, "_mapped"]["field"]))
        if case != "control":
            continue
        for level in LEVELS:
            for via in (0, 1):
                inlet, bypass = result[f"inlet_{via}"], result[f"bypass_{via}"]
                dam = result[f"dam_{level}_{via}"]
                downstream = result[f"downstream_{level}_{via}"]
                _close(inlet + bypass, result["field"], "reservoir source partition")
                _close(dam + bypass, downstream, "reservoir outlet partition")
                _close(dam, inlet * coefficients.at[pol, level], "reservoir passage")
                rows.append(dict(formulation=row.formulation, case=case, cps=code, pollutant=pol,
                                 coefficient=level, mixed_upstream=bool(via), passage=coefficients.at[pol, level],
                                 inlet_kg_yr=inlet, retained_change_kg_yr=inlet - dam, dam_kg_yr=dam,
                                 bypass_kg_yr=bypass, downstream_kg_yr=downstream))
    return dict(huc_screen=areas, selected_fields=fields, factors=coefficients.reset_index(),
                by_huc=by_huc, benefits=totals, tile_comparison=pd.DataFrame(screen), transfers=stats,
                harsha=pd.DataFrame(rows))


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


def prepare_crop_delivery(folder, units, paths, coefficients):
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


def _write(path, data):
    """Write study inputs with relative file references.

    Parameters
    ----------
    path : pathlib.Path
        Destination YAML.
    data : dict
        Native configuration mapping.
    """
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def prepare_variants(folder, paths, hosts):
    """Write portable split and HUC erosion studies without altering either control.

    Parameters
    ----------
    folder : pathlib.Path
        New folder for the shared physical assets and each scientific variant.
    paths : pandas.DataFrame
        Annual per-hectare inputs by case, pollutant and pathway.
    hosts : tuple of str
        Ten ordered whole hosts from the first native uniform comparison.
    """
    if len(hosts) != 10 or len(set(hosts)) != 10:
        raise ValueError("Expected ten distinct treated parcels")
    folder.mkdir(parents=True)
    assets = {}
    for code in CODES:
        strategy = yaml.safe_load((MATCHED / f"strategy_{code}.yaml").read_bytes())
        parcel = strategy["parcel_source"]
        for mapping, key in ((parcel, "path"), (parcel, "domain_path"), (strategy, "cost_table")):
            source = (MATCHED / mapping[key]).resolve()
            mapping[key] = "physical_" + source.name
            if mapping[key] in assets and assets[mapping[key]] != source:
                raise ValueError("Strategies disagree on the shared physical inputs")
            if mapping[key] not in assets:
                shutil.copyfile(source, folder / mapping[key])
                assets[mapping[key]] = source
        _write(folder / f"strategy_{code}.yaml", strategy)
    control = paths[paths.case == "control"]
    for case in [*paths.case.unique(), "unit_erosion", "huc_erosion"]:
        mode = "plet_rusle" if case.endswith("_erosion") else "statistical"
        study = yaml.safe_load((STUDIES / f"study_{mode}.yaml").read_bytes())
        evaluation = yaml.safe_load((STUDIES / study["evaluation"]).read_bytes())
        model = yaml.safe_load((STUDIES / evaluation["input_files"]["model_config"]).read_bytes())
        for entry in study["strategies"]:
            entry["strategy"] = Path(entry["strategy"]).name
        for key in ("domain", "outlets", "huc_parameters", "bmp_efficiency"):
            if key in model:
                source = (STUDIES / model[key]).resolve()
                model[key] = mode + "_" + source.name
                if not (folder / model[key]).exists():
                    shutil.copyfile(source, folder / model[key])
        parcels = (STUDIES / model["parcels"]).resolve(strict=True)
        model["parcels"] = f"parcels_{case}.gpkg"
        destination = folder / model["parcels"]
        if case == "huc_erosion":
            sensitivity_copy(parcels, destination, huc_delivery())
        else:
            shutil.copyfile(parcels, destination)
            if case not in ("control", "unit_erosion"):
                del model["pollutant_load_rate_pathway_fractions"]
                variant = paths[paths.case == case]
                defaults = [(None, r.pollutant, r.pathway, r.rate_kg_ha_yr, "control") for r in control.itertuples()]
                overrides = [(int(pid), r.pollutant, r.pathway, r.rate_kg_ha_yr, case)
                             for pid in hosts for r in variant.itertuples()]
                _pathway_rates(destination, defaults + overrides)
        evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
        study["evaluation"] = f"evaluation_{case}.yaml"
        for kind, cfg in (("formulation", model), ("evaluation", evaluation), ("study", study)):
            _write(folder / f"{kind}_{case}.yaml", cfg)


def pathway_cases():
    """Allocate fixed annual totals under separate TN and TP hypotheses.

    Returns
    -------
    pandas.DataFrame
        Long-form input table with one row per affected pollutant and case.
    """
    rates = control_rates()
    paths = ["surface", "shallow subsurface", "deep subsurface"]
    rows = []
    for pol in POLLUTANTS:
        total = rates.loc[pol].sum()
        shares = rates.loc[pol, paths].to_numpy() / total
        cases = {"control": shares}
        if pol == "TN":
            # USDA CEAP, HUC 0509, Table B2. Only losses to water enter the denominator.
            surface = 13.9 / (13.9 + 15.5)
            for case, shallow in (("ceap_split", shares[1] / sum(shares[1:])),
                                  ("ceap_shallow", 1.), ("ceap_deep", 0.)):
                cases[case] = (surface, (1 - surface) * shallow, (1 - surface) * (1 - shallow))
        if pol == "TP":
            # S37 measured two outlets. Test the proxy separately from a deep reserve.
            for case, tile in (("tile_low", .69 - .27), ("tile_mean", .69), ("tile_high", .69 + .27)):
                cases[case] = (1 - tile, tile, 0.)
            deep = shares[2]
            cases["tile_reserve"] = ((1 - deep) * .31, (1 - deep) * .69, deep)
        for case, fractions in cases.items():
            _close(sum(fractions), 1., "pathway fractions")
            if min(fractions) < 0 or max(fractions) > 1:
                raise ValueError("Invalid pathway fraction")
            for path, share in zip(paths, fractions):
                rows.append(dict(case=case, pollutant=pol, pathway=path, fraction=share,
                                 rate_kg_ha_yr=total * share))
    return pd.DataFrame(rows)


def _parts(row, parameters):
    """Label retained masses and partition PLET surface diagnostics for display.

    Parameters
    ----------
    row : dict
        A single exposure record from the annual model.
    parameters : dict
        PLET initial load diagnostics by parcel, empty for statistical studies.

    Returns
    -------
    tuple
        Component name, share of the recorded pathway, and applied internal SDR.
    """
    if not parameters:
        return ((row["pathway"], 1., 1.),)
    if row["pathway"] == "subsurface":
        return (("groundwater", 1., 1.),)
    p = parameters[row["host_pid"]]
    pol = row["pollutant"].lower()
    # The annual model reports one combined surface response. The sediment
    # rate already includes the SDR. Split the recorded masses only for audit.
    sediment = p["initial_sediment_load_rate_kg_ha_yr"] * p[f"initial_load_multiplier_{pol}"]
    if pol in ("tn", "tp"):
        sediment *= p[f"initial_sediment_{pol[-1]}_pct"] / 100 * p["initial_enrichment_ratio"]
    surface = p[f"initial_surface_{pol}_load_rate_kg_ha_yr"]
    share = sediment / surface if surface else 0.
    if not 0 <= share <= 1 or (not surface and sediment):
        raise ValueError("Inconsistent sediment share in surface diagnostics")
    return (("runoff", 1 - share, 1.), ("bound", share, p["initial_sdr"]))


def read_case(folder, case, formulation, inventories, pollutants=POLLUTANTS):
    """Read a completed whole-host study and reconcile signed changes.

    Parameters
    ----------
    folder : pathlib.Path
        Completed three-strategy study.
    case, formulation : str
        Sensitivity case name and packaged load generation mode.
    inventories : dict
        First inventory per practice, reused to verify exact physical pairing.
    pollutants : iterable of str
        Constituents affected by this substitution.

    Returns
    -------
    tuple
        Diagnostic components, paired outlet values and placement impacts.
    """
    components, pairs, impacts = [], [], []
    for code in CODES:
        strategy = f"cps_{code}"
        data = load_retained_stream_results(folder / "runs" / strategy)
        record, = data.records
        inv = data.inventories[1]
        if inv != inventories.setdefault(code, inv):
            raise ValueError(f"Changed whole-host inventory for {case} {code}")
        tables = record["diagnostics"]["tables"]
        parameters = ({r["pid"]: r for r in tables["load_parameters"]}
                      if formulation == "plet_rusle" else {})
        routes = {}
        for row in tables["bmp_exposure"]:
            if (row["cps"] != code or row["source_pid"] != row["host_pid"] or row["fraction"] != 1.):
                raise ValueError("Expected full exposure on each whole host")
            routes.setdefault((row["placement_id"], row["pollutant"]), []).append(row)
        for pol in pollutants:
            key = pol + "_export"
            label = dict(formulation=formulation, case=case, cps=code, pollutant=pol)
            total = 0.
            for plan, impact in zip(inv["placements"], record["bmp_impacts"], strict=True):
                pid = plan["pid"]
                if plan["cps"] != code or plan["placement_id"] != impact["placement_id"]:
                    raise ValueError("Physical placement and response order differ")
                change = -impact["changes"][key]["1"]
                impacts.append(dict(**label, pid=pid, placement_id=plan["placement_id"], reduction_kg_yr=change))
                total += change
                rows = routes[plan["placement_id"], pol]
                if (len({r["pathway"] for r in rows}) != len(rows)
                        or len(rows) != (2 if parameters else 3) or any(r["host_pid"] != pid for r in rows)):
                    raise ValueError("Incomplete or mismatched pathway diagnostics")
                _close(sum(r["removed_kg_yr"] for r in rows), change, f"{case} {pol} on {pid}")
                for row in rows:
                    for name, share, factor in _parts(row, parameters):
                        components.append(dict(**label, pid=pid, component=name, pathway=row["pathway"],
                                               internal_factor=factor, baseline_kg_yr=share * row["eligible_kg_yr"],
                                               efficiency=row["efficiency_after_failure"],
                                               reduction_kg_yr=share * row["removed_kg_yr"],
                                               scenario_kg_yr=share * row["residual_kg_yr"]))
            pair = record["values"][key]["1"]
            _close([pair["baseline"] - pair["scenario"], total], -pair["change"], f"{case} paired {pol}")
            pairs.append(dict(**label, baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                              reduction_kg_yr=-pair["change"], strategy=strategy,
                              evaluation_seed=record["evaluation_seed"], inventory_sha256=record["inventory_sha256"]))
    _index(list(inventories.values()))
    return components, pairs, impacts


def read_transport(whole, paths):
    """Collect one copy of each affected pollutant from the completed studies.

    Parameters
    ----------
    whole : pathlib.Path
        Root containing one whole-host study per case.
    paths : pandas.DataFrame
        Statistical allocation cases.

    Returns
    -------
    tuple
        Diagnostic components, outlet metrics, host impacts and physical plans.
    """
    inventories, ledger, pairs, impacts = {}, [], [], []
    cases = {name: ("statistical", group.pollutant.unique()) for name, group in paths.groupby("case", sort=False)}
    for name in ("unit_erosion", "huc_erosion"):
        cases[name] = ("plet_rusle", POLLUTANTS)
    for case, (mode, pollutants) in cases.items():
        records, results, hosts = read_case(whole / case, case, mode, inventories, pollutants)
        ledger.extend(records)
        pairs.extend(results)
        impacts.extend(hosts)
    metrics = pd.DataFrame(pairs)
    # Only internal erosion delivery changes total mass before treatment.
    baseline = metrics.case.where(metrics.formulation != "statistical", "statistical")
    for _, group in metrics.groupby([baseline, "pollutant"]):
        _close(group.baseline_kg_yr, group.baseline_kg_yr.iloc[0], "paired baselines")
    return pd.DataFrame(ledger), metrics, pd.DataFrame(impacts), list(inventories.values())


def _transport_files(output):
    """List both original controls and all variants by accounting boundary.

    Parameters
    ----------
    output : pathlib.Path
        Root with ten whole-host and 24 crop cases.

    Returns
    -------
    list of tuple
        Input YAML and expected destination in each reporting domain.
    """
    whole = output / "whole"
    crop = output / "crop_studies"
    pairs = []
    for inputs, destination, count in ((output / "inputs", whole, 10),
                                       (crop / "inputs", crop / "runs", 24)):
        studies = sorted(inputs.glob("study_*.yaml"))
        if len(studies) != count:
            raise ValueError(f"Expected {count} transport studies in {inputs}")
        pairs.extend((source, destination / source.stem.removeprefix("study_")) for source in studies)
    return pairs


def prepare_transport(output):
    """Prepare delivery variants for the first whole-host draw and its crop units.

    Parameters
    ----------
    output : pathlib.Path
        Fresh root for the variant and crop input directories.

    Returns
    -------
    list of tuple
        Ten whole-host and 24 crop study paths with suggested destinations.
    """
    output.mkdir(parents=True)
    paths = pathway_cases()
    hosts = tuple(p["pid"] for p in paired_inventories(1)[0]["placements"])
    prepare_variants(output / "inputs", paths, hosts)
    hucs, pieces, _, mask = landscape(all_crops=True)
    prepare_delivery(hosts, hucs, pieces, mask, paths=paths, output=output / "crop_studies")
    return _transport_files(output)


def ef4_area(hucs):
    """Change the drainage-area denominator in the fixed EF-4 ledger.

    Parameters
    ----------
    hucs : pandas.DataFrame
        Unique HUC12s with mapped in-domain hectares and workbook acres.

    Returns
    -------
    pandas.DataFrame
        One row per HUC and area source. The two tillage bounds share
        these loads. This ledger is separate from the ten-host runs.
    """
    source = ROOT / "empirical/loads/plet"
    cross = pd.read_csv(source / "workbook_crosswalk.csv", dtype={"huc12": str})
    area = hucs.set_index("huc12", verify_integrity=True)
    quantities = ["net_background_ha", "gross_kg_ha_yr", *(f"runoff_{p.lower()}_kg_ha_yr" for p in POLLUTANTS)]
    if (len(area) != 18 or set(cross.huc12) != set(area.index)
            or not np.isfinite(cross[quantities]).all().all() or (cross[quantities] < 0).any().any()
            or cross.duplicated(["huc12", "land_cover"]).any()
            or not cross.cover_ha.between(0, cross.net_background_ha).all()):
        raise ValueError("Expected a complete EF-4 drainage crosswalk")
    _close(cross.huc_acres, cross.huc12.map(area.workbook_total_acres), "EF-4 HUC acres")
    table = pd.read_csv(PLET / "bmp_efficiency.csv")
    surface = table[(table.cps == 340) & (table.pathway == "Surface")].set_index("Pollutant")
    if not surface["BMP Name"].str.contains("High Till only for TP and Sediment", regex=False).all():
        raise ValueError("Recheck the PLET cover crop tillage conditions")
    rows = []
    for basis, acres in (("workbook", area.workbook_total_acres),
                         ("mapped", area.huc_in_domain_ha / ACRE_HA)):
        if not (np.isfinite(acres) & (acres > 200)).all():
            raise ValueError("PLET large-area equation requires more than 200 acres")
        sdr = .417662 * (acres / 640.) ** (-.134958) - .127097
        if not sdr.between(0, 1).all():
            raise ValueError("Invalid sediment delivery ratio")
        sediment = cross.gross_kg_ha_yr * cross.huc12.map(sdr)
        if basis == "workbook":
            _close(sediment, cross.huc_sediment_kg_ha_yr, "workbook delivery")
        frame = pd.DataFrame(dict(area_source=basis, acres=acres, sdr=sdr))
        frame["workbook_minus_mapped_fraction"] = area.workbook_total_acres * ACRE_HA / area.huc_in_domain_ha - 1
        frame["sheet_rill_kg_yr"] = (sediment * cross.net_background_ha).groupby(cross.huc12).sum()
        # Soil N and P fractions times enrichment of two. External passage stays one.
        for pol, enrichment in (("TN", .0016), ("TP", .000616), ("TSS", 1.)):
            rate = cross[f"runoff_{pol.lower()}_kg_ha_yr"] + sediment * enrichment
            supply = (rate * cross.cover_ha).groupby(cross.huc12).sum()
            benefit = surface.at[pol, "Value"] * supply
            frame[f"{pol}_high_till_kg_yr"] = benefit
            frame[f"{pol}_unverified_kg_yr"] = benefit if pol == "TN" else 0.
        rows.append(frame)
    reference = pd.read_csv(source / "ef4_loads.csv").query("case == 'plet_huc'").set_index("pollutant")
    _close([rows[0][f"{p}_high_till_kg_yr"].sum() for p in POLLUTANTS],
           reference.loc[list(POLLUTANTS), "avoided_kg_yr"], "EF-4 enrolled surface benefit")
    return pd.concat(rows).reset_index()


def collect_transport(output):
    """Check completed transport cases and export the cross-study mass balances.

    Parameters
    ----------
    output : pathlib.Path
        Directory containing the original prepared inputs and completed studies.
    """
    for source, destination in _transport_files(output):
        verify_case(source, destination)
    paths = pathway_cases()
    ledger, pairs, impacts, inventories = read_transport(output / "whole", paths)
    if inventories != paired_inventories(1):
        raise ValueError("Prepared and evaluated whole-host inventories differ")
    # Rejoin the original maps instead of trusting a prior CSV for split area.
    hucs, pieces, _, mask = landscape(all_crops=True)
    areas, fields = drainage(hucs, pieces, mask)
    fields = fields[fields.pid.isin(impacts.pid)]
    tables = read_delivery(impacts, areas, fields, output / "crop_studies")
    tables["ef4_area"] = ef4_area(hucs)
    tables.update(pathway_inputs=paths, components=ledger, evaluator=pairs, host_impacts=impacts)
    with (output / "inventories.json").open("x", encoding="utf-8") as stream:
        json.dump(inventories, stream, indent=2)
    for name, frame in tables.items():
        frame.to_csv(output / f"{name}.csv", index=False, float_format="%.14g", mode="x")


def _host_results(ledger, pairs, hosts, area):
    """Reconcile the selected whole-host loads with paired changes at unit delivery.

    Parameters
    ----------
    ledger : list of dict
        Annual component masses for the selected hosts only.
    pairs : list of dict
        Paired evaluator results for all modeled parcels.
    hosts : tuple of str
        Common ordered parcel IDs.
    area : float
        Total treated hectares.

    Returns
    -------
    list of dict
        Pathway masses and signed reductions on each treatment alternative.
    """
    rows = []
    for pair in pairs:
        label = {k: pair[k] for k in ("case", "formulation", "pollutant", "cps")}
        parts = [r for r in ledger if all(r[k] == v for k, v in label.items())]
        surface = [r for r in parts if r["pathway"] == "surface"]
        other = [r for r in parts if r["pathway"] != "surface"]
        if {r["pid"] for r in surface} != set(hosts) or {r["pid"] for r in other} != set(hosts):
            raise ValueError("Expected complete surface and subsurface components on the same hosts")
        # PLET/RUSLE surface mass includes both runoff chemistry and sediment-bound export.
        efficiency, = {r["efficiency"] for r in surface}
        exposed = fsum(r["baseline_kg_yr"] for r in surface)
        surface_change = fsum(r["reduction_kg_yr"] for r in surface)
        other_change = fsum(r["reduction_kg_yr"] for r in other)
        _close(exposed * efficiency, surface_change, "uniform surface response")
        _close(surface_change + other_change, pair["reduction_kg_yr"], "matched host reduction")
        if label["case"] != "statistical":
            _close([r["efficiency"] for r in other], 0., "surface-only credit")
        rows.append(dict(**pair, host_ids="|".join(hosts), host_ha=area,
                         surface_kg_yr=exposed, subsurface_kg_yr=fsum(r["baseline_kg_yr"] for r in other),
                         surface_efficiency=efficiency, surface_reduction_kg_yr=surface_change,
                         subsurface_reduction_kg_yr=other_change))
    return rows


def _ranks(reductions):
    """Count alternatives exceeding each reduction by the pilot numerical tolerance.

    Parameters
    ----------
    reductions : pandas.Series
        Annual avoided mass in kg/yr under one case for one pollutant.

    Returns
    -------
    numpy.ndarray
        One plus the number of alternatives ahead by more than 1e-9 kg/yr.
    """
    values = reductions.to_numpy()
    return 1 + np.sum(values[None, :] - values[:, None] > 1e-9, axis=1)


def read_model_comparison(output):
    """Compare retained controls in pathway, coefficient and source order.

    Parameters
    ----------
    output : pathlib.Path
        Parent directory of the four completed native studies.

    Returns
    -------
    pandas.DataFrame
        Signed reductions and successive differences in kg/yr, ranked by case.
    """
    inventories, rows = {}, []
    for case in CASES:
        verify_case(STUDIES / f"study_{case}.yaml", output / case)
        mode = "plet_rusle" if case == "plet_rusle" else "statistical"
        ledger, pairs, _ = read_case(output / case, case, mode, inventories)
        plans = inventories[329]["placements"]
        hosts = tuple(p["pid"] for p in plans)
        area = fsum(p["design"]["cost_quantity_ha"] for p in plans)
        rows.extend(_host_results(ledger, pairs, hosts, area))
    results = pd.DataFrame(rows)
    keys = results[["case", "pollutant", "cps"]]
    expected = set(product(CASES, POLLUTANTS, CODES))
    if (len(keys) != len(expected) or set(keys.itertuples(index=False, name=None)) != expected
            or not np.isfinite(results.reduction_kg_yr).all()):
        raise ValueError("Invalid or incomplete whole-host comparison")
    for _, group in results.groupby(["formulation", "pollutant"]):
        for column in ("surface_kg_yr", "subsurface_kg_yr"):
            _close(group[column], group[column].iloc[0], "unchanged source mass")
    ranked = results.groupby(["case", "pollutant"]).reduction_kg_yr
    results["rank"] = ranked.transform(_ranks)
    results["change_from_previous_kg_yr"] = results.groupby(["pollutant", "cps"]).reduction_kg_yr.diff()
    return results


def _stochastic_parcels(folder: Path) -> None:
    """Scale each control quantile curve to the fixed crop-source expectation.

    Parameters
    ----------
    folder : pathlib.Path
        Study input directory containing the fixed crop parcel package.
    """
    source = (STOCHASTIC / "parcels.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(source, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("SELECT * FROM input_pollutant_load_rate")]
    target = folder / "parcels_stochastic.gpkg"
    shutil.copyfile(folder / "parcels.gpkg", target)
    with closing(sqlite3.connect(target)) as db, db:
        means = dict(db.execute("SELECT pollutant, value FROM input_pollutant_load_rate"))
        if len(rows) != len(means) or {r["pollutant"] for r in rows} != set(means):
            raise ValueError("Expected one statistical load curve per crop pollutant")
        # Retain the control's percentile grid and independent parcel scope.
        knots = [k for k in rows[0] if k in ("min", "max") or (k.startswith("p") and k[1:].isdigit())]
        for key in knots:
            db.execute(f"ALTER TABLE input_pollutant_load_rate ADD COLUMN {key} REAL")
        assignments = ", ".join(f"{k}=?" for k in knots)
        for row in rows:
            pol = row["pollutant"]
            if (row["units"] != "kg/ha/year" or any(row.get(k) is not None for k in
                    ("pid", "sample_group", "value", "mean", "sd"))):
                raise ValueError(f"Expected an independent aggregate quantile distribution for {pol}")
            expected = quantile_mean(row)
            if expected <= 0 or float(row["min"]) < 0:
                raise ValueError(f"Invalid control load curve for {pol}")
            factor = means[pol] / expected
            scaled = [None if row[k] is None else factor * float(row[k]) for k in knots]
            db.execute(f"UPDATE input_pollutant_load_rate SET value=NULL, {assignments} WHERE pollutant=?",
                       (*scaled, pol))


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


def practice_responses():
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
