"""Verify the native Fivemile strategies, enrollment limits and portable annual study."""

from contextlib import closing
import csv
from decimal import Decimal, ROUND_HALF_UP
from math import fsum
from pathlib import Path
import shutil
import sqlite3

import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results


ROOT = Path(__file__).resolve().parents[1] / "examples" / "east_fork"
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
