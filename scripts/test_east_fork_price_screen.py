"""Check Fivemile's analytical price grid independently of the annual runs."""

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_decision_inputs import saved_block_design
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_pilot_land import pilot_land
from scripts.east_fork_pilot_plans import RULES, Design, candidate_table, plans
from scripts.east_fork_price_screen import crossings, screen_block


def test_archived_crossings():
    """Regenerate the eight archived cohorts from packaged fields and the original seed."""
    design = Design(inventories=2, landscapes=2, seed=12701, payment_schedule="statewide_standard")
    land = pilot_land()
    fields, cap = candidate_table(land)
    blocks = []
    for block in range(1, 9):
        spec = saved_block_design(design, block, {})
        _, orders, _ = plans(spec, 1, fields, cap)
        blocks.append(screen_block(land, orders.assign(block=block), block, design.public_budget_usd))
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
