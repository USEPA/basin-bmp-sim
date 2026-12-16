"""Extract a small, complete modeled drainage network in Fivemile.

The statistical deterministic control's parcel 1365 gives two immediate
branches and one indirect contributor on less than 100 ha, with a host of
at least 1 ha. Its next parcel, 1374, adds two untreated branches and its
own land. This is a fixed routing example chosen for its topology. The
control's cover crop screen identifies crop-dominant parcels only. Neither
that screen nor the modeled links establish wetland suitability, measured
drainage paths or coverage of all land in the physical catchment.
"""

from contextlib import closing
import sqlite3

import pandas as pd
from shapely import union_all

from basin_bmp_sim.config.annual.spatial import _build_parcel_down_map
from basin_bmp_sim.config.parcel_geometry import read_parcel_layer
from basin_bmp_sim.domain.parcel_graph import immediate_upstream_indices, iter_full_upstream_by_distance
from scripts.east_fork_landscape import CRS, FIVEMILE, check_area
from scripts.east_fork_source_transfer import STAT


def east_fork_network():
    """Trace all contributors in the full control before cutting the outlet link.

    Returns
    -------
    tuple
        Whole projected parcel geometries with integer pid and nullable Int64
        pid_down, wetland host PID and downstream reporting PID.
    """
    host, report = 1365, 1374
    source = STAT / "parcels.gpkg"
    parcels = read_parcel_layer(source, "parcels")
    parcels["pid"] = parcels.pid.astype("int64")
    if not parcels.pid.is_unique or report not in set(parcels.pid):
        raise ValueError("Expected unique parcel IDs including the Fivemile reporting parcel")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        links = pd.read_sql_query("SELECT pid, pid_down FROM parcel_down", db)
        eligible = {pid for pid, in db.execute(
            "SELECT pid FROM field_eligibility_cover WHERE cps=340")}
        fivemile = {pid for pid, in db.execute(
            "SELECT pid FROM parcel_huc WHERE huc_id=? AND abs(area_fraction-1)<1e-9", (FIVEMILE,))}
    animals = STAT / "animal_operations.gpkg"
    with closing(sqlite3.connect(animals.as_uri() + "?mode=ro", uri=True)) as db:
        afo = {pid for pid, in db.execute(
            "SELECT pid FROM afo_operations UNION SELECT pid FROM afo_manure_fields")}

    # Filtering by HUC or eligibility first could hide a contributing branch.
    ids = parcels.pid.astype(str).tolist()
    down = _build_parcel_down_map(links, ids)
    index = {pid: i for i, pid in enumerate(ids)}
    upstream = immediate_upstream_indices(down, index)
    contributors = iter_full_upstream_by_distance(index[str(report)], upstream, ids)
    selected = {report} | {int(ids[i]) for i in contributors}
    # Detect even a changed indirect link or an additional contributing parcel.
    edges = {pid: down[str(pid)] for pid in selected}
    if edges != {1322: "1341", 1341: "1365", 1348: "1365", 1358: "1374",
                 host: "1374", 1367: "1374", report: "1389"}:
        raise ValueError("Fivemile contributing network changed in the East Fork control")
    if not selected <= (eligible & fivemile) - afo:
        raise ValueError("Expected only crop-dominant Fivemile parcels without AFO assignments")

    land = parcels.loc[parcels.pid.isin(selected), ["pid", "geometry"]].to_crs(CRS)
    land = land.sort_values("pid").reset_index(drop=True)
    if not land.is_valid.all() or not (land.area > 0).all():
        raise ValueError("Invalid Fivemile parcel geometry")
    check_area("Fivemile whole parcels", land.area.sum(), union_all(land.geometry).area, tolerance=1e-4)
    land["pid_down"] = land.pid.map(edges).mask(land.pid == report).astype("Int64")
    return land, host, report
