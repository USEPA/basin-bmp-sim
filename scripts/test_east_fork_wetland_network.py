"""Check the Fivemile demonstration against the unmodified East Fork controls."""

from contextlib import closing
import shutil
import sqlite3

import pytest

from basin_bmp_sim.config.parcel_geometry import read_parcel_layer
from scripts import east_fork_wetland_network as network
from scripts.east_fork_landscape import CRS, HA


def test_whole_parcels_and_complete_branches():
    """Independently trace both contributing areas in the original GeoPackage."""
    land, host, report = network.east_fork_network()
    assert (host, report) == (1365, 1374)
    assert land.pid.is_unique and land.pid.dtype == "int64" and land.pid_down.dtype == "Int64"
    assert land.crs.to_epsg() == CRS
    source = network.STAT / "parcels.gpkg"
    trace = """
        WITH RECURSIVE contributors(pid) AS (
            SELECT ?
            UNION
            SELECT d.pid FROM parcel_down d JOIN contributors c ON d.pid_down = c.pid
        )
        SELECT pid, pid_down FROM parcel_down JOIN contributors USING (pid)
    """
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        treated = dict(db.execute(trace, (host,)))
        total = dict(db.execute(trace, (report,)))
    assert treated == {1322: 1341, 1341: host, 1348: host, host: report}
    assert total == {**treated, 1358: report, 1367: report, report: 1389}
    assert land.pid.tolist() == sorted(total)
    assert land.loc[land.pid_down.isna(), "pid"].tolist() == [report]
    assert land.dropna(subset=["pid_down"]).set_index("pid").pid_down.to_dict() == {
        pid: target for pid, target in total.items() if pid != report}

    original = read_parcel_layer(source, "parcels").set_index("pid").loc[land.pid].to_crs(CRS)
    assert land.geometry.to_wkb().tolist() == original.geometry.to_wkb().tolist()
    area = land.set_index("pid").area / HA
    assert area[host] == pytest.approx(10.044045, abs=1e-6)
    assert area.loc[list(treated)].sum() == pytest.approx(45.850810, abs=1e-6)
    assert area.sum() == pytest.approx(106.114975, abs=1e-6)


@pytest.mark.parametrize(("database", "change", "error"), [
    ("parcels", "DELETE FROM parcel_down WHERE pid=1322", "network changed"),
    ("parcels", "UPDATE parcel_down SET pid_down=1322 WHERE pid=1", "network changed"),
    ("parcels", "UPDATE parcel_down SET pid_down=1322 WHERE pid=1374", "cycle"),
    ("parcels", "DELETE FROM field_eligibility_cover WHERE pid=1358", "crop-dominant"),
    ("animal_operations", "INSERT INTO afo_manure_fields(pid) VALUES(1365)", "AFO"),
])
def test_changed_control_is_rejected(tmp_path, monkeypatch, database, change, error):
    """Ensure a graph or eligibility change cannot silently alter the example.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary copy destination.
    monkeypatch : pytest.MonkeyPatch
        Redirect reads to temporary inputs.
    database : str
        Name of the copied GeoPackage to modify.
    change : str
        SQL statement introducing the change.
    error : str
        Expected validation failure.
    """
    for name in ("parcels.gpkg", "animal_operations.gpkg"):
        shutil.copyfile(network.STAT / name, tmp_path / name)
    monkeypatch.setattr(network, "STAT", tmp_path)
    with closing(sqlite3.connect(tmp_path / f"{database}.gpkg")) as db:
        db.execute(change)
        db.commit()
    with pytest.raises(ValueError, match=error):
        network.east_fork_network()
