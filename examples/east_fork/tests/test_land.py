"""Check land in the East Fork example."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely import box

from examples.east_fork.tools.enrollment import candidate_table
from examples.east_fork.tools.land import (
    ACRE_HA,
    CRS,
    DATA,
    FIVEMILE,
    HA,
    _read_grid,
    _units,
    adoption_sensitivity,
    partition,
    pilot_land,
    run,
    screen,
    targets,
)
from examples.east_fork.tools.rates import resolve_pricing
from examples.east_fork.tools.records import ROOT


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
    """Reconcile GeoPackage features with the CSVs by HUC and field.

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
    footprint = pd.read_csv(report / "fivemile_fields.csv").set_index("pid")
    hectares = mapped.area.groupby(mapped.pid).sum() / HA
    np.testing.assert_allclose(hectares.reindex(footprint.index, fill_value=0), footprint.candidate_ha)
    assert str(outlet.oid) == "1"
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


@pytest.fixture
def pieces():
    """Separate two fragments of one host and include a neighboring HUC record.

    Returns
    -------
    tuple
        Projected repeated crop pieces, pilot boundary and parcel by HUC records.
    """
    crop = gpd.GeoDataFrame({"pid": [10, 2, 10]},
                            geometry=[box(0, 0, 10, 10), box(10, 0, 20, 10), box(20, 0, 30, 10)],
                            crs=CRS)
    field = pd.DataFrame({"pid": ["10", "10", "2", "3"],
                          "huc12": ["050902021302", FIVEMILE, FIVEMILE, FIVEMILE],
                          "candidate_ha": [.1, .03, .01, .05], "tile_crop_ha": [0., .007, 0., 0.]})
    return crop, box(0, 0, 30, 20), field


def test_disjoint_fragments_and_numeric_parent_order(pieces):
    """Retain multipart parents once and omit units without repeated crops.

    Parameters
    ----------
    pieces : tuple
        Synthetic intersections.
    """
    land = _units(*pieces)
    assert list(land.pid) == [2, 10] and land.crs == CRS
    assert land.geom_type.tolist() == ["Polygon", "MultiPolygon"]
    np.testing.assert_allclose(land.crop_ha, [.01, .02])
    np.testing.assert_allclose(land.tile_crop_ha, [0., .007])


def test_crop_overlap_and_clip(pieces):
    """Reject duplicated pixels within and across units and fragments outside the HUC.

    Parameters
    ----------
    pieces : tuple
        Synthetic intersections.
    """
    crop, boundary, field = pieces
    with pytest.raises(ValueError, match="outside Fivemile"):
        _units(crop, box(0, 0, 29, 10), field)
    with pytest.raises(ValueError, match="crop fragments"):
        _units(crop.iloc[[0, 1, 2, 2]], boundary, field)
    crop.loc[1, "geometry"] = box(9, 0, 20, 10)
    with pytest.raises(ValueError, match="overlapping crop units"):
        _units(crop, boundary, field)


def test_tile_nesting_and_omitted_units(pieces):
    """Require tile area on the exact three-year footprint and reconcile omitted rows.

    Parameters
    ----------
    pieces : tuple
        Synthetic intersections.
    """
    crop, boundary, field = pieces
    for bad in (.021, -1., np.nan):
        with pytest.raises(ValueError, match="tile overlap within"):
            _units(crop, boundary, field.assign(tile_crop_ha=[0., bad, 0., 0.]))
    field.loc[3, "tile_crop_ha"] = .01
    with pytest.raises(ValueError, match="Fivemile tile overlap"):
        _units(crop, boundary, field)


@pytest.fixture(scope="module")
def published_fields():
    """Reuse the mapped footprint for the geometry and historical enrollment checks.

    Returns
    -------
    geopandas.GeoDataFrame
        Published cropland units in persistent field order.
    """

    return pilot_land()


def test_published_pilot_footprint(published_fields):
    """Check the actual source package used by both standard studies.

    Parameters
    ----------
    published_fields : geopandas.GeoDataFrame
        The 309 Fivemile crop units.
    """
    fields = published_fields
    assert len(fields) == 309 and fields.pid.is_unique
    np.testing.assert_allclose(fields[["crop_ha", "tile_crop_ha"]].sum(), [3635.751, 399.44439], atol=.0001)


def test_fivemile_price_replay(published_fields):
    """Reproduce the 48 statewide plans and test county acreage on identical offers.

    Parameters
    ----------
    published_fields : geopandas.GeoDataFrame
        The 309 mapped Fivemile crop units.
    """
    import json
    from hashlib import sha256

    offers = pd.read_csv(ROOT / "fivemile/field_orders.csv").query("rule == 'uniform'")
    assert len(offers) == 16 and offers.groupby("block").size().eq(2).all()
    statewide_plans, matched = [], {}
    acreage = {}
    for schedule in ("statewide_standard", "county_standard"):
        fields, cap = candidate_table(published_fields, resolve_pricing(schedule))
        assert cap == 8_799_000
        fields = fields.set_index("pid")
        assert fields.index.is_unique
        enrolled = []
        for row in offers.itertuples():
            # Read the recorded order once. Only the payment changes between schedules.
            pids = row.ordered_pids.split()
            assert len(pids) == len(fields) and set(map(int, pids)) == set(fields.index)
            ordered = fields.loc[list(map(int, pids))]
            hectares = ordered.crop_ha.cumsum().to_numpy()
            n = int(hectares.searchsorted(1400 * ACRE_HA, side="right"))
            assert 0 < n < len(pids) and hectares[n - 1] <= 1400 * ACRE_HA < hectares[n]
            assert pids[:n] == matched.setdefault((row.block, row.inventory), pids[:n])
            for code in (329, 340, 590):
                cents = ordered[f"public_{code}_cents"].cumsum().to_numpy()
                count = int(cents.searchsorted(cap, side="right"))
                assert 0 < count < len(pids) and cents[count - 1] <= cap < cents[count]
                enrolled.append((code, hectares[count - 1]))
                if schedule == "statewide_standard":
                    statewide_plans.append((row.block, row.inventory, code, count, int(cents[count - 1]),
                                            " ".join(pids[:count])))
        totals = pd.DataFrame(enrolled, columns=["cps", "crop_ha"])
        acreage[schedule] = totals.groupby("cps").crop_ha.mean() / ACRE_HA
    assert len(matched) == 16

    # The plan fingerprint includes the selected fields, their order and the payment in cents.
    payload = json.dumps(sorted(statewide_plans), separators=(",", ":")).encode("ascii")
    assert len(statewide_plans) == 48
    assert sha256(payload).hexdigest() == "5bf38892c3039d9d06cf885e40460caef7be0c1d31fd92a0abfdbfdc69ed2924"
    np.testing.assert_allclose(acreage["statewide_standard"].loc[[329, 340, 590]],
                               [5058.77817, 1377.84322, 3637.23862], atol=.0001, rtol=0)
    np.testing.assert_allclose(acreage["county_standard"].loc[[329, 340, 590]],
                               [4829.34743, 1308.28553, 3470.78058], atol=.0001, rtol=0)
