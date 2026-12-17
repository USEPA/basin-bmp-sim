"""Check residual treatment and conditional performance in the East Fork example."""

import json

import numpy as np
import pytest

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_practice_stacks import stacks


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


def check_retained_stacks(comparison):
    """Verify the original designs, both nitrogen increments and adverse shallow phosphorus.

    Parameters
    ----------
    comparison : pathlib.Path
        Published comparison shared with the ten-host tests.
    """
    catalogue = json.loads((comparison / "inventories.json").read_text(encoding="utf-8"))
    for label, expected in (("340_590", [9., 5.63125]), ("590_340", [8.875, 5.75625]), ("329", [2.])):
        data = load_retained_stream_results(comparison / "studies/stacks/runs" / f"cps_{label}")
        record, = data.records
        placements = data.inventories[record["realization_id"]]["placements"]
        assert placements == [dict(catalogue[code]["placements"][0], placement_id=i)
                              for i, code in enumerate(label.split("_"), 1)]
        area = placements[0]["design"]["cost_quantity_ha"]
        seq = record["diagnostics"]["sequence"]
        pair = record["values"]["TN_export"]["1"]
        states = [pair["baseline"], *(s["scenario"]["TN_export"]["1"] for s in seq)]
        np.testing.assert_allclose(-np.diff(states) / area, expected)
        assert -pair["change"] / area == pytest.approx(sum(expected))
        if label == "329":
            rows = record["diagnostics"]["tables"]["bmp_exposure"]
            shallow, = [r for r in rows if r["pollutant"] == "TP" and r["pathway"] == "shallow subsurface"]
            assert shallow["removed_kg_yr"] / area == pytest.approx(-.026)
            assert -record["values"]["TP_export"]["1"]["change"] / area == pytest.approx(.1768)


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
