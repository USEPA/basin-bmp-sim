"""Run the packaged evaluator on a small, movable Fivemile decision study."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
import yaml

from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.config.replications import replication_seeds
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from scripts import east_fork_cost_comparison as costs
from scripts.east_fork_decision_inputs import CASES, block_design
from scripts.east_fork_decisions import _check_contrasts, reanalyze, run, verify
from scripts.east_fork_pilot import _prepare, _run_case
from scripts.east_fork_pilot_plans import Design


@pytest.fixture
def fields(monkeypatch):
    """Use real pilot preparation and enrollment on three synthetic parcels.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Substitute geometry only.
    """
    land = gpd.GeoDataFrame(dict(pid=[10, 11, 12], crop_ha=[1.] * 3, tile_crop_ha=[0., .25, .5]),
                            crs=32617, geometry=[box(x, 4335522, x + 100, 4335622)
                                                 for x in (232085, 232205, 232325)])
    monkeypatch.setattr("scripts.east_fork_pilot.pilot_land", lambda: land)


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
    run(tmp_path / "decisions", spec, blocks=2)
    out = (tmp_path / "decisions").rename(tmp_path / "moved")
    verify(out)
    with pytest.raises(FileExistsError):
        run(out)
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
        report = (review / "index.html").read_text(encoding="utf-8")
        assert "$142.37" in report and "county HU" in report and "369" in report
    assert not (summary / "block_1").exists()
    with pytest.raises(ValueError, match="complete decision review"):
        costs.run(tmp_path / "invalid", source=summary, plans_only=True)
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
        run(tmp_path / "mixed", spec, blocks=2, all_strategies=True, pilot=pilot)
    design.write_bytes(original)
    _run_case(pilot, "stochastic")
    out = tmp_path / "comparison"
    run(out, spec, blocks=1, all_strategies=True, pilot=pilot)
    verify(out)
    assert not (out / "block_1/stochastic").exists()
    budget_check = tmp_path / "check"
    costs.run(budget_check, source=out, plans_only=True)
    costs.verify(budget_check)
    assert not (budget_check / "reductions.csv").exists()
    assert not list(budget_check.rglob("study_manifest.json"))
    accounts = pd.read_csv(budget_check / "accounting.csv")
    assert len(accounts) == 24 * 6 * 2
    prior = accounts.query("limit == 'prior' and experiment == 'reenroll'")
    assert set(prior.rule) == {"uniform", "area", "drainage"} and set(prior.cps) == {329, 340}
    assert prior.overrun_usd.eq(0).all()
    screen = tmp_path / "screen"
    costs.run(screen, source=out, plans_only=True, nutrient_prices=True)
    costs.verify(screen)
    accounts = pd.read_csv(screen / "accounting.csv")
    assert len(accounts) == 6 * 6 * 2 and set(accounts.rule) == {"uniform"}
    assert set(accounts.limit) == {"matched", "budget"}
    assert set(pd.read_csv(screen / "crossings.csv").rule) == {"uniform", "area", "drainage"}
    assert not (screen / "tp_contrasts.csv").exists() and not list(screen.rglob("study_manifest.json"))
    assert len(pd.read_csv(out / "scores.csv")) == 24 * 3 * 4
    assert len(pd.read_csv(out / "variance.csv")) == 24 * 3 * 4 * 4
    enrollment = pd.read_csv(out / "enrollment.csv")
    assert len(enrollment) == 30 * 3 * 4 and enrollment.mcse_kg_yr.isna().all()
    assert "enrollment.csv" in (out / "index.html").read_text(encoding="utf-8")
    precision = pd.read_csv(out / "precision.csv")
    assert len(precision) == 21 * 3 * 4 and precision.mcse_kg_yr.isna().all()
    assert precision.step_mcse_kg_yr.isna().all() and precision.loo_min_kg_yr.isna().all()
    ref = load_retained_stream_results(pilot / "stochastic/runs/uniform_budget_329")
    row, = ref.records
    values = pd.read_csv(out / "evaluations.csv")
    saved = values.query("case == 'stochastic' and rule == 'uniform' and limit == 'budget' and cps == 329")
    np.testing.assert_allclose(saved.avoided_kg_yr, [-row["values"][p + "_export"]["1"]["change"]
                                                    for p in saved.pollutant])


@pytest.mark.parametrize("options", [{"blocks": 0}, {"study_workers": -1}])
def test_invalid_counts(tmp_path, options):
    """Fail before creating a review if execution settings are invalid.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Parent of the proposed result.
    options : dict
        Invalid execution setting.
    """
    with pytest.raises(ValueError, match="positive"):
        run(tmp_path / "out", **options)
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
    run(saved, spec, blocks=1)
    output = tmp_path / "costs"
    costs.run(output, source=saved)
    verify(saved)
    costs.verify(output)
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
    annual = pd.read_csv(output / "annual.csv.gz", dtype=dict.fromkeys(costs.SEEDS, str))
    source = annual.loc[annual.evaluation_source == "source"]
    with pytest.raises(ValueError, match="Unpaired"):
        costs._paired(source, source.assign(response_seed="0"))
    with pytest.raises(ValueError, match="Incomplete annual"):
        costs._paired(source, source.iloc[1:])
    with pytest.raises(ValueError, match="Identical treatments"):
        costs._paired(source, source.assign(avoided_kg_yr=source.avoided_kg_yr + 1))
    with pytest.raises(ValueError, match="outside"):
        costs.run(saved / "overwrite", source=saved)
    with pytest.raises(FileExistsError):
        costs.run(output, source=saved)
    (output / "accounting.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="accounting.csv"):
        costs.verify(output)
