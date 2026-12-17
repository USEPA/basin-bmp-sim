"""Check Fivemile cost per kg, paired sampling error and nonpositive effects."""

import pandas as pd
import pytest

from scripts.east_fork_cost_effectiveness import CHOICE, KEY, _block_means, _paired_ratios, _ratios


def _sample():
    """Make two independent blocks with both positive and nonpositive means.

    Returns
    -------
    pandas.DataFrame
        A pair with a shared error term and a practice with no mean benefit.
    """
    rows = []
    # Both positive practices have exactly the same linearized error.
    for code, y, cost in ((329, [1., 3.], [8., 12.]), (590, [2., 6.], [10., 6.]),
                          (340, [-1., 1.], [9., 9.])):
        for i in range(2):
            rows.append(dict(price_case="county_standard", case="susceptible", rule="uniform",
                             limit="budget", pollutant="TP", cps=code, block=i + 1,
                             public_usd=cost[i], gross_usd=cost[i] * 2, avoided_kg_yr=y[i],
                             zero_share=0., adverse_share=float(y[i] < 0)))
    return pd.DataFrame(rows)


def test_paired_cost_ratios():
    """Recover a ratio of means, covariance and cancellation in the paired contrast."""
    rows = _sample()
    summary, terms = _ratios(rows.sample(frac=1, random_state=5))
    lookup = summary.set_index("cps")
    a = lookup.loc[329]
    assert a.public_usd_kg == 5 and a.gross_usd_kg == 10
    assert a.public_mcse_usd_kg == pytest.approx(1.5)
    assert a.ratio_status == "uncertain" and a.forgone_kg_yr == 2.
    assert lookup.at[590, "public_mcse_usd_kg"] == pytest.approx(1.5)
    zero = lookup.loc[340]
    assert zero.ratio_status == "near_zero" and zero.nonpositive_share == .5
    assert pd.isna(zero.public_usd_kg) and pd.isna(zero.gross_mcse_usd_kg)
    labels = summary[CHOICE].iloc[0].to_dict()
    gaps = pd.DataFrame([dict(labels, left_cps=590, right_cps=c) for c in (329, 340)])
    combined = _paired_ratios(gaps, summary, terms).set_index("right_cps")
    assert combined.at[329, "public_gap_usd_kg"] == -3
    assert combined.at[329, "gross_gap_usd_kg"] == -6
    assert combined.at[329, "public_gap_mcse_usd_kg"] == pytest.approx(0.)
    assert pd.isna(combined.at[340, "public_gap_usd_kg"])
    assert pd.isna(combined.at[340, "gross_gap_mcse_usd_kg"])


def test_adverse_and_single_repeat():
    """Never divide by an adverse or negligible mean and withhold single-block MCSE."""
    data = _sample().query("block == 1").copy()
    data.loc[data.cps == 590, "avoided_kg_yr"] = 1e-12
    summary, _ = _ratios(data)
    lookup = summary.set_index("cps")
    assert lookup.at[340, "ratio_status"] == "adverse" and lookup.at[590, "ratio_status"] == "near_zero"
    assert lookup.at[329, "ratio_status"] == "one_block" and lookup.at[329, "public_usd_kg"] == 8.
    assert lookup.loc[[340, 590], ["gross_usd_kg", "public_usd_kg"]].isna().all().all()
    assert summary.public_mcse_usd_kg.isna().all()


def test_inventory_weight_and_regret():
    """Retain adverse outcomes and distinguish a fixed choice from hindsight."""
    accounts, draws = [], []
    for code in (329, 590):
        for inventory in (1, 2):
            key = dict(rule="area", limit="budget", block=1, inventory=inventory, cps=code)
            for mode in ("reenroll", "same_treatment"):
                paid = inventory * (10 if mode == "reenroll" else 12)
                accounts.append(dict(key, experiment=mode, price_case="test", public_usd=paid, gross_usd=24,
                                     acres=5, unspent_usd=24 - paid, overrun_usd=0, benchmark_residual_usd=24 - paid))
            effects = [-1, 0, 4, 5] if code == 329 else [2, 2, 2, 2]
            for replicate in (1, 2):
                draws.append(dict(key, case="combined", pollutant="TP", landscape_id=1, response_id=1,
                                  replicate_id=replicate, public_usd=999,
                                  avoided_kg_yr=effects[2 * inventory + replicate - 3]))
    costs = pd.DataFrame(accounts)
    frame = pd.DataFrame(draws)
    blocks = _block_means(costs, {"test": frame})
    assert len(blocks) == 2 and not blocks.duplicated([*KEY, "block"]).any()
    summary, _ = _ratios(blocks)
    r = summary.set_index("cps").loc[329]
    assert r.mean_public_usd == 15 and r.mean_fixed_public_usd == 18
    assert r.mean_avoided_kg_yr == 2. and r.public_usd_kg == 7.5
    assert r.adverse_share == r.zero_share == .25
    assert r.forgone_kg_yr == 0 and r.mean_regret_kg_yr == 1.25
    more = pd.concat([frame, frame.assign(replicate_id=frame.replicate_id + 2)])
    pd.testing.assert_frame_equal(blocks, _block_means(costs, {"test": more}))
    with pytest.raises(ValueError, match="Missing program cost"):
        _block_means(costs.loc[costs.cps == 590], {"test": frame})
