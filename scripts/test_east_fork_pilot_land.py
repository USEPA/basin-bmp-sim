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


def test_published_pilot_footprint():
    """Check the actual source package used by both standard studies."""
    from scripts.east_fork_pilot_land import pilot_land

    fields = pilot_land()
    assert len(fields) == 309 and fields.pid.is_unique
    np.testing.assert_allclose(fields[["crop_ha", "tile_crop_ha"]].sum(), [3635.751, 399.44439], atol=.0001)
