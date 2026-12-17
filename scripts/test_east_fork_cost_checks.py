"""Reject accounting drift while allowing legitimate repricing and empty programs."""

import pandas as pd
import pytest

from scripts.east_fork_cost_checks import _charge, check_accounts
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_programs import program_cases


def _accounts():
    """Reprice an acre at all payments and remove it where it no longer fits.

    Returns
    -------
    tuple
        Shuffled plan ledger with both experiments, limits and price settings.
    """
    design = dict(public_budget_usd=26., area_limit_acres=1.)
    schedules = program_cases(26.)
    rows = []
    for name, schedule in schedules.items():
        for experiment in ("same_treatment", "reenroll"):
            for limit in ("matched", "budget"):
                matched = limit == "matched"
                price = schedule["pricing"]["rates"]["590"]["public_usd_ac"]
                empty = experiment == "reenroll" and not matched and price > 26
                public, gross = (0., 0.) if empty else (price, 32.07)
                rows.append(dict(block=1, inventory=1, rule="uniform", cps=590, limit=limit,
                                 price_case=name, experiment=experiment, count=int(not empty),
                                 ordered_pids=None if empty else "51", physical_sha256="empty" if empty else "full",
                                 acres=0. if empty else 1., crop_ha=0. if empty else ACRE_HA,
                                 booked_usd=public if experiment == "reenroll" else 25.22,
                                 public_usd=public, gross_usd=gross, changed_from_county=empty,
                                 benchmark_residual_usd=round(gross - public, 2), net_farm_usd=None,
                                 area_limit_acres=1. if matched else None, budget_usd=None if matched else 26.,
                                 unspent_usd=None if matched else round(max(0., 26 - public), 2),
                                 overrun_usd=None if matched else round(max(0., public - 26), 2)))
    return pd.DataFrame(rows).sample(frac=1, random_state=123), design, schedules


def test_funding_identities():
    """Keep fixed overruns, negative residuals and no enrollment distinct."""
    ledger, design, schedules = _accounts()
    check_accounts(ledger, design, schedules)
    cases = [
        (0, "unspent_usd", 0., "matched area"),
        (0, "area_limit_acres", .5, "matched area"),
        (0, "crop_ha", 1., "acreage"),
        (1, "gross_usd", 57.29, "field rates"),
        (6, "public_usd", 28.65, "Conflicting"),
        (1, "benchmark_residual_usd", 0., "residual"),
        (1, "net_farm_usd", 0., "farm costs"),
        (5, "overrun_usd", 0., "overrun"),
        (5, "booked_usd", 28.64, "Booked payment"),
        (6, "ordered_pids", "52", "county plan"),
        (7, "unspent_usd", 0., "balance"),
        (7, "changed_from_county", False, "county plan"),
    ]
    for index, field, value, message in cases:
        bad = ledger.copy()
        bad.loc[index, field] = value
        with pytest.raises(ValueError, match=message):
            check_accounts(bad, design, schedules)
    with pytest.raises(ValueError, match="one account"):
        check_accounts(pd.concat([ledger, ledger.loc[[1]]]), design, schedules)


def test_separate_placement_rounding():
    """Two half-cent placements cost two cents even though their total rounds to one."""
    assert _charge(.02, 5., .002, 2) == 2
    assert _charge(.01, 5., .001, 1) == 1
    with pytest.raises(ValueError, match="placement rounding"):
        _charge(.03, 5., .002, 2)
    with pytest.raises(ValueError, match="placement rounding"):
        _charge(.005, 5., .001, 1)
