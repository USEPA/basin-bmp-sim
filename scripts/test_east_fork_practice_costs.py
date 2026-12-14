"""Check the East Fork cost comparison independently of the pollutant calculations."""

import numpy as np
import pandas as pd
import pytest

from scripts import east_fork_practice_costs as pricing


def test_control_payers_and_quantile_expectations():
    """A fixed component total differs from the mean and neither identifies the payer."""
    rates = pricing.costs()
    assert len(rates) == 15 and not rates.duplicated(["cps", "case"]).any()
    control = rates.loc[rates.case.str.startswith("control_")]
    assert control[["public_usd_ha", "producer_usd_ha"]].isna().all().all()
    prices = control.pivot(index="cps", columns="case", values="resource_usd_ha")
    np.testing.assert_allclose(prices.control_fixed, [33., 95., 38.])
    np.testing.assert_allclose(prices.control_mean, [64.275, 163.30, 86.525])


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
        np.testing.assert_allclose(case.producer_usd_ha + case.public_usd_ha, case.resource_usd_ha)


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
    source = pd.read_csv(pricing.ROOT / path, dtype={"cps": str})
    (tmp_path / "practices").mkdir()
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    for table in (source.assign(resource_usd_ac=source.resource_usd_ac / .40468564224),
                  pd.concat((source, source.head(1)))):
        table.to_csv(tmp_path / path, index=False)
        with pytest.raises(ValueError, match="Ohio scenarios"):
            pricing.costs()
