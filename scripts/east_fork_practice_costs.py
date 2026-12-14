"""Reprice a hectare of each East Fork practice without changing its physical design."""

import csv
from math import fsum

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from scripts.east_fork_landscape import ACRE_HA, ROOT
from scripts.east_fork_matched import CODES, quantile_mean


def _control_rates(mode):
    """Recover the current per-hectare price or expectation from its components.

    Parameters
    ----------
    mode : str
        Deterministic or stochastic statistical study directory name.

    Returns
    -------
    dict
        Nominal USD per hectare by practice code.
    """
    amounts = {str(code): {} for code in CODES}
    path = ROOT / "statistical" / mode / "bmp_cost.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["cps"] not in amounts:
                continue
            parts = amounts[row["cps"]]
            name = row["cost_component"]
            if row["unit"] != "USD/ha" or not name or name in parts:
                raise ValueError(f"Expected distinct per-hectare components in {path}")
            parts[name] = float(row["value"]) if mode == "deterministic" else quantile_mean(row)
    return {code: fsum(parts.values()) for code, parts in amounts.items()}


def costs():
    """Compare fixed and expected control prices with statewide Ohio FY 2025 cases.

    Returns
    -------
    pandas.DataFrame
        Each pair of CPS and cost case identifies one set of USD/ha rates.
        The controls lack a payer split. Producer residuals exclude farm savings.
    """
    rates = pd.read_csv(ROOT / "practices/cost_inputs.csv", dtype={"cps": str})
    codes = {str(code) for code in CODES}
    values = rates[["typical_ac", "typical_usd", "resource_usd_ac", "eqip_usd_ac"]]
    if (not rates.cps.is_unique or set(rates.cps) != codes or rates.isna().any().any()
            or not np.isfinite(values).all().all() or (values <= 0).any().any()
            or (rates.eqip_usd_ac > rates.resource_usd_ac).any()
            or not np.allclose(rates.typical_usd / rates.typical_ac, rates.resource_usd_ac,
                               rtol=0, atol=.005)):
        raise ValueError("Check the three Ohio scenarios, typical totals and per-acre rates")
    fixed = _control_rates("deterministic")
    expected = _control_rates("stochastic")
    rows = []
    for item in rates.itertuples(index=False):
        code = item.cps
        gross = item.resource_usd_ac / ACRE_HA
        payment = item.eqip_usd_ac / ACRE_HA
        # Hold the published schedule fixed during the common input-price sensitivity.
        for case, resource, public in (
            ("control_fixed", fixed[code], np.nan),
            ("control_mean", expected[code], np.nan),
            ("fy25_unassisted", gross, 0.),
            ("fy25_eqip", gross, payment),
            ("fy25_cost_up", gross * 1.10, payment),
        ):
            if not np.isfinite(resource) or resource <= 0:
                raise ValueError(f"Missing or invalid price for {code}, {case}")
            rows.append(dict(cps=code, case=case, resource_usd_ha=resource,
                             public_usd_ha=public, producer_usd_ha=resource - public))
    return pd.DataFrame(rows)


def reprice(prices, inventories):
    """Book each price case once per placement on the identical crop geometry.

    Parameters
    ----------
    prices : pandas.DataFrame
        Gross rates and available public rates in USD per hectare.
    inventories : dict
        Actual physical inventories keyed by practice code as text.

    Returns
    -------
    pandas.DataFrame
        Implementation totals per plan, with the producer residual calculated in cents.
    """
    rows = []
    for rate in prices.itertuples(index=False):
        inventory = inventories[rate.cps]
        gross = 0
        public = 0 if np.isfinite(rate.public_usd_ha) else None
        for p in inventory["placements"]:
            area = p["design"]["cost_quantity_ha"]
            gross += placement_cents([(rate.resource_usd_ha, area)])
            if public is not None:
                payment = placement_cents([(rate.public_usd_ha, area)])
                if rate.case == "fy25_eqip" and payment != usd_cents(p["cost_usd"]):
                    raise ValueError("Payment disagrees with the physical inventory")
                public += payment
        if rate.case == "fy25_eqip" and public != usd_cents(inventory["total_cost_usd"]):
            raise ValueError("Program total disagrees with the physical inventory")
        rows.append(dict(cps=rate.cps, case=rate.case, resource_usd=cents_usd(gross),
                         public_usd=np.nan if public is None else cents_usd(public),
                         producer_usd=np.nan if public is None else cents_usd(gross - public)))
    return pd.DataFrame(rows)
