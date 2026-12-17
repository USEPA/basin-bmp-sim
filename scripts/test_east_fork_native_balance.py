"""Regression checks for the six matched East Fork cover crop studies."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import pytest

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_balance import BALANCE, SEED, cover_inventory, run


def test_matched_balance_inputs(tmp_path):
    """Preflight every relocated case and replay the deterministic statistical control.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh input and output directories.
    """
    source = tmp_path / "source"
    run(source, prepare_only=True)
    assert not (source / "source_balance.csv").exists()
    inputs = tmp_path / "moved"
    shutil.move(source / "inputs", inputs)
    modes = ("deterministic", "stochastic")
    cases = {f"{model}_{mode}_{delivery}" for mode in modes
             for model, delivery in (("statistical", "unit_control"), ("plet_rusle", "unit_control"),
                                     ("plet_rusle", "huc_area"))}
    assert {path.parent.name for path in inputs.glob("*/study.yaml")} == cases
    for case in cases:
        folder = inputs / case
        _, _, plan, _, factory = prepare_study(folder / "study.yaml", tmp_path / case)
        assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert plan["execution"]["retention"] == "detailed"
        strategy, = plan["strategies"]
        assert Path(strategy["inventory_source"]) == inputs / "cover"
        assert strategy["inventory_ids"] == [1]
        evaluation = read_config(folder / "evaluation.yaml")
        assert evaluation["diagnostics"] and evaluation["evaluation_base_seed"] == SEED
        if case.startswith("plet_rusle"):
            with closing(sqlite3.connect(folder / "parcels.gpkg")) as db:
                values = db.execute("SELECT pid,value FROM input_sediment_delivery_ratio").fetchall()
            assert [v for pid, v in values if pid is None] == [1.]
            overrides = [v for pid, v in values if pid is not None]
            if case.endswith("huc_area"):
                assert len(set(overrides)) == 18 and .124 < min(overrides) <= max(overrides) < .164
            else:
                assert not overrides

    # Independently run the checked-in YAML and a moved, generated input directory.
    results = []
    for name, study in (("control", BALANCE), ("replay", inputs / "statistical_deterministic_unit_control")):
        out = tmp_path / name
        run_study(study / "study.yaml", out)
        result = load_retained_stream_results(out / "runs/cover_20")
        assert result.inventories == {1: cover_inventory()}
        record, = result.records
        assert len(record["diagnostics"]["tables"]["bmps"]) == 20
        assert record["evaluation_seed"] == experiment_evaluation_seed(SEED, 1, 1, 1)
        assert record["values"]["TP_export"]["1"]["change"] == pytest.approx(-89.49537645, abs=1e-5)
        results.append(record["values"])
    assert results[0] == results[1]
