"""Check the East Fork regional livestock inputs and annual paired experiments."""

import csv
from contextlib import closing
from math import fsum
from pathlib import Path
import shutil
import sqlite3
from statistics import mean, stdev

import geopandas as gpd
import pandas as pd
import pytest
import yaml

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

    for case in ["exposure", "capture", "recovery"]:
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
            counts = db.execute("SELECT afo_id, species, count, factor_tn, factor_tp, animal_days FROM afo_animals").fetchall()
            assert sorted(counts) == sorted(
                (r.region, r.model_class, r.reference_head, r.factor_tn, r.factor_tp, 182.5) for r in cohort.itertuples()
            )
            management = db.execute("SELECT collection_fraction, export_fraction FROM afo_manure_management")
            assert list(management) == [(1.0 if case == "capture" else .5, .5)] * len(HUC)
            if case == "recovery":
                effects = db.execute("SELECT cps, additional_collection_fraction FROM afo_feedlot_manure_effects")
                assert list(effects) == [(313, .5)] * len(HUC)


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
        Fresh output folders for three packaged manure studies.
    """
    all_regions = set(HUC)
    plans = {"current": (set(), set()), "storage": (all_regions, set()),
             "fields": (set(), all_regions), "combined": (all_regions, all_regions)}
    studies = {"baseline": ["current", "fields"], "treatment": ["current", "storage", "fields", "combined"],
               "recovery": ["storage", "combined"]}
    with (ROOT / "livestock/results.csv").open(encoding="utf-8") as stream:
        expected = {(r["study"], r["strategy"], r["metric"], r["location"]): r
                    for r in csv.DictReader(stream) if r["study"] != "pasture"}
    assert len(expected) == 96
    paired, storage = {}, {}
    for case, programs in studies.items():
        output = tmp_path / case
        run_study(ROOT / "livestock" / f"study_{case}.yaml", output)
        assert {p.name for p in (output / "runs").iterdir() if p.is_dir()} == set(programs)
        for name in programs:
            result = load_retained_stream_results(output / "runs" / name)
            if name == "storage":
                storage[case] = result.records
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
                        assert (before, after) == (.5, .75)
                    else:
                        assert before == after
                for pol in ("tn", "tp"):
                    values = rec["values"][pol.upper() + "_export"]
                    for op, b in budgets.items():
                        production = b[f"{pol}_produced_kg"]
                        assert production == paired.setdefault((seed, op, pol), production)
                        if case != "baseline":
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
                            # Export from receiving fields is part of application.
                            terms = ("offsite", "handling_loss", "applied", "direct_runoff",
                                     "direct_treated", "uncollected_residual")
                            mass = fsum(b[stem + term + "_kg"] for term in terms)
                            assert b[stem + "produced_kg"] == pytest.approx(mass, rel=0, abs=1e-8)
                            assert b[stem + "collected_kg"] / 2 == pytest.approx(b[stem + "offsite_kg"])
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
    assert not expected
    assert len(paired) == 16 * len(HUC) * 2 * 4
    _check_recovery(storage, "management")


def _check_recovery(storage, inputs):
    """Check the first block against actual storage pairs and all saved block statistics.

    Parameters
    ----------
    storage : dict
        Study names mapped to the records from the two storage arms.
    inputs : str
        Management design label in the retained block table.
    """
    paired = {}
    for case, rows in storage.items():
        paired[case] = {(r["realization_id"], r["parameter_set_id"], r["replicate_id"],
                         r["evaluation_seed"], r["inventory_sha256"]): r["values"] for r in rows}
    assert len(paired["treatment"]) == 16
    assert paired["treatment"].keys() == paired["recovery"].keys()
    summary = pd.read_csv(ROOT / "livestock/recovery_blocks.csv")
    expected = {("management", "TN"): (153.20, 6.52, 119), ("management", "TP"): (26.29, 2.34, 118),
                ("85f3816", "TN"): (-27.01, 39.02, 69), ("85f3816", "TP"): (-6.17, 8.89, 75)}
    for nutrient in ("TN", "TP"):
        blocks = summary[(summary.inputs == inputs) & (summary.nutrient == nutrient)]
        assert list(blocks.block) == list(range(1, 9))
        assert (blocks.pairs == 16).all()
        assert (blocks.direct_change_kg_yr + blocks.field_change_kg_yr - blocks.total_change_kg_yr).abs().max() < 2e-8
        avg, mcse, increases = expected[inputs, nutrient]
        assert mean(blocks.total_change_kg_yr) == pytest.approx(avg, abs=.005)
        assert stdev(blocks.total_change_kg_yr) / 8**.5 == pytest.approx(mcse, abs=.005)
        assert blocks.higher_total.sum() == increases
        first = blocks.iloc[0]
        for location, label in (("direct", "direct"), ("receivers", "field"), ("total", "total")):
            delta = []
            for key in paired["treatment"]:
                base, extra = (paired[c][key][nutrient + "_export"][location] for c in ("treatment", "recovery"))
                assert base["baseline"] == pytest.approx(extra["baseline"], abs=1e-8)
                delta.append(extra["scenario"] - base["scenario"])
            assert mean(delta) == pytest.approx(first[label + "_change_kg_yr"], abs=1e-8)
            if location == "total":
                assert sum(d > 0 for d in delta) == first.higher_total


def test_lot_contact_and_uncertain_management(tmp_path):
    """Isolate Headwaters lot contact and reproduce the wide management comparison.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private copies of operation inputs, leaving the example unchanged.
    """
    data, studies = _copy_inputs(tmp_path)
    storage = {}
    for case in ("treatment", "recovery"):
        study = studies / f"study_{case}.yaml"
        content = yaml.safe_load((ROOT / "livestock" / study.name).read_text(encoding="utf-8"))
        content["strategies"] = [s for s in content["strategies"] if s["name"] == "storage"]
        study.write_text(yaml.safe_dump(content), encoding="utf-8")
        operation = data / ("exposure.gpkg" if case == "treatment" else "recovery.gpkg")
        if case == "treatment":
            # Zero effective lot rainfall, leaving manure collection and field export intact.
            with closing(sqlite3.connect(operation)) as db, db:
                db.execute("UPDATE afo_hydrology SET annual_precip_mm=0 WHERE pid=10020")
            run_study(study, tmp_path / "covered")
            runs = load_retained_stream_results(tmp_path / "covered/runs/storage")
            for record in runs.records:
                swine, = (r for r in record["diagnostics"]["tables"]["afo_operation_budgets"]
                          if r["afo_id"] == "headwaters")
                assert swine["collection_fraction"] == swine["final_collection_fraction"] == .5
                for pol in ("tn", "tp"):
                    assert swine[pol + "_direct_demand_kg"] == swine[pol + "_direct_runoff_kg"] == 0
                    assert swine[pol + "_applied_kg"] > 0
                    assert record["values"][pol.upper() + "_export"]["headwaters"]["change"] == 0
            tp = [r["values"]["TP_export"] for r in runs.records]
            assert mean(v["receivers"]["scenario"] for v in tp) == pytest.approx(77.44, abs=.005)
            assert -mean(v["total"]["change"] for v in tp) == pytest.approx(134.86, abs=.005)
        else:
            # Holding the local collected share at .25 requires moving 2/3 of
            # .75 offsite. Compare absolute scenario export since baseline changes.
            with closing(sqlite3.connect(operation)) as db, db:
                db.execute("UPDATE afo_manure_management SET export_fraction = 2.0 / 3.0")
            run_study(study, tmp_path / "limited")
            runs = load_retained_stream_results(tmp_path / "limited/runs/storage")
            for pol, original in (("TN", 423.89), ("TP", 77.44)):
                field = [r["values"][pol + "_export"]["receivers"]["scenario"] for r in runs.records]
                assert mean(field) == pytest.approx(original, abs=.005)
        shutil.copyfile(data / "uncertainty" / operation.name, operation)
        run_study(study, tmp_path / case)
        storage[case] = load_retained_stream_results(tmp_path / case / "runs/storage").records
    _check_recovery(storage, "85f3816")


def _copy_inputs(tmp_path):
    """Copy just the inputs required by the manure regression cases.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Test workspace.

    Returns
    -------
    tuple of pathlib.Path
        Operation inputs and independent study folder.
    """
    data = tmp_path / "data/livestock"
    shutil.copytree(DATA, data)
    for source in ("deterministic/domain.gpkg", "stochastic/bmp_efficiency.csv",
                   "stochastic/excretion_factors.csv"):
        target = tmp_path / "statistical" / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "statistical" / source, target)
    studies = tmp_path / "livestock"
    studies.mkdir()
    return data, studies


def test_regional_reporting_from_treatment(tmp_path):
    """Test regional addition, complements and omission against single-draw native cases.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Test workspace containing the native L2 plan and reduced variants.
    """
    data, studies = _copy_inputs(tmp_path)
    study = studies / "study_treatment.yaml"
    content = yaml.safe_load((ROOT / "livestock" / study.name).read_text(encoding="utf-8"))
    evaluation = data / "evaluation_exposure.yaml"
    config = yaml.safe_load(evaluation.read_text(encoding="utf-8"))
    config["experiment"].update(parameter_sets=1, replicates=1)
    evaluation.write_text(yaml.safe_dump(config), encoding="utf-8")
    content["strategies"] = [s for s in content["strategies"] if s["name"] == "combined"]
    plans = {"combined": set(HUC)}
    for key in HUC:
        plans[key] = {key}
        plans["miss_" + key] = set(HUC) - {key}
    for name, regions in plans.items():
        if name == "combined":
            continue
        strategy = yaml.safe_load((data / "combined.yaml").read_text(encoding="utf-8"))
        strategy["parcel_source"]["eligibility_table"] = "fields_" + name
        strategy["features"] = [f for f in strategy["features"] if f["feature_id"] in regions]
        strategy["max_placements"] = 2 * len(regions)
        (data / f"{name}.yaml").write_text(yaml.safe_dump(strategy), encoding="utf-8")
        content["strategies"].append({"name": name, "strategy": f"../data/livestock/{name}.yaml"})
    study.write_text(yaml.safe_dump(content), encoding="utf-8")
    run_study(study, tmp_path / "regional")
    # L7 uses the L6 plan with the omitted swine stock zeroed.
    with closing(sqlite3.connect(data / "exposure.gpkg")) as db, db:
        db.execute("UPDATE afo_animals SET count=0 WHERE afo_id='headwaters'")
    content["strategies"] = [s for s in content["strategies"] if s["name"] == "miss_headwaters"]
    study.write_text(yaml.safe_dump(content), encoding="utf-8")
    run_study(study, tmp_path / "omission")
    full, = load_retained_stream_results(tmp_path / "regional/runs/combined").records
    for folder, names in (("regional", plans), ("omission", ["miss_headwaters"])):
        for name in names:
            result = load_retained_stream_results(tmp_path / folder / "runs" / name)
            rec, = result.records
            assert rec["evaluation_seed"] == full["evaluation_seed"]
            placements = result.inventories[1]["placements"]
            assert {p["pid"] for p in placements if p["cps"] == 313} == {HOST[k] for k in plans[name]}
            assert {p["pid"] for p in placements if p["cps"] == 590} == {FIELD[k] for k in plans[name]}
            for pol in ("TN_export", "TP_export"):
                values, reference = rec["values"][pol], full["values"][pol]
                included = set(HUC) - {"headwaters"} if folder == "omission" else set(HUC)
                before = fsum(reference[o]["baseline"] for o in included)
                effect = fsum(reference[o]["change"] for o in plans[name])
                assert values["total"]["baseline"] == pytest.approx(before)
                assert values["total"]["scenario"] == pytest.approx(before + effect)
                for region in included:
                    q = "scenario" if region in plans[name] else "baseline"
                    assert values[region]["scenario"] == pytest.approx(reference[region][q])
                if folder == "omission":
                    assert values["headwaters"]["baseline"] == values["headwaters"]["scenario"] == 0
