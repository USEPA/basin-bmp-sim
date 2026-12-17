"""Check the portable delivery cases against a three-parcel accounting experiment."""

from contextlib import closing
import sqlite3

import geopandas as gpd
import pandas as pd
import pytest
from shapely import box

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_delivery_inputs import crop_partition, prepare
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_transport import pathway_cases
from scripts.east_fork_transport_routes import factors


def test_disjoint_tile_partition():
    """Keep the untiled remainder and never credit the flagged hectares twice."""
    fields = pd.DataFrame(dict(pid=["101", "103"], huc12=["a", "b"], harsha_screen=["mixed", "upstream"],
                               candidate_ha=[1., 1.], tile_crop_ha=[.3, 0.]))
    mask = gpd.GeoDataFrame(dict(row_id=[0, 1]), crs=32617,
                            geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)])
    tiled = gpd.GeoDataFrame(dict(row_id=[0]), crs=32617, geometry=[box(50, 0, 80, 100)])
    units = crop_partition(fields, mask, tiled)
    assert len(units) == 3
    assert units.area.sum() == 20000
    assert units.loc[units.tiled].area.sum() == 3000
    assert units.loc[units.tiled, "host_pid"].item() == "101"


def test_native_mixed_delivery(tmp_path):
    """Recover all reported passage values from one standard, single-constituent study.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    """
    units = gpd.read_file(STAT / "parcels.gpkg", layer="parcels")[["geometry"]].iloc[:3].copy()
    units["pid"] = [1, 2, 3]
    units["harsha_screen"] = ["upstream", "mixed", "bypass"]
    units["tiled"] = [False, True, False]
    cases = pathway_cases()
    chosen = cases[(cases.pollutant == "TP") & cases.case.isin(["control", "tile_high"])]
    inputs = tmp_path / "inputs"
    coefficients = factors()
    studies = prepare(inputs, units, chosen, coefficients)
    assert set(studies) == {"TP_control", "TP_control_no_deep", "TP_tile_high",
                            "TP_tile_high_no_deep", "TP_tile_high_mapped"}
    table = pd.read_csv(inputs / "efficiency_TP_no_deep.csv")
    assert table.loc[table.pathway == "deep subsurface", "value"].eq(0).all()
    assert table.loc[table.pathway == "shallow subsurface", "value"].lt(0).any()
    with closing(sqlite3.connect(inputs / "parcels_TP_tile_high_mapped.gpkg")) as db:
        shallow = db.execute("SELECT value FROM input_pollutant_load_rate "
                             "WHERE pathway='shallow subsurface' ORDER BY pid").fetchall()
        assert [row[0] for row in shallow] == pytest.approx([.52, 1.3 * .96, .52])

    output = tmp_path / "study"
    run_study(inputs / "study_TP_control.yaml", output)
    data = load_retained_stream_results(output / "runs/cps_340")
    record, = data.records
    ids = data.inventories[1]["placements"]
    field = {p["pid"]: -effect["changes"]["TP_export"]["field"]
             for p, effect in zip(ids, record["bmp_impacts"], strict=True)}
    assert set(field) == {"1", "2", "3"}
    changes = {oid: -state["change"] for oid, state in record["values"]["TP_export"].items()}
    assert changes["field"] == pytest.approx(sum(field.values()))
    assert changes["regional"] == pytest.approx(changes["field"] * coefficients.at["TP", "ceap_ratio"])
    assert changes["reach"] == pytest.approx(changes["field"] * coefficients.at["TP", "one_day_passage"])
    for via in (0, 1):
        inlet = field["1"] + via * field["2"]
        bypass = field["3"] + (1 - via) * field["2"]
        assert changes[f"inlet_{via}"] == pytest.approx(inlet)
        assert changes[f"bypass_{via}"] == pytest.approx(bypass)
        dam = inlet * coefficients.at["TP", "central"]
        assert changes[f"dam_central_{via}"] == pytest.approx(dam)
        assert changes[f"downstream_central_{via}"] == pytest.approx(dam + bypass)
