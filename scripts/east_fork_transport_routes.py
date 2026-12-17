"""Separate field exposure, regional delivery and reservoir passage in East Fork."""

import json
from math import exp

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import union_all

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_delivery_inputs import LEVELS, crop_partition, prepare
from scripts.east_fork_matched import CODES
from scripts.east_fork_landscape import HA, ROOT, _polygons, _read_grid
from scripts.east_fork_sources import POLLUTANTS, _close


DATA = ROOT / "transport"
KEYS = ["formulation", "case", "cps", "pollutant"]


def _overlay(hucs, pieces, mask):
    """Intersect two independent grids and retain split hosts and mixed drainage.

    Parameters
    ----------
    hucs : geopandas.GeoDataFrame
        Partition of the domain from the landscape review.
    pieces : geopandas.GeoDataFrame
        Positive host intersections keyed by row number.
    mask : geopandas.GeoDataFrame
        Cultivated pixels on eligible pieces, with their original row numbers.

    Returns
    -------
    tuple
        Geographic screening table, piece areas and polygons flagged by both maps.
    """
    meta = json.loads((DATA / "source.json").read_text(encoding="utf-8"))
    pixels, transform, crs = _read_grid(DATA / meta["file"], meta["sha256"], 30,
                                        union_all(hucs.geometry), allow_zero=True)
    if set(np.unique(pixels)) != {0, 1}:
        raise ValueError("Expected a binary AgTile-US window")
    grid = _polygons(pixels, transform, crs, [1])
    index = pd.read_csv(DATA / "monitoring.csv", dtype=str)
    if (set(index.huc12) != set(hucs.huc12) or index.isna().any().any()
            or set(index.harsha_screen) != {"upstream", "mixed", "bypass"}):
        raise ValueError("Incomplete Harsha or monitoring screen")
    areas = hucs[["huc12", "name", "huc_in_domain_ha", "candidate_ha"]].merge(
        index, on="huc12", validate="1:1")
    tiles = gpd.overlay(hucs[["huc12", "geometry"]], grid, keep_geom_type=True, make_valid=False)
    areas["predicted_tile_ha"] = areas.huc12.map(tiles.area.groupby(tiles.huc12).sum()).fillna(0) / HA
    crop = gpd.overlay(mask, grid, keep_geom_type=True, make_valid=False)
    field = pieces[["pid", "huc12", "dominant_huc12", "source_ha", "candidate_ha"]].copy()
    field["pid"] = field.pid.astype(str)
    field["tile_crop_ha"] = crop.area.groupby(crop.row_id).sum().reindex(field.index, fill_value=0) / HA
    field["harsha_screen"] = field.huc12.map(index.set_index("huc12").harsha_screen)
    field["host_ha"] = field.groupby("pid").source_ha.transform("sum")
    areas["tile_crop_ha"] = areas.huc12.map(field.groupby("huc12").tile_crop_ha.sum()).fillna(0)
    if ((field.tile_crop_ha > field.candidate_ha + 1e-8).any()
            or (areas.tile_crop_ha > areas.predicted_tile_ha + 1e-8).any()
            or (areas.predicted_tile_ha > areas.huc_in_domain_ha + 1e-8).any()):
        raise ValueError("Tile and crop area intersections are inconsistent")
    _close(field.tile_crop_ha.sum(), crop.area.sum() / HA, "mapped tile area")
    return areas, field, crop


def drainage(hucs, pieces, mask):
    """Return the geographic screen used by the other East Fork examples.

    Parameters
    ----------
    hucs, pieces, mask : geopandas.GeoDataFrame
        Watersheds, host intersections and eligible crop polygons.

    Returns
    -------
    tuple
        Watershed and piece tables including predicted drainage hectares.
    """
    return _overlay(hucs, pieces, mask)[:2]


def factors():
    """Derive separate transfer factors for three distinct spatial comparisons.

    Returns
    -------
    pandas.DataFrame
        Regional reduction ratios, one-day reach factors and Harsha passage.
    """
    table = pd.read_csv(DATA / "transport_inputs.csv").set_index("pollutant")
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
    return areas, fields, prepare(output / "inputs", units, paths, factors())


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
