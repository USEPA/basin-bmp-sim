"""Build crop units, adoption masks, neighborhood weights and spatial controls."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import yaml
from rasterio.features import shapes
from rasterio.transform import from_origin
from shapely import box, make_valid, segmentize, union_all
from shapely.geometry import shape

from basin_bmp_sim.common.units import M2_PER_HA
from basin_bmp_sim.config.parcel_geometry import read_parcel_layer, reproject_geometry
from examples.east_fork.tools.records import POLLUTANTS, ROOT, _close

DATA = ROOT / "landscape"

MODEL = ROOT / "plet_rusle/deterministic"

CRS = 32617

HA = M2_PER_HA

FIVEMILE = "050902021102"

ACRE_HA = 0.40468564224

# Snap shared edges during overlay. Re-intersecting a clipped field with
# its original HUC can otherwise produce gaps along nearly coincident lines.
_GRID_M = 1e-8

_PRIORITY = ("excluded", "existing", "available")

_STATUSES = ("outside_priority", *_PRIORITY, "unknown")

CELL_M = 1000

TRANSPORT = ROOT / "transport"


def check_area(label, actual, expected, tolerance=1.0):
    """Check spatial accounting in square metres without discarding slivers.

    Parameters
    ----------
    label : str
        Quantity to report on failure.
    actual : array_like
        Measured areas.
    expected : array_like
        Reference areas.
    tolerance : float
        Absolute tolerance in square metres.
    """
    if not np.allclose(actual, expected, rtol=0, atol=tolerance):
        raise ValueError(f"Area mismatch for {label}")


def _read_landscape():
    """Read the common control geography and verify its parcel relationships.

    Returns
    -------
    tuple
        Projected domain, subwatersheds, hosts and reporting point.
    """
    domain = gpd.read_file(MODEL / "domain.gpkg", layer="domain").to_crs(CRS)
    hucs = gpd.read_file(MODEL / "huc_parameters.gpkg", layer="hucs").to_crs(CRS)
    hucs = hucs.rename(columns={"huc_id": "huc12", "areaacres": "huc_attribute_acres"})
    hucs = hucs[["huc12", "name", "huc_attribute_acres", "geometry"]].sort_values("huc12")
    outlets = reproject_geometry(gpd.read_file(MODEL / "outlets.gpkg", layer="outlets"), CRS)
    source = MODEL / "parcels.gpkg"
    hosts = read_parcel_layer(source, "parcels").to_crs(CRS)
    hosts["pid"] = hosts.pid.astype("int64")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        relations = pd.read_sql_query(
            "SELECT pid, huc_id AS dominant_huc12, area_fraction AS assigned_fraction FROM parcel_huc", db)
        eligible = pd.read_sql_query("SELECT pid FROM field_eligibility_cover WHERE cps=340", db)
        links = pd.read_sql_query("SELECT pid, oid FROM parcel_outlets", db)
    if (not hucs.huc12.str.fullmatch(r"[0-9]{12}", na=False).all()
            or not hucs.huc12.is_unique or FIVEMILE not in set(hucs.huc12)):
        raise ValueError("Expected unique HUC12 strings including Fivemile")
    if (not eligible.pid.is_unique or eligible.empty or not eligible.pid.isin(hosts.pid).all()
            or set(hosts.pid) != set(relations.pid) or set(hosts.pid) != set(links.pid)
            or not links.pid.is_unique or set(links.oid.astype(str)) != {"1"}
            or outlets.oid.astype(str).tolist() != ["1"]):
        raise ValueError("Invalid control host eligibility, assignments or outlet links")
    hosts = hosts.merge(relations, on="pid", validate="1:1")
    hosts["control_eligible"] = hosts.pid.isin(eligible.pid)
    return domain, hucs, hosts, outlets


def partition(domain, hucs, hosts):
    """Intersect source polygons with subwatersheds and reconcile both margins.

    Parameters
    ----------
    domain : geopandas.GeoDataFrame
        Study boundary.
    hucs : geopandas.GeoDataFrame
        Projected subwatersheds.
    hosts : geopandas.GeoDataFrame
        Control parcels.

    Returns
    -------
    tuple
        In-domain HUC12 polygons and one row per positive parcel intersection.
    """
    for layer in (domain, hucs, hosts):
        if (layer.crs != CRS or layer.empty or not layer.is_valid.all()
                or not (layer.area > 0).all()):
            raise ValueError("Expected nonempty, valid East Fork polygons in EPSG:32617")
    boundary = union_all(domain.geometry)
    hucs = hucs.copy().reset_index(drop=True)
    hosts = hosts.copy().reset_index(drop=True)
    hucs.geometry = hucs.intersection(boundary)
    hosts.geometry = hosts.intersection(boundary)
    if not (hucs.area > 0).all() or not (hosts.area > 0).all():
        raise ValueError("A control polygon falls outside the domain")
    tiled = union_all(hucs.geometry)
    check_area("HUC gaps", tiled.symmetric_difference(boundary).area, 0)
    check_area("HUC overlap", hucs.area.sum(), tiled.area)
    covered = union_all(hosts.geometry)
    check_area("source overlap", hosts.area.sum(), covered.area)

    pieces = gpd.overlay(hosts, hucs[["huc12", "geometry"]], how="intersection",
                         keep_geom_type=True, make_valid=False)
    pieces = pieces[pieces.area > 0].sort_values(["huc12", "pid"]).reset_index(drop=True)
    pieces["source_ha"] = pieces.area / HA
    pieces["is_dominant"] = pieces.huc12 == pieces.dominant_huc12
    pieces["host_fraction"] = pieces.area / pieces.pid.map(hosts.set_index("pid").area)
    by_pid = pieces.groupby("pid").source_ha
    check_area("parcel pieces", by_pid.sum().reindex(hosts.pid).to_numpy() * HA,
               hosts.area.to_numpy(), 1e-4)
    assigned = pieces[pieces.is_dominant].set_index("pid")
    check_area("dominant HUC", assigned.source_ha.reindex(hosts.pid).to_numpy() * HA,
               by_pid.max().reindex(hosts.pid).to_numpy() * HA, 1e-4)

    index = hucs.huc12
    hucs["huc_in_domain_ha"] = hucs.area / HA
    hucs["source_covered_ha"] = hucs.intersection(covered).area / HA
    hucs["uncovered_ha"] = hucs.huc_in_domain_ha - hucs.source_covered_ha
    hucs["source_coverage_pct"] = 100 * hucs.source_covered_ha / hucs.huc_in_domain_ha
    hucs["eligible_host_overlap_ha"] = index.map(
        pieces[pieces.control_eligible].groupby("huc12").source_ha.sum()).fillna(0)
    hucs["positive_overlap_count"] = index.map(pieces.huc12.value_counts()).fillna(0).astype(int)
    hucs["dominant_assignment_count"] = index.map(hosts.dominant_huc12.value_counts()).fillna(0).astype(int)
    hucs["dominant_assignment_ha"] = index.map(hosts.area.groupby(hosts.dominant_huc12).sum()).fillna(0) / HA
    check_area("HUC pieces", index.map(pieces.groupby("huc12").source_ha.sum()).fillna(0) * HA,
               hucs.source_covered_ha * HA)
    check_area("dominant allocation", hucs.dominant_assignment_ha.sum() * HA, covered.area)
    return hucs, pieces


def _read_grid(path, digest, cell_size, boundary, *, allow_zero=False):
    """Check the exact extract and its coverage before classifying any hosts.

    Parameters
    ----------
    path : pathlib.Path
        Bundled categorical raster.
    digest : str
        Expected file SHA-256.
    cell_size : int
        Native resolution in metres.
    boundary : shapely.geometry.base.BaseGeometry
        Required footprint in the study CRS.
    allow_zero : bool, optional
        Accept zero as a valid class in binary maps.

    Returns
    -------
    tuple
        Native pixel codes, affine transform and CRS.
    """
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected raster checksum for {path.name}")
    with rasterio.open(path) as src:
        values = src.read(1, masked=True)
        if (src.transform != from_origin(src.bounds.left, src.bounds.top, cell_size, cell_size)
                or np.ma.getmaskarray(values).any()
                or (not allow_zero and (values == 0).any())):
            raise ValueError(f"Incomplete grid or unexpected resolution in {path.name}")
        outline = segmentize(box(*src.bounds), cell_size)
        extent = gpd.GeoSeries([outline], crs=src.crs).to_crs(CRS).item()
        if not extent.covers(boundary):
            raise ValueError(f"{path.name} does not cover the requested area")
        return values.data, src.transform, src.crs


def _polygons(values, transform, crs, codes):
    """Trace selected classes on their native grid before reprojection.

    Parameters
    ----------
    values : numpy.ndarray
        Categorical grid.
    transform : affine.Affine
        Pixel to map transform.
    crs : rasterio.crs.CRS
        Grid coordinate system.
    codes : list
        Classes to keep.

    Returns
    -------
    geopandas.GeoDataFrame
        Projected class polygons with edges sampled at cell corners.
    """
    records = []
    # Blocks bound polygon complexity without changing any cell footprints.
    for y in range(0, values.shape[0], 128):
        for x in range(0, values.shape[1], 128):
            block = values[y:y+128, x:x+128]
            origin = from_origin(transform.c + x * transform.a, transform.f + y * transform.e,
                                 transform.a, -transform.e)
            for geom, code in shapes(block, mask=np.isin(block, codes), transform=origin):
                poly = shape(geom)
                if not poly.is_valid:  # A ring can touch itself at a pixel corner.
                    poly = make_valid(poly)
                records.append((int(code), segmentize(poly, transform.a)))
    grid = gpd.GeoDataFrame(records, columns=["class_id", "geometry"], geometry="geometry", crs=crs)
    return grid.to_crs(CRS)


def _measure(layer, grid):
    """Attach crop, open-water and residual hectares to one polygon layer.

    Parameters
    ----------
    layer : geopandas.GeoDataFrame
        HUCs or parcel pieces.
    grid : geopandas.GeoDataFrame
        Class polygons.

    Returns
    -------
    geopandas.GeoDataFrame
        Pixel intersections keyed by the input row.
    """
    features = layer[["geometry"]].assign(row_id=layer.index)
    overlap = gpd.overlay(features, grid, keep_geom_type=True, make_valid=False)
    for code, column in [(82, "crop_ha"), (11, "water_ha")]:
        group = overlap[overlap.class_id == code]
        layer[column] = group.area.groupby(group.row_id).sum().reindex(layer.index, fill_value=0) / HA
    residual = layer.area / HA - layer.crop_ha - layer.water_ha
    if (residual < -1e-8).any():
        raise ValueError("Land-cover areas exceed the polygon")
    layer["other_ha"] = residual.clip(lower=0)
    return overlap


def classify(hucs, pieces, *, all_crops=False):
    """Measure pixel areas in both the modeled and unrepresented landscape.

    Parameters
    ----------
    hucs : geopandas.GeoDataFrame
        Clipped subwatersheds.
    pieces : geopandas.GeoDataFrame
        Area-checked host intersections.
    all_crops : bool, optional
        Return eligible crop fragments keyed to parcel pieces across all HUCs.

    Returns
    -------
    geopandas.GeoDataFrame
        Eligible class 82 footprints in Fivemile or across the domain.
    """
    meta = json.loads((DATA / "source.json").read_text(encoding="utf-8"))
    values, transform, crs = _read_grid(DATA / "annual_nlcd_2024.tif", meta["sha256"],
                                        30, union_all(hucs.geometry))
    if not np.isin(values, [11, 12, 21, 22, 23, 24, 31, 41, 42, 43, 52, 71, 81, 82, 90, 95]).all():
        raise ValueError("Unexpected Annual NLCD classes")
    grid = _polygons(values, transform, crs, [11, 82])
    _measure(hucs, grid)
    overlap = _measure(pieces, grid)

    pieces["candidate_ha"] = pieces.crop_ha.where(pieces.control_eligible, 0.0)
    for column in ("crop_ha", "water_ha", "other_ha"):
        inside = hucs.huc12.map(pieces.groupby("huc12")[column].sum()).fillna(0)
        hucs["source_" + column] = inside
        gap = hucs[column] - inside
        if (gap < -1e-8).any():
            raise ValueError("Source land class exceeds HUC total")
        hucs["uncovered_" + column] = gap.clip(lower=0)
    check_area("uncovered classes", (hucs.uncovered_crop_ha + hucs.uncovered_water_ha
               + hucs.uncovered_other_ha) * HA, hucs.uncovered_ha * HA)
    hucs["candidate_ha"] = hucs.huc12.map(pieces.groupby("huc12").candidate_ha.sum()).fillna(0)
    selected = pieces[pieces.control_eligible]
    if not all_crops:
        selected = selected[selected.huc12 == FIVEMILE]
    mask = overlap[(overlap.class_id == 82) & overlap.row_id.isin(selected.index)].copy()
    mask["pid"] = mask.row_id.map(selected.pid)
    check_area("eligible crop mask", mask.area.sum(), selected.candidate_ha.sum() * HA)
    columns = ["pid", "geometry"]
    if all_crops:
        columns.append("row_id")
    return mask[columns].reset_index(drop=True)


def landscape(*, all_crops=False):
    """Rebuild the area tables and locate the configured reporting point.

    Parameters
    ----------
    all_crops : bool, optional
        Expand the crop mask beyond Fivemile and include parcel piece IDs.

    Returns
    -------
    tuple
        HUCs, parcel pieces, outlet context and the requested crop screen.
    """
    domain, hucs, hosts, outlets = _read_landscape()
    hucs, pieces = partition(domain, hucs, hosts)
    book = pd.read_excel(ROOT / "plet_rusle/reference/EastFork_plet_inputs.xlsx",
                         sheet_name="1. Watershed Land Use", engine="calamine")
    book.index = book.WATERSHED.str.split().str[0]
    if not book.index.is_unique or set(book.index) != set(hucs.huc12):
        raise ValueError("Expected one workbook record per HUC12")
    for name, col in [("total", "TOTAL"), ("cropland", "CROPLAND")]:
        hucs[f"workbook_{name}_acres"] = hucs.huc12.map(book[col])
    if not (np.isfinite(book.TOTAL) & np.isfinite(book.CROPLAND)
            & (book.TOTAL > 0) & book.CROPLAND.between(0, book.TOTAL)).all():
        raise ValueError("Invalid workbook acres")
    hucs["workbook_minus_domain_ha"] = hucs.workbook_total_acres * ACRE_HA - hucs.huc_in_domain_ha
    hucs["attribute_minus_domain_ha"] = hucs.huc_attribute_acres * ACRE_HA - hucs.huc_in_domain_ha
    point = outlets.geometry.item()
    outlets["huc12"] = hucs.loc[hucs.covers(point), "huc12"].item()
    outlets["assigned_hosts"] = len(hosts)
    outlets["distance_to_fivemile_m"] = hucs.loc[hucs.huc12 == FIVEMILE].distance(point).item()
    mask = classify(hucs, pieces, all_crops=all_crops)
    return hucs, pieces, outlets, mask


def crop_history(mask, boundary):
    """Compare nested corn or soybean screens inside the NLCD footprint.

    Parameters
    ----------
    mask : geopandas.GeoDataFrame
        Eligible-host class 82 fragments in Fivemile.
    boundary : shapely.geometry.base.BaseGeometry
        Fivemile polygon.

    Returns
    -------
    geopandas.GeoDataFrame
        Class 82 area with corn or soy in 2024, flagged for all three years.
    """
    years = json.loads((DATA / "source.json").read_text(encoding="utf-8"))["cdl"]["years"]
    # S32. Count double-crop codes once even when both crops occur.
    codes = [1, 225, 226, 228, 237, 241, 5, 26, 239, 240, 254]
    current, transform, crs = _read_grid(DATA / "cdl2024.tif", years["2024"]["sha256"], 10, boundary)
    now = np.isin(current, codes)
    persistent = now.copy()
    for year in ("2022", "2023"):
        values, earlier, source_crs = _read_grid(
            DATA / f"cdl{year}.tif", years[year]["sha256"], 30, boundary)
        # The grids nest exactly. Split the footprint of each coarse cell
        # without interpolating classes or inferring finer historical detail.
        x = (transform.c - earlier.c) / transform.a
        y = (transform.f - earlier.f) / transform.e
        col, row = round(x), round(y)
        if source_crs != crs or (col, row) != (x, y) or min(col, row) < 0:
            raise ValueError("CDL grids are not nested")
        prior = np.isin(values, codes).repeat(3, axis=0).repeat(3, axis=1)
        window = prior[row:row+now.shape[0], col:col+now.shape[1]]
        if window.shape != now.shape:
            raise ValueError("Historical CDL grid does not span the current window")
        persistent &= window
    crops = _polygons(now.astype("uint8") + persistent, transform, crs, [1, 2])
    overlap = gpd.overlay(mask, crops, keep_geom_type=True, make_valid=False)
    overlap["all_three_years"] = overlap.pop("class_id") == 2
    return overlap


def field_summary(pieces, history, screened):
    """Roll up disjoint fragments while retaining zero-candidate hosts.

    Parameters
    ----------
    pieces : geopandas.GeoDataFrame
        Parcel intersections by HUC.
    history : geopandas.GeoDataFrame
        Two nested corn or soybean screens.
    screened : geopandas.GeoDataFrame
        Additionality review results.

    Returns
    -------
    pandas.DataFrame
        One row for each parcel intersecting Fivemile.
    """
    fields = pieces[pieces.huc12 == FIVEMILE].drop(columns="geometry").set_index("pid")
    for name, part in (("corn_soy_2024_ha", history),
                       ("corn_soy_2022_to_2024_ha", history[history.all_three_years])):
        fields[name] = part.area.groupby(part.pid).sum().reindex(fields.index, fill_value=0) / HA
    if ((fields.corn_soy_2024_ha > fields.candidate_ha + 1e-8)
            | (fields.corn_soy_2022_to_2024_ha > fields.corn_soy_2024_ha + 1e-8)).any():
        raise ValueError("Crop history exceeds the underlying footprint")
    columns = []
    for state in ("outside_priority", "excluded", "existing", "available", "unknown"):
        part = screened[screened.status == state]
        columns.append(state + "_ha")
        fields[columns[-1]] = part.area.groupby(part.pid).sum().reindex(fields.index, fill_value=0) / HA
    check_area("review by host", fields[columns].sum(axis=1) * HA, fields.candidate_ha * HA, 1e-4)
    return fields.reset_index()


def adoption_sensitivity(candidate_ha):
    """Transfer each county ratio and the pooled ratio in separate scenarios.

    Parameters
    ----------
    candidate_ha : float
        Candidate hectares of class 82 in the selected eligibility frame.

    Returns
    -------
    pandas.DataFrame
        Illustrative aggregate areas for each independent practice case.
    """
    census = pd.read_csv(DATA / "county_practices.csv").set_index("county")
    data = census[["notill_ac", "reduced_ac", "conventional_ac", "cover_ac"]]
    counties = {"Brown", "Clermont", "Clinton", "Hamilton", "Highland", "Warren"}
    if (not data.index.is_unique or set(data.index) != counties
            or not np.isfinite(data).all().all() or (data < 0).any().any()):
        raise ValueError("Incomplete 2022 county practice figures")
    data = pd.concat([data, data.sum().to_frame("six_counties").T])
    tillage = data.notill_ac + data.reduced_ac + data.conventional_ac
    if (tillage <= 0).any() or (data.cover_ac > tillage).any():
        raise ValueError("County ratios cannot be used as area fractions")
    rows = []
    for name, numerator in [("cover_crop", data.cover_ac), ("no_till", data.notill_ac)]:
        ratio = numerator / tillage
        cases = pd.DataFrame(dict(practice=name, reported_acres=numerator, tillage_acres=tillage,
                                  proxy_fraction=ratio, candidate_ha=candidate_ha,
                                  hypothetical_existing_ha=candidate_ha * ratio,
                                  hypothetical_remaining_ha=candidate_ha * (1 - ratio)))
        rows.append(cases.rename_axis("proxy_geography").reset_index())
    return pd.concat(rows, ignore_index=True)


def run(output, review=None):
    """Build the offline landscape report in a new directory.

    Parameters
    ----------
    output : pathlib.Path
        New directory for the GeoPackage and CSVs.
    review : pathlib.Path, optional
        Independently reviewed cover crop polygons.
    """

    if output.exists():
        raise FileExistsError(f"Choose a new output directory, {output} exists")
    hucs, pieces, outlets, mask = landscape()
    focus = hucs[hucs.huc12 == FIVEMILE]
    history = crop_history(mask, focus.geometry.item())
    screened = screen(mask, review)
    fields = field_summary(pieces, history, screened)
    scenarios = adoption_sensitivity(fields.candidate_ha.sum())
    requests = targets(screened)
    requests["review_sha256"] = "none" if review is None else sha256(review.read_bytes()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "landscape"
        stage.mkdir()
        layers = {"huc12": hucs, "parcel_huc": pieces, "outlets": outlets,
                  "fivemile_crop": mask, "corn_soy": history, "cover_review": screened}
        for name, layer in layers.items():
            layer.to_file(stage / "landscape.gpkg", layer=name, driver="GPKG",
                          engine="pyogrio", index=False)
        tables = {"huc12": hucs.drop(columns="geometry"), "parcel_huc": pieces.drop(columns="geometry"),
                  "fivemile_fields": fields, "historical_targets": requests,
                  "adoption_sensitivity": scenarios}
        for name, table in tables.items():
            table.to_csv(stage / f"{name}.csv", index=False, float_format="%.12g")
        stage.rename(output)


def _validate(frame, layer):
    """Reject missing, nonpolygonal or unusable areas before overlay.

    Parameters
    ----------
    frame : geopandas.GeoDataFrame
        Candidate or review polygons.
    layer : str
        Layer name for diagnostics.
    """
    if (not isinstance(frame, gpd.GeoDataFrame) or "geometry" not in frame
            or frame.empty or frame.crs is None or not frame.is_valid.all()
            or not frame.geom_type.isin(["Polygon", "MultiPolygon"]).all()
            or frame.is_empty.any() or not np.isfinite(frame.bounds.to_numpy()).all()):
        raise ValueError(f"{layer} requires valid nonempty polygons and a declared CRS")


def _review(path, layer):
    """Read attributed review geometries and place them in the mask CRS.

    Parameters
    ----------
    path : pathlib.Path
        GeoPackage supplied for the current screening run.
    layer : str
        Priority boundary or management evidence.

    Returns
    -------
    geopandas.GeoDataFrame
        Checked polygons in metres.
    """
    if layer not in set(gpd.list_layers(path)["name"]):
        raise ValueError(f"Missing {layer} review layer")
    frame = gpd.read_file(path, layer=layer, engine="pyogrio")
    _validate(frame, layer)
    if "source" not in frame or not all(isinstance(v, str) and v.strip() for v in frame["source"]):
        raise ValueError(f"Every {layer} polygon requires a nonblank source")
    frame = frame.to_crs(CRS)
    _validate(frame, layer)
    return frame


def _areal_parts(geom):
    """Keep polygonal components while discarding contact lines and points.

    Parameters
    ----------
    geom : shapely.geometry.base.BaseGeometry
        Result of an intersection or difference.

    Returns
    -------
    shapely.geometry.base.BaseGeometry
        Areal component or an empty geometry.
    """
    if geom.geom_type in {"Polygon", "MultiPolygon"}:
        return geom
    if geom.geom_type == "GeometryCollection":
        return union_all([_areal_parts(part) for part in geom.geoms if part.area > 0])
    return union_all([])


def screen(mask, review=None):
    """Partition crop fragments by evidence of suitability and prior treatment.

    Parameters
    ----------
    mask : geopandas.GeoDataFrame
        Fivemile class 82 polygons on eligible hosts with pid in EPSG:32617.
    review : pathlib.Path, optional
        GeoPackage with priority and management layers. Available means
        independently confirmed suitable with no existing cover crop.

    Returns
    -------
    geopandas.GeoDataFrame
        Exclusive areas by pid and status. Missing evidence remains unknown.
    """
    _validate(mask, "mask")
    if mask.crs != CRS or "pid" not in mask or mask.pid.isna().any():
        raise ValueError("Expected a mask with pid in EPSG:32617")
    # Repeated pixels or fragments of one host can contribute area only once.
    hosts = mask[["pid", "geometry"]].dissolve(by="pid")
    if not np.isclose(hosts.area.sum(), union_all(hosts.geometry).area, atol=1e-4, rtol=0):
        raise ValueError("Crop mask polygons overlap across hosts")
    if review is None:
        return hosts.assign(status="unknown").reset_index()[["pid", "status", "geometry"]]

    priority = union_all(_review(Path(review), "priority").geometry, grid_size=_GRID_M)
    management = _review(Path(review), "management")
    if "status" not in management or not management.status.isin(_PRIORITY).all():
        raise ValueError("Management status must be excluded, existing or available")
    boundaries = {s: union_all(management.loc[management.status == s, "geometry"], grid_size=_GRID_M)
                  for s in _PRIORITY}
    rows = []
    for pid, field in hosts.geometry.items():
        parts = {"outside_priority": field.difference(priority, grid_size=_GRID_M)}
        remainder = _areal_parts(field.intersection(priority, grid_size=_GRID_M))
        for status, boundary in boundaries.items():
            if remainder.area == 0 or boundary.is_empty:
                continue
            parts[status] = remainder.intersection(boundary, grid_size=_GRID_M)
            remainder = _areal_parts(remainder.difference(boundary, grid_size=_GRID_M))
        parts["unknown"] = remainder
        rows.extend((pid, status, _areal_parts(area)) for status, area in parts.items() if area.area > 0)
    result = gpd.GeoDataFrame(rows, columns=["pid", "status", "geometry"], geometry="geometry", crs=CRS)
    _validate(result, "screened area")
    totals = result.area.groupby(result.pid).sum().reindex(hosts.index)
    if not np.allclose(totals, hosts.area, rtol=0, atol=1e-4):
        raise ValueError("Screened area does not reconcile with each host")
    return result


def targets(screened):
    """Bound the shortfall for the two historical Fivemile area requests.

    Parameters
    ----------
    screened : geopandas.GeoDataFrame
        Exclusive polygons returned by screen.

    Returns
    -------
    pandas.DataFrame
        Area bounds and conditional feasibility for each acreage request.
    """
    _validate(screened, "screened area")
    if (screened.crs != CRS or "status" not in screened
            or not screened.status.isin(_STATUSES).all()):
        raise ValueError("Expected screened areas and known status labels in EPSG:32617")
    areas = screened.area.groupby(screened.status).sum() / HA
    lower = areas.get("available", 0.0)
    upper = lower + areas.get("unknown", 0.0)
    rows = []
    for acres in (1363, 1400):
        requested = acres * ACRE_HA
        status = "unresolved"
        if requested > upper:
            status = "insufficient"
        elif requested <= lower:
            status = "sufficient_area_only"
        rows.append(dict(requested_acres=acres, requested_ha=requested,
                         lower_available_ha=lower, upper_available_ha=upper,
                         min_shortfall_ha=max(0.0, requested - upper),
                         max_shortfall_ha=max(0.0, requested - lower), status=status))
    return pd.DataFrame(rows)


def _units(repeated, boundary, field):
    """Combine fragments of one parent inside Fivemile and check both area margins.

    Parameters
    ----------
    repeated : geopandas.GeoDataFrame
        Eligible fragments with corn or soy in each crop year.
    boundary : shapely.geometry.base.BaseGeometry
        Fivemile boundary in the study projection.
    field : pandas.DataFrame
        Parcel by HUC intersections and tile hectares on the repeated footprint.

    Returns
    -------
    geopandas.GeoDataFrame
        One positive treatment unit per parent with its tile overlap.
    """
    if repeated.empty or repeated.crs != CRS or repeated.pid.isna().any():
        raise ValueError("Expected projected Fivemile crop fragments with a parent ID")
    units = repeated[["pid", "geometry"]].dissolve("pid").sort_index()
    if not units.is_valid.all() or not (units.area > 0).all():
        raise ValueError("Invalid or empty cropped unit")
    check_area("crop fragments", units.area, repeated.area.groupby(repeated.pid).sum().reindex(units.index), 1e-4)
    footprint = union_all(units.geometry)
    check_area("overlapping crop units", units.area.sum(), footprint.area, 1e-4)
    check_area("crops outside Fivemile", footprint.difference(boundary).area, 0., 1e-4)

    local = field.loc[field.huc12 == FIVEMILE].set_index("pid")
    local.index = local.index.astype("int64")
    if not local.index.is_unique or not units.index.isin(local.index).all():
        raise ValueError("Expected one Fivemile intersection for every cropped parent")
    units["crop_ha"] = units.area / HA
    units["tile_crop_ha"] = local.tile_crop_ha
    if (not np.isfinite(units.tile_crop_ha).all() or (units.tile_crop_ha < 0).any()
            or (units.tile_crop_ha > units.crop_ha + 1e-8).any()
            or (units.crop_ha > local.candidate_ha.reindex(units.index) + 1e-8).any()):
        raise ValueError("Expected tile overlap within repeated crops and eligible cultivated area")
    check_area("Fivemile tile overlap", units.tile_crop_ha.sum() * HA, field.tile_crop_ha.sum() * HA, 1e-4)
    return units.reset_index()[["pid", "crop_ha", "tile_crop_ha", "geometry"]]


def pilot_land():
    """Measure mapped crop and likely tile area on a common three-year footprint.

    Returns
    -------
    geopandas.GeoDataFrame
        Fivemile candidate units in EPSG:32617 sorted by integer parent ID.
    """

    hucs, pieces, _, mask = landscape(all_crops=True)
    boundary = hucs.loc[hucs.huc12 == FIVEMILE].geometry.item()
    rows = pieces.index[pieces.huc12 == FIVEMILE]
    history = crop_history(mask[mask.row_id.isin(rows)], boundary)
    repeated = history[history.all_three_years]
    # Keep the original row_id through the overlay, including cross-boundary parents.
    _, field = drainage(hucs, pieces, repeated)
    return _units(repeated, boundary, field)


def write_neighborhoods(folder, land):
    """Vary the spatial sampling scope without changing areas or rate curves.

    Parameters
    ----------
    folder : pathlib.Path
        Pilot input directory with the independent stochastic parcel package.
    land : geopandas.GeoDataFrame
        Crop units with integer IDs in the East Fork projection.

    Returns
    -------
    pandas.DataFrame
        Grid assignment and centroid coordinates by parent parcel ID.
    """

    if (land.crs != CRS or land.empty or land.pid.isna().any() or not land.pid.is_unique
            or not land.is_valid.all() or not (land.area > 0).all()):
        raise ValueError("Expected unique projected crop units in EPSG:32617")
    centers = land.geometry.centroid
    groups = [f"grid_{int(x // CELL_M)}_{int(y // CELL_M)}" for x, y in zip(centers.x, centers.y)]
    cells = pd.DataFrame(dict(pid=land.pid, group=groups, centroid_x_m=centers.x,
                              centroid_y_m=centers.y)).sort_values("pid", ignore_index=True)

    source = folder / "parcels_stochastic.gpkg"
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        pids = [row[0] for row in db.execute("SELECT pid FROM parcels ORDER BY pid")]
        curves = pd.read_sql_query("SELECT * FROM input_pollutant_load_rate ORDER BY id", db)
    if pids != cells.pid.tolist():
        raise ValueError("Neighborhoods must cover exactly the pilot parcel IDs")
    if (curves.pid.notna().any() or "sample_group" in curves
            or not curves.pollutant.is_unique or set(curves.pollutant) != set(POLLUTANTS)):
        raise ValueError("Expected one independent wildcard rate curve per pollutant")

    # The evaluator keys the draw by pollutant as well as the sample group.
    rates = curves.drop(columns=["id", "pid"])
    for case, labels in (("neighborhood", cells["group"]), ("regional", "region")):
        target = folder / f"parcels_{case}.gpkg"
        shutil.copyfile(source, target)
        assignments = cells[["pid"]].assign(sample_group=labels)
        with closing(sqlite3.connect(target)) as db, db:
            db.execute("ALTER TABLE input_pollutant_load_rate ADD COLUMN sample_group TEXT")
            db.execute("DELETE FROM input_pollutant_load_rate")
            assignments.merge(rates, how="cross").to_sql(
                "input_pollutant_load_rate", db, if_exists="append", index=False)
    cells.to_csv(folder / "neighborhoods.csv", index=False)
    return cells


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
    meta = json.loads((TRANSPORT / "source.json").read_text(encoding="utf-8"))
    pixels, transform, crs = _read_grid(TRANSPORT / meta["file"], meta["sha256"], 30,
                                        union_all(hucs.geometry), allow_zero=True)
    if set(np.unique(pixels)) != {0, 1}:
        raise ValueError("Expected a binary AgTile-US window")
    grid = _polygons(pixels, transform, crs, [1])
    index = pd.read_csv(TRANSPORT / "monitoring.csv", dtype=str)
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


def watershed_units():
    """Separate eligible cultivated ground and untreated source area on each host.

    Returns
    -------
    geopandas.GeoDataFrame
        Nonoverlapping source units in EPSG:32617 with the original parent IDs.
    """
    domain, _, hosts, _ = _read_landscape()
    boundary = union_all(domain.geometry)
    hosts.geometry = hosts.intersection(boundary)
    with closing(sqlite3.connect((MODEL / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        eligible = {pid for pid, in db.execute("SELECT pid FROM input_land_cover WHERE value='cropland'")}
    meta = json.loads((DATA / "source.json").read_text(encoding="utf-8"))
    pixels, transform, crs = _read_grid(DATA / "annual_nlcd_2024.tif", meta["sha256"], 30, boundary)
    grid = _polygons(pixels, transform, crs, [82])
    overlap = gpd.overlay(hosts.loc[hosts.pid.isin(eligible), ["pid", "geometry"]],
                          grid, keep_geom_type=True, make_valid=False)
    # Snap at submillimetre precision to avoid residual slivers along shared edges.
    cropped = overlap.geometry.groupby(overlap.pid).agg(lambda g: union_all(g, grid_size=1e-6))
    if set(cropped.index) != eligible:
        raise ValueError("Every crop-dominant host must intersect the cultivated mask")
    records = []
    offset = int(hosts.pid.max())
    for host in hosts.itertuples():
        field = host.geometry
        if host.pid in eligible:
            crop = _areal_parts(field.intersection(cropped[host.pid], grid_size=1e-6))
            remainder = _areal_parts(field.difference(crop, grid_size=1e-6))
            # Keep sub-0.001 m² numerical remnants with their parent instead of
            # creating nearly empty source polygons at the domain boundary.
            if remainder.area < 0.001:
                records.append((host.pid, host.pid, 1, field))
                continue
            records.append((host.pid, host.pid, 1, crop))
            field = remainder
        records.append((host.pid + offset if host.pid in eligible else host.pid, host.pid, 0, field))
    units = gpd.GeoDataFrame(records, columns=["pid", "parent_pid", "cultivated", "geometry"],
                             geometry="geometry", crs=CRS).sort_values("pid")
    if not units.pid.is_unique or not units.is_valid.all() or not (units.area > 0).all():
        raise ValueError("Invalid cultivated or untreated source unit")
    check_area("split hosts", units.area.groupby(units.parent_pid).sum().reindex(hosts.pid).to_numpy(),
               hosts.area.to_numpy(), 0.01)
    check_area("cultivated footprint", units[units.cultivated == 1].area.sum(), overlap.area.sum())
    return units


def _watershed_package(units, path):
    """Write the cultivated EF-3 inputs using the packaged annual-model schema.

    Parameters
    ----------
    units : geopandas.GeoDataFrame
        Cultivated and untreated geometries from :func:`watershed_units`.
    path : pathlib.Path
        Fresh GeoPackage destination.
    """
    from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES, INPUT_SCHEMA_VERSION

    eligible = units.loc[(units.cultivated == 1) & (units.area >= 30**2), "pid"].tolist()
    units.to_file(path, layer="parcels", engine="pyogrio", FID="pid", index=False)
    source = ROOT / "data/watershed/fields.gpkg"
    with closing(sqlite3.connect(path.resolve().as_uri(), uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("ATTACH DATABASE ? AS original", (source.as_uri() + "?mode=ro",))
        db.execute("CREATE TABLE model_input_schema (schema_version INTEGER NOT NULL)")
        db.execute("INSERT INTO model_input_schema VALUES (?)", (INPUT_SCHEMA_VERSION,))
        tables = ["parcel_down", "parcel_outlets", "input_pollutant_load_rate"]
        db.execute("CREATE TABLE parcel_down (id INTEGER PRIMARY KEY, pid INTEGER UNIQUE REFERENCES parcels(pid), "
                   "pid_down INTEGER REFERENCES parcels(pid), CHECK(pid!=pid_down))")
        db.execute("INSERT INTO parcel_down(pid,pid_down) SELECT u.pid,d.pid_down FROM parcels u "
                   "JOIN original.parcel_down d ON u.parent_pid=d.pid")
        db.execute("CREATE TABLE parcel_outlets (id INTEGER PRIMARY KEY, pid INTEGER UNIQUE REFERENCES parcels(pid), "
                   "oid TEXT NOT NULL)")
        db.execute("INSERT INTO parcel_outlets(pid,oid) SELECT u.pid,o.oid FROM parcels u "
                   "JOIN original.parcel_outlets o ON u.parent_pid=o.pid")
        for table, codes in (("field_eligibility_mixed", (329, 340, 590)), ("field_eligibility_cover", (340,))):
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), "
                       "cps INTEGER NOT NULL, UNIQUE(pid,cps))")
            db.executemany(f"INSERT INTO {table}(pid,cps) VALUES (?,?)", [(p, c) for p in eligible for c in codes])
            tables.append(table)
        for table in GPKG_DELIVERY_RATIO_TABLES.values():
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, pid INTEGER, oid TEXT, value REAL, units TEXT)")
            db.execute(f"INSERT INTO {table}(value,units) VALUES (1,'fraction')")
            tables.append(table)
        db.execute("CREATE TABLE input_pollutant_load_rate (id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), "
                   "pollutant TEXT, value REAL, min REAL, p10 REAL, p25 REAL, p50 REAL, p75 REAL, p90 REAL, max REAL, "
                   "sample_group TEXT, units TEXT, UNIQUE(pid,pollutant))")
        db.execute("INSERT INTO input_pollutant_load_rate(pid,pollutant,min,p10,p25,p50,p75,p90,max,sample_group,units) "
                   "SELECT u.pid,r.pollutant,r.min,r.p10,r.p25,r.p50,r.p75,r.p90,r.max,r.sample_group,r.units "
                   "FROM parcels u JOIN original.input_pollutant_load_rate r ON u.parent_pid=r.pid")
        db.executemany("INSERT INTO gpkg_contents(table_name,data_type,identifier) VALUES (?, 'attributes', ?)",
                       [(name, name) for name in tables])
        if (db.execute("SELECT COUNT(*) FROM parcel_outlets").fetchone()[0] != len(units)
                or db.execute("SELECT COUNT(*) FROM input_pollutant_load_rate").fetchone()[0] != 3 * len(units)):
            raise ValueError("Each source needs one outlet and all three pollutants")


def _watershed_rates(package, *, fixed=False):
    """Use the deterministic benchmarks as expected rates on the same source layer.

    Parameters
    ----------
    package : pathlib.Path
        Writable copy of the parcel GeoPackage with the historical curves.
    fixed : bool
        Use constant rates instead of scaling the quantile ordinates.
    """
    from examples.east_fork.tools.rates import quantile_mean

    source = ROOT / "statistical/deterministic/parcels.gpkg"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        targets = dict(db.execute("SELECT pollutant,value FROM input_pollutant_load_rate "
                                  "WHERE pid IS NULL AND units='kg/ha/year'"))
    knots = ["min", "p10", "p25", "p50", "p75", "p90", "max"]
    with closing(sqlite3.connect(package)) as db, db:
        curves = db.execute(f"SELECT DISTINCT pollutant,units,{','.join(knots)} FROM input_pollutant_load_rate").fetchall()
        if len(curves) != 3 or {row[0] for row in curves} != set(targets) or set(targets) != set(POLLUTANTS):
            raise ValueError("Expected one common curve per pollutant")
        for pol, unit, *values in curves:
            if unit != "kg/ha/year" or targets[pol] <= 0:
                raise ValueError("Expected positive annual rates in kg/ha/year")
            factor = targets[pol] / quantile_mean(dict(zip(knots, values)))
            assignments = ", ".join(f"{key}=?" for key in knots)
            db.execute(f"UPDATE input_pollutant_load_rate SET value=?, {assignments} WHERE pollutant=?",
                       (targets[pol] if fixed else None, *(None if fixed else x * factor for x in values), pol))


def _watershed_access(folder, study, crop_area):
    """Restrict new enrollment without removing loads or revaluing existing BMPs.

    Parameters
    ----------
    folder : pathlib.Path
        Generated EF-3 inputs.
    study : dict
        Cultivated study with local strategy paths.
    crop_area : float
        Candidate hectares for the county adoption comparison.
    """
    census = adoption_sensitivity(crop_area)
    pooled = census[census.proxy_geography == "six_counties"].set_index("practice").proxy_fraction
    prior = {329: pooled.no_till, 340: pooled.cover_crop}
    optional = deepcopy(study)
    mixed, = [row for row in study["strategies"] if row["name"] == "mixed_300"]
    optional["strategies"] = []
    package = folder / "cultivated.gpkg"
    with closing(sqlite3.connect(package)) as db, db:
        pairs = db.execute("SELECT pid,cps FROM field_eligibility_mixed ORDER BY pid,cps").fetchall()
        draws = {}
        for pid, cps in pairs:
            token = f"watershed-v1/{cps}/{pid}".encode("utf-8")
            draws[pid, cps] = int.from_bytes(sha256(token).digest()[:8], "big") / 2**64
        for name, share_590 in (("after_prior", 0.), ("prior_590", .5)):
            prior[590] = share_590
            table = f"eligible_{name}"
            db.execute(f"CREATE TABLE {table}(id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), "
                       "cps INTEGER NOT NULL, UNIQUE(pid,cps))")
            db.execute("INSERT INTO gpkg_contents(table_name,data_type,identifier) VALUES (?, 'attributes', ?)",
                       (table, table))
            db.executemany(f"INSERT INTO {table}(pid,cps) VALUES (?,?)",
                           [(p, c) for p, c in pairs if draws[p, c] >= prior[c]])
            source = dict(study["strategy_defaults"]["parcel_source"], eligibility_table=table)
            optional["strategies"].append(dict(deepcopy(mixed), name=name, parcel_source=source))
    (folder / "study_access.yaml").write_text(yaml.safe_dump(optional, sort_keys=False), encoding="utf-8")


def watershed_cases(output):
    """Prepare, without evaluating, EF-3 and its matched sensitivity cases.

    Parameters
    ----------
    output : pathlib.Path
        New directory for relative-path native configurations and model inputs.
    """
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    base = ROOT / "watershed"
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "cases"
        stage.mkdir()
        original = stage / "historical_rates.gpkg"
        units = watershed_units()
        _watershed_package(units, original)
        for name in ("cultivated", "fixed"):
            package = stage / f"{name}.gpkg"
            shutil.copyfile(original, package)
            _watershed_rates(package, fixed=name == "fixed")
        study = yaml.safe_load((base / "study_cultivated.yaml").read_bytes())
        evaluation = yaml.safe_load((base / study["evaluation"]).read_bytes())
        template = yaml.safe_load((base / evaluation["input_files"]["model_config"]).read_bytes())
        defaults = study["strategy_defaults"]
        for config, key in ((defaults, "cost_table"), (template, "domain"), (template, "outlets"),
                            (template, "bmp_efficiency")):
            source = base / config[key]
            shutil.copyfile(source, stage / source.name)
            config[key] = source.name
        for entry in [defaults, *study["strategies"]]:
            if "parcel_source" in entry:
                entry["parcel_source"].update(path="cultivated.gpkg", domain_path=template["domain"])
        offered = units[(units.cultivated == 1) & (units.area >= 30**2)]
        _watershed_access(stage, study, offered.area.sum() / HA)
        # All strategies read the same physical units. Only the evaluator sees
        # different statistical inputs.
        for name in ("cultivated", "historical_rates", "fixed", "no_deep"):
            model = deepcopy(template)
            study["evaluation"] = f"evaluation_{name}.yaml"
            evaluation["input_files"]["model_config"] = f"formulation_{name}.yaml"
            model["parcels"] = "cultivated.gpkg" if name == "no_deep" else f"{name}.gpkg"
            if name == "no_deep":
                model["bmp_exposure"].extend(
                    dict(cps=code, pollutant=pol, pathway="deep subsurface",
                         efficiency_basis="conditional_on_susceptible_mass", fraction=0)
                    for code in model["cps"] for pol in ("TN", "TP"))
            for label, config in (("study", study), ("evaluation", evaluation), ("formulation", model)):
                (stage / f"{label}_{name}.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
        stage.rename(output)


def main():
    """Parse command line arguments and run the East Fork landscape checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--watershed", action="store_true", help="rebuild EF-3 and its optional studies and stop")
    group.add_argument("--review", type=Path, help="GeoPackage of priority and management evidence for CPS 340")
    args = parser.parse_args()
    if args.watershed:
        watershed_cases(args.output)
        print(f"Wrote the EF-3 inputs to {args.output}")
        return
    run(args.output, args.review)
    print(f"Wrote the spatial layers and area ledgers to {args.output}")
    print(pd.read_csv(args.output / "historical_targets.csv").drop(columns="review_sha256").to_string(index=False))


if __name__ == "__main__":
    main()
