"""Check precision in the East Fork example."""

from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd
import pytest

from examples.east_fork.tests.fixtures import _trials
from examples.east_fork.tools.cost_metrics import _group, estimate
from examples.east_fork.tools.decisions import (
    enrollment_comparisons,
    precision,
    stability,
    write_precision,
)
from examples.east_fork.tools.rates import (
    DEFAULT_SCHEDULE,
    program_cases,
)
from examples.east_fork.tools.records import CELL


def test_adjacent_changes():
    """Calculate changes before computing uncertainty and align any row order."""
    data = _trials()
    summary, blocks, profiles = precision(data.sample(frac=1, random_state=50))
    selected = "pollutant == 'TP' and limit == 'matched' and left_cps == 329 and right_cps == 340"
    s = summary.query(selected).set_index("case")
    # Original differences [4, 4, 0, -1] become [-4, 0, -2, 2].
    # The two paired changes in block means are therefore -6 and +0.5.
    assert pd.isna(s.at["stochastic", "step_kg_yr"])
    assert pd.isna(s.at["stochastic", "step_reversal_rate"])
    assert s.at["combined", "step_kg_yr"] == pytest.approx(-2.75)
    assert s.at["combined", "step_mcse_kg_yr"] == pytest.approx(3.25)
    assert s.at["combined", "mcse_kg_yr"] == pytest.approx(1.)
    assert s.at["combined", "step_reversal_rate"] == .5
    for case in ("clustered", "susceptible"):
        assert s.at[case, "step_reversals"] == 0 and s.at[case, "step_mcse_kg_yr"] == 0.
    b = blocks.query(selected + " and case == 'combined'").sort_values("block")
    np.testing.assert_allclose(b["mean"], [-2., 0.])
    np.testing.assert_allclose(b.without_kg_yr, [0., -2.])
    assert s.at["combined", "loo_min_kg_yr"] == -2.
    assert s.at["combined", "loo_max_kg_yr"] == 0.
    assert set(profiles.response_seed) == {str(2**63 + 1), str(2**63 + 2)}


def test_response_influence():
    """Only whole blocks estimate error even when response profiles differ."""
    data = _trials().query("block == 1")
    extra = data.assign(response_id=2, response_seed="52", parameter_set_id=2,
                        evaluation_seed=data.evaluation_seed - 42)
    extra["avoided_kg_yr"] += 10 * (extra.cps == 329)
    extra["scenario_kg_yr"] = extra.baseline_kg_yr - extra.avoided_kg_yr
    summary, blocks, profiles = precision(pd.concat([data, extra], ignore_index=True))
    assert summary.response_profiles.eq(2).all() and summary.n.eq(4).all()
    assert summary[["mcse_kg_yr", "step_mcse_kg_yr", "loo_min_kg_yr", "loo_max_kg_yr"]].isna().all().all()
    assert blocks.without_kg_yr.isna().all()
    p = profiles.query("case == 'stochastic' and pollutant == 'TP' and limit == 'matched' "
                       "and left_cps == 329 and right_cps == 340").sort_values("response_id")
    np.testing.assert_allclose(p["mean"], [4., 14.])
    np.testing.assert_allclose(p.without_kg_yr, [14., 4.])


def test_reconcile(tmp_path):
    """Reject missing pairings and differences inconsistent with the parent report.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Output directory that should remain empty.
    """
    data = _trials()
    with pytest.raises(ValueError, match="balanced"):
        precision(data.iloc[1:])
    _, pairs = stability(data)
    pairs.at[0, "mcse_kg_yr"] += 1.
    with pytest.raises(ValueError, match="disagree"):
        write_precision(tmp_path, data, pairs)
    assert not list(tmp_path.iterdir())


def test_score_loss_and_precision():
    """Separate the expected penalty of a fixed choice from per-draw regret."""
    data = _trials()
    scores, pairs = stability(data.sample(frac=1., random_state=40))
    assert len(scores) == len(pairs) == 4 * 6 * 3
    subset = "case == 'combined' and pollutant == 'TN' and limit == 'budget'"
    s = scores.query(subset).set_index("cps")
    assert s.n.eq(4).all() and s.blocks.eq(2).all()
    assert s.index[s.choice].tolist() == [340]
    assert s.index[s.reference_choice].tolist() == [329]
    # Unique leaders change twice. A tie on either side never counts.
    assert s.change_rate.eq(.5).all() and s.reference_loss_kg_yr.eq(1.).all()
    assert s.at[329, "best"] == .25 and s.at[340, "best"] == .5
    assert s.at[329, "tied_best"] == s.at[340, "tied_best"] == .25
    assert s.at[590, "increase"] == 1. and s.at[590, "tied_best"] == 0.
    assert s.at[329, "attainment"] == .5 and s.at[329, "public_usd"] == 1500.
    assert s.at[340, "crop_ha"] == 340. and s.at[329, "crop_ha"] == 329.
    np.testing.assert_allclose(s.loc[329, ["mcse_kg_yr", "best_mcse", "attainment_mcse", "regret_mcse_kg_yr"]]
                               .to_numpy(dtype=float), [2., .25, .5, .5])
    assert s.at[329, "regret_kg_yr"] == 1.5 and s.at[329, "p95_regret_kg_yr"] == pytest.approx(3.7)
    p = pairs.query(subset).set_index(["left_cps", "right_cps"])
    row = p.loc[329, 340]
    np.testing.assert_allclose([row["mean"], row.p05, row.p50, row.p95], [-1., -3.7, -1., 1.7])
    assert row.win == row.tie == .25 and row.strict_reversals == 2
    # Paired differences are [-4, 0, -2, 2]. Independent block means are [-2, 0].
    assert row.precision_available and not row.stable_sign and row.mcse_kg_yr == pytest.approx(1.)
    assert row.reversal_rate == .5 and row.reversal_mcse == 0.
    assert p.at[(329, 590), "stable_sign"]
    repeated = pd.concat([data, data.assign(replicate_id=2, evaluation_seed=data.evaluation_seed - 10)])
    _, duplicates = stability(repeated)
    np.testing.assert_allclose(pairs.mcse_kg_yr, duplicates.mcse_kg_yr)


def test_prior_tied_reference_and_single_block():
    """Leave the estimate of precision and tied reference choice unresolved."""
    data = _trials(full=True).query("block == 1").copy()
    equal = (data.case == "stochastic") & (data.cps == 340)
    data.loc[equal, "avoided_kg_yr"] = 2000. - 5e-10
    data["scenario_kg_yr"] = data.baseline_kg_yr - data.avoided_kg_yr
    scores, pairs = stability(data)
    assert len(scores) == 4 * 24 * 3 and len(pairs) == 4 * 21 * 3
    assert not pairs.precision_available.any() and pairs.mcse_kg_yr.isna().all() and pairs.stable_sign.isna().all()
    assert scores.reference_loss_kg_yr.isna().all()
    assert scores[["mcse_kg_yr", "attainment_mcse", "best_mcse", "regret_mcse_kg_yr"]].isna().all().all()
    assert pairs.reversal_mcse.isna().all()
    assert scores.change_rate.eq(0.).all() and pairs.strict_reversals.eq(0).all()
    prior = scores[(scores.limit == "prior") & (scores.case == "stochastic")]
    assert set(prior.cps) == {329, 340} and prior.tied_best.eq(1.).all() and prior.choice.all()


@pytest.mark.parametrize("column", ["landscape_seed", "response_seed", "evaluation_seed", "bmp_fail_rate",
                                    "crop_ha", "public_usd", "inventory_sha256", "baseline_kg_yr",
                                    "parameter_set_id", "avoided_kg_yr"])
def test_misaligned_draw(column):
    """Reject one mismatched result irrespective of row order.

    Parameters
    ----------
    column : str
        Coordinate or physical input to change.
    """
    data = _trials()
    data.at[0, column] = data.at[len(data) - 1, column] if column != "parameter_set_id" else 2
    with pytest.raises(ValueError):
        stability(data)


def test_incomplete_and_reused_blocks():
    """Require balanced, complete cells and distinguish adjacent 64-bit seeds."""
    data = _trials()
    for bad in (data.iloc[:-1], data.query("cps != 590"), data.query("case != 'combined'"),
                pd.concat([data.iloc[1:], data.iloc[[1]]]), data.assign(landscape_seed=str(2**64 - 1)),
                data.assign(evaluation_seed=data.evaluation_seed.astype(float))):
        with pytest.raises(ValueError):
            stability(bad)


def test_enrollment_and_prior_use():
    """Use paired rule differences and isolate prior use from the matched-area case."""
    data = _trials(full=True)
    shifts = np.where(data.case == "stochastic", 5., 2. * data.block - 4.)
    data["avoided_kg_yr"] += 2. * (data.rule != "uniform") + shifts * (data.rule == "drainage")
    data["avoided_kg_yr"] -= 7. * (data.limit == "prior")
    data["scenario_kg_yr"] = data.baseline_kg_yr - data.avoided_kg_yr
    pairs = enrollment_comparisons(data.sample(frac=1., random_state=10))
    assert len(pairs) == 4 * 3 * 30
    prior = pairs.query("comparison == 'prior_use'")
    assert len(prior) == 4 * 3 * 6 and set(prior.cps) == {329, 340}
    assert prior.left_rule.eq(prior.right_rule).all()
    assert prior.left_limit.eq("prior").all() and prior.right_limit.eq("budget").all()
    assert prior["mean"].eq(-7.).all() and prior.stable_sign.all()
    enrollment = pairs.query("comparison == 'enrollment' and case == 'combined'")
    assert enrollment.left_limit.eq(enrollment.right_limit).all()
    contrast = enrollment.query("left_rule == 'drainage' and right_rule == 'area'")
    assert len(contrast) == 3 * 8
    assert contrast["mean"].eq(-1.).all()
    np.testing.assert_allclose(contrast.mcse_kg_yr, 1.)
    np.testing.assert_allclose(contrast.reversal_mcse, .5)
    assert contrast.strict_reversals.eq(2).all() and contrast.reversal_rate.eq(.5).all()
    small = enrollment_comparisons(_trials())
    assert small.empty and small.columns.equals(pairs.columns)


def test_block_influence():
    """Use sample variance and recompute signed gaps for each single omission."""
    pair = pd.Series([4., 6.])
    row = estimate(pair, 1.)
    assert row["mean_kg_yr"] == 5 and row["direction"] == "positive"
    assert (row["loo_min_kg_yr"], row["loo_max_kg_yr"]) == (4., 6.)
    assert estimate(-pair, 1.)["direction"] == "negative"
    assert estimate(pd.Series([1., 3.]), 1.)["direction"] == "unresolved"
    sample = pd.Series([1., 3., 7., 10., -2.])
    row = estimate(sample, sample.sem())
    omitted = [sample.drop(i).mean() for i in sample.index]
    assert (row["loo_min_kg_yr"], row["loo_max_kg_yr"]) == (min(omitted), max(omitted))


def test_insufficient_evidence_and_inconsistent_errors():
    """Withhold unsupported directions and reject inconsistent inputs."""
    one = estimate(pd.Series([4.]), None)
    assert one["mcse_kg_yr"] is None and one["direction"] == "unresolved"
    same = estimate(pd.Series([4., 4.]), 0.)
    assert same["mcse_kg_yr"] == 0. and same["direction"] == "unresolved"
    with pytest.raises(ValueError, match="Framework MCSE"):
        estimate(pd.Series([0., 1.]), .25)
    with pytest.raises(ValueError, match="one finite"):
        estimate(pd.Series([0., 1.], index=[1, 1]), .5)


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
    pairs, ranks = _group(grid, {}, schedules)
    table = pd.DataFrame(pairs).query("left_cps == 590 and right_cps == 329").set_index("price_case")
    county = table.loc[DEFAULT_SCHEDULE]
    assert county.mean_kg_yr == 15 and county.mcse_kg_yr == 5
    other = table.loc["price_2864"]
    assert other.mean_kg_yr == 12 and other.change_mean_kg_yr == -3
    assert other.mcse_kg_yr == 4 and other.change_mcse_kg_yr == 1 and other.change_direction == "negative"
    rank = pd.DataFrame(ranks).query("price_case == 'county_standard' and cps == 590").iloc[0]
    assert rank.highest_mean and rank.unique_best_share == .75 and rank.tied_best_share == .25
    assert rank.best_share_mcse == .25 and not rank.leads_all_pairs
    more = pd.concat([grid, grid.rename(index={1: 2}, level="replicate_id")])
    repeated = pd.DataFrame(_group(more, {}, schedules)[0])
    pd.testing.assert_frame_equal(repeated.drop(columns="draws"), pd.DataFrame(pairs).drop(columns="draws"))
    with pytest.raises(ValueError, match="Incomplete"):
        _group(grid.drop(columns=[("price_2864", 590)]), {}, schedules)
    single = _group(grid.loc[[1]], {}, schedules)
    assert all(r["mcse_kg_yr"] is None for r in single[0])
    assert all(pd.isna(r["best_share_mcse"]) and not r["leads_all_pairs"] for r in single[1])
