"""Check the East Fork cost comparison independently of the pollutant calculations."""

import numpy as np
import pandas as pd
import pytest

from scripts import east_fork_practice_costs as pricing
from scripts.east_fork_matched import paired_inventories
from scripts.east_fork_pilot_plans import candidate_table


def test_legacy_payers_and_quantile_expectations():
    """A fixed component total differs from the mean and neither identifies the payer."""
    rates = pricing.costs()
    assert rates.net_farm_usd_ha.isna().all()
    assert len(rates) == 15 and not rates.duplicated(["cps", "case"]).any()
    control = rates.loc[rates.case.str.startswith("legacy_")]
    assert control[["public_usd_ha", "benchmark_residual_usd_ha"]].isna().all().all()
    prices = control.pivot(index="cps", columns="case", values="resource_usd_ha")
    np.testing.assert_allclose(prices.legacy_fixed, [33., 95., 38.])
    np.testing.assert_allclose(prices.legacy_mean, [64.275, 163.30, 86.525])


def test_statewide_prices_and_payer_split():
    """Check all six source rates, transfer accounting and the common price shock."""
    rates = pricing.costs().set_index(["case", "cps"]).sort_index()
    paid = rates.loc["fy25_eqip"]
    assert list(paid.index) == ["329", "340", "590"]
    np.testing.assert_allclose(paid.resource_usd_ha * .40468564224, [23.07, 83.80, 32.07])
    np.testing.assert_allclose(paid.public_usd_ha * .40468564224, [17.31, 62.85, 24.05])
    own = rates.loc["fy25_unassisted"]
    np.testing.assert_allclose(own.resource_usd_ha, paid.resource_usd_ha)
    np.testing.assert_allclose(own.public_usd_ha, 0.)
    high = rates.loc["fy25_cost_up"]
    np.testing.assert_allclose(high.resource_usd_ha, 1.1 * paid.resource_usd_ha)
    np.testing.assert_allclose(high.public_usd_ha, paid.public_usd_ha)
    for case in (paid, own, high):
        np.testing.assert_allclose(case.benchmark_residual_usd_ha + case.public_usd_ha, case.resource_usd_ha)


def test_matched_reference_and_legacy_costs():
    """The same ten fields receive the gross benchmark or the original expected price."""
    plans = paired_inventories(1)
    original = paired_inventories(1, legacy_costs=True)
    rates = pricing.costs().set_index(["case", "cps"]).resource_usd_ha
    assert len(plans) == len(original) == 3
    for new, old in zip(plans, original):
        assert [p["pid"] for p in new["placements"]] == [p["pid"] for p in old["placements"]]
        for plan, case in ((new, "fy25_eqip"), (old, "legacy_mean")):
            for p in plan["placements"]:
                price = rates.at[case, str(p["cps"])]
                assert p["cost_usd"] == pytest.approx(price * p["design"]["cost_quantity_ha"], abs=.005)


def test_wrong_units_and_duplicate_cost_scenario(tmp_path, monkeypatch):
    """Reject a mistaken per-hectare input or duplicate practice.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary directory for a malformed pricing table.
    monkeypatch : pytest.MonkeyPatch
        Substitute the malformed pricing table only within this test.
    """
    path = "practices/cost_inputs.csv"
    source = pd.read_csv(pricing.ROOT / path, dtype={"cps": str, "s46_page": str})
    (tmp_path / "practices").mkdir()
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    for table in (source.assign(resource_usd_ac=source.resource_usd_ac / .40468564224),
                  pd.concat((source, source.head(1)))):
        table.to_csv(tmp_path / path, index=False)
        with pytest.raises(ValueError, match="Ohio scenarios"):
            pricing.costs()


@pytest.mark.parametrize("schedule,scenario,expected", [
    ("statewide_standard", 370, (1731, 6285, 2405)),
    ("county_standard", 370, (1815, 6591, 2522)),
    ("county_hu", 370, (2178, 7909, 3027)),
    ("county_standard", 369, (1815, 6591, 3314)),
    ("county_hu", 369, (2178, 7909, 3976)),
])
def test_one_acre_payments_and_independent_budget(schedule, scenario, expected):
    """A change of design or tier must not also change the spending limit.

    Parameters
    ----------
    schedule : str
        FY2025 EQIP list.
    scenario : int
        Selected nutrient design.
    expected : tuple
        Public cents in 329, 340, 590 order.
    """
    selection = pricing.resolve_pricing(schedule, scenario)
    assert set(selection["rates"]) == {"329", "340", "590"}
    assert selection["rates"]["590"]["scenario"] == scenario
    assert selection["nutrient_price_only"] == (scenario == 369)
    assert selection["year"] == 2025 and len(selection["sha256"]) == 64
    land = pd.DataFrame(dict(pid=[1], crop_ha=[.40468564224], tile_crop_ha=[.1]))
    fields, budget = candidate_table(land, selection)
    assert budget == 8799000
    for code, payment, gross in zip((329, 340, 590), expected, (2307, 8380, 3207 if scenario == 370 else 4213)):
        assert fields.at[0, f"public_{code}_cents"] == payment
        assert fields.at[0, f"gross_{code}_cents"] == gross
    assert set(selection["rates"]["340"]["s46_pages"]) == (
        {"statewide"} if schedule == "statewide_standard" else {"Brown", "Clermont"})


def test_missing_schedule_never_falls_back(tmp_path, monkeypatch):
    """Reject a missing selection even if a different design has the same CPS.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated example directory.
    monkeypatch : pytest.MonkeyPatch
        Redirect only the practice rate source.
    """
    name = "practices/cost_inputs.csv"
    source = pd.read_csv(pricing.ROOT / name, dtype=str)
    (tmp_path / "practices").mkdir()
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    for frame in (source[source.scenario != "370"], source.assign(quantity="ha"),
                  source.assign(county_standard=np.nan), source.assign(county_hu=-1),
                  source.assign(year=2026), source.drop(columns="brown_page")):
        frame.to_csv(tmp_path / name, index=False)
        with pytest.raises(ValueError):
            pricing.resolve_pricing()
