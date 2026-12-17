"""Check Ohio service inputs, fitted price distributions and job-level sampling."""

import json

import numpy as np
import pandas as pd
import pytest

from scripts import east_fork_service_quotes as prices


def test_service_moments():
    """Recover survey moments for each operation and both positive families."""
    rates = prices.load_rates()
    assert json.loads(json.dumps(rates, allow_nan=False)) == rates
    for service, mean, sd in (("chisel", 23.58, 5.40), ("drill_cover", 21.57, 7.36),
                              ("spray_self_propelled", 10.63, 2.81), ("sample_grid", 8.55, 2.57),
                              ("variable_rate", 10.96, 3.36), ("dry_fixed_rate", 9.68, 2.34)):
        row = rates[service]
        assert (row["mean_usd_ac"], row["sd"]) == (mean, sd)
        np.testing.assert_array_equal(prices.quotes(rates, service, "fixed", 90, "job", 4), [mean] * 4)
        for family in ("lognormal", "gamma"):
            draws = prices.quotes(rates, service, family, 90, "job", 150_000)
            assert (draws > 0).all()
            assert abs(draws.mean() - mean) < 5 * sd / np.sqrt(len(draws))
            assert draws.std() == pytest.approx(sd, rel=.015)
    for service, mu, sigma in (("drill_cover", 3.0162, .3319), ("spray_self_propelled", 2.3299, .2599)):
        assert rates[service]["mu_log"] == pytest.approx(mu, abs=.00005)
        assert rates[service]["sigma_log"] == pytest.approx(sigma, abs=.00005)


def test_quote_identity():
    """Retain a common quote across requests while keeping other jobs and services distinct."""
    rates = prices.load_rates()
    for family in ("lognormal", "gamma"):
        first = prices.quotes(rates, "chisel", family, 0, "contract 1", 12)
        other = prices.quotes(rates, "chisel", family, 0, "contract 2", 12)
        assert not np.array_equal(first, other)
        assert not np.array_equal(first, prices.quotes(rates, "chisel", family, 1, "contract 1", 12))
        same_rates = {"other": rates["chisel"]}
        assert not np.array_equal(first, prices.quotes(same_rates, "other", family, 0, "contract 1", 12))
        np.testing.assert_array_equal(first, prices.quotes(rates, "chisel", family, 0, "contract 1", 16)[:12])
    with pytest.raises(ValueError, match="job ID"):
        prices.quotes(rates, "chisel", "gamma", 0, " ", 12)
    with pytest.raises(ValueError, match="family"):
        prices.quotes(rates, "chisel", "normal", 0, "job", 12)


def test_invalid_service_inputs(tmp_path, monkeypatch):
    """Reject duplicate, mixed-year and malformed survey inputs before fitting.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary alternative source.
    monkeypatch : pytest.MonkeyPatch
        Redirect just this test to the temporary source.
    """
    data = pd.read_csv(prices.SERVICE_PATH)
    monkeypatch.setattr(prices, "SERVICE_PATH", tmp_path / "rates.csv")
    for invalid in (data.iloc[:-1], pd.concat([data, data.iloc[:1]]), data.assign(sd=-1), data.assign(year=2024)):
        invalid.to_csv(prices.SERVICE_PATH, index=False)
        with pytest.raises(ValueError, match="Ohio"):
            prices.load_rates()
