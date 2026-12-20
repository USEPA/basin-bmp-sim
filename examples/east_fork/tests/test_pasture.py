"""Check L5 against the original pasture screen and East Fork hydrology."""

import csv
import sqlite3
from contextlib import closing
from pathlib import Path

import geopandas as gpd
import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "plet_rusle/deterministic/parcels.gpkg"
FIELDS = ROOT / "data/livestock/pasture/fields.gpkg"
HUC = {"poplar": "050902021201", "fivemile": "050902021102"}


def test_pasture_screen():
    """Preserve the seven source polygons, HUC assignments and reporting groups."""
    with closing(sqlite3.connect(SOURCE)) as db:
        selected = dict(db.execute(
            "SELECT pid, huc_id FROM input_land_cover JOIN parcel_huc USING(pid) "
            "WHERE value = 'pastureland' AND huc_id IN (?, ?)", tuple(HUC.values())
        ))
    with closing(sqlite3.connect(FIELDS)) as db:
        assert dict(db.execute("SELECT pid, huc_id FROM parcel_huc")) == selected
        assert dict(db.execute("SELECT pid, value FROM input_land_cover")) == {
            pid: "pastureland" for pid in selected
        }
        names = {code: label for label, code in HUC.items()}
        expected = [(pid, label) for pid, code in selected.items() for label in ("total", names[code])]
        assert sorted(db.execute("SELECT pid, oid FROM parcel_outlets")) == sorted(expected)
    original = gpd.read_file(SOURCE, layer="parcels", fid_as_index=True)
    fields = gpd.read_file(FIELDS, layer="parcels", fid_as_index=True)
    assert len(fields) == len(selected) == 7
    assert set(fields.index) == set(selected)
    assert fields.crs == original.crs
    assert fields.geom_equals(original.loc[fields.index]).all()
    crops = gpd.read_file(ROOT / "equal_budget/parcels.gpkg", layer="parcels")
    assert fields.to_crs(crops.crs).intersection(crops.geometry.union_all()).area.sum() < 1e-6


def test_pasture_response(tmp_path):
    """Verify coverage and independently remove groundwater from eligible mass.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty location for the annual pasture study.
    """
    with (ROOT / "empirical/loads/plet/workbook_crosswalk.csv").open(encoding="utf-8-sig") as stream:
        reference = {row["huc12"]: row for row in csv.DictReader(stream)
                     if row["land_cover"] == "pastureland"}
    with closing(sqlite3.connect(FIELDS)) as db:
        groups = {label: {str(pid) for pid, in db.execute(
            "SELECT pid FROM parcel_outlets WHERE oid = ?", (label,)
        )} for label in HUC}
    # EPA PLET pastureland means, in TN, TP and sediment order.
    efficiency = {528: (.41, .23, .33), 382: (.20, .43, .64)}
    strategy = {"current": (None, set()), "poplar_grazing": (528, {"poplar"}),
                "poplar_fencing": (382, {"poplar"}), "both_fencing": (382, set(HUC))}
    out = tmp_path / "pasture"
    run_study(ROOT / "livestock/study_pasture.yaml", out)
    with (ROOT / "livestock/results.csv").open(encoding="utf-8") as stream:
        published = {(r["strategy"], r["metric"], r["location"]): r
                     for r in csv.DictReader(stream) if r["study"] == "pasture"}
    assert len(published) == 36
    baselines = {}
    for name, (cps, active) in strategy.items():
        result = load_retained_stream_results(out / "runs" / name)
        record, = result.records
        assert not record["diagnostics"]["tables"].get("afo_operation_budgets")
        placements = result.inventories[1]["placements"]
        assert sorted((p["pid"], p["cps"]) for p in placements) == sorted(
            (pid, cps) for label in active for pid in groups[label]
        )
        for index, nutrient in enumerate(("TN", "TP", "TSS")):
            values = record["values"][nutrient + "_export"]
            for location, values_at_location in values.items():
                saved = published.pop((name, nutrient + "_export", location))
                assert int(saved["evaluations"]) == 1
                for q in ("baseline", "scenario", "change"):
                    value = -float(saved["avoided_kg_yr"]) if q == "change" else float(saved[q + "_kg_yr"])
                    assert values_at_location[q] == pytest.approx(value, rel=1e-8, abs=1e-7)
            for label, huc in HUC.items():
                load = values[label]["baseline"]
                assert load == pytest.approx(baselines.setdefault((nutrient, label), load))
                row = reference[huc]
                assert len(groups[label]) == int(row["parcel_count"])
                groundwater = 0 if nutrient == "TSS" else (
                    float(row[f"groundwater_{nutrient.lower()}_kg_ha_yr"]) * float(row["net_background_ha"])
                )
                fraction = efficiency[cps][index] if label in active else 0.
                assert values[label]["change"] == pytest.approx(-(load - groundwater) * fraction)
            for key in ("baseline", "scenario", "change"):
                assert values["total"][key] == pytest.approx(sum(values[g][key] for g in HUC))
    assert not published
