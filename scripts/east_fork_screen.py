"""Screen mapped Fivemile crop area for additional cover crop treatment."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import union_all


_CRS = 32617
_ACRE_HA = 0.40468564224
# Snap shared edges during overlay. Re-intersecting a clipped field with
# its original HUC can otherwise produce gaps along nearly coincident lines.
_GRID_M = 1e-8
_PRIORITY = ("excluded", "existing", "available")
_STATUSES = ("outside_priority", *_PRIORITY, "unknown")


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
    frame = frame.to_crs(_CRS)
    _validate(frame, layer)
    return frame


def _polygons(geom):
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
        return union_all([_polygons(part) for part in geom.geoms if part.area > 0])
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
    if mask.crs != _CRS or "pid" not in mask or mask.pid.isna().any():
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
        remainder = _polygons(field.intersection(priority, grid_size=_GRID_M))
        for status, boundary in boundaries.items():
            if remainder.area == 0 or boundary.is_empty:
                continue
            parts[status] = remainder.intersection(boundary, grid_size=_GRID_M)
            remainder = _polygons(remainder.difference(boundary, grid_size=_GRID_M))
        parts["unknown"] = remainder
        rows.extend((pid, status, _polygons(area)) for status, area in parts.items() if area.area > 0)
    result = gpd.GeoDataFrame(rows, columns=["pid", "status", "geometry"], geometry="geometry", crs=_CRS)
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
    if (screened.crs != _CRS or "status" not in screened
            or not screened.status.isin(_STATUSES).all()):
        raise ValueError("Expected screened areas and known status labels in EPSG:32617")
    areas = screened.area.groupby(screened.status).sum() / 10_000
    lower = areas.get("available", 0.0)
    upper = lower + areas.get("unknown", 0.0)
    rows = []
    for acres in (1363, 1400):
        requested = acres * _ACRE_HA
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
