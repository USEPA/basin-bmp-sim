"""Check Fivemile crop and drainage accounting on small projected polygons."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely import box

from scripts.east_fork_pilot_land import CRS, FIVEMILE, _units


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
    from scripts.east_fork_pilot_land import pilot_land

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
    """Reproduce the 48 Patch 06 plans and test county acreage on identical offers.

    Parameters
    ----------
    published_fields : geopandas.GeoDataFrame
        The same mapped units used to generate the original review.
    """
    from hashlib import sha256
    import json

    from scripts.east_fork_landscape import ACRE_HA, ROOT
    from scripts.east_fork_pilot_plans import candidate_table
    from scripts.east_fork_practice_costs import resolve_pricing

    offers = pd.read_csv(ROOT / "demonstration/archived_orders.csv").query("rule == 'uniform'")
    assert len(offers) == 16 and offers.groupby("block").size().eq(2).all()
    archived, matched = [], {}
    acreage = {}
    for schedule in ("statewide_standard", "county_standard"):
        fields, cap = candidate_table(published_fields, resolve_pricing(schedule))
        assert cap == 8_799_000
        fields = fields.set_index("pid")
        assert fields.index.is_unique
        enrolled = []
        for row in offers.itertuples():
            # Read the historical order once. Only the payment changes between schedules.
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
                    archived.append((row.block, row.inventory, code, count, int(cents[count - 1]),
                                     " ".join(pids[:count])))
        totals = pd.DataFrame(enrolled, columns=["cps", "crop_ha"])
        acreage[schedule] = totals.groupby("cps").crop_ha.mean() / ACRE_HA
    assert len(matched) == 16

    # Canonical sorted records from the original eight blocks' plans.csv.gz.
    payload = json.dumps(sorted(archived), separators=(",", ":")).encode("ascii")
    assert len(archived) == 48
    assert sha256(payload).hexdigest() == "5bf38892c3039d9d06cf885e40460caef7be0c1d31fd92a0abfdbfdc69ed2924"
    np.testing.assert_allclose(acreage["statewide_standard"].loc[[329, 340, 590]],
                               [5058.77817, 1377.84322, 3637.23862], atol=.0001, rtol=0)
    np.testing.assert_allclose(acreage["county_standard"].loc[[329, 340, 590]],
                               [4829.34743, 1308.28553, 3470.78058], atol=.0001, rtol=0)
