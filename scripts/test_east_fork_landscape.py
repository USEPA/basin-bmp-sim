"""Exercise East Fork spatial accounting and new cover crop area offline."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely import box

from scripts.east_fork_landscape import (
    CRS, DATA, FIVEMILE, HA, _read_grid, adoption_sensitivity, partition, run,
)
from scripts.east_fork_screen import screen, targets


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    """Build one report from the unmodified controls and published grids.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Temporary directory factory.

    Returns
    -------
    pathlib.Path
        Output directory.
    """
    folder = tmp_path_factory.mktemp("east_fork") / "landscape"
    run(folder)
    return folder


def test_spatial_closure_and_cross_boundary_accounting(report):
    """Rebuild the HUC and host totals independently from the output rows.

    Parameters
    ----------
    report : pathlib.Path
        Completed report.
    """
    hucs = pd.read_csv(report / "huc12.csv", dtype={"huc12": str}).set_index("huc12")
    parts = pd.read_csv(report / "parcel_huc.csv", dtype={"huc12": str, "dominant_huc12": str})
    assert len(hucs) == 18 and hucs.index.str.fullmatch(r"0[0-9]{11}").all()
    assert len(parts) == 2934 and parts.pid.nunique() == 2563
    assert not parts.duplicated(["pid", "huc12"]).any()
    assert (parts.groupby("pid").size() > 1).sum() == 359
    assert parts.source_ha.min() * HA == pytest.approx(0.386, abs=.01)
    assert parts.loc[~parts.is_dominant, "source_ha"].sum() == pytest.approx(2274.43, abs=.01)
    assert (parts.is_dominant == (parts.huc12 == parts.dominant_huc12)).all()
    assert parts.groupby("pid").is_dominant.sum().eq(1).all()
    np.testing.assert_allclose(parts.groupby("pid").host_fraction.sum(), 1, atol=1e-8)
    assert hucs.huc_in_domain_ha.sum() == pytest.approx(129457.25, abs=.01)
    assert hucs.source_covered_ha.sum() == pytest.approx(49230.36, abs=.01)
    assert hucs.workbook_minus_domain_ha.sum() == pytest.approx(-5477.22, abs=.01)
    assert hucs.dominant_assignment_count.sum() == 2563
    np.testing.assert_allclose(parts.groupby("huc12").source_ha.sum(), hucs.source_covered_ha)
    np.testing.assert_allclose(hucs.source_covered_ha + hucs.uncovered_ha, hucs.huc_in_domain_ha)
    for prefix, area in [("", "huc_in_domain_ha"), ("source_", "source_covered_ha"),
                         ("uncovered_", "uncovered_ha")]:
        values = hucs[[prefix + var + "_ha" for var in ("crop", "water", "other")]]
        assert (values >= 0).all().all()
        np.testing.assert_allclose(values.sum(axis=1), hucs[area])
    assert hucs.uncovered_crop_ha.sum() == pytest.approx(11647.83, abs=.05)
    assert hucs.candidate_ha.sum() == pytest.approx(40405.05, abs=.05)
    assert parts.loc[~parts.control_eligible, "candidate_ha"].eq(0).all()
    assert parts.loc[parts.control_eligible, "pid"].nunique() == 2433


def test_fivemile_nested_screens_and_missing_evidence(report):
    """Check dates, masked area, availability and the two project acreages.

    Parameters
    ----------
    report : pathlib.Path
        Completed report.
    """
    fields = pd.read_csv(report / "fivemile_fields.csv", dtype={"huc12": str})
    assert fields.huc12.eq(FIVEMILE).all() and fields.pid.is_unique
    assert (len(fields), fields.is_dominant.sum(), fields.control_eligible.sum()) == (326, 288, 317)
    steps = fields[["source_ha", "candidate_ha", "corn_soy_2024_ha", "corn_soy_2022_to_2024_ha"]]
    assert (np.diff(steps, axis=1) <= 1e-8).all()
    np.testing.assert_allclose(steps.sum(), [5117.14, 4164.83, 3792.10, 3635.75], rtol=0, atol=.05)
    assert (fields.candidate_ha > 0).sum() == 314
    assert fields.available_ha.eq(0).all()
    np.testing.assert_allclose(fields.unknown_ha, fields.candidate_ha)
    cases = pd.read_csv(report / "historical_targets.csv")
    assert cases.requested_acres.tolist() == [1363, 1400]
    np.testing.assert_allclose(cases.requested_ha, [551.586530, 566.559899])
    assert cases.status.eq("unresolved").all()
    assert cases.lower_available_ha.eq(0).all()
    np.testing.assert_allclose(cases.upper_available_ha, fields.candidate_ha.sum())
    np.testing.assert_allclose(cases.max_shortfall_ha, cases.requested_ha)
    assert cases.min_shortfall_ha.eq(0).all()


def test_gis_report_and_output_protection(report):
    """Check that map, layers and CSVs refer to the same spatial data.

    Parameters
    ----------
    report : pathlib.Path
        Completed report.
    """
    path = report / "landscape.gpkg"
    assert set(gpd.list_layers(path).name) == {
        "huc12", "parcel_huc", "outlets", "fivemile_crop", "corn_soy", "cover_review"}
    outlet = gpd.read_file(path, layer="outlets").iloc[0]
    assert outlet.huc12 == "050902021305" and outlet.assigned_hosts == 2563
    assert outlet.distance_to_fivemile_m == pytest.approx(16003.28, abs=.1)
    for layer in ("cover_review", "fivemile_crop"):
        mapped = gpd.read_file(path, layer=layer)
        assert mapped.crs == CRS and mapped.is_valid.all()
        assert mapped.area.sum() / HA == pytest.approx(4164.83, abs=.05)
    svg = (report / "landscape.svg").read_text(encoding="utf-8")
    assert FIVEMILE in svg and "Outlet 1" in svg and "<image" in svg
    with pytest.raises(FileExistsError):
        run(report)


def test_adoption_cases_use_pooled_acres_and_never_stack():
    """Check Table 41 totals and the distinct cover and tillage cases."""
    cases = adoption_sensitivity(1000)
    assert len(cases) == 14
    pooled = cases[cases.proxy_geography == "six_counties"].set_index("practice")
    assert pooled.reported_acres.to_dict() == {"cover_crop": 39576, "no_till": 338061}
    assert pooled.tillage_acres.eq(565251).all()
    assert pooled.loc["cover_crop", "proxy_fraction"] == pytest.approx(39576 / 565251)
    np.testing.assert_allclose(cases.hypothetical_existing_ha + cases.hypothetical_remaining_ha, 1000)


def test_review_reuses_actual_huc_edges(report, tmp_path):
    """Clip a synthetic review to the same HUC boundary used to cut the mask.

    Parameters
    ----------
    report : pathlib.Path
        Completed report with actual field edges.
    tmp_path : pathlib.Path
        Temporary review directory.
    """
    path = report / "landscape.gpkg"
    mask = gpd.read_file(path, layer="fivemile_crop")
    hucs = gpd.read_file(path, layer="huc12")
    huc = hucs.loc[hucs.huc12 == FIVEMILE, "geometry"].item()
    review = tmp_path / "repeated_edges.gpkg"
    priority = gpd.GeoDataFrame({"source": ["synthetic"]}, geometry=[huc], crs=CRS)
    priority.to_file(review, layer="priority", engine="pyogrio")
    existing = box(245000, 4320000, 250000, 4350000)
    excluded = box(247000, 4320000, 248000, 4350000)
    data = {"source": ["synthetic"] * 3, "status": ["available", "existing", "excluded"]}
    management = gpd.GeoDataFrame(data, geometry=[huc, existing, excluded], crs=CRS)
    management.to_file(review, layer="management", engine="pyogrio")
    result = screen(mask, review)
    areas = result.area.groupby(result.status).sum()
    assert areas["available"] == pytest.approx(mask.difference(existing).area.sum(), rel=0, abs=.001)
    assert areas["excluded"] == pytest.approx(mask.intersection(excluded).area.sum(), rel=0, abs=.001)
    assert areas.get("unknown", 0) + areas.get("outside_priority", 0) < .001


def _review(path, statuses, shapes, source="synthetic check"):
    """Supply a 90% priority footprint and a small management layer.

    Parameters
    ----------
    path : pathlib.Path
        GeoPackage destination.
    statuses : list
        Management status per geometry.
    shapes : list
        Projected polygons.
    source : str
        Source text to validate.
    """
    boundary = gpd.GeoDataFrame({"source": ["test"]}, geometry=[box(0, 0, 900, 100)], crs=CRS)
    boundary.to_file(path, layer="priority", engine="pyogrio")
    data = {"source": [source] * len(shapes), "status": statuses}
    gpd.GeoDataFrame(data, geometry=shapes, crs=CRS).to_file(path, layer="management", engine="pyogrio")


def test_existing_and_excluded_land_cannot_earn_new_area(tmp_path):
    """Resolve duplicates, partial fields, priority limits and overlaps.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated review data.
    """
    mask = gpd.GeoDataFrame({"pid": [1, 1, 2]}, crs=CRS, geometry=[
        box(0, 0, 500, 100), box(400, 0, 500, 100), box(500, 0, 1000, 100)])
    review = tmp_path / "review.gpkg"
    _review(review, ["available", "available", "existing", "excluded", "available"],
            [box(0, 0, 700, 100), box(0, 0, 700, 100), box(100, 0, 400, 100),
             box(0, 0, 200, 100), box(900, 0, 1000, 100)])
    result = screen(mask, review)
    assert (result.area.groupby(result.status).sum() / HA).to_dict() == {
        "outside_priority": 1, "excluded": 2, "existing": 2, "available": 3, "unknown": 2}
    assert (result.area.groupby(result.pid).sum() / HA).to_dict() == {1: 5, 2: 5}
    cases = targets(result)
    assert cases.status.eq("insufficient").all()
    assert cases.lower_available_ha.eq(3).all() and cases.upper_available_ha.eq(5).all()
    np.testing.assert_allclose(cases.min_shortfall_ha, cases.requested_ha - 5)
    np.testing.assert_allclose(cases.max_shortfall_ha, cases.requested_ha - 3)


def test_historical_requests_reach_different_conclusions():
    """An intermediate 560 ha meets only the smaller area request."""
    area = gpd.GeoDataFrame({"pid": [1], "status": ["available"]},
                            geometry=[box(0, 0, 5600, 1000)], crs=CRS)
    assert targets(area).status.tolist() == ["sufficient_area_only", "insufficient"]


@pytest.mark.parametrize("label, source", [("available", "  "), ("new", "test")])
def test_unusable_management_fails(tmp_path, label, source):
    """Reject missing evidence or unsupported status instead of assuming eligibility.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary review directory.
    label : str
        Candidate status.
    source : str
        Source text.
    """
    mask = gpd.GeoDataFrame({"pid": [1]}, geometry=[box(0, 0, 100, 100)], crs=CRS)
    path = tmp_path / "invalid.gpkg"
    _review(path, [label], list(mask.geometry), source)
    with pytest.raises(ValueError):
        screen(mask, path)


def test_overlap_and_bad_raster_fail_before_credit():
    """Reject spatial double counting and an unrecognized raster."""
    mask = gpd.GeoDataFrame({"pid": [1, 2]}, geometry=[box(0, 0, 100, 100), box(0, 0, 90, 90)], crs=CRS)
    with pytest.raises(ValueError, match="overlap"):
        screen(mask)
    whole = mask.iloc[:1]
    with pytest.raises(ValueError, match="source overlap"):
        partition(whole, whole, mask)
    with pytest.raises(ValueError, match="HUC overlap"):
        partition(whole, mask, whole)
    with pytest.raises(ValueError, match="HUC gaps"):
        partition(whole, mask.iloc[1:], whole)
    with pytest.raises(ValueError, match="checksum"):
        _read_grid(DATA / "cdl2024.tif", "0" * 64, 10, whole.geometry.item())
