"""Check practices in the East Fork example."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools.rates import costs, reprice
from examples.east_fork.tools.responses import (
    _weights,
    collect_practices,
    component_inputs,
    nitrate_contrasts,
    no_till_fraction,
    prepare_practices,
    stacks,
)


def test_phase_specific_nitrate():
    """Keep the baseline and units of the conditional tile nitrate increments."""
    contrasts = nitrate_contrasts().set_index(["phase", "contrast"]).sort_index()
    assert len(contrasts) == 12
    balanced = contrasts.loc["equal_area"]
    assert balanced.at["spring_rate_cut", "avoided_kg_n_ha_yr"] == pytest.approx(3.05)
    assert balanced.at["fall_to_split", "avoided_kg_n_ha_yr"] == pytest.approx(9.55)
    assert balanced.at["cover_given_split", "avoided_kg_n_ha_yr"] == pytest.approx(3.15)
    assert balanced.at["package", "avoided_kg_n_ha_yr"] == pytest.approx(12.70)
    assert balanced.at["package", "avoided_fraction"] == pytest.approx(12.7 / 28.9)
    assert contrasts.at[("soybean", "cover_given_split"), "avoided_fraction"] == pytest.approx(4.6 / 15.5)


def test_form_and_area_limits():
    """Check the reported P balance and the sign change under a different initial mix."""
    assert no_till_fraction(.25) == pytest.approx(.05 / .84)
    assert no_till_fraction(16 / 49) == pytest.approx(0.)
    assert no_till_fraction(.5) < 0
    for invalid in (-.01, 1.1, np.nan):
        with pytest.raises(ValueError):
            no_till_fraction(invalid)
    with pytest.raises(ValueError, match="nested tile"):
        component_inputs(pd.DataFrame({"crop_ha": [1], "tile_crop_ha": [1.1]}), None)


@pytest.fixture(scope="module")
def comparison(tmp_path_factory):
    """Rebuild the ten-host comparisons and first-host controls once.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Test session directory factory.

    Returns
    -------
    pathlib.Path
        Verified offline comparison.
    """
    folder = tmp_path_factory.mktemp("practice") / "comparison"
    studies = prepare_practices(folder)
    assert len(studies) == 21 and len({destination for _, destination in studies}) == 21
    assert not (folder / "studies").exists()
    for source, destination in studies:
        run_study(source, destination)
    collect_practices(folder)
    with pytest.raises(FileExistsError):
        prepare_practices(folder)
    return folder


def test_crop_geometry_prices_and_order(comparison):
    """Check the clipped area, payment schedule, inventory and price alternatives.

    Parameters
    ----------
    comparison : pathlib.Path
        Results from the normal study engine.
    """
    fields = pd.read_csv(comparison / "fields.csv", dtype={"pid": str}).set_index("pid")
    assert fields.index.is_unique and len(fields) == 10
    np.testing.assert_allclose(fields[["source_ha", "crop_ha", "tile_crop_ha"]].sum(),
                               [200.91747, 162.00319, 25.41963], atol=.001)
    inventories = json.loads((comparison / "inventories.json").read_text(encoding="utf-8"))
    assert set(inventories) == {"329", "340", "590"}
    for code, inventory in inventories.items():
        for p in inventory["placements"]:
            assert p["cps"] == int(code)
            assert p["design"]["cost_quantity_ha"] == pytest.approx(fields.at[p["pid"], "crop_ha"])
    prices = pd.read_csv(comparison / "plan_costs.csv")
    assert prices.net_farm_usd.isna().all()
    assert (comparison / "inputs/pricing.json").read_bytes() == (comparison / "pricing.json").read_bytes()
    assert json.loads((comparison / "pricing.json").read_text())["payment_schedule"] == "statewide_standard"
    paid = prices[prices.case == "fy25_eqip"].sort_values("cps")
    np.testing.assert_allclose(paid.public_usd, [6929.53, 25160.01, 9627.65], rtol=0, atol=.001)
    np.testing.assert_allclose(paid.benchmark_residual_usd + paid.public_usd, paid.resource_usd, rtol=0, atol=.001)
    inventories["329"]["placements"][0]["cost_usd"] += .01
    with pytest.raises(ValueError, match="Payment"):
        reprice(costs(), inventories)


def test_response_and_budget(comparison):
    """Separate a missing pathway, a coefficient change and a public spending cap.

    Parameters
    ----------
    comparison : pathlib.Path
        Results from the normal study engine.
    """
    frame = pd.read_csv(comparison / "benefits.csv")
    assert round(frame.query("cps == 590 and response == 'control' and pollutant == 'TN'").avoided_kg_yr.item()) == 1438
    assert len(frame) == 27 and not frame.duplicated(["cps", "response", "pollutant"]).any()
    np.testing.assert_allclose(frame.baseline_kg_yr - frame.scenario_kg_yr, frame.avoided_kg_yr)
    assert frame.public_usd_per_kg.isna().equals(frame.avoided_kg_yr.le(0))
    assert frame.groupby("pollutant").baseline_kg_yr.nunique().eq(1).all()
    tn = frame[frame.pollutant == "TN"].pivot(index="response", columns="cps", values="avoided_kg_yr")
    np.testing.assert_allclose(tn.loc["control"], 162.00319 * np.array([2., 9., 8.875]))
    np.testing.assert_allclose(tn.loc["surface_only"], 162.00319 * 7.5 * np.array([.15, .35, .30]))
    np.testing.assert_allclose(tn.loc["plet_surface"], 162.00319 * 7.5 * np.array([.13, .20, .22]))
    steps = pd.read_csv(comparison / "prefixes.csv")
    assert len(steps) == 99
    for _, group in steps.groupby(["response", "cps"]):
        assert group["count"].tolist() == list(range(11))
        assert group.public_usd.is_monotonic_increasing
        np.testing.assert_allclose(group[["public_usd", "crop_ha", "TN", "TP", "TSS"]].iloc[0], 0.)
    under = steps[(steps.response == "control") & (steps.public_usd <= 20000)]
    paid = under.groupby("cps").last()
    assert paid["count"].tolist() == [10, 7, 10]
    assert paid.at[340, "TN"] == pytest.approx(9 * 110.42215)
    assert paid.at[340, "public_usd"] == 17149.18


def test_retained_crop_studies(comparison):
    """Trace all nine budget paths to the original annual outlet states.

    Parameters
    ----------
    comparison : pathlib.Path
        Published studies and comparison tables.
    """
    steps = pd.read_csv(comparison / "prefixes.csv").set_index(["response", "cps", "count"])
    totals = pd.read_csv(comparison / "benefits.csv").set_index(["response", "cps", "pollutant"])
    inventories = json.loads((comparison / "inventories.json").read_text(encoding="utf-8"))
    for case in ("control", "surface_only", "plet_surface"):
        for code in (329, 340, 590):
            study = comparison / "studies" / case
            data = load_retained_stream_results(study / "runs" / f"cps_{code}")
            record, = data.records
            plan = data.inventories[record["realization_id"]]
            assert plan == inventories[str(code)]
            states = record["diagnostics"]["sequence"]
            assert [s["placement_id"] for s in states] == [p["placement_id"] for p in plan["placements"]]
            for pol in ("TN", "TP", "TSS"):
                metric = pol + "_export"
                pair = record["values"][metric]["1"]
                assert totals.at[(case, code, pol), "avoided_kg_yr"] == pytest.approx(-pair["change"])
                for count, state in enumerate(states, start=1):
                    avoided = pair["baseline"] - state["scenario"][metric]["1"]
                    assert steps.at[(case, code, count), pol] == pytest.approx(avoided)


def test_native_stack_orders(comparison):
    """Check the separate one-host runs using the same study fixture.

    Parameters
    ----------
    comparison : pathlib.Path
        Results from the normal study engine.
    """
    check_retained_stacks(comparison)


def test_signed_tp_and_legacy_partition(comparison):
    """Never assign a new-fertilizer effect to total legacy mass or unflagged acres.

    Parameters
    ----------
    comparison : pathlib.Path
        Results from the normal study engine.
    """
    rows = pd.read_csv(comparison / "phosphorus.csv").set_index("contrast")
    assert len(rows) == rows.run.nunique() == 8
    for item in rows.itertuples():
        data = load_retained_stream_results(comparison / item.run)
        record, = data.records
        assert item.avoided_tp_kg_yr == pytest.approx(-record["values"]["TP_export"]["1"]["change"])
        sub = [r for r in record["diagnostics"]["tables"]["bmp_exposure"] if r["pathway"] == "shallow subsurface"]
        assert len(sub) == 10
        assert sum(r["exposed_kg_yr"] for r in sub) == pytest.approx(item.tile_exposed_tp_kg_yr)
        assert sum(r["removed_kg_yr"] for r in sub) == pytest.approx(item.tile_avoided_kg_yr)
    result = rows.avoided_tp_kg_yr
    assert result.all_recent_tile_p_avoided == pytest.approx(25.41963 * .52 * .05)
    assert result.shallow_control_on_tile == pytest.approx(5 * result.all_recent_tile_p_avoided)
    assert result.tile_increase_only == pytest.approx(-25.41963 * .52 * .20)
    assert result.high_till_unverified == 0
    assert result.high_till_and_tile_increase == pytest.approx(result.high_till_only + result.tile_increase_only)
    assert result.study_mix > 0 > result.equal_p_forms


def test_failure_weights():
    """Assign separate weights to the two mixed states only for independent events."""
    independent = _weights(["590", "340"], .15, .25, False)
    assert independent == pytest.approx({("none", 1.): .85**2, ("340", .25): .15 * .85,
                                         ("590", .25): .15 * .85, ("340+590", .25): .15**2})
    assert _weights(["340", "590"], .15, .25, True) == {("none", 1.): .85, ("340+590", .25): .15}
    assert _weights(["329"], 0., 0., False) == {("none", 1.): 1.}


def check_stack_accounting(rows):
    """Preserve mass and unique hectares under every permitted ordering.

    Parameters
    ----------
    rows : pandas.DataFrame
        Saved weighted outcomes.
    """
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
    states = pd.read_csv(comparison / "stack_states.csv")
    assert len(states) == 96 and states.run.nunique() == 32
    for name, group in states.groupby("run"):
        data = load_retained_stream_results(comparison / name)
        record, = data.records
        first = data.inventories[record["realization_id"]]["placements"][0]
        for row in group.itertuples():
            pair = record["values"][row.pollutant + "_export"]["1"]
            assert row.treated_ha == pytest.approx(first["design"]["cost_quantity_ha"])
            assert row.avoided_kg_ha_yr * row.treated_ha == pytest.approx(-pair["change"])
    rows = pd.read_csv(comparison / "stacks.csv")
    assert len(rows) == 204
    pd.testing.assert_frame_equal(stacks(states), rows, atol=1e-10)
    with pytest.raises(KeyError):
        stacks(states.iloc[1:])
    with pytest.raises(ValueError, match="Duplicate"):
        stacks(pd.concat([states, states.iloc[:1]]))
    check_stack_accounting(rows)
    check_signed_partial_failure(rows)
    check_conditional_means(rows)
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


def check_signed_partial_failure(rows):
    """Calculate one signed component and the conditional SD for two identical fields.

    Parameters
    ----------
    rows : pandas.DataFrame
        Saved weighted outcomes.
    """
    assert set(rows.failure_probability) == {0., .05, .15, .25}
    assert set(rows.retained_fraction) == {0., .25, .5}
    phosphorus = rows[(rows.cps_order == "329") & (rows.pollutant == "TP")]
    p = phosphorus.failure_probability
    r = phosphorus.retained_fraction
    np.testing.assert_allclose(phosphorus.shallow_avoided_kg_ha_yr, 1.3 * .4 * (-.05) * (1 - p + p * r))
    sd = .1768 * (1 - r) * np.sqrt(p * (1 - p))
    np.testing.assert_allclose(phosphorus.sd_two_independent_fields_kg_ha_yr, sd / np.sqrt(2))
    np.testing.assert_allclose(phosphorus.sd_two_shared_fields_kg_ha_yr, sd)


def check_conditional_means(rows):
    """Check the product term using the first and second moments of the multiplier.

    Parameters
    ----------
    rows : pandas.DataFrame
        Saved weighted outcomes.
    """
    subset = rows[(rows.cps_order == "340>590") & (rows.pollutant == "TN")
                  & (rows.failure_probability == .15) & (rows.retained_fraction == .25)]
    mean = .85 + .15 * .25
    cross = 7.5 * .35 * .30 + 10 * .45 * .40 + 7.5 * .25 * .35
    actual = subset.set_index("within_field").avoided_kg_ha_yr
    assert actual["independent"] == pytest.approx((9 + 8.875) * mean - cross * mean**2)
    assert actual["shared"] == pytest.approx((9 + 8.875) * mean - cross * (.85 + .15 * .25**2))
