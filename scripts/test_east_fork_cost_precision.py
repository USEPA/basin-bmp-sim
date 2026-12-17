"""Check paired nutrient price effects, independent-block precision and workload estimates."""

from itertools import product
import json
from math import ceil

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_cost_precision import _settings, run, verify, workload
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_program_precision import _group, estimate
from scripts.east_fork_programs import program_cases
from scripts.east_fork_stability import CELL
from scripts.test_east_fork_precision_inputs import _export


def test_pilot_size_and_influence():
    """Use sample variance and recompute precision for each single omission."""
    pair = pd.Series([4., 6.])
    row, omitted = estimate(pair, 1., .5)
    assert row["mean_kg_yr"] == 5 and row["direction"] == "positive"
    assert row["precision_status"] == "above_target" and row["fresh_blocks"] == 8
    assert row["loo_min_fresh_blocks"] is None and omitted.tolist() == [6., 4.]
    row, _ = estimate(-pair, 1., 1.)
    assert row["direction"] == "negative" and row["fresh_blocks"] == 2 and row["precision_status"] == "met"
    assert estimate(pair, 1., None)[0]["precision_status"] == "no_target"
    assert estimate(pd.Series([1., 3.]), 1., 1.)[0]["direction"] == "unresolved"
    sample = pd.Series([1., 3., 7., 10., -2.])
    row, omitted = estimate(sample, sample.sem(), 1.1)
    reduced = [sample.drop(i) for i in sample.index]
    np.testing.assert_allclose(omitted, [v.mean() for v in reduced])
    sizes = [ceil(v.var() / 1.1**2) for v in reduced]
    assert (row["loo_min_fresh_blocks"], row["loo_max_fresh_blocks"]) == (min(sizes), max(sizes))
    assert row["fresh_blocks"] == ceil(sample.var() / 1.1**2)


def test_insufficient_evidence_and_invalid_goals():
    """Withhold unsupported projections and reject inconsistent inputs."""
    one, _ = estimate(pd.Series([4.]), None, 10)
    assert one["mcse_kg_yr"] is None and one["precision_status"] == "insufficient_blocks"
    same, _ = estimate(pd.Series([4., 4.]), 0., 10)
    assert same["precision_status"] == "no_observed_spread"
    for row in (one, same):
        assert row["fresh_blocks"] is None and row["direction"] == "unresolved"
    with pytest.raises(ValueError, match="Framework MCSE"):
        estimate(pd.Series([0., 1.]), .25, 1)
    with pytest.raises(ValueError, match="one finite"):
        estimate(pd.Series([0., 1.], index=[1, 1]), .5, 1)
    for targets, limit in [({"TP": x}, None) for x in (0, -1, np.nan, np.inf, True)] + [
            ({"bad": 5}, None), ({}, 100), ({"TSS": 2}, -1), ({"TN": 1}, 1.5)]:
        with pytest.raises(ValueError):
            _settings(targets, limit)


def test_matched_price_change_and_repeated_draws():
    """Paired changes have their own uncertainty, even when prices share inputs."""
    schedules = program_cases(87990.)
    index = pd.MultiIndex.from_tuples(product([1, 2], [1, 2], [1], [1], [1]), names=CELL)
    cols = {}
    for name in schedules:
        cols[name, 329] = [1., 1., 1., 1.]
        cols[name, 340] = [11., 2., 2., 2.]
        cols[name, 590] = [11., 11., 21., 21.] if name == DEFAULT_SCHEDULE else [9., 9., 17., 17.]
    grid = pd.DataFrame(cols, index=index)
    pairs, blocks, ranks = _group(grid, {}, schedules, 2.)
    table = pd.DataFrame(pairs).query("left_cps == 590 and right_cps == 329").set_index("price_case")
    county = table.loc[DEFAULT_SCHEDULE]
    assert county.mean_kg_yr == 15 and county.mcse_kg_yr == 5 and county.fresh_blocks == 13
    other = table.loc["price_2864"]
    assert other.mean_kg_yr == 12 and other.change_mean_kg_yr == -3
    assert other.mcse_kg_yr == 4 and other.change_mcse_kg_yr == 1 and other.change_direction == "negative"
    assert len(blocks) == 18
    rank = pd.DataFrame(ranks).query("price_case == 'county_standard' and cps == 590").iloc[0]
    assert rank.highest_mean and rank.unique_best_share == .75 and rank.tied_best_share == .25
    assert rank.best_share_mcse == .25 and not rank.leads_all_pairs
    more = pd.concat([grid, grid.rename(index={1: 2}, level="replicate_id")])
    repeated = pd.DataFrame(_group(more, {}, schedules, 2.)[0])
    pd.testing.assert_frame_equal(repeated.drop(columns="draws"), pd.DataFrame(pairs).drop(columns="draws"))
    with pytest.raises(ValueError, match="Incomplete"):
        _group(grid.drop(columns=[("price_2864", 590)]), {}, schedules, 2.)
    single = _group(grid.loc[[1]], {}, schedules, 2.)
    assert all(r["mcse_kg_yr"] is None and r["fresh_blocks"] is None for r in single[0])
    assert all(pd.isna(r["best_share_mcse"]) and not r["leads_all_pairs"] for r in single[2])


def test_shared_workload():
    """Share complete blocks across rules, prices and pollutants without summing sizes."""
    design = dict(inventories=2, landscapes=2, parameters=2, replicates=2)
    rows = pd.DataFrame(dict(case=["susceptible", "susceptible", "combined"], pollutant="TP",
                             rule=["area", "uniform", "uniform"], limit="budget", payment_590_usd_ac=25.22,
                             left_cps=590, right_cps=329, fresh_blocks=pd.array([2, 5, None], dtype="Int64")))
    table, primary, plan = workload(rows, design, program_cases(87990.), 9600)
    assert plan["pair_per_block"] == 32 and plan["county_per_block"] == 1536
    assert plan["full_per_block_upper"] == 1920 and len(primary) == 2
    assert plan["primary_tp"]["fresh_blocks"] == 5 and plan["primary_tp"]["within_limit_at_upper_bound"]
    assert plan["budget_tp_all_scientific_cases"]["fresh_blocks"] is None
    assert table.pair_evaluations.tolist() == [64, 160, None]
    assert pd.isna(table.pair_within_limit.iloc[2])
    table, _, plan = workload(rows, design, program_cases(87990.), 64)
    assert not plan["primary_tp"]["within_limit_at_upper_bound"]
    assert table.pair_within_limit.iloc[0] and not table.pair_within_limit.iloc[1]


def test_saved_precision_review(tmp_path):
    """Exercise the tables entry point, default settings, output checks and seed fidelity.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Scratch area for the synthetic experiment.
    """
    source, output = tmp_path / "tables", tmp_path / "precision"
    source.mkdir()
    _export(source)
    with pytest.raises(ValueError, match="outside"):
        run(source / "nested", source)
    run(output, source)
    verify(output)
    plan = json.loads((output / "plan.json").read_text(encoding="utf-8"))
    assert plan["design"]["seed"] is None and plan["target_mcse_kg_yr"] == {}
    assert plan["retained_annual_evaluations"] == 4 * 24 * 4 and plan["primary_tp"]["fresh_blocks"] is None
    assert len(pd.read_csv(output / "primary_tp.csv")) == 9
    pairs = pd.read_csv(output / "contrasts.csv")
    assert len(pairs) == 756 and pairs.fresh_blocks.isna().all()
    assert set(pairs.loc[pairs.limit == "prior", "left_cps"]) == {340}
    assert len(pd.read_csv(output / "rankings.csv")) == 864
    assert len(pd.read_csv(output / "block_contrasts.csv")) == 2 * 756
    seeds = pd.read_csv(output / "seeds.csv", dtype=str)
    assert set(seeds.evaluation_seed) == {str(2**64 - i) for i in range(1, 5)}
    with pytest.raises(FileExistsError):
        run(output, source)
    (output / "primary_tp.csv").write_text("modified", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        verify(output)
