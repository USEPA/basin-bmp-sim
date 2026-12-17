"""Separate year-zero construction from annual resource costs in constant FY 2025 dollars."""

import json
from math import exp, expm1, fsum, log1p
from pathlib import Path

from basin_bmp_sim.common.money import cents_usd, placement_cents
from basin_bmp_sim.common.validation import fields, finite, integer
from scripts.east_fork_landscape import ROOT


TEMPLATE = ROOT / "practices/capital_2025.json"
COMMON = ("mobilization_usd", "engineering_usd", "other_installation_usd")
UPFRONT = {
    412: (*COMMON, "drainage_usd", "blanket_usd", "inlets_usd", "outlets_usd", "water_control_usd"),
    656: (*COMMON, "dikes_usd", "control_structures_usd", "sediment_basins_usd"),
}
FUTURE = ("maintenance_usd_yr", "land_usd_yr", "repairs_usd_by_year", "salvage_usd")
TIME = ("horizon_years", "real_discount_rate")


def _validate(config):
    """Require consistent timing, units and explicit provision for every component.

    Parameters
    ----------
    config : dict
        Per-installation amounts and common economic assumptions.
    """
    fields(config, ("price_year", *TIME, "412", "656"), (), "Capital assumptions")
    if config["price_year"] != 2025:
        raise ValueError("Use constant FY 2025 dollars")
    horizon = config["horizon_years"]
    if horizon is not None:
        integer(horizon, "horizon_years", low=1)
    if config["real_discount_rate"] is not None:
        finite(config["real_discount_rate"], "real_discount_rate", nonnegative=True)
    for code, upfront in UPFRONT.items():
        row = fields(config[str(code)], (*upfront, *FUTURE), (), f"CPS {code}")
        for name, amount in row.items():
            if amount is None:
                continue
            if name != "repairs_usd_by_year":
                finite(amount, name, nonnegative=True)
                continue
            if not isinstance(amount, dict):
                raise ValueError("Expected a repair schedule by year")
            for year, cost in amount.items():
                if not isinstance(year, str) or not year.isdecimal() or str(int(year)) != year:
                    raise ValueError("Use integer year labels for repairs")
                integer(int(year), "Repair year", low=1, high=horizon)
                finite(cost, "Repair cost", nonnegative=True)


def load_capital(path=TEMPLATE):
    """Read common timing and two practice profiles, retaining unknowns as nulls.

    Parameters
    ----------
    path : pathlib.Path
        JSON budget. Use explicit zeros for confirmed exclusions or amounts
        already included in the design and an empty object for no repairs.

    Returns
    -------
    dict
        Validated inputs suitable for saving with the run.
    """
    config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    _validate(config)
    return config


def account(config, cps, gross_usd):
    """Calculate the cost of one installation before public transfers.

    Parameters
    ----------
    config : dict
        A common positive horizon and real rate expressed as a decimal.
        Assign shared mobilization once. Maintenance, land opportunity cost
        and dated repairs or replacements fall at year end. Salvage is a
        credit at the end of the final year.
    cps : int
        Waterway (412) or wetland (656).
    gross_usd : float
        Year-zero design benchmark for the installed channel or pool.

    Returns
    -------
    dict
        Priced installation subtotal, installation total if complete,
        annualized design alone, project present and equivalent annual
        costs when all inputs are known, and missing input names.
    """
    _validate(config)
    if type(cps) is not int or cps not in UPFRONT:
        raise ValueError("Capital accounting requires CPS 412 or 656")
    gross = finite(gross_usd, "Design cost", nonnegative=True)
    row = config[str(cps)]
    amounts = [gross, *(row[k] for k in UPFRONT[cps] if row[k] is not None)]
    known = cents_usd(placement_cents((v, 1.) for v in amounts))
    missing = [k for k in (*UPFRONT[cps], *FUTURE) if row[k] is None]
    missing.extend(k for k in TIME if config[k] is None)
    result = dict(known_installation_usd=known,
                  installation_usd=None if any(k in missing for k in UPFRONT[cps]) else known,
                  design_annual_usd=None, present_cost_usd=None, equivalent_annual_usd=None,
                  unpriced=" ".join(missing))
    years, rate = config["horizon_years"], config["real_discount_rate"]
    if years is None or rate is None:
        return result
    log_factor = log1p(rate)
    annuity = -expm1(-years * log_factor) / rate if rate else years
    result["design_annual_usd"] = gross / annuity
    if not missing:
        annual = row["maintenance_usd_yr"] + row["land_usd_yr"]
        repairs = fsum(v * exp(-int(y) * log_factor) for y, v in row["repairs_usd_by_year"].items())
        salvage = row["salvage_usd"] * exp(-years * log_factor)
        present = fsum((known, annual * annuity, repairs, -salvage))
        result.update(present_cost_usd=present, equivalent_annual_usd=present / annuity)
    return result
