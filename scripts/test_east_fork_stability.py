"""Known paired contrasts, top ties and independent block means for the decision study."""

from itertools import product

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_pilot_plans import LIMITS, RULES, TARGETS
from scripts.east_fork_stability import enrollment_comparisons, stability


def _trials(full=False):
    """Cross two independent blocks and two inventory draws with each option.

    Parameters
    ----------
    full : bool
        Include all enrollment rules and the reduced prior-use comparison.

    Returns
    -------
    pandas.DataFrame
        Retained evaluation schema with one landscape and response per block.
    """
    original = [(10, 6), (10, 6), (10, 10), (10, 11)]
    changed = [(6, 10), (8, 8), (10, 12), (12, 10)]
    rules, limits = (RULES, (*LIMITS, "prior")) if full else (["uniform"], LIMITS)
    rows = []
    for case, pol, rule, limit, i in product(CASES, TARGETS, rules, limits, range(4)):
        block, inventory = i // 2 + 1, i % 2 + 1
        a, b = (original if case == "stochastic" else changed)[i]
        values = {329: a + 1990., 340: b + 1990., 590: -1. - i}
        if limit == "prior":
            del values[590]
        total = 3000. + 100. * (case in ("clustered", "susceptible"))
        for cps, value in values.items():
            rows.append(dict(case=case, rule=rule, limit=limit, cps=cps, pollutant=pol, block=block,
                             inventory=inventory, inventory_sha256=f"{i * 1000 + cps:064x}",
                             landscape_id=1, response_id=1, replicate_id=1, parameter_set_id=1,
                             landscape_seed=str(2**64 - block), response_seed=str(2**63 + block),
                             evaluation_seed=2**64 - 1 - i, bmp_fail_rate=.1 * block,
                             crop_ha=100. if limit == "matched" else float(cps), public_usd=1000. * i,
                             baseline_kg_yr=total, scenario_kg_yr=total - value, avoided_kg_yr=value))
    return pd.DataFrame(rows)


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
