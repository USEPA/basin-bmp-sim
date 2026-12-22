"""Check enrollment in the East Fork example."""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from contextlib import closing
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from itertools import product
from math import fsum
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.money import usd_cents
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.cases import (
    CASES,
    PILOT_STUDIES,
    prepare_pilot,
    summarize_pilot,
)
from examples.east_fork.tools.delivery import _geometry
from examples.east_fork.tools.enrollment import (
    Design,
    candidate_table,
    field_count,
    generate_plans,
    prepare,
    redraw_prior_use,
    verify_generation,
)
from examples.east_fork.tools.prices import reprice_study
from examples.east_fork.tools.rates import SOURCE, price_settings, resolve_pricing
from examples.east_fork.tools.records import (
    PROGRAMS,
    TARGETS,
    check_pilot_summary,
    enrolled_loads,
)
from examples.east_fork.tools.responses import _paired_responses
from examples.east_fork.tools.verify import study_index

ROOT = Path(__file__).resolve().parents[1]

STUDY = ROOT / "equal_budget"

RULES = ("uniform", "area", "drainage")

CODES = (329, 340, 590)


def test_native_budget_prefixes(tmp_path):
    """Check the nine funded orders against unlimited draws and county rates.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated study destination for preflight.
    """
    with (ROOT / "practices" / "cost_inputs.csv").open(encoding="utf-8-sig") as stream:
        prices = {int(row["cps"]): Decimal(row["county_standard"])
                  for row in csv.DictReader(stream)
                  if (row["cps"], row["scenario"]) in {("329", "1"), ("340", "1"), ("590", "370")}}
    with closing(sqlite3.connect((STUDY / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        fields = {str(pid): (crop, tile) for pid, crop, tile in
                  db.execute("SELECT pid, crop_ha, tile_crop_ha FROM weight_drainage")}
    crop_sum, tile_sum = map(fsum, zip(*fields.values()))
    assert len(fields) == 309
    assert crop_sum == pytest.approx(3635.75, abs=.005)
    assert tile_sum == pytest.approx(399.44, abs=.005)
    assert all(0 <= tile <= crop for crop, tile in fields.values())

    _, _, plan, _, factory = prepare_study(STUDY / "study.yaml", tmp_path / "study")
    assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
    assert {s["name"] for s in plan["strategies"]} == {
        f"{rule}_budget_{code}" for rule in RULES for code in CODES}
    orders = {}
    for entry in plan["strategies"]:
        rule, _, code = entry["name"].split("_")
        code = int(code)
        assert "inventory_source" not in entry
        cfg = resolve_strategy(yaml.safe_load(entry["inline_strategy"]), STUDY)
        assert cfg["budget_usd"] == 87990 and cfg["max_placements"] == len(fields)
        assert cfg["n_realizations"] == 2 and cfg["deterministic_design"]
        for parcel in cfg["parcels"]:
            crop, tile = fields[parcel["pid"]]
            assert parcel["eligible_cps"] == [code]
            assert parcel["area_ha"] == pytest.approx(crop, abs=1e-8)
            expected = dict(uniform=1., area=crop / crop_sum,
                            drainage=.5 * (crop / crop_sum + tile / tile_sum))
            assert parcel["weight"] == pytest.approx(expected[rule], rel=1e-12)

        capped = BMPStrategy(cfg)
        uncapped = BMPStrategy({k: v for k, v in cfg.items() if k != "budget_usd"})
        for rid in (1, 2):
            seed = capped.worker_seed(rid)
            full = uncapped.generate(rid, seed)["placements"]
            order = tuple(p["pid"] for p in full)
            assert len(order) == len(fields) and set(order) == fields.keys()
            assert order == orders.setdefault((rule, rid), order)
            actual = capped.generate(rid, seed)
            count = actual["bmp_count"]
            assert actual["stop_reason"] == "budget_limit" and 0 < count < len(order)
            assert actual["placements"] == full[:count]
            # Check costs independently in the source units, rounding once per field.
            charges = [(Decimal(str(p["design"]["cost_quantity_ha"])) * prices[code]
                        / Decimal("0.40468564224")).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                       for p in full]
            assert [Decimal(str(p["cost_usd"])) for p in full] == charges
            spent = sum(charges[:count])
            assert Decimal(str(actual["total_cost_usd"])) == spent
            assert spent <= 87990 < spent + charges[count]


def test_mixed_offers_and_prior_use():
    """Check the allocation and both prior-use screens against the original crop units."""
    source = ROOT / "data/fivemile/offers.gpkg"
    with (STUDY / "prior_use.csv").open(newline="", encoding="utf-8-sig") as stream:
        flags = {int(row["pid"]): row for row in csv.DictReader(stream)}
    order = sorted(flags, key=lambda pid: sha256(f"fivemile-v1/{pid}".encode()).digest())
    expected = {pid: CODES[i % 3] for i, pid in enumerate(order)}
    assert len(order) == 309 and all(list(expected.values()).count(code) == 103 for code in CODES)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        db.execute("ATTACH DATABASE ? AS reference", ((STUDY / "parcels.gpkg").as_uri() + "?mode=ro",))
        for table in ("parcels", "parcel_down", "weight_area", "weight_drainage"):
            assert db.execute(f"SELECT * FROM main.{table} ORDER BY pid").fetchall() == db.execute(
                f"SELECT * FROM reference.{table} ORDER BY pid"
            ).fetchall()
        for i, table in enumerate(("offer_mix", "offer_prior_1", "offer_prior_2")):
            pairs = db.execute(f"SELECT pid, cps FROM {table}").fetchall()
            assert len(pairs) == len(dict(pairs)) == (309, 231, 242)[i]
            assert dict(pairs) == {
                pid: cps for pid, cps in expected.items()
                if not i or cps == 590 or flags[pid][f"prior_{cps}_{i}"] == "0"
            }


def test_fivemile_decision_comparisons(tmp_path):
    """Verify comparable field orders, land, funding and the paired targeting design.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh preflight destinations for the two study definitions.
    """
    folder = ROOT / "fivemile"
    _, _, plans, _, _ = prepare_study(folder / "study_decisions.yaml", tmp_path / "decisions")
    _, _, repeats, _, _ = prepare_study(folder / "study_targeting.yaml", tmp_path / "targeting")
    assert plans["evaluation"] == repeats["evaluation"]
    evaluation = yaml.safe_load(Path(plans["evaluation"]).read_bytes())
    original = yaml.safe_load((STUDY / "evaluation.yaml").read_bytes())
    original["targets"] = original["targets"][:2]
    original["input_files"]["model_config"] = "../equal_budget/formulation.yaml"
    assert evaluation == original
    assert [t["metric"] for t in evaluation["targets"]] == ["TN_export", "TP_export"]
    mixed = {f"{rule}_budget_mix" for rule in RULES}
    assert {s["name"] for s in repeats["strategies"]} == mixed
    assert len(repeats["replication_seeds"]) == 4
    replication = repeats["independent_replications"]
    assert replication["redraw_crossed_seed"] == "landscape_seed"
    assert {(p["left"], p["right"]) for p in replication["comparisons"]} == {
        ("uniform_budget_mix", "area_budget_mix"), ("uniform_budget_mix", "drainage_budget_mix"),
        ("area_budget_mix", "drainage_budget_mix"),
    }

    entries = {s["name"]: s for s in plans["strategies"]}
    assert set(entries) == {"uniform_prior_mix_1", "uniform_prior_mix_2",
                            "uniform_matched_329", "uniform_matched_340", "uniform_matched_590"}
    # Block 1 already holds the three mixed arms, plus the nine single practices
    # in the independent susceptibility experiment. Keep the original coordinates.
    _, _, pure, _, _ = prepare_study(ROOT / "science/decisions/study_susceptible.yaml", tmp_path / "pure")
    assert Path(pure["evaluation"]) == STUDY / "evaluation.yaml"
    for other in (repeats, pure):
        first = other["replication_seeds"][0]
        assert first["evaluation_base_seed"] == evaluation["evaluation_base_seed"]
        assert first["crossed_values"]["landscape_seed"] == (
            evaluation["experiment"]["parameter_draws"]["landscape_seed"]["values"])
        assert set(first["strategy_base_seeds"].values()) == {12701}
        for entry in other["strategies"]:
            assert entry["name"] not in entries
            entries[entry["name"]] = entry
    assert len(entries) == 17
    orders, matched = {}, {}
    for name, entry in entries.items():
        rule, constraint, *_ = name.split("_")
        path = Path(entry["strategy"])
        raw = entry["inline_strategy"] if "inline_strategy" in entry else path.read_bytes()
        cfg = resolve_strategy(yaml.safe_load(raw), path.parent)
        assert len(cfg["parcels"]) == 309 and cfg["base_seed"] == 12701
        assert cfg["n_realizations"] == 2 and cfg["deterministic_design"]
        by_id = {row["pid"]: row["eligible_cps"] for row in cfg["parcels"]}
        assert all(len(codes) <= 1 for codes in by_id.values())
        capped = BMPStrategy(cfg)
        all_fields = BMPStrategy({k: v for k, v in cfg.items() if k != "budget_usd"})
        for rid in (1, 2):
            seed = capped.worker_seed(rid)
            full = all_fields.generate(rid, seed)["placements"]
            order = tuple(p["pid"] for p in full)
            assert len(set(order)) == len(order) == sum(bool(codes) for codes in by_id.values())
            if constraint != "prior":
                assert order == orders.setdefault((rule, rid), order)
            plan = capped.generate(rid, seed)
            count = plan["bmp_count"]
            assert 0 < count < len(order) and plan["stop_reason"] == "budget_limit"
            assert plan["placements"] == full[:count]
            if constraint == "matched":
                assert order[:count] == matched.setdefault(rid, order[:count])
                acres = [p["design"]["cost_quantity_ha"] / 0.40468564224 for p in full]
                assert fsum(acres[:count]) <= 1400 < fsum(acres[:count + 1])
            else:
                assert cfg["budget_usd"] == 87990
                cost = usd_cents(plan["total_cost_usd"])
                assert cost <= 8799000 < cost + usd_cents(full[count]["cost_usd"])


def test_portable_budget_study(tmp_path):
    """Run all nine strategies on a reduced paired grid from copied inputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary standalone copy and native run destination.
    """
    folder = tmp_path / "inputs"
    shutil.copytree(STUDY, folder)
    path = folder / "evaluation.yaml"
    evaluation = yaml.safe_load(path.read_text(encoding="utf-8"))
    evaluation["experiment"].update(inventory_ids=[1], parameter_sets=2, replicates=1)
    path.write_text(yaml.safe_dump(evaluation), encoding="utf-8")
    root = tmp_path / "runs"
    run_study(folder / "study.yaml", root)
    reference = {}
    for rule in RULES:
        for code in CODES:
            run = load_retained_stream_results(root / "runs" / f"{rule}_budget_{code}")
            assert run.inventory_ids == (1,) and len(run.records) == 2
            assert {p["cps"] for p in run.inventories[1]["placements"]} == {code}
            for record in run.records:
                assert set(record["values"]) == {"TN_export", "TP_export", "TSS_export"}
                for metric, locations in record["values"].items():
                    pair = locations["1"]
                    key = record["parameter_set_id"], metric
                    assert pair["baseline"] == pytest.approx(reference.setdefault(key, pair["baseline"]))
                    assert pair["change"] == pytest.approx(pair["scenario"] - pair["baseline"])
    # A read-only price change must leave these exact selections in place.

    priced = tmp_path / "fixed"
    reprice_study(root, priced, price_settings())
    with (priced / "fixed_treatment.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6 * len(RULES) * len(CODES)
    assert len({row["inventory_sha256"] for row in rows}) == len(RULES) * len(CODES)
    assert all(row["inventory_sha256"] == row["original_inventory_sha256"] for row in rows)
    assert any(float(row["overrun_usd"]) > 0 for row in rows)
    assert not list(priced.rglob("study_manifest.json"))


def test_area_stops_before_first_excess():
    """Include an exact fit, allow an empty plan and never jump over a field."""
    placements = [{"design": {"cost_quantity_ha": ha}} for ha in (0.40468564224, 1., .01)]
    assert field_count(placements, Decimal("0")) == 0
    assert field_count(placements, Decimal("0.9")) == 0
    assert field_count(placements, Decimal("1")) == 1
    assert field_count(placements, Decimal("2")) == 1
    assert field_count(placements, Decimal("4")) == 3


@pytest.mark.parametrize("rid", [1, 2])
def test_enrollment_orders_and_limits(tmp_path, rid):
    """Check every plan against full native orders, original IDs and explicit flags.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated study destination for preflight.
    rid : int
        Selected original inventory ID.
    """
    path = SOURCE / f"study_enrollment_{rid}.yaml"
    _, _, plan, _, factory = prepare_study(path, tmp_path / "check")
    assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
    evaluation = yaml.safe_load(Path(plan["evaluation"]).read_bytes())
    assert evaluation["experiment"].pop("inventory_ids") == [rid]
    assert evaluation == yaml.safe_load((SOURCE / "evaluation.yaml").read_bytes())
    with (SOURCE / "prior_use.csv").open(encoding="utf-8", newline="") as stream:
        flags = {row["pid"]: row for row in csv.DictReader(stream)}
    assert len(flags) == 309
    assert {s["name"] for s in plan["strategies"]} == {
        f"{rule}_{kind}_{code}" for rule in ("uniform", "area", "drainage")
        for kind, codes in (("matched", (329, 340, 590)), ("prior", (329, 340))) for code in codes}
    orders = {}
    for entry in plan["strategies"]:
        rule, kind, code = entry["name"].split("_")
        assert "inventory_source" not in entry
        cfg = resolve_strategy(yaml.safe_load(entry["inline_strategy"]), SOURCE)
        assert cfg["base_seed"] == 12701 and cfg["n_realizations"] == 2
        assert {p["pid"] for p in cfg["parcels"]} == set(flags)
        assert [p["cps"] for p in cfg["practices"]] == [int(code)]
        limited = BMPStrategy(cfg)
        seed = limited.worker_seed(rid)
        result = limited.generate(rid, seed)
        unlimited = dict(cfg, max_placements=309)
        unlimited.pop("budget_usd", None)
        full = BMPStrategy(unlimited).generate(rid, seed)["placements"]
        n = result["bmp_count"]
        assert result["placements"] == full[:n]
        if kind == "matched":
            assert "budget_usd" not in cfg and n == cfg["max_placements"]
            assert len(full) == 309
            ordered = [p["pid"] for p in result["placements"]]
            assert ordered == orders.setdefault(rule, ordered)
            areas = [p["design"]["cost_quantity_ha"] for p in full]
            assert fsum(areas[:n]) <= 1400 * .40468564224 < fsum(areas[:n + 1])
        else:
            assert cfg["budget_usd"] == 87990 and cfg["max_placements"] == 309
            eligible = {pid for pid, row in flags.items() if row[f"prior_{code}_{rid}"] == "0"}
            assert len(eligible) == {"329": (124, 116), "340": (282, 287)}[code][rid - 1]
            assert {p["pid"] for p in full} == eligible
            spent = sum(usd_cents(p["cost_usd"]) for p in full[:n])
            assert usd_cents(result["total_cost_usd"]) == spent <= 8799000
            if code == "329":
                # All three queues exhaust the same no-till pool under each prior mask.
                assert n == len(eligible)
                assert {p["pid"] for p in result["placements"]} == eligible
                assert round(spent / 100) == (71150, 65929)[rid - 1]
            if n == len(full):
                assert result["stop_reason"] == "eligibility_exhausted"
            else:
                assert result["stop_reason"] == "budget_limit"
                assert spent + usd_cents(full[n]["cost_usd"]) > 8799000
    assert len({tuple(order) for order in orders.values()}) == 3


def test_prepared_inputs_and_original_draw(tmp_path):
    """Rebuild the studies and run one matched and one prior-use case on draw two.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh input and study directories.
    """
    folder = tmp_path / "inputs"
    prepare(SOURCE, folder, Decimal("1400"))
    for rid in (1, 2):
        for key in ("study", "evaluation"):
            name = f"{key}_enrollment_{rid}.yaml"
            assert yaml.safe_load((folder / name).read_bytes()) == yaml.safe_load((SOURCE / name).read_bytes())
    paths = folder / "study_enrollment_2.yaml", folder / "evaluation_enrollment_2.yaml"
    study, evaluation = (yaml.safe_load(path.read_bytes()) for path in paths)
    selected = {"drainage_matched_590", "drainage_prior_340"}
    study["strategies"] = [s for s in study["strategies"] if s["name"] in selected]
    evaluation["experiment"].update(parameter_sets=2, replicates=1)
    for path, data in zip(paths, (study, evaluation)):
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
    root = tmp_path / "result"
    run_study(paths[0], root)
    baseline = {}
    for name in selected:
        run = load_retained_stream_results(root / "runs" / name)
        assert run.inventory_ids == (2,) and len(run.records) == 2
        for record in run.records:
            assert record["realization_id"] == 2
            for metric, locations in record["values"].items():
                key = record["parameter_set_id"], metric
                value = locations["1"]["baseline"]
                assert value == pytest.approx(baseline.setdefault(key, value))


def test_invalid_eligibility_stays_unpublished(tmp_path):
    """Reject a missing eligibility flag before creating a partial study.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated working copies.
    """
    source = tmp_path / "source"
    shutil.copytree(SOURCE, source)
    csv_path = source / "prior_use.csv"
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].rsplit(",", 1)[0] + ","
    csv_path.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match="prior_340_2"):
        prepare(source, tmp_path / "invalid", Decimal("1400"))
    assert not (tmp_path / "invalid").exists()


def test_redraw_masks_from_physical_seed(tmp_path):
    """Reproduce distributed first-block flags and redraw every inventory on a new root.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Staged parcel package.
    """

    shutil.copyfile(SOURCE / "parcels.gpkg", tmp_path / "parcels.gpkg")
    flags = tmp_path / "prior_use.csv"
    redraw_prior_use(tmp_path, 12701)
    reference = flags.read_text(encoding="utf-8").splitlines()
    assert reference == (SOURCE / "prior_use.csv").read_text(encoding="utf-8-sig").splitlines()
    redraw_prior_use(tmp_path, 12702)
    current = flags.read_text(encoding="utf-8").splitlines()
    columns = list(zip(*(row.split(",") for row in reference), strict=True))
    changed = list(zip(*(row.split(",") for row in current), strict=True))
    assert changed[0] == columns[0]
    assert all(a != b for a, b in zip(changed[1:], columns[1:], strict=True))


def test_eligibility_is_applied_before_sampling(tmp_path):
    """Check native exclusion on every prior-use plan against the saved eligible set.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary physical input directory.
    """
    ids = list(range(1, 11))
    land = pd.DataFrame(dict(pid=ids, crop_ha=1., tile_crop_ha=np.arange(10) / 10))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=ids), crs=32617,
              geometry=[box(x, 4335522, x + 100, 4335622) for x in range(232085, 233285, 120)]))
    fields, _ = candidate_table(land)
    _, choices, orders, _ = generate_plans(tmp_path, Design(inventories=2), fields, resolve_pricing(), publish=False)
    prior = choices.query("limit == 'prior'").merge(orders, on=["inventory", "rule"], suffixes=("", "_all"))
    assert len(prior) == 12 and prior["count"].min() < len(ids)
    for row in prior.itertuples():
        available = getattr(row, f"available_{row.cps}_pids").split()
        assert set(row.ordered_pids.split()) == set(available)


def test_admissible_land_and_design():
    """Reject invalid axes, ambiguous area, duplicate units and absent tile support."""
    for kwargs in (dict(inventories=0), dict(parameters=True), dict(seed=-1), dict(seed=2**64),
                   dict(replicates=3.5), dict(landscapes=0), dict(landscapes=True),
                   dict(payment_schedule="missing"), dict(public_budget_usd=1.001),
                   dict(public_budget_usd=-1), dict(area_limit_acres=float("nan")),
                   dict(area_limit_acres=False), dict(nutrient_scenario=0),
                   dict(payment_schedule="statewide_standard", nutrient_scenario=369)):
        with pytest.raises(ValueError):
            Design(**kwargs)
    land = pd.DataFrame(dict(pid=[11, 12], crop_ha=[1., 2.], tile_crop_ha=[0., .5]))
    for bad in (land[::-1], land.assign(pid=1), land.assign(crop_ha=np.nan),
                land.assign(tile_crop_ha=0.), land.assign(tile_crop_ha=[2., 0.])):
        with pytest.raises(ValueError):
            candidate_table(bad)
    fields, cap = candidate_table(land)
    assert cap == 8799000
    np.testing.assert_allclose(fields.drainage, [1 / 6, 5 / 6])
    np.testing.assert_allclose(fields[["uniform", "area", "drainage"]].sum(), 1.)


def test_same_plan_cohort_after_extending_scientific_axes(tmp_path):
    """Check random order, costs and eligibility with a binding cap.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Synthetic ten-unit example.
    """
    assert Design().landscape_seeds == Design(landscapes=7, parameters=3, inventories=2).landscape_seeds[:4]
    assert set(Design().landscape_seeds).isdisjoint(Design(seed=902).landscape_seeds)
    fields, cap = candidate_table(pd.DataFrame(dict(pid=list(range(1, 11)), crop_ha=[300.] * 10,
                                                    tile_crop_ha=np.arange(10) * 10.)))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=fields.pid), crs=32617,
              geometry=[box(x, 4335000, x + 1000, 4338000) for x in range(230000, 240000, 1000)]))
    _, detailed, _, inclusion = generate_plans(tmp_path, Design(inventories=6), fields, resolve_pricing(),
                                               publish=False)
    larger = Design(inventories=7, parameters=5, replicates=6)
    _, extended, _, _ = generate_plans(tmp_path, larger, fields, resolve_pricing(), publish=False)
    pd.testing.assert_frame_equal(detailed, extended[extended.inventory <= 6].reset_index(drop=True))
    matched = detailed.query("limit == 'matched'")
    assert matched["count"].eq(1).all()
    assert matched.groupby(["inventory", "rule"]).ordered_pids.nunique().eq(1).all()
    assert detailed.query("limit == 'budget' and cps == 329")["count"].eq(6).all()
    assert detailed.query("limit == 'budget' and cps == 590")["count"].eq(4).all()
    assert not detailed.query("limit == 'prior' and cps == 590").shape[0]
    assert detailed.public_usd.max() <= cap / 100
    assert inclusion.included.sum() == detailed["count"].sum()


def test_enrollment_mass_uses_only_booked_units():
    """Sum native field masses once, even for empty or differently ordered plans."""
    fields = pd.DataFrame([dict(pid=pid, landscape_seed="11", pollutant=p, pathway=path, mass_kg_yr=value)
                           for p in ("TN", "TP", "TSS") for pid, value in (("11", 10.), ("20", 100.))
                           for path in ("surface", "shallow subsurface", "deep subsurface")])
    details = pd.DataFrame(dict(rule="area", limit="budget", cps=340, inventory=[1, 2, 3],
                                ordered_pids=["20 11", "", "11"]))
    table = enrolled_loads(fields, details)
    np.testing.assert_allclose(table[table.pollutant == "TP"].enrolled_kg_yr, [330., 0., 30.])
    with pytest.raises(ValueError, match="Duplicate"):
        enrolled_loads(fields, details.assign(ordered_pids="11 11"))
    with pytest.raises(ValueError, match="Incomplete"):
        enrolled_loads(fields, details.assign(ordered_pids="12"))


def test_small_pilot(tmp_path, monkeypatch):
    """Exercise real studies, saved sources, pairing and a changed model input.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh location for study and replay outputs.
    monkeypatch : pytest.MonkeyPatch
        Substitute a tiny geographic fixture only. The framework and model run normally.
    """
    units = gpd.GeoDataFrame(dict(pid=[10, 11, 12], crop_ha=[1.] * 3, tile_crop_ha=[0., .25, .5]),
                             crs=32617, geometry=[box(x, 4335522, x + 100, 4335622)
                                                  for x in (232085, 232205, 232325)])
    monkeypatch.setattr("examples.east_fork.tools.cases.pilot_land", lambda: units)
    dest = tmp_path / "small"
    cfg = Design(seed=112, inventories=2, parameters=2, replicates=2, landscapes=2)
    prepare_pilot(dest, cfg)
    with pytest.raises(FileExistsError):
        prepare_pilot(dest, cfg)
    index = pd.read_csv(dest / "studies.csv")
    assert tuple(index.output) == PILOT_STUDIES and len(PILOT_STUDIES) == 15
    assert not (dest / "fixed").exists()
    for entry in index.itertuples():
        run_study(dest / entry.study, dest / entry.output)
    summarize_pilot(dest)
    saved = pd.read_csv(dest / "plans.csv.gz")
    recorded = json.loads((dest / "design.json").read_text(encoding="utf-8"))
    assert recorded["pricing"] == resolve_pricing()
    assert recorded["public_limit_usd"] == 87990
    assert saved.net_farm_usd.isna().all()
    assert len(saved) == 2 * 24
    assert recorded["selector"] == "BMPStrategy"
    verify_generation(dest)
    recipe = dest / "inputs/inventories/area_prior_329/generation/2.yaml"
    original = recipe.read_bytes()
    recipe.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="Changed pilot strategy"):
        verify_generation(dest)
    recipe.write_bytes(original)
    matched = saved[saved.limit == "matched"]
    assert matched.groupby(["inventory", "rule"]).ordered_pids.nunique().eq(1).all()
    assert saved.loc[saved.limit != "matched", "public_usd"].max() <= 87990
    np.testing.assert_allclose(saved.gross_usd, saved.benchmark_residual_usd + saved.public_usd)
    inc = pd.read_csv(dest / "inclusion.csv")
    assert inc.included.sum() == saved["count"].sum()
    np.testing.assert_allclose(inc.frequency, inc.included / 2)

    records = pd.read_csv(dest / "evaluations.csv", dtype={"landscape_seed": str, "response_seed": str})
    index = pd.DataFrame(study_index(dest)).query("study in @CASES")
    assert len(index) == 24 * len(CASES) and index.inventory.eq("saved").all()
    assert set(index.run_manifest_sha256) == set(records.run_manifest_sha256)
    assert len(records) == 24 * 2 * (1 + 6 * 2 + 2 * 2 * 2) * 3
    assert records.groupby(["case", "landscape_id", "pollutant"]).baseline_kg_yr.nunique().eq(1).all()
    stochastic = records[records.case == "stochastic"]
    assert stochastic.groupby("response_id")[["response_seed", "bmp_fail_rate"]].nunique().eq(1).all().all()
    assert stochastic.response_seed.nunique() == 2
    assert set(stochastic.landscape_seed) == set(map(str, cfg.landscape_seeds))
    assert stochastic.query("pollutant == 'TN'").baseline_kg_yr.nunique() == 2
    assert records.groupby(["inventory", "rule", "limit", "cps"]).inventory_sha256.nunique().eq(1).all()
    np.testing.assert_allclose(records.avoided_kg_yr, records.baseline_kg_yr - records.scenario_kg_yr)
    summary = pd.read_csv(dest / "summary.csv")
    assert len(summary) == len(CASES) * 24 * 3
    assert len(pd.read_csv(dest / "paired.csv")) == len(CASES) * 42 * 3
    assert len(pd.read_csv(dest / "variance.csv")) == 4 * len(summary)
    crossed = pd.read_csv(dest / "crossed_variance.csv")
    assert len(crossed) == 8 * (len(CASES) - 1) * 24 * 3
    for case in CASES:
        plan, _ = load_completed_study(dest / case)
        assert len(plan["strategies"]) == 24
        result = load_retained_stream_results(dest / case / "runs/uniform_matched_340")
        assert set(records.query("case == @case and rule == 'uniform' and limit == 'matched' and cps == 340")
                   .run_manifest_sha256) == {result.manifest_sha256}
        assert result.configuration["factory"] == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert set(result.inventories) == {1, 2}
        expected = [-r["values"]["TN_export"]["1"]["change"] for r in result.records]
        label = "rule == 'uniform' and limit == 'matched' and cps == 340 and pollutant == 'TN' and case == @case"
        np.testing.assert_allclose(records.query(label).avoided_kg_yr, expected)
        row = summary.query(label).iloc[0]
        np.testing.assert_allclose([row["mean"], row.p05, row.p50, row.p95],
                                   [np.mean(expected), *np.percentile(expected, [5, 50, 95])])
        if case == "fixed":
            np.testing.assert_allclose(expected, 27.)
        else:
            assert np.ptp(expected) > 0
            grid = np.reshape(expected, (2, 2, -1))
            parts = crossed.query(label)
            assert parts.variance.sum() == pytest.approx(np.var(grid))
            rms = np.sqrt(np.var(grid.mean(axis=2), axis=0).mean())
            np.testing.assert_allclose(parts.rms_within_factor_inventory_sd, rms, atol=1e-8)

    fields = pd.read_csv(dest / "background_pathways.csv.gz", dtype={"landscape_seed": str})
    assert set(fields.landscape_seed) == set(stochastic.landscape_seed)
    assert len(fields) == 2 * 3 * 3 * 3
    enrolled = pd.read_csv(dest / "enrolled_loads.csv")
    assert len(enrolled) == 2 * 2 * 24 * 3
    totals = enrolled.query("rule == 'uniform' and limit == 'matched' and cps == 590 and pollutant == 'TP'")
    assert totals.enrolled_kg_yr.nunique() == 2
    np.testing.assert_allclose(totals.shallow_kg_yr, .4 * totals.enrolled_kg_yr)
    rates = fields.groupby(["landscape_seed", "pollutant", "pid"]).load_rate_kg_ha_yr.sum()
    assert rates.groupby(level=[0, 1]).nunique().eq(3).all()
    tp = pd.read_csv(dest / "susceptibility.csv", dtype={"landscape_seed": str})
    assert len(tp) == 4 and tp.groupby("landscape_seed").susceptible_fraction.nunique().eq(1).all()
    np.testing.assert_allclose(tp.design_kg_yr, totals.sort_values(["inventory", "landscape_id"]).shallow_kg_yr)
    np.testing.assert_allclose(tp.design_kg_yr, tp.exposed_kg_yr + tp.unaffected_kg_yr)
    np.testing.assert_allclose(tp.nominal_tp_avoided_kg_yr - tp.susceptible_tp_avoided_kg_yr,
                               .25 * tp.unaffected_kg_yr)
    np.testing.assert_allclose(tp.nominal_tp_avoided_kg_yr - tp.half_tp_avoided_kg_yr, .125 * tp.design_kg_yr)
    splits = pd.read_csv(dest / "sensitivity_pathways.csv.gz", dtype={"landscape_seed": str})
    assert len(splits) == 5 * len(fields)
    keys = ["landscape_seed", "pid", "pollutant", "pathway"]
    wide = splits[splits.case == "paths_wide"].set_index(keys).sort_index()
    uniform = splits[splits.case == "paths_uniform"].set_index(keys).sort_index()
    np.testing.assert_allclose(wide.mass_fraction, uniform.mass_fraction)
    assert wide.xs("TN", level="pollutant").mass_fraction.nunique() > 3
    threshold = pd.read_csv(dest / "tn_threshold.csv", dtype={"landscape_seed": str})
    assert len(threshold) == 6 * 3 * 2 * 2 and set(threshold.rule) == {"area", "uniform", "drainage"}
    np.testing.assert_allclose(threshold.difference_kg_yr,
                               threshold.enrolled_kg_yr * (.05 - .15 * threshold.deep_fraction))
    records.loc[0, "baseline_kg_yr"] += 1.
    with pytest.raises(ValueError, match="Unpaired"):
        list(_paired_responses(records))

    # An external user can rerun the emitted inputs using the normal engine.
    # Set just one practice's TN effects to zero and hold the inventories fixed.
    inputs = dest / "inputs"
    study = yaml.safe_load((inputs / "study_fixed.yaml").read_text())
    study["strategies"] = [s for s in study["strategies"] if s["name"] == "uniform_matched_340"]
    (inputs / "one.yaml").write_text(yaml.safe_dump(study))
    path = inputs / "efficiency_fixed.csv"
    effects = pd.read_csv(path)
    effects.loc[(effects.cps == 340) & (effects.pollutant == "TN"), "value"] = 0.
    effects.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Pilot asset changed"):
        summarize_pilot(dest)
    run_study(inputs / "one.yaml", tmp_path / "rerun")
    rerun = load_retained_stream_results(tmp_path / "rerun/runs/uniform_matched_340")
    assert all(r["values"]["TN_export"]["1"]["change"] == 0 for r in rerun.records)
    assert rerun.inventories == result.inventories
    (dest / "fixed/study.yaml").write_bytes(b"changed")
    with pytest.raises(ValueError, match="study artifacts differ"):
        study_index(dest / "fixed")
    with pytest.raises(ValueError, match="No completed strategy"):
        study_index(dest / "inputs")


def test_area_and_funding_limits_are_independent(tmp_path):
    """Changing one limit leaves the other enrollment constraint and prices intact.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Three one-acre fields with a binding cap.
    """
    land = pd.DataFrame(dict(pid=[1, 2, 3], crop_ha=[.40468564224] * 3, tile_crop_ha=[0., 0., .1]))
    _geometry(tmp_path, gpd.GeoDataFrame(dict(pid=land.pid), crs=32617,
              geometry=[box(x, 4335522, x + 100, 4335562.468564224)
                        for x in (232085, 232205, 232325)]))
    results = []
    for area, dollars in ((2.1, 65.91), (2.1, 131.82), (1.1, 131.82)):
        design = Design(inventories=1, area_limit_acres=area, public_budget_usd=dollars)
        fields, _ = candidate_table(land, public_budget_usd=design.public_budget_usd)
        _, details, order, _ = generate_plans(tmp_path, design, fields, resolve_pricing(), publish=False)
        example = details.query("rule == 'uniform' and cps == 340").set_index("limit")
        results.append((example.at["matched", "count"], example.at["budget", "count"]))
        assert example.at["budget", "public_usd"] == dollars
        assert example.at["budget", "ordered_pids"].split() == order.iloc[0].ordered_pids.split()[:round(dollars / 65.91)]
    assert results == [(2, 1), (2, 2), (1, 2)]


@pytest.fixture
def pilot_summary():
    """Build complete signed program outcomes in reverse display order.

    Returns
    -------
    pandas.DataFrame
        Two inventories, three load maps and two response profiles.
    """
    summary = []
    for case, pol, (rule, limit, cps) in product(CASES, TARGETS, PROGRAMS):
        maps = 1 if case == "fixed" else 3
        responses = replicates = 2 if case == "stochastic" else 1
        parameters = maps * responses
        mean = -12.34 if case == "stochastic" and cps == 590 else float(cps)
        summary.append(dict(case=case, pollutant=pol, rule=rule, limit=limit, cps=cps,
                            mean=mean, p05=mean - 8, p50=mean, p95=mean + 12, crop_ha=120., public_usd=6123.45,
                            n=2 * parameters * replicates, inventories=2, landscapes=maps, responses=responses,
                            parameter_sets=parameters, replicates=replicates))
    return pd.DataFrame(summary[::-1])


def test_pilot_summary_preserves_reported_values(pilot_summary):
    """Retain adverse outcomes, signed quantiles, public payments and sample sizes.

    Parameters
    ----------
    pilot_summary : pandas.DataFrame
        Synthetic Fivemile outcomes.
    """
    check_pilot_summary(pilot_summary, CASES)
    adverse = pilot_summary.query("case == 'stochastic' and cps == 590")
    assert len(adverse) == 3 * 2 * 3
    assert adverse["mean"].eq(-12.34).all() and adverse.public_usd.eq(6123.45).all()
    assert adverse.n.eq(2 * 3 * 2 * 2).all()


def test_pilot_summary_rejects_inconsistent_tables(pilot_summary):
    """Reject missing alternatives, unordered percentiles and invalid dimensions.

    Parameters
    ----------
    pilot_summary : pandas.DataFrame
        Fully crossed program summaries.
    """
    for invalid in (pilot_summary.iloc[1:], pilot_summary.assign(p05=pilot_summary.p95 + 1),
                    pilot_summary.assign(n=0), pilot_summary.assign(crop_ha=float("nan"))):
        with pytest.raises(ValueError, match="Fivemile"):
            check_pilot_summary(invalid, CASES)
