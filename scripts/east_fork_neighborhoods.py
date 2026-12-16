"""Group Fivemile loading curves by a fixed grid or by the whole study area."""

from contextlib import closing
import shutil
import sqlite3

import pandas as pd

from scripts.east_fork_landscape import CRS
from scripts.east_fork_sources import POLLUTANTS


CELL_M = 1000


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
