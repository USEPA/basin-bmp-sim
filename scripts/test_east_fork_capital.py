"""Exercise capital cost accounting independently of geometry or mass transport."""

import json

import pytest

from scripts.east_fork_capital import account, load_capital


def test_missing_capital_inputs():
    """Do not infer absent expenses or a time horizon from a local planning total."""
    config = load_capital()
    for cps in (412, 656):
        partial = account(config, cps, 1000.)
        assert partial["known_installation_usd"] == 1000.
        assert "engineering_usd" in partial["unpriced"]
        assert "land_usd_yr" in partial["unpriced"]
        assert partial["installation_usd"] is partial["design_annual_usd"] is None
        assert partial["present_cost_usd"] is partial["equivalent_annual_usd"] is None
    config.update(horizon_years=10, real_discount_rate=0)
    config["656"]["dikes_usd"] = 300
    scope = account(config, 656, 1000.)
    assert scope["known_installation_usd"] == 1300.
    assert scope["design_annual_usd"] == 100.
    assert scope["installation_usd"] is scope["equivalent_annual_usd"] is None
    config["412"] = dict.fromkeys(config["412"], 0)
    config["412"].update(repairs_usd_by_year={}, salvage_usd=None)
    missing = account(config, 412, 1000.)
    assert missing["installation_usd"] == 1000.
    assert missing["unpriced"] == "salvage_usd"
    assert missing["equivalent_annual_usd"] is None


@pytest.mark.parametrize("rate", [0., .03, 1.e-12])
def test_project_cash_flows(tmp_path, rate):
    """Reconstruct dated expenses without the annuity formula under test.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary project profile.
    rate : float
        Illustrative annual real discount rate.
    """
    config = load_capital()
    config.update(horizon_years=4, real_discount_rate=rate)
    for code, extra in (("412", "outlets_usd"), ("656", "sediment_basins_usd")):
        row = config[code] = dict.fromkeys(config[code], 0)
        row.update(mobilization_usd=55, engineering_usd=125, maintenance_usd_yr=20, land_usd_yr=15,
                   repairs_usd_by_year={"2": 80, "4": 20}, salvage_usd=300)
        row[extra] = 20
    path = tmp_path / "capital.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assumptions = load_capital(path)
    discounts = [(1 + rate)**-t for t in range(1, 5)]
    annual_costs = [35, 115, 35, 35 + 20 - 300]
    present = 1200. + sum(amount * discount for amount, discount in zip(annual_costs, discounts))
    for cps in (412, 656):
        row = account(assumptions, cps, 1000.)
        assert row["unpriced"] == ""
        assert row["known_installation_usd"] == row["installation_usd"] == 1200.
        assert row["design_annual_usd"] == pytest.approx(1000. / sum(discounts), rel=1.e-13)
        assert row["present_cost_usd"] == pytest.approx(present, rel=1.e-13)
        assert row["equivalent_annual_usd"] == pytest.approx(present / sum(discounts), rel=1.e-13)


def test_invalid_capital_scope(tmp_path):
    """Reject mixed years, duplicate funding, unknown practices and invalid timing.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Budget files with invalid project assumptions.
    """
    config = load_capital()
    config.update(horizon_years=3, real_discount_rate=.03)
    for code, gross in ((313, 100), (412, None), (656, -1), (656, float("nan"))):
        with pytest.raises(ValueError):
            account(config, code, gross)
    path = tmp_path / "invalid.json"
    for key, value in (("price_year", 2024), ("horizon_years", 0), ("horizon_years", 3.5),
                       ("real_discount_rate", True), ("real_discount_rate", float("inf")),
                       ("real_discount_rate", -.01), ("maintenance_usd_yr", -5), ("payment_usd", 1000),
                       ("repairs_usd_by_year", []), ("repairs_usd_by_year", {"4": 1}),
                       ("repairs_usd_by_year", {"0": 2}), ("repairs_usd_by_year", {"1": -3})):
        bad = dict(config)
        if key in config:
            bad[key] = value
        else:
            bad["656"] = dict(config["656"], **{key: value})
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError):
            load_capital(path)
