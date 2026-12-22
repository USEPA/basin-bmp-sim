"""Protect the cultivated EF-3 source boundary, gross costs and paired sensitivities."""

from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import closing

import numpy as np
import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.parcel_geometry import read_parcel_layer
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from examples.east_fork.tools.land import HA, _read_landscape, watershed_cases
from examples.east_fork.tools.rates import quantile_mean
from examples.east_fork.tools.records import ROOT, footprint


STUDY = ROOT / "watershed/study_cultivated.yaml"
PACKAGE = ROOT / "data/watershed/cultivated.gpkg"
BENCHMARK = {"TN": 25., "TP": 1.3, "TSS": 250.}
HISTORICAL = {"TN": 34.5, "TP": 2.8325, "TSS": 508.75}


def test_source_split_and_routing():
    """Check all parents, residuals and links, including restored control IDs."""
    domain, _, hosts, _ = _read_landscape()
    clipped = hosts.set_index("pid").intersection(domain.geometry.union_all())
    units = read_parcel_layer(PACKAGE, "parcels")
    assert units.is_valid.all() and units.crs == clipped.crs
    assert len(units) == 4899 and units.pid.is_unique and (units.area > 0).all()
    total = units.area.groupby(units.parent_pid).sum()
    merged = units.dissolve("parent_pid")
    assert set(merged.index) == set(clipped.index)
    assert total.sum() / HA == pytest.approx(49230.36, abs=.005)
    np.testing.assert_allclose(total, merged.area, rtol=0, atol=1e-4)
    assert merged.symmetric_difference(clipped.reindex(merged.index)).area.max() < .01
    cropped = units[units.cultivated == 1]
    assert len(cropped) == 2435
    assert cropped.area.sum() / HA == pytest.approx(40418.34, abs=.005)
    offered = set(cropped[cropped.area >= 900].pid)
    assert len(offered) == 2428 and {1, 3} <= offered
    assert cropped[cropped.pid.isin(offered)].area.sum() / HA == pytest.approx(40418.22, abs=.005)
    with closing(sqlite3.connect(PACKAGE.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS previous", (PACKAGE.with_name("fields.gpkg").as_uri() + "?mode=ro",))
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert set(db.execute("SELECT pid,cps FROM field_eligibility_mixed")) == {
            (p, c) for p in offered for c in (329, 340, 590)}
        assert set(db.execute("SELECT pid,cps FROM field_eligibility_cover")) == {(p, 340) for p in offered}
        for table, field in (("parcel_down", "pid_down"), ("parcel_outlets", "oid")):
            current = set(db.execute(f"SELECT pid,{field} FROM {table}"))
            expected = db.execute(f"SELECT u.pid,d.{field} FROM parcels u JOIN previous.{table} d ON u.parent_pid=d.pid")
            assert current == set(expected)
        grouped = db.execute(
            "SELECT u.pid,r.pollutant,r.sample_group,h.huc_id FROM input_pollutant_load_rate r "
            "JOIN parcels u USING(pid) JOIN previous.parcel_huc h ON h.pid=u.parent_pid").fetchall()
        assert len(grouped) == len(units) * 3
        assert all(group == f"{huc}:{pol}" for _, pol, group, huc in grouped)


def test_physical_and_scientific_area(tmp_path):
    """Check crop-only billing, overlapping practices and annual target semantics.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Scratch destination for native planning.
    """
    plan = prepare_study(STUDY, tmp_path / "result")[2]
    study = yaml.safe_load(STUDY.read_bytes())
    evaluation = yaml.safe_load((STUDY.parent / study["evaluation"]).read_bytes())
    assert study["analysis"]["budget_usd"] == 600000
    assert evaluation["targets"] == yaml.safe_load((STUDY.parent / "evaluation_combined.yaml").read_bytes())["targets"]
    model = yaml.safe_load((STUDY.parent / evaluation["input_files"]["model_config"]).read_bytes())
    assert (STUDY.parent / model["parcels"]).resolve() == PACKAGE
    seen = 0
    for entry in plan["strategies"]:
        raw = yaml.safe_load(entry["inline_strategy"])
        assert raw["parcel_source"]["path"] == str(PACKAGE)
        resolved = resolve_strategy(raw, STUDY.parent)
        areas = {p["pid"]: p["area_ha"] for p in resolved["parcels"] if p["eligible_cps"]}
        assert sum(areas.values()) == pytest.approx(40418.22, abs=.005)
        strategy = BMPStrategy(resolved)
        for rid in range(1, strategy.n_realizations + 1):
            inventory = strategy.generate(rid, strategy.worker_seed(rid))
            units = set()
            for row in inventory["placements"]:
                pid = row["pid"]
                units.add(pid)
                assert row["design"]["treated"] == [{"pid": pid, "fraction": 1.}]
                assert row["design"]["cost_quantity_ha"] == pytest.approx(areas[pid])
                seen += 1
            assert footprint(inventory)["unique_area_ha"] == pytest.approx(sum(areas[p] for p in units))
    assert seen == 2100


def _rates(path):
    """Read each distinct rate vector on its declared annual mass basis.

    Parameters
    ----------
    path : pathlib.Path
        EF-3 input package.

    Returns
    -------
    dict
        Aggregate annual curve by pollutant.
    """
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT DISTINCT pollutant,units,value,min,p10,p25,p50,p75,p90,max "
                          "FROM input_pollutant_load_rate").fetchall()
        assert len(rows) == 3 and {r["units"] for r in rows} == {"kg/ha/year"}
        return {r["pollutant"]: dict(r) for r in rows}


def test_matched_watershed_inputs(tmp_path):
    """Regenerate all cases and isolate marginal loads and deep susceptibility.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Scratch input and preflight directories.
    """
    inputs = tmp_path / "inputs"
    watershed_cases(inputs)
    assert _rates(PACKAGE) == _rates(inputs / "cultivated.gpkg")
    for name, expected in (("cultivated", BENCHMARK), ("historical_rates", HISTORICAL)):
        curves = _rates(inputs / f"{name}.gpkg")
        assert {p: quantile_mean(r) for p, r in curves.items()} == pytest.approx(expected)
    fixed = _rates(inputs / "fixed.gpkg")
    assert {p: row["value"] for p, row in fixed.items()} == BENCHMARK
    assert all(row["min"] is None and row["max"] is None for row in fixed.values())
    shipped = read_parcel_layer(PACKAGE, "parcels").set_index("pid")
    rebuilt = read_parcel_layer(inputs / "cultivated.gpkg", "parcels").set_index("pid")
    assert set(shipped.index) == set(rebuilt.index)
    np.testing.assert_allclose(shipped.area, rebuilt.area.reindex(shipped.index), rtol=0, atol=.01)
    controls = []
    for name in ("cultivated", "historical_rates", "fixed", "no_deep"):
        file = inputs / f"study_{name}.yaml"
        prepare_study(file, tmp_path / name)
        study = yaml.safe_load(file.read_bytes())
        evaluation = yaml.safe_load((inputs / study.pop("evaluation")).read_bytes())
        model = yaml.safe_load((inputs / evaluation["input_files"].pop("model_config")).read_bytes())
        assert model.pop("parcels") == ("cultivated.gpkg" if name == "no_deep" else f"{name}.gpkg")
        if name == "no_deep":
            rules = model["bmp_exposure"][1:]
            assert len(rules) == 6
            assert {(r["cps"], r["pollutant"]) for r in rules} == {
                (c, p) for c in (329, 340, 590) for p in ("TN", "TP")}
            assert all(r["fraction"] == 0 and r["pathway"] == "deep subsurface" for r in rules)
            model["bmp_exposure"] = model["bmp_exposure"][:1]
        controls.append((study, evaluation, model))
    assert all(case == controls[0] for case in controls)

    # Prior use changes only the eligible pairs in a new 300-placement draw.
    access = inputs / "study_access.yaml"
    prepare_study(access, tmp_path / "access")
    screened = yaml.safe_load(access.read_bytes())
    common = yaml.safe_load((inputs / "study_cultivated.yaml").read_bytes())
    mixed, = [r for r in common.pop("strategies") if r["name"] == "mixed_300"]
    arms = screened.pop("strategies")
    assert common == screened
    assert [arm["name"] for arm in arms] == ["after_prior", "prior_590"]
    for arm in arms:
        name, source = arm.pop("name"), arm.pop("parcel_source")
        assert {**arm, "name": "mixed_300"} == mixed
        assert source == dict(common["strategy_defaults"]["parcel_source"], eligibility_table="eligible_" + name)
    with closing(sqlite3.connect(inputs / "cultivated.gpkg")) as db:
        all_pairs = set(db.execute("SELECT pid,cps FROM field_eligibility_mixed"))
        prior = set(db.execute("SELECT pid,cps FROM eligible_after_prior"))
        stress = set(db.execute("SELECT pid,cps FROM eligible_prior_590"))
        assert stress < prior < all_pairs
        assert Counter(cps for _, cps in prior) == {329: 953, 340: 2267, 590: 2428}
        assert {cps for _, cps in prior - stress} == {590}
        assert sum(cps == 590 for _, cps in stress) == 1215
        db.execute("ATTACH DATABASE ? AS old", (str(PACKAGE.with_name("fields.gpkg")),))
        old = set(db.execute("SELECT pid,cps FROM old.eligible_after_prior"))
        assert {(p, c) for p, c in prior if p not in (1, 3)} == all_pairs & old
