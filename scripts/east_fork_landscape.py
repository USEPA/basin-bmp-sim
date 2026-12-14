"""Build spatial controls for East Fork without changing the annual studies."""

from __future__ import annotations

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
from rasterio.transform import from_origin
from shapely import box, make_valid, segmentize, union_all
from shapely.geometry import shape

from basin_bmp_sim.config.parcel_geometry import read_parcel_layer, reproject_geometry
from scripts.east_fork_landscape_map import FIVEMILE, write_map
from scripts.east_fork_screen import screen, targets


ROOT = Path(__file__).resolve().parents[1] / "examples/east_fork"
DATA = ROOT / "landscape"
MODEL = ROOT / "plet_rusle/deterministic"
CRS = 32617
HA = 10_000
ACRE_HA = 0.40468564224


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
        Fivemile hectares of class 82 on control-eligible hosts.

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
        New directory for the map, GeoPackage and CSVs.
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
        write_map(hucs, pieces, outlets, stage / "landscape.svg", mask)
        stage.rename(output)


def main():
    """Parse command line arguments and run the East Fork landscape checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--review", type=Path, help="GeoPackage of priority and management evidence for CPS 340")
    args = parser.parse_args()
    run(args.output, args.review)
    print(f"Wrote the map and area ledgers to {args.output}")
    print(pd.read_csv(args.output / "historical_targets.csv").drop(columns="review_sha256").to_string(index=False))


if __name__ == "__main__":
    main()
