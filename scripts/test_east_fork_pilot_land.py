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

    from basin_bmp_sim.common.money import usd_cents
    from scripts.east_fork_decision_inputs import saved_block_design
    from scripts.east_fork_landscape import ACRE_HA
    from scripts.east_fork_pilot_plans import Design, candidate_table, plans
    from scripts.east_fork_practice_costs import resolve_pricing

    archived, offers, matched = [], {}, {}
    acreage = {}
    for schedule in ("statewide_standard", "county_standard"):
        base = Design(inventories=2, landscapes=2, seed=12701, payment_schedule=schedule)
        fields, cap = candidate_table(published_fields, resolve_pricing(schedule))
        assert cap == 8_799_000
        enrolled = []
        for block in range(1, 9):
            details, order, _ = plans(saved_block_design(base, block, {}), 1, fields, cap)
            assert order.equals(offers.setdefault(block, order))
            assert len(order.query("rule == 'uniform'")) == 2
            fixed = details.query("rule == 'uniform' and limit == 'matched'")
            assert len(fixed) == 6 and fixed.crop_ha.le(1400 * ACRE_HA).all()
            for row in fixed.itertuples():
                key = block, row.inventory
                assert row.count == len(row.ordered_pids.split())
                assert (row.ordered_pids, row.count) == matched.setdefault(key, (row.ordered_pids, row.count))
            selected = details.query("rule == 'uniform' and limit == 'budget'")
            assert len(selected) == 6 and selected.public_usd.map(usd_cents).le(cap).all()
            enrolled.append(selected)
            if schedule == "statewide_standard":
                archived.extend((block, r.inventory, r.cps, r.count, usd_cents(r.public_usd), r.ordered_pids)
                                for r in selected.itertuples())
        acreage[schedule] = pd.concat(enrolled).groupby("cps").crop_ha.mean() / ACRE_HA
    assert len(matched) == 16

    # Canonical sorted records from the original eight blocks' plans.csv.gz.
    payload = json.dumps(sorted(archived), separators=(",", ":")).encode("ascii")
    assert len(archived) == 48
    assert sha256(payload).hexdigest() == "5bf38892c3039d9d06cf885e40460caef7be0c1d31fd92a0abfdbfdc69ed2924"
    np.testing.assert_allclose(acreage["statewide_standard"].loc[[329, 340, 590]],
                               [5058.77817, 1377.84322, 3637.23862], atol=.0001, rtol=0)
    np.testing.assert_allclose(acreage["county_standard"].loc[[329, 340, 590]],
                               [4829.34743, 1308.28553, 3470.78058], atol=.0001, rtol=0)
