"""Construct Fivemile treatment units on the repeated corn or soybean footprint."""

import numpy as np
from shapely import union_all

from scripts.east_fork_landscape import CRS, FIVEMILE, HA, check_area, crop_history, landscape
from scripts.east_fork_transport_routes import drainage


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
