"""Check the East Fork regional livestock inputs and annual paired experiments."""

import csv
from contextlib import closing
from math import fsum
from pathlib import Path
import sqlite3

import geopandas as gpd
import pandas as pd
import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/livestock"
PLET = ROOT / "plet_rusle/deterministic"
HUC = {"headwaters": "050902021002", "cloverlick": "050902021202", "backbone": "050902021204"}
AREAS = {"SWINE": 15, "BEEF_CATTLE": 25, "CHICKEN": 1, "HORSE": 45}
HOST = {name: str(int(code[-4:]) * 10) for name, code in HUC.items()}
FIELD = {name: str(int(pid) + 1) for name, pid in HOST.items()}


def test_workbook_and_local_inventory():
    """Reconstruct the class mix, contributing acres, animal factors and weather."""
    book = PLET.parent / "reference/EastFork_plet_inputs.xlsx"
    inputs = pd.read_excel(book, sheet_name=[0, 1, "Feedlots Reference"], engine="calamine")
    land, animals = inputs[0], inputs[1]
    for frame in (land, animals):
        frame.index = frame.WATERSHED.str[:12]
        assert frame.index.is_unique and len(frame) == 18
    # EPA PLET v3, equation 64. The retained workbook has no young stock.
    sqft = {**AREAS, "DAIRY_CATTLE": 40, "SHEEP": 8, "TURKEY": 8, "DUCK": 3}
    assert (animals[["YOUNG_BEEF", "YOUNG_DAIRY_STOCK", "FEEDER_PIG"]] == 0).all().all()
    acres = sum(animals[col] * size for col, size in sqft.items()) / 43560
    assert (acres.round(4) == land.FEEDLOTS).all()
    ref = inputs["Feedlots Reference"].set_index("ANIMAL")
    labels = {"Beef": "1. Slaughter Steer", "Swine": "5. Swine", "Horse": "8. Horse", "Layer": "9. Chicken"}
    cohort = pd.read_csv(DATA / "cohorts.csv", dtype={"huc12": str})
    inventory = pd.read_csv(DATA / "inventory.csv", dtype={"huc12": str}, keep_default_na=False)
    assert list(inventory.record) == [f"EF{i:02d}" for i in range(1, 12)]
    assert inventory.study_role.value_counts().to_dict() == {
        "regional class": 3, "shared class": 3, "pasture": 3, "unlocated": 1, "withheld": 1}
    assert list(inventory.loc[inventory.huc12 == "", "record"]) == ["EF10"]
    assert set(inventory.loc[inventory.study_role == "pasture", "huc12"]) == {"050902021201", "050902021102"}
    selected = inventory[inventory.workbook_class != ""]
    assert set(zip(selected.huc12, selected.workbook_class)) == set(zip(cohort.huc12, cohort.workbook_class))
    assert list(zip(cohort.region, cohort.workbook_class, cohort.model_class)) == [
        ("headwaters", "SWINE", "Swine"), ("cloverlick", "BEEF_CATTLE", "Beef"),
        ("cloverlick", "CHICKEN", "Layer"), ("backbone", "HORSE", "Horse"),
    ]
    for row in cohort.itertuples():
        assert row.huc12 == HUC[row.region]
        assert row.reference_head == animals.loc[row.huc12, row.workbook_class]
        assert row.square_feet_per_head == AREAS[row.workbook_class]
        assert (row.factor_tn, row.factor_tp) == tuple(ref.loc[labels[row.model_class], ["N", "P"]])
        assert str(row.source_pid) == HOST[row.region] and str(row.receiver_pid) == FIELD[row.region]

    for case in ["exposure", "capture", "omission", "recovery"]:
        with closing(sqlite3.connect(DATA / f"{case}.gpkg")) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            ops = db.execute("SELECT afo_id, pid, feedlot_area_ha, paved_pct, allocation FROM afo_operations").fetchall()
            assert len(ops) == len(HUC)
            for key, pid, area, paved, allocation in ops:
                rows = cohort[cohort.region == key]
                assert str(pid) == HOST[key] and paved == 0 and allocation == "explicit"
                expected_area = sum(rows.reference_head * rows.square_feet_per_head) * 0.000009290304
                assert area == pytest.approx(expected_area, abs=1e-10)
                weather = land.loc[HUC[key]]
                forcing, = db.execute("SELECT annual_precip_mm, rain_days FROM afo_hydrology WHERE pid=?", (pid,))
                assert forcing == pytest.approx((weather.ANNUAL_RAINFALL * 25.4, weather.RAIN_DAYS))
            counts = db.execute("SELECT afo_id, species, count, factor_tn, factor_tp, animal_days_min, "
                                "animal_days_max FROM afo_animals").fetchall()
            assert sorted(counts) == sorted(
                (r.region, r.model_class, 0 if case == "omission" and r.region == "headwaters"
                 else r.reference_head, r.factor_tn, r.factor_tp, 0, 365) for r in cohort.itertuples()
            )


def test_source_and_receiver_geometry():
    """Require disjoint local crop and residual areas, with complete regional coverage."""
    spatial = gpd.read_file(DATA / "areas.gpkg", layer="parcels", fid_as_index=True)
    assert len(spatial) == 6 and spatial.is_valid.all()
    hucs = gpd.read_file(PLET / "huc_parameters.gpkg", layer="hucs").set_index("huc_id")
    domain = gpd.read_file(PLET / "domain.gpkg", layer="domain").geometry.union_all()
    source = PLET / "parcels.gpkg"
    with closing(sqlite3.connect(source)) as db:
        ids = [r[0] for r in db.execute("SELECT pid FROM input_land_cover WHERE value='cropland'")]
    crops = gpd.read_file(source, layer="parcels", fid_as_index=True).loc[ids]
    for key, code in HUC.items():
        boundary = hucs.loc[code].geometry.intersection(domain)
        crop = crops[crops.intersects(boundary)].intersection(boundary).union_all()
        host = spatial.loc[int(HOST[key])].geometry
        field = spatial.loc[int(FIELD[key])].geometry
        assert field.symmetric_difference(crop).area < 1e-12
        assert field.intersection(host).area < 1e-12
        assert field.union(host).symmetric_difference(boundary).area < 1e-12


def test_annual_livestock_experiments(tmp_path):
    """Verify each program's spatial reach, common draws and nutrient fate.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output folders for six packaged manure studies.
    """
    all_regions = set(HUC)
    plans = {"current": (set(), set()), "storage": (all_regions, set()),
             "fields": (set(), all_regions), "combined": (all_regions, all_regions)}
    for key in HUC:
        plans[key] = ({key}, {key})
        plans["miss_" + key] = (all_regions - {key}, all_regions - {key})
    studies = {"baseline": ["current", "fields"], "treatment": ["current", "storage", "fields", "combined"],
               "recovery": ["storage", "combined"], "targeting": list(HUC),
               "coverage": ["miss_" + key for key in HUC] + ["combined"],
               "inventory": ["current", "miss_headwaters"]}
    with (ROOT / "livestock/results.csv").open(encoding="utf-8") as stream:
        expected = {(r["study"], r["strategy"], r["metric"], r["location"]): r
                    for r in csv.DictReader(stream) if r["study"] != "pasture"}
    assert len(expected) == 204
    paired, changes, recovered = {}, {}, {}
    for case, programs in studies.items():
        output = tmp_path / case
        run_study(ROOT / "livestock" / f"study_{case}.yaml", output)
        assert {p.name for p in (output / "runs").iterdir() if p.is_dir()} == set(programs)
        for name in programs:
            result = load_retained_stream_results(output / "runs" / name)
            lots, fields = plans[name]
            placements = result.inventories[1]["placements"]
            assert len(placements) == len(lots) + len(fields)
            assert {p["feature_id"]: p["pid"] for p in placements if p["cps"] == 313} == {
                key: HOST[key] for key in lots}
            assert {p["pid"] for p in placements if p["cps"] == 590} == {FIELD[k] for k in fields}
            assert len({rec["evaluation_seed"] for rec in result.records}) == len(result.records) == 16
            for metric in ("TN_export", "TP_export"):
                for location in ("total", "direct", "receivers", *HUC):
                    row = expected.pop((case, name, metric, location))
                    assert int(row["evaluations"]) == len(result.records)
                    for q in ("baseline", "scenario", "change"):
                        mean = fsum(r["values"][metric][location][q] for r in result.records) / len(result.records)
                        reported = -float(row["avoided_kg_yr"]) if q == "change" else float(row[q + "_kg_yr"])
                        assert mean == pytest.approx(reported, rel=1e-9, abs=1e-7)
            for rec in result.records:
                seed = rec["evaluation_seed"]
                tables = rec["diagnostics"]["tables"]
                budgets = {b["afo_id"]: b for b in tables["afo_operation_budgets"]}
                assert budgets.keys() == all_regions
                assert {(r["afo_id"], r["host_pid"], r["receiving_pid"])
                        for r in tables["afo_manure_assignments"]} == {
                            (key, HOST[key], FIELD[key]) for key in HUC}
                assert rec["values"]["TSS_export"]["total"]["scenario"] == 0
                for op, b in budgets.items():
                    before, after = b["collection_fraction"], b["final_collection_fraction"]
                    if case == "baseline":
                        assert before == 1
                    if case == "recovery":
                        assert before < after <= 1
                        assert after == recovered.setdefault((seed, op), after)
                    else:
                        assert before == after
                for pol in ("tn", "tp"):
                    values = rec["values"][pol.upper() + "_export"]
                    for op, b in budgets.items():
                        missing = case == "inventory" and op == "headwaters"
                        if missing:
                            assert b[f"{pol}_produced_kg"] == values[op]["baseline"] == 0
                        else:
                            production = b[f"{pol}_produced_kg"]
                            assert production == paired.setdefault((seed, op, pol), production)
                        if case != "baseline" and not missing:
                            for part in ("applied", "exported", "direct_runoff"):
                                v = b[f"{pol}_{part}_kg"]
                                assert v == paired.setdefault((seed, op, pol, part), v)
                        if op not in lots:
                            assert b[f"final_{pol}_direct_runoff_kg"] == b[f"{pol}_direct_runoff_kg"]
                        if op not in fields and case != "recovery":
                            assert b[f"final_{pol}_exported_kg"] == pytest.approx(b[f"{pol}_exported_kg"])
                        for prefix, quantity in (("", "baseline"), ("final_", "scenario")):
                            stem = prefix + pol + "_"
                            exported = b[stem + "exported_kg"]
                            assert 0 <= exported <= b[stem + "applied_kg"]
                            assert abs(b[stem + "unexplained_kg"]) < 1e-8
                            assert values[op][quantity] == pytest.approx(exported + b[stem + "direct_runoff_kg"])
                    for quantity in ("baseline", "scenario", "change"):
                        total = values["total"][quantity]
                        assert total == pytest.approx(fsum(values[o][quantity] for o in HUC), abs=1e-8)
                        assert total == pytest.approx(values["direct"][quantity] + values["receivers"][quantity],
                                                     abs=1e-8)
                    if case == "baseline":
                        assert values["direct"]["scenario"] == 0
                    if case == "recovery" and name == "storage":
                        assert values["receivers"]["change"] > 0
                    changes[case, name, pol, seed] = values["total"]["change"]
    # Drop a source, then miss that same region with the inventory intact.
    # The apparent percentage changes while absolute benefit stays constant.
    for (case, name, pol, seed), change in changes.items():
        if case == "inventory" and name == "miss_headwaters":
            assert change == pytest.approx(changes["coverage", name, pol, seed])
        if case == "targeting":
            assert change + changes["coverage", "miss_" + name, pol, seed] == pytest.approx(
                changes["treatment", "combined", pol, seed])
    assert not expected
    assert len(paired) == 16 * len(HUC) * 2 * 4
