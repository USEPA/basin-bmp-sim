"""Separate field exposure, regional delivery and reservoir passage in East Fork."""

import json
from math import exp

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import union_all

from scripts.east_fork_landscape import HA, ROOT, _polygons, _read_grid
from scripts.east_fork_sources import POLLUTANTS, _close


DATA = ROOT / "transport"
KEYS = ["formulation", "case", "cps", "pollutant"]


def drainage(hucs, pieces, mask):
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
        Geographic screening table and parcel pieces including predicted tile hectares.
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
    return areas, field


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


def lake_change(upstream, mixed, bypass, passage, mixed_upstream):
    """Apply reservoir loss only to the signed increment crossing the lake.

    Parameters
    ----------
    upstream, mixed, bypass : float
        Source reductions in kg/yr for each geographic group.
    passage : float
        Fraction surviving reservoir transit.
    mixed_upstream : bool
        Include the unresolved group in the lake inflow sensitivity.

    Returns
    -------
    dict
        Signed annual reductions at the inlet, dam and hypothetical downstream sum.
    """
    if not 0 <= passage <= 1 or not np.isfinite([upstream, mixed, bypass]).all():
        raise ValueError("Invalid lake passage or mass")
    inlet = upstream + (mixed if mixed_upstream else 0.)
    other = bypass + (0. if mixed_upstream else mixed)
    outflow = inlet * passage
    return dict(inlet_kg_yr=inlet, retained_change_kg_yr=inlet - outflow, dam_kg_yr=outflow,
                bypass_kg_yr=other, downstream_kg_yr=outflow + other)


def route(ledger, hucs, pieces, mask):
    """Calculate conditional effects on the cultivated footprint and audit each boundary.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Whole-host signed effects by component, verified against the evaluator.
    hucs, pieces, mask : geopandas.GeoDataFrame
        HUC polygons, parcel pieces and eligible cultivated footprints.

    Returns
    -------
    dict
        Noncumulative comparison tables. Positive mass differences are reductions.
    """
    areas, fields = drainage(hucs, pieces, mask)
    fields = fields[fields.pid.isin(ledger.pid)].copy()
    if set(fields.pid) != set(ledger.pid) or (fields.host_ha <= 0).any():
        raise ValueError("Selected hosts and mapped pieces differ")
    coefficients = factors()
    # Preserve the control host's forcing. Only exposure and drainage use split geometry.
    split = ledger.merge(fields, on="pid", validate="m:m")
    split["host_piece_kg_yr"] = split.reduction_kg_yr * split.source_ha / split.host_ha
    _close(split.groupby(KEYS).host_piece_kg_yr.sum(), ledger.groupby(KEYS).reduction_kg_yr.sum(),
           "parcel pieces")
    split["crop_kg_yr"] = split.reduction_kg_yr * split.candidate_ha / split.host_ha
    split["tile_crop_kg_yr"] = split.reduction_kg_yr * split.tile_crop_ha / split.host_ha
    # Isolate the credit for the deep pathway, a limiting connectivity case.
    split["no_deep_kg_yr"] = split.crop_kg_yr.where(split.pathway != "deep subsurface", 0.)
    by_huc = split.groupby(KEYS + ["huc12", "harsha_screen"], as_index=False)[
        ["host_piece_kg_yr", "crop_kg_yr", "tile_crop_kg_yr", "no_deep_kg_yr"]].sum()
    totals = by_huc.groupby(KEYS, as_index=False)[
        ["host_piece_kg_yr", "crop_kg_yr", "tile_crop_kg_yr", "no_deep_kg_yr"]].sum()
    stats = totals[totals.formulation == "statistical"].copy()
    base = stats[stats.case == "control"].set_index(["cps", "pollutant"])
    # Unflagged crop retains the original split, including where drainage is unknown.
    screen = stats[stats.case.str.startswith("tile_")].copy()
    control = base.reindex(pd.MultiIndex.from_frame(screen[["cps", "pollutant"]]))
    screen["control_kg_yr"] = control.crop_kg_yr.to_numpy()
    screen["mapped_kg_yr"] = (screen.control_kg_yr - control.tile_crop_kg_yr.to_numpy()
                              + screen.tile_crop_kg_yr)
    screen = screen[["case", "cps", "control_kg_yr", "crop_kg_yr", "mapped_kg_yr"]].rename(
        columns={"crop_kg_yr": "all_crop_as_tiled_kg_yr"})
    # Independent transfer experiments start at the same statistical field boundary.
    stats["ceap_huc8_kg_yr"] = stats.crop_kg_yr * stats.pollutant.map(coefficients.ceap_ratio)
    stats["one_day_kg_yr"] = stats.crop_kg_yr * stats.pollutant.map(coefficients.one_day_passage)
    rows = []
    for key, group in by_huc[by_huc.case == "control"].groupby(KEYS):
        masses = group.groupby("harsha_screen").crop_kg_yr.sum().reindex(
            ["upstream", "mixed", "bypass"], fill_value=0.)
        for level in ("low_v", "central", "high_v"):
            passage = coefficients.at[key[-1], level]
            for via_lake in (False, True):
                delta = lake_change(*masses, passage, via_lake)
                _close(delta["downstream_kg_yr"] + delta["retained_change_kg_yr"],
                       group.crop_kg_yr.sum(), "reservoir")
                rows.append(dict(**dict(zip(KEYS, key)), coefficient=level, mixed_upstream=via_lake,
                                 passage=passage, **delta))
    return dict(huc_screen=areas, selected_fields=fields, factors=coefficients.reset_index(),
                by_huc=by_huc, benefits=totals, tile_comparison=screen, transfers=stats,
                harsha=pd.DataFrame(rows))
