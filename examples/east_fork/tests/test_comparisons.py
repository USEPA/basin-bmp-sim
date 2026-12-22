"""Check paired comparisons and price sensitivity in the East Fork example."""

from __future__ import annotations

from hashlib import sha256
from math import sqrt

import numpy as np
import pandas as pd
import pytest

from examples.east_fork.tools.comparisons import interval
from examples.east_fork.tools.cost_metrics import crossings, screen_block
from examples.east_fork.tools.land import ACRE_HA, pilot_land
from examples.east_fork.tools.records import ROOT, RULES


def test_shared_parameter_sets_have_five_draws():
    """All 100 inventories depend only on the same five parameter draws."""
    grid = np.broadcast_to(np.array([0, 0, 1, 1, 0])[None, :, None], (100, 5, 2))
    result = interval(grid)
    assert result["status"] == "crossed"
    assert result["estimate"] == .4
    # The bootstrap hit count is Binomial(5, .4) even with 1,000 evaluations.
    assert result["mcse"] == pytest.approx(sqrt(.4 * .6 / 5))
    assert (result["lower_95"], result["upper_95"]) == (0., .8)


def test_fixed_parameter_clusters_keep_conditional_replicates_together():
    """Preserve each inventory's two replicates and condition on one fixed set."""
    grid = np.array([[[0, 1]], [[1, 1]]] * 4)
    result = interval(grid, seed=71)
    assert result["status"] == "fixed_parameter"
    assert result["estimate"] == .75
    # Inventory means are equally split between 0.5 and 1.
    assert result["mcse"] == pytest.approx(.25 / sqrt(8))
    assert interval(np.repeat(grid, 4, axis=2), seed=71) == result
    assert interval(grid, seed=71) == result


def test_paired_interaction_and_small_grid():
    """A pure signed interaction has zero row and column effects."""
    a = np.eye(2, dtype=int)[:, :, None]
    b = 1 - a
    # Two independent draws per axis. The mean is +1 or -1 only if
    # both axes repeat one index, with probability 1/2 × 1/2.
    result = interval(a - b)
    assert result == dict(estimate=0., mcse=.5, lower_95=None,
                          upper_95=None, status="few_levels")
    assert interval(a - a)["status"] == "constant_cells"


def test_crossed_contrast_matches_exhaustive_resampling():
    """Check a nonsymmetric signed contrast against all 108 row/column draws."""
    from itertools import product

    grid = np.array([[[1, 1], [0, 0], [-1, 0]],
                     [[1, 0], [1, 1], [0, 0]]])
    means = [grid[list(rows)][:, list(cols)].mean()
             for rows in product(range(2), repeat=2)
             for cols in product(range(3), repeat=3)]
    result = interval(grid)
    assert len(means) == 108
    assert result["estimate"] == pytest.approx(np.mean(means))
    assert result["mcse"] == pytest.approx(np.std(means))


def test_constant_cells_and_one_inventory_do_not_imply_perfect_precision():
    """Withhold precision when resampling cannot resolve it."""
    for hit in (0, 1):
        result = interval(np.full((100, 5, 2), hit, dtype=bool))
        assert result == dict(estimate=float(hit), mcse=None, lower_95=None,
                              upper_95=None, status="constant_cells")
    assert interval(np.array([[[0, 1]], [[1, 0]]]))["mcse"] is None
    assert interval(np.array([[[1], [0]]]))["status"] == "single_inventory"


@pytest.mark.parametrize("grid", [
    np.zeros((2, 2)), np.empty((2, 2, 0)), np.array([[[np.nan]]]),
    np.array([[[.5]]]), np.array([[[2]]]), np.ma.array([[[1]]], mask=True),
])
def test_reject_incomplete_or_nonindicator_grids(grid):
    """Reject invalid outcomes before resampling.

    Parameters
    ----------
    grid : numpy.ndarray
        Malformed grid of simulation results.
    """
    with pytest.raises(ValueError):
        interval(grid)


@pytest.mark.parametrize("option", [{"seed": -1}, {"draws": 1}, {"draws": 2.5}])
def test_reject_invalid_resampling_options(option):
    """Validate bootstrap options even when the observed sample is constant.

    Parameters
    ----------
    option : dict
        Invalid override of the seed or draw count.
    """
    with pytest.raises(ValueError):
        interval(np.zeros((10, 1, 1)), **option)


def test_fivemile_crossings():
    """Check analytical price crossings on the published Fivemile field orders."""
    source = ROOT / "fivemile/field_orders.csv"
    digest = sha256(source.read_text(encoding="ascii").encode("ascii")).hexdigest()
    assert digest == "de811bdd4203c5c40b4e61b3bc6b13c8a4fc6afea9c0a397d2b1d07d95831103"
    offers = pd.read_csv(source)
    assert list(offers) == ["block", "inventory", "rule", "ordered_pids"]
    assert set(offers.block) == set(range(1, 9)) and set(offers.inventory) == {1, 2}
    land = pilot_land()
    blocks = [screen_block(land, orders, block, 87_990.) for block, orders in offers.groupby("block")]
    screen = pd.concat(blocks, ignore_index=True)
    assert len(screen) == 48 * 793
    assert screen.full_kg_yr.gt(0).all()
    assert screen.loc[screen.price_cents == 2522, "partial_kg_yr"].gt(0).all()
    assert screen.loc[screen.price_cents == 3314, "partial_kg_yr"].lt(0).all()
    means = screen.query("rule == 'uniform'").groupby("price_cents")[["full_kg_yr", "partial_kg_yr"]].mean()
    np.testing.assert_allclose(means.loc[[2522, 2864, 3314]],
                               [[122.78, 41.75], [71.06, -.21], [19.24, -42.25]], atol=.005)
    summary = crossings(screen.sample(frac=1, random_state=31))
    full = summary.query("susceptibility == 'full'")
    assert full.crossed_orders.eq(0).all() and full.first_mean_negative_cents.isna().all()
    partial = summary.query("susceptibility == 'partial'").set_index("rule")
    assert partial.orders.eq(16).all() and partial.crossed_orders.eq(16).all()
    keys = ["first_mean_negative_cents", "min_first_negative_cents", "max_first_negative_cents",
            "favor_590_at_2864"]
    assert partial.loc[list(RULES), keys].values.tolist() == [
        [2864, 2798, 2907, 8], [2856, 2779, 2893, 6], [2859, 2821, 2912, 8]]


def test_stop_at_first_unaffordable_unit():
    """Accept exact budget equality and never jump over a field to reach a smaller one."""
    land = pd.DataFrame(dict(pid=[1, 2, 3], crop_ha=ACRE_HA * np.array([1., 10., .1]),
                             tile_crop_ha=[.1, 0., 0.]))
    order = pd.DataFrame(dict(rule=RULES, block=1, inventory=1, ordered_pids="1 2 3"))
    screen = screen_block(land, order, 1, 25.22)
    assert screen.ha_329.eq(ACRE_HA).all()
    assert screen.loc[screen.price_cents == 2522, "ha_590"].eq(ACRE_HA).all()
    assert screen.loc[screen.price_cents > 2522, "ha_590"].eq(0.).all()
    empty = crossings(screen_block(land, order, 1, .01))
    assert empty.first_mean_negative_cents.isna().all() and empty.favor_590_at_2864.eq(0).all()
    with pytest.raises(ValueError, match="every candidate"):
        screen_block(land, order.assign(ordered_pids="1 2 2"), 1, 25.22)
    with pytest.raises(ValueError, match="offer queue"):
        screen_block(land, order.iloc[1:], 1, 25.22)
    with pytest.raises(ValueError, match="Incomplete"):
        crossings(screen.iloc[1:])


def test_joint_attainment_separates_thresholds_budgets_and_conditional_means():
    """Use the same verified records for the nutrient and sediment endpoints."""
    from types import SimpleNamespace
    from examples.east_fork.tools.comparisons import attainment

    targets = [dict(metric=key, location="all_crops", quantity="change", operator="<=", threshold=threshold)
               for key, threshold in [("TN_export", -2000), ("TP_export", -100)]]
    rows = []
    for rid, cost in ((7, 10), (9, 11)):
        for j, tn in enumerate((2200, 1800), 1):
            values = {pol + "_export": {"all_crops": {"change": -mass}}
                      for pol, mass in [("TN", tn), ("TP", 100), ("TSS", 39000)]}
            rows.append(dict(realization_id=rid, parameter_set_id=2, replicate_id=j,
                             values=values, total_cost_usd=cost))
    study = SimpleNamespace(configuration={"targets": targets}, records=rows,
                            summary={"decisions": {"budget_usd": 10}})
    nutrients, combined = attainment(study, tss=40000)
    assert (nutrients["hits"], nutrients["evaluations"]) == (2, 4)
    assert (nutrients["mean_hits"], nutrients["conditional_means"]) == (2, 2)
    assert nutrients["affordable_hits"] == nutrients["affordable_mean_hits"] == 1
    assert combined["hits"] == combined["mean_hits"] == 0
    assert attainment(study, inventory=9)[0]["affordable_hits"] == 0
    assert attainment(study, inventory=7, tss=39000)[1]["mean_hits"] == 1
    with pytest.raises(ValueError, match="inventory"):
        attainment(study, inventory=1)
    with pytest.raises(ValueError, match="nonnegative"):
        attainment(study, tss=-1)
    rows[0]["total_cost_usd"] = None
    with pytest.raises(ValueError, match="costs"):
        attainment(study)
    study.summary["decisions"] = {}
    assert attainment(study)[0]["affordable_hits"] is None
