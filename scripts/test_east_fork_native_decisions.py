"""Check Fivemile decision pairings, generated enrollment and native precision reports."""

from contextlib import closing
import csv
import json
from math import fsum, sqrt
from pathlib import Path
import shutil
import sqlite3
from statistics import mean, pvariance, stdev

import pytest
import yaml

from basin_bmp_sim.config.strategy import absolute_strategy_paths
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import report_study, run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_review import study_index
from scripts.prepare_east_fork_blocks import CASES, DECISIONS, SOURCE, prepare_blocks


def test_decision_inputs(tmp_path):
    """Only the declared scientific assumptions can vary between decision cases.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary destination for preflight.
    """
    _, _, reference, _, _ = prepare_study(SOURCE / "study.yaml", tmp_path / "budget")
    expected = {s["name"]: yaml.safe_load(s["inline_strategy"]) for s in reference["strategies"]}
    schedule = None
    models = {}
    for case in CASES:
        path = DECISIONS / f"study_{case}.yaml"
        _, _, plan, _, factory = prepare_study(path, tmp_path / case)
        assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert plan["execution"]["retention"] == "detailed"
        assert plan["independent_replications"]["redraw_crossed_seed"] == "landscape_seed"
        pairs = plan["independent_replications"]["comparisons"]
        assert len(pairs) == 9
        assert all(p["left"].split("_")[0] == p["right"].split("_")[0] for p in pairs)
        assert {s["name"] for s in plan["strategies"]} == set(expected)
        for s in plan["strategies"]:
            source = Path(s["strategy"])
            strategy = absolute_strategy_paths(yaml.safe_load(source.read_bytes()), source.parent)
            assert strategy == expected[s["name"]]
        schedule = schedule or plan["replication_seeds"]
        assert schedule == plan["replication_seeds"]
        evpath = Path(plan["evaluation"])
        ev = yaml.safe_load(evpath.read_bytes())
        model = evpath.parent / ev["input_files"].pop("model_config")
        baseline = yaml.safe_load((SOURCE / "evaluation.yaml").read_bytes())
        baseline["input_files"].pop("model_config")
        assert ev == baseline
        models[case] = yaml.safe_load(model.read_bytes())
        for key in ("domain", "parcels", "outlets", "bmp_efficiency"):
            models[case][key] = (model.parent / models[case][key]).resolve()
    assert len(schedule) == 2
    assert len({s["evaluation_base_seed"] for s in schedule}) == 2
    assert len({level for s in schedule for level in s["crossed_values"]["landscape_seed"]}) == 4
    assert models["stochastic"]["load_group_probability"] == 0
    assert "pathway_uncertainty" not in models["stochastic"]
    assert models["combined"] == dict(models["stochastic"], pathway_uncertainty={
        p: dict(surface_concentration=8, shallow_given_subsurface_concentration=8) for p in ("TN", "TP")})
    assert models["clustered"] == dict(models["combined"], load_group_probability=.7)
    assert models["susceptible"] == dict(models["clustered"], bmp_exposure=[dict(
        cps=590, pollutant="TP", pathway="shallow subsurface", efficiency_basis="conditional_on_susceptible_mass",
        fraction=dict(zero_probability=.2, mean_when_positive=.625, concentration=12))])


def test_enrollment_blocks(tmp_path):
    """Rebuild two blocks and check native seed propagation, counts and eligibility.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated output for the optional input preparation.
    """
    root = tmp_path / "prepared"
    with pytest.raises(ValueError, match="one prior-use CSV"):
        prepare_blocks(root, [SOURCE / "prior_use.csv"])
    assert not root.exists()
    prepare_blocks(root)
    _, _, plan, _, _ = prepare_study(DECISIONS / "study_combined.yaml", tmp_path / "plan")
    for seeds, counts in zip(plan["replication_seeds"], [((46, 29, 28), (41, 32, 25)),
                                                       ((37, 30, 33), (52, 29, 29))], strict=True):
        block = root / f"block_{seeds['index']}"
        with (block / "prior_use.csv").open(encoding="utf-8-sig", newline="") as stream:
            flags = list(csv.DictReader(stream))
        for rid, expected in enumerate(counts, 1):
            with closing(sqlite3.connect(block / "parcels.gpkg")) as db:
                for code in (329, 340):
                    eligible = {p["pid"] for p in flags if p[f"prior_{code}_{rid}"] == "0"}
                    assert {str(p) for p, in db.execute(f"SELECT pid FROM eligible_{code}_{rid}")} == eligible
            reference = None
            for case in CASES:
                study = yaml.safe_load((block / f"study_{case}_{rid}.yaml").read_bytes())
                ev = yaml.safe_load((block / study.pop("evaluation")).read_bytes())
                reference = reference or study
                assert study == reference and "independent_replications" not in study
                assert len(study["strategies"]) == 15
                assert set(seeds["strategy_base_seeds"].values()) == {study["strategy_defaults"]["base_seed"]}
                assert ev["evaluation_base_seed"] == seeds["evaluation_base_seed"]
                assert ev["experiment"]["inventory_ids"] == [rid]
                levels = ev["experiment"]["parameter_draws"]["landscape_seed"]["values"]
                assert levels == seeds["crossed_values"]["landscape_seed"]
                assert ev["input_files"]["model_config"] == f"formulation_{case}.yaml"
                assert (block / ev["input_files"]["model_config"]).is_file()
                for row in study["strategies"]:
                    rule, kind, code = row["name"].split("_")
                    if kind == "matched":
                        assert row["max_placements"] == dict(zip(("uniform", "area", "drainage"), expected))[rule]
                    else:
                        assert row["parcel_source"]["eligibility_table"] == f"eligible_{code}_{rid}"


def test_native_precision(tmp_path):
    """Reconcile a paired TP report with raw annual records from two replications.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Portable inputs and study destinations.
    """
    # Retain the full scientific grid with two of the nine generated strategies.
    folder = tmp_path / "science"
    shutil.copytree(SOURCE, tmp_path / "equal_budget")
    for part in ("decisions", "strategies"):
        shutil.copytree(DECISIONS.parent / part, folder / part)
    path = folder / "decisions/study_susceptible.yaml"
    study = yaml.safe_load(path.read_bytes())
    names = ("uniform_budget_329", "uniform_budget_590")
    study["strategies"] = [s for s in study["strategies"] if s["name"] in names]
    study["independent_replications"]["comparisons"] = [dict(left=names[0], right=names[1])]
    path.write_text(yaml.safe_dump(study), encoding="utf-8")
    out = tmp_path / "results"
    run_study(path, out)
    report_study(out)
    summary = json.loads((out / "report/replication_summary.json").read_bytes())
    index = study_index(out)
    assert len(index) == 4 and all(row["inventory"] == "generated" for row in index)
    assert sum(row["evaluations"] for row in index) == 64
    assert summary["n_evaluations"] == 64 and summary["n_replications"] == 2
    differences = []
    previous = {}
    for index in (1, 2):
        averages, seeds = [], {}
        for name in names:
            run = load_retained_stream_results(out / f"replications/{index}/runs/{name}")
            assert run.inventories != previous.get(name)
            previous[name] = run.inventories
            assert run.inventory_ids == (1, 2)
            for row in run.records:
                key = row["realization_id"], row["parameter_set_id"], row["replicate_id"]
                assert seeds.setdefault(key, row["evaluation_seed"]) == row["evaluation_seed"]
            changes = [row["values"]["TP_export"]["1"]["change"] for row in run.records]
            averages.append(mean(changes))
            grid = run.summary["metrics"]["TP_export"]["1"]["change"]["crossed_factor_variance"]
            assert len(grid["components"]) == 8
            assert fsum(grid["components"].values()) == pytest.approx(pvariance(changes))
        differences.append(averages[0] - averages[1])
    pair, = (r for r in summary["estimates"] if r["right"] and r["metric"] == "TP_export"
             and r["quantity"] == "change")
    assert pair["replication_means"] == pytest.approx(differences)
    assert pair["mean"] == pytest.approx(mean(differences))
    assert pair["mcse"] == pytest.approx(stdev(differences) / sqrt(2))
