"""Check decisions in the East Fork example."""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from itertools import product
from math import fsum, sqrt
from pathlib import Path
from statistics import mean, pvariance, stdev

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.config.replications import replication_seeds
from basin_bmp_sim.config.strategy import absolute_strategy_paths
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import report_study, run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from examples.east_fork.tests.fixtures import build_decision_fixture, compare_saved
from examples.east_fork.tests.fixtures import fields as fields
from examples.east_fork.tools.archive import verify_costs
from examples.east_fork.tools.cases import _prepare
from examples.east_fork.tools.decisions import (
    _check_contrasts,
    check_tables,
    compare_programs,
    decision_rows,
    reanalyze,
    stability,
    variance_shares,
    verify,
    write_precision,
)
from examples.east_fork.tools.enrollment import (
    DECISIONS,
    Design,
    block_design,
    prepare_blocks,
)
from examples.east_fork.tools.prices import prepare_prices
from examples.east_fork.tools.rates import DEFAULT_SCHEDULE, SOURCE
from examples.east_fork.tools.records import CASES, SEEDS, check_paired_outcomes
from examples.east_fork.tools.verify import study_index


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


def test_native_decision_metrics(tmp_path):
    """Verify signs, variance, eligibility of costs and the true MCSE denominator.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Generated studies and derived summaries for a small paired run.
    """
    case = "susceptible"
    source = tmp_path / "inputs"
    prepare_prices(source, cases=(case,), reduced=True)
    inputs = source / DEFAULT_SCHEDULE
    budget, extra = tmp_path / "budget", tmp_path / "extra"
    run_study(inputs / f"budget/study_{case}.yaml", budget / case)
    report_study(budget / case)
    for block in ("block_1", "block_2"):
        for rid in (1, 2):
            study = inputs / "enrollment" / block / f"study_{case}_{rid}.yaml"
            run_study(study, extra / block / f"{case}_{rid}")

    changes = defaultdict(list)
    calls = []

    def observe(label, number, strategy, folder, data):
        """Capture the native TP changes before merging inventories.

        Parameters
        ----------
        label, strategy : str
            Scientific case and program name.
        number : int
            Independent block.
        folder : pathlib.Path
            Verified strategy run.
        data : RetainedStreamResults
            The strategy's complete retained records.
        """
        assert label == case and strategy == folder.name
        calls.append(folder)
        rows = list(decision_rows(label, number, strategy, data))
        assert len(rows) == 3 * len(data.records)
        tp = [r for r in rows if r["pollutant"] == "TP"]
        assert [r["inventory"] for r in tp] == [r["realization_id"] for r in data.records]
        assert [r["evaluation_seed"] for r in tp] == [str(r["evaluation_seed"]) for r in data.records]
        assert all(r["run_manifest_sha256"] == data.manifest_sha256 for r in rows)
        assert [r["avoided_kg_yr"] for r in tp] == [-r["values"]["TP_export"]["1"]["change"] for r in data.records]
        for row in data.records:
            changes[number, strategy].append(-row["values"]["TP_export"]["1"]["change"])

    out = tmp_path / "report"
    with pytest.raises(ValueError, match="four paired"):
        compare_programs(out, budget, extra, cases=(case,), ranks=True)
    metrics, estimates = compare_programs(out, budget, extra, cases=(case,), on_run=observe)
    assert len(calls) == len(set(calls)) == 18
    assert len(metrics) == 2 * 6 * 3 and len(estimates) == (6 + 6) * 3
    assert metrics.n_inventories.eq(2).all() and metrics.n_evaluations.eq(4).all()
    assert metrics.target_fraction.between(0., 1.).all()
    assert metrics.loc[metrics.strategy.str.contains("_matched_"), "affordable_fraction"].isna().all()
    capped = metrics.loc[metrics.strategy.str.contains("_budget_")]
    assert capped.affordable_fraction.eq(1.).all() and capped.target_fraction.equals(capped.joint_fraction)
    for row in metrics.loc[metrics.pollutant == "TP"].itertuples():
        values = changes[row.block, row.strategy]
        assert row.target_fraction == sum(v >= row.target_kg_yr for v in values) / len(values)
        assert row.population_variance == pytest.approx(pvariance(values))
        assert row.mean_avoided_kg_yr == pytest.approx(mean(values))

    pair = estimates.query("pollutant == 'TP' and left == 'uniform_matched_329' and right == 'uniform_matched_590'")
    values = [mean(changes[b, "uniform_matched_329"]) - mean(changes[b, "uniform_matched_590"]) for b in (1, 2)]
    assert pair.mean_avoided_kg_yr.item() == pytest.approx(mean(values))
    assert pair.mcse_kg_yr.item() == pytest.approx(stdev(values) / sqrt(2))
    native = json.loads((budget / case / "report/replication_summary.json").read_bytes())
    reported = json.loads((out / f"{case}.json").read_bytes())
    assert [r for r in reported["estimates"] if "_budget_" in r["left"]] == native["estimates"]
    with pytest.raises(FileExistsError):
        compare_programs(out, budget, extra, cases=(case,))
    (extra / "block_1" / f"{case}_2").rename(extra / "hidden")
    with pytest.raises(FileNotFoundError):
        compare_programs(tmp_path / "missing", budget, extra, cases=(case,))
    assert not (tmp_path / "missing").exists()


def test_paired_execution_and_replay(tmp_path, fields):
    """Reproduce two complete blocks and detect tampering after moving the output.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary study workspace.
    fields : fixture
        Synthetic crop polygons.
    """

    spec = Design(inventories=2, landscapes=2, parameters=2, replicates=2, payment_schedule="county_hu",
                  nutrient_scenario=369, public_budget_usd=142.37, area_limit_acres=3)
    assert block_design(spec, 1) == spec
    assert set(spec.landscape_seeds).isdisjoint(block_design(spec, 2).landscape_seeds)
    build_decision_fixture(tmp_path / "decisions", spec, blocks=2)
    out = (tmp_path / "decisions").rename(tmp_path / "moved")
    verify(out)
    with pytest.raises(FileExistsError):
        build_decision_fixture(out)
    scores, pairs, variance, records = [pd.read_csv(out / f"{name}.csv") for name in
                                       ("scores", "pairs", "variance", "evaluations")]
    assert len(scores) == len(pairs) == 72 and scores.n.eq(32).all()
    assert len(records) == 72 * 32 and records.inventory_sha256.notna().all()
    assert pairs.mcse_kg_yr.notna().all() and len(variance) == 72 * 2 * 8
    assert not (out / "enrollment.csv").exists()
    summary = tmp_path / "compact"
    reanalyze(out, summary)
    verify(summary)
    for review in (out, summary):
        meta = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
        assert meta["pricing"]["rates"]["590"]["public_usd_ac"] == 39.76
        assert meta["pricing"]["sha256"] == meta["inputs"]["practices/cost_inputs.csv"]
        assert meta["design"]["public_budget_usd"] == 142.37
        assert meta["design"]["payment_schedule"] == "county_hu" and meta["design"]["nutrient_scenario"] == 369
    assert not (summary / "block_1").exists()
    with pytest.raises(ValueError, match="complete decision review"):
        compare_saved(tmp_path / "invalid", source=summary, plans_only=True)
    for name in ("evaluations", "precision", "block_pairs", "response_pairs"):
        assert (out / f"{name}.csv").read_bytes() == (summary / f"{name}.csv").read_bytes()
    (summary / "precision.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="precision.csv"):
        verify(summary)
    with pytest.raises(FileExistsError):
        reanalyze(out, summary)
    for b in (1, 2):
        folder = out / f"block_{b}"
        assert pd.read_csv(folder / "plans.csv.gz").block.eq(b).all()
        assert pd.read_csv(folder / "orders.csv.gz").block.eq(b).all()
        settings = json.loads((folder / "design.json").read_text(encoding="utf-8"))
        assert settings["pricing"] == meta["pricing"]
        assert settings["public_limit_usd"] == 142.37
        assert settings["design"]["seed"] == block_design(spec, b).seed
        assert len(settings["strategies"]) == 6
        inputs = folder / "inputs"
        models = [yaml.safe_load((inputs / f"formulation_{case}.yaml").read_text(encoding="utf-8")) for case in CASES]
        ref, paths, grouped, partial = models
        assert paths == dict(ref, pathway_uncertainty=paths["pathway_uncertainty"])
        assert grouped == dict(paths, parcels="parcels_neighborhood.gpkg", load_group_probability=.7)
        assert partial == dict(grouped, bmp_exposure=partial["bmp_exposure"])
        assert partial["bmp_exposure"][0]["efficiency_basis"] == "conditional_on_susceptible_mass"
    # Check the new root and the paired estimate against the merged framework.
    roots = replication_seeds({"evaluation_base_seed": spec.seed}, {},
                              {"count": 8, "redraw_crossed_seed": None}, 2)
    assert settings["design"]["seed"] == roots["evaluation_base_seed"]
    names = ("uniform_budget_329", "uniform_budget_590")
    groups = [{key: load_streaming_summary(out / f"block_{b}/susceptible/runs" / key)[1] for key in names}
              for b in (1, 2)]
    report = summarize_replications(groups, [dict(left=names[0], right=names[1])])
    native, = [row for row in report["estimates"] if row["right"] and row["metric"] == "TP_export"
               and row["quantity"] == "change"]
    pair = pairs.query("case == 'susceptible' and pollutant == 'TP' and limit == 'budget' "
                       "and left_cps == 329 and right_cps == 590")
    assert pair["mean"].item() == pytest.approx(-native["mean"], abs=1e-8)
    assert pair.mcse_kg_yr.item() == pytest.approx(native["mcse"], abs=1e-8)
    run_study(inputs / "study_susceptible.yaml", tmp_path / "again")
    old, new = [load_retained_stream_results(p / "runs/uniform_matched_590")
                for p in (folder / "susceptible", tmp_path / "again")]
    assert list(old.records) == list(new.records)
    damaged = records.copy()
    target = (damaged.case == "susceptible") & (damaged.cps == 340)
    damaged.loc[target, "avoided_kg_yr"] += 1
    with pytest.raises(ValueError, match="unaffected"):
        _check_contrasts(damaged)
    (inputs / "formulation_clustered.yaml").write_bytes(b"changed")
    with pytest.raises(ValueError, match="formulation_clustered"):
        verify(out)
    with pytest.raises(ValueError, match="formulation_clustered"):
        reanalyze(out, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_pilot_reference_full_cohort(tmp_path, fields):
    """Check the single-map fallback and all 24 programs against a retained reference.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Study destination.
    fields : fixture
        Synthetic crop polygons.
    """

    spec = Design(inventories=1, landscapes=1, parameters=1, replicates=1)
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    _prepare(pilot, spec)
    # A historical reference cannot supply one block of a new native ensemble.
    design = pilot / "design.json"
    original = design.read_bytes()
    historical = json.loads(original)
    del historical["selector"]
    design.write_text(json.dumps(historical))
    with pytest.raises(ValueError, match="BMPStrategy pilot"):
        build_decision_fixture(tmp_path / "mixed", spec, blocks=2, all_strategies=True, pilot=pilot)
    design.write_bytes(original)
    run_study(pilot / "inputs/study_stochastic.yaml", pilot / "stochastic")
    out = tmp_path / "comparison"
    build_decision_fixture(out, spec, blocks=1, all_strategies=True, pilot=pilot)
    verify(out)
    assert not (out / "block_1/stochastic").exists()
    budget_check = tmp_path / "check"
    compare_saved(budget_check, source=out, plans_only=True)
    verify_costs(budget_check)
    assert not (budget_check / "reductions.csv").exists()
    assert not list(budget_check.rglob("study_manifest.json"))
    accounts = pd.read_csv(budget_check / "accounting.csv")
    assert len(accounts) == 24 * 6 * 2
    prior = accounts.query("limit == 'prior' and experiment == 'reenroll'")
    assert set(prior.rule) == {"uniform", "area", "drainage"} and set(prior.cps) == {329, 340}
    assert prior.overrun_usd.eq(0).all()
    screen = tmp_path / "screen"
    compare_saved(screen, source=out, plans_only=True, nutrient_prices=True)
    verify_costs(screen)
    accounts = pd.read_csv(screen / "accounting.csv")
    assert len(accounts) == 6 * 6 * 2 and set(accounts.rule) == {"uniform"}
    assert set(accounts.limit) == {"matched", "budget"}
    assert set(pd.read_csv(screen / "crossings.csv").rule) == {"uniform", "area", "drainage"}
    assert not (screen / "tp_contrasts.csv").exists() and not list(screen.rglob("study_manifest.json"))
    assert len(pd.read_csv(out / "scores.csv")) == 24 * 3 * 4
    assert len(pd.read_csv(out / "variance.csv")) == 24 * 3 * 4 * 4
    enrollment = pd.read_csv(out / "enrollment.csv")
    assert len(enrollment) == 30 * 3 * 4 and enrollment.mcse_kg_yr.isna().all()
    precision = pd.read_csv(out / "precision.csv")
    assert len(precision) == 21 * 3 * 4 and precision.mcse_kg_yr.isna().all()
    assert precision.step_mcse_kg_yr.isna().all() and precision.loo_min_kg_yr.isna().all()
    ref = load_retained_stream_results(pilot / "stochastic/runs/uniform_budget_329")
    row, = ref.records
    values = pd.read_csv(out / "evaluations.csv")
    saved = values.query("case == 'stochastic' and rule == 'uniform' and limit == 'budget' and cps == 329")
    np.testing.assert_allclose(saved.avoided_kg_yr, [-row["values"][p + "_export"]["1"]["change"]
                                                    for p in saved.pollutant])


@pytest.mark.parametrize("options", [{"blocks": 0}, {"blocks": True}])
def test_invalid_counts(tmp_path, options):
    """Fail before creating a review if block counts are invalid.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Parent of the proposed result.
    options : dict
        Invalid execution setting.
    """
    with pytest.raises(ValueError, match="positive"):
        build_decision_fixture(tmp_path / "out", **options)
    assert not (tmp_path / "out").exists()


def test_paired_cost_experiments(tmp_path, fields):
    """Compare a binding budget, empty plans and fixed acreage on real annual model runs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated review directories.
    fields : fixture
        Three one-hectare candidate units.
    """

    spec = Design(inventories=1, landscapes=1, parameters=1, replicates=1, payment_schedule="statewide_standard",
                  public_budget_usd=130., area_limit_acres=3.)
    saved = tmp_path / "saved"
    build_decision_fixture(saved, spec, blocks=1)
    output = tmp_path / "costs"
    compare_saved(output, source=saved)
    verify(saved)
    verify_costs(output)
    ledger = pd.read_csv(output / "accounting.csv", dtype={"ordered_pids": str})
    assert len(ledger) == 6 * 2 * 6 and ledger.net_farm_usd.isna().all()
    fixed = ledger.query("experiment == 'same_treatment'")
    assert fixed.inventory_sha256.eq(fixed.original_inventory_sha256).all()
    assert fixed.evaluation_source.eq("source").all() and not fixed.changed_treatment.any()
    matched = ledger[ledger.limit == "matched"]
    assert matched["count"].eq(1).all() and matched.budget_usd.isna().all()
    assert not matched.changed_treatment.any() and matched.overrun_usd.isna().all()
    rebuilt = ledger.query("experiment == 'reenroll' and limit == 'budget'")
    assert rebuilt.overrun_usd.eq(0).all()
    assert np.allclose(rebuilt.public_usd + rebuilt.unspent_usd, rebuilt.budget_usd)
    county = rebuilt[rebuilt.price_case == "county_standard"].set_index("cps")
    replay = fixed.query("price_case == 'county_standard' and limit == 'budget'").set_index("cps")
    assert replay.at[329, "booked_usd"] == 128.31 and replay.at[329, "overrun_usd"] == 4.55
    assert county.at[329, "count"] == 2 and county.at[329, "public_usd"] == 89.70
    assert county.at[329, "ordered_pids"].split() == replay.at[329, "ordered_pids"].split()[:2]
    assert county.at[329, "evaluation_source"] == "county_standard"
    assert county.at[340, "count"] == 0 and county.at[340, "unspent_usd"] == 130.
    assert rebuilt.query("price_case == 'coverage_target'").budget_usd.eq(92274).all()
    stress = rebuilt[rebuilt.price_case == "gross_stress"].set_index("cps")
    for column in ("inventory_sha256", "public_usd", "evaluation_source", "evaluated_inventory_sha256"):
        assert county[column].equals(stress[column])
    assert stress.at[329, "gross_usd"] > county.at[329, "gross_usd"]
    nutrient = fixed.query("price_case == 'nutrient_369' and limit == 'budget'").set_index("cps")
    assert replay.gross_usd.equals(nutrient.gross_usd)
    assert nutrient.at[590, "public_usd"] > replay.at[590, "public_usd"]
    assert nutrient.at[590, "benchmark_residual_usd"] < 0
    reductions = pd.read_csv(output / "reductions.csv")
    assert len(reductions) == len(ledger) * 4 * 3
    unchanged = reductions.query("experiment == 'same_treatment' or limit == 'matched'")
    assert unchanged.change_from_source_kg_yr.eq(0).all()
    changed = reductions.query("experiment == 'reenroll' and limit == 'budget' and cps == 329")
    delta = changed.pivot(index=["case", "pollutant"], columns="price_case", values="change_from_source_kg_yr")
    assert delta.county_standard.ne(0).any() and delta.county_standard.equals(delta.gross_stress)
    assert reductions.query("price_case == 'gross_stress'").change_from_county_kg_yr.eq(0).all()
    assert not ledger.query("price_case == 'gross_stress'").changed_from_county.any()
    assert not ledger.query("price_case == 'nutrient_369' and cps != 590").changed_from_county.any()
    annual = pd.read_csv(output / "annual.csv.gz", dtype=dict.fromkeys(SEEDS, str))
    source = annual.loc[annual.evaluation_source == "source"]
    with pytest.raises(ValueError, match="Unpaired"):
        check_paired_outcomes(source, source.assign(response_seed="0"))
    with pytest.raises(ValueError, match="Incomplete annual"):
        check_paired_outcomes(source, source.iloc[1:])
    with pytest.raises(ValueError, match="Identical treatments"):
        check_paired_outcomes(source, source.assign(avoided_kg_yr=source.avoided_kg_yr + 1))
    with pytest.raises(ValueError, match="outside"):
        compare_saved(saved / "overwrite", source=saved)
    with pytest.raises(FileExistsError):
        compare_saved(output, source=saved)
    (output / "accounting.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="accounting.csv"):
        verify_costs(output)


def _tables(folder, blocks, *, precision=False):
    """Shift the leading practice, include a tie and hold physical plans fixed.

    Parameters
    ----------
    folder : pathlib.Path
        Directory for paired result tables.
    blocks : int
        Number of independent simulation repeats.
    precision : bool
        Include a second block with distinct paired changes when possible.
    """
    rows = []
    for b, i, case, limit, pol, cps in product(range(1, blocks + 1), (1, 2), CASES,
                                              ("matched", "budget"), ("TN", "TP", "TSS"), (329, 340, 590)):
        mass = {329: 80., 340: 100., 590: 130. if i == 1 else 50.}[cps]
        if case != "stochastic" and cps == 590:
            mass = 110. if i == 1 else 120.
        if limit == "budget" and pol == "TP" and cps == 340:
            mass = 130. if i == 1 else 50.
        if precision and b == 2 and pol == "TP" and cps == 590:
            mass -= 40. if case == "stochastic" else 60.
        scale = {"TN": 50, "TP": 1, "TSS": 1200}[pol]
        rows.append(dict(case=case, rule="uniform", limit=limit, pollutant=pol, cps=cps,
                         block=b, inventory=i, landscape_id=1, response_id=1, replicate_id=1,
                         landscape_seed=b, response_seed=b + 10, evaluation_seed=10 * b + i,
                         parameter_set_id=1, bmp_fail_rate=.15, inventory_sha256=f"{i}-{cps}",
                         public_usd=87850.50, crop_ha=2054., baseline_kg_yr=200 * scale,
                         scenario_kg_yr=(200 - mass) * scale, avoided_kg_yr=mass * scale))
    data = pd.DataFrame(rows)
    scores, pairs = stability(data)
    if precision:
        write_precision(folder, data, pairs)
    scores.to_csv(folder / "scores.csv", index=False)
    pairs.to_csv(folder / "pairs.csv", index=False)


@pytest.mark.parametrize("blocks", [1, 2])
def test_decision_tables(tmp_path, blocks):
    """Confirm two-sided contrasts, distinct loss measures and precision labels.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New review directory.
    blocks : int
        Number of independent simulation repeats.
    """
    _tables(tmp_path, blocks)
    check_tables(tmp_path)
    scores, pairs = (pd.read_csv(tmp_path / f"{name}.csv") for name in ("scores", "pairs"))
    leaders = scores[scores.choice]
    assert set(leaders.cps) == {340, 590}
    assert len(leaders.query("case == 'stochastic' and limit == 'budget' and pollutant == 'TP'")) == 2
    assert {0.5, 1.0}.issubset(set(leaders.best))
    contrast = pairs.query("pollutant == 'TN' and left_cps == 340 and right_cps == 590")
    assert set(contrast["mean"]) == {500., -750.} and contrast.win.eq(.5).any()
    loss = leaders.query("case == 'susceptible' and pollutant == 'TN'")
    assert loss.regret_kg_yr.eq(0.).all() and loss.reference_loss_kg_yr.eq(750.).all()
    assert loss["mean"].eq(5750.).all() and loss.change_rate.eq(.5).all()
    assert contrast.mcse_kg_yr.isna().all() == (blocks == 1)


@pytest.mark.parametrize("name", ["scores", "pairs"])
def test_missing_nitrogen_comparison(tmp_path, name):
    """Reject a missing practice or paired contrast.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input tables.
    name : str
        Table to truncate.
    """
    _tables(tmp_path, 1)
    path = tmp_path / f"{name}.csv"
    frame = pd.read_csv(path)
    frame[frame.pollutant != "TN"].to_csv(path, index=False)
    with pytest.raises(ValueError, match="paired"):
        check_tables(tmp_path)


def test_unpaired_contrast(tmp_path):
    """Disallow contrasts from a different set of paired scores.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input tables.
    """
    _tables(tmp_path, 2)
    path = tmp_path / "pairs.csv"
    frame = pd.read_csv(path)
    frame["mean"] += 5
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="disagree"):
        check_tables(tmp_path)


@pytest.mark.parametrize("maps", [1, 2])
def test_variance_shares(tmp_path, maps):
    """Recover shares from variances instead of averaging percentages.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Destination for the test review.
    maps : int
        Number of maps per block.
    """
    _tables(tmp_path, 2)
    rows = []
    keys = ["between_inventories", "within_combination"]
    if maps == 1:
        keys.extend(["between_parameter_sets", "parameter_inventory_interaction"])
    else:
        keys.extend(["between_factor", "between_response", "factor_inventory_interaction", "factor_response_interaction",
                     "response_inventory_interaction", "factor_response_inventory_interaction"])
    for code, pol, block in product((340, 590), ("TN", "TP", "TSS"), (1, 2)):
        sizes = dict.fromkeys(keys, 0.)
        if pol != "TP":
            sizes["between_inventories"] = 1. if block == 1 else 0.
            sizes["within_combination"] = 0. if block == 1 else 4.
        for key, value in sizes.items():
            rows.append(dict(case="clustered", rule="uniform", limit="matched", block=block,
                             pollutant=pol, cps=code, component=key, variance=value, levels=maps,
                             rms_within_factor_inventory_sd=sizes["between_inventories"] ** .5))
    shares = variance_shares(pd.DataFrame(rows), 2)
    assert set(shares.loc[shares.pollutant == "TN", "fraction"]) == {0., .2, .8}
    assert shares.loc[shares.pollutant == "TP", "fraction"].isna().all()
    if maps == 2:
        spread = shares.loc[shares.pollutant != "TP", "rms_within_factor_inventory_sd"]
        assert (spread - .5 ** .5).abs().lt(1e-9).all()
    else:
        assert "rms_within_factor_inventory_sd" not in shares
    with pytest.raises(ValueError, match="variance components"):
        variance_shares(pd.DataFrame(rows[:-1]), 2)


@pytest.mark.parametrize("blocks", [1, 2])
def test_phosphorus_precision(tmp_path, blocks):
    """Distinguish the signed practice gap from successive changes on paired draws.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary result directory.
    blocks : int
        One grid without error estimates and one with an unstable sign.
    """
    _tables(tmp_path, blocks, precision=True)
    check_tables(tmp_path)
    table = pd.read_csv(tmp_path / "precision.csv")
    rows = table.query("pollutant == 'TP' and limit == 'matched' and right_cps == 590").set_index(["case", "left_cps"])
    if blocks == 1:
        assert rows.loc[("stochastic", 329), "mean"] == -10.
        assert rows.loc[("stochastic", 340), "mean"] == 10.
        assert rows.loc[("combined", 329), "step_kg_yr"] == -25.
        assert rows.loc[("combined", 340), "mean"] == -15.
        assert rows.mcse_kg_yr.isna().all()
    else:
        # Block differences of -10 and +30. Adjacent changes are -25 and -5.
        assert rows.loc[("stochastic", 329), ["mean", "mcse_kg_yr"]].tolist() == [10., 20.]
        assert rows.loc[("combined", 329), ["step_kg_yr", "step_mcse_kg_yr"]].tolist() == [-15., 10.]
        assert rows.loc[("stochastic", 340), ["mean", "mcse_kg_yr"]].tolist() == [30., 20.]


def test_invalid_phosphorus_precision(tmp_path):
    """Reject misaligned means, incorrect changes and impossible error estimates.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary result directory.
    """
    _tables(tmp_path, 2, precision=True)
    path = tmp_path / "precision.csv"
    frame = pd.read_csv(path)
    row = frame.query("pollutant == 'TP' and left_cps == 329 and right_cps == 590 "
                      "and case == 'combined' and limit == 'matched'").index.item()
    for column, value in (("previous", "clustered"), ("step_kg_yr", 5.), ("step_mcse_kg_yr", -1.), ("mean", 0.)):
        changed = frame.copy()
        changed.loc[row, column] = value
        changed.to_csv(path, index=False)
        with pytest.raises(ValueError, match="precision"):
            check_tables(tmp_path)
