"""Check residual treatment and conditional performance in the East Fork example."""

import numpy as np
import pytest

from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from scripts.east_fork_balance import LOGGER, SEED
from scripts.east_fork_matched import paired_inventories
from scripts.east_fork_practice_stacks import stacks
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_transport import _prepare


def test_stack_accounting_and_scope():
    """Preserve mass and unique hectares under every permitted ordering."""
    rows = stacks()
    assert set(rows.cps_order) == {"329", "340", "590", "340>590", "590>340"}
    assert (rows.unique_ha == 1).all()
    assert (rows.practice_ha == 1 + rows.cps_order.str.count(">")).all()
    assert (rows.residual_kg_ha_yr >= 0).all()
    np.testing.assert_allclose(rows.first_kg_ha_yr + rows.second_kg_ha_yr, rows.avoided_kg_ha_yr)
    np.testing.assert_allclose(rows.residual_kg_ha_yr + rows.avoided_kg_ha_yr, rows.baseline_kg_ha_yr)
    pair = rows[rows.practice_ha == 2].pivot(
        index=["pollutant", "failure_probability", "retained_fraction", "within_field"],
        columns="cps_order", values="avoided_kg_ha_yr")
    np.testing.assert_allclose(pair["340>590"], pair["590>340"])


def test_stack_matches_two_real_placements():
    """Replay two practices on a single matched host and check both marginal benefits."""
    config, data = _prepare(STAT)
    _, cover, nutrients = paired_inventories(1)
    first = cover["placements"][0]
    second = dict(nutrients["placements"][0], placement_id=2)
    assert first["pid"] == second["pid"]
    area = first["design"]["cost_quantity_ha"]
    inventory = dict(cover, placements=[first, second], bmp_count=2,
                     total_cost_usd=round(first["cost_usd"] + second["cost_usd"], 2))
    values, impacts = evaluate_annual_inventory(
        config, data, inventory, np.random.default_rng(SEED), LOGGER, attributed_impacts=True)
    rows = stacks()
    pair = rows[(rows.cps_order == "340>590") & (rows.failure_probability == 0)].set_index("pollutant")
    for pol in data.pollutants:
        key = pol + "_export"
        totals = values[key]["1"]
        assert totals["baseline"] - totals["scenario"] == pytest.approx(area * pair.at[pol, "avoided_kg_ha_yr"])
        for step, field in zip(impacts, ["first_kg_ha_yr", "second_kg_ha_yr"], strict=True):
            assert -step["changes"][key]["1"] == pytest.approx(area * pair.at[pol, field])
    assert pair.at["TN", "second_kg_ha_yr"] == pytest.approx(5.63125)


def test_signed_partial_failure_and_spatial_dependence():
    """Calculate one signed component and the conditional SD for two identical fields."""
    rows = stacks()
    assert set(rows.failure_probability) == {0., .05, .15, .25}
    assert set(rows.retained_fraction) == {0., .25, .5}
    phosphorus = rows[(rows.cps_order == "329") & (rows.pollutant == "TP")]
    p = phosphorus.failure_probability
    r = phosphorus.retained_fraction
    np.testing.assert_allclose(phosphorus.shallow_avoided_kg_ha_yr, 1.3 * .4 * (-.05) * (1 - p + p * r))
    sd = .1768 * (1 - r) * np.sqrt(p * (1 - p))
    np.testing.assert_allclose(phosphorus.sd_two_independent_fields_kg_ha_yr, sd / np.sqrt(2))
    np.testing.assert_allclose(phosphorus.sd_two_shared_fields_kg_ha_yr, sd)


def test_conditional_means_for_shared_and_independent_events():
    """Check the product term using the first and second moments of the multiplier."""
    rows = stacks()
    subset = rows[(rows.cps_order == "340>590") & (rows.pollutant == "TN")
                  & (rows.failure_probability == .15) & (rows.retained_fraction == .25)]
    mean = .85 + .15 * .25
    cross = 7.5 * .35 * .30 + 10 * .45 * .40 + 7.5 * .25 * .35
    actual = subset.set_index("within_field").avoided_kg_ha_yr
    assert actual["independent"] == pytest.approx((9 + 8.875) * mean - cross * mean**2)
    assert actual["shared"] == pytest.approx((9 + 8.875) * mean - cross * (.85 + .15 * .25**2))
