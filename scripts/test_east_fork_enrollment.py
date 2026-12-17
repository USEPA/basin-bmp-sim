"""Check native matching, binding budgets and prior-use eligibility in Fivemile."""

import csv
from decimal import Decimal
from math import fsum
from pathlib import Path
import shutil

import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.money import usd_cents
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.prepare_east_fork_enrollment import SOURCE, field_count, prepare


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
