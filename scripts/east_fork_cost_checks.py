"""Reconcile retained Fivemile funding and resource accounts before comparing performance."""

from math import isclose, isfinite

import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from scripts.east_fork_cost_accounting import PLAN
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE


def _charge(amount, rate, area, count):
    """Check plan cents against the possible range of summed whole-field charges.

    Parameters
    ----------
    amount, rate : float
        Reported dollars and selected dollars per hectare.
    area : float
        Sum of the placement quantities in hectares.
    count : int
        Number of separately rounded placements.

    Returns
    -------
    int
        Recorded cents. An export without individual field areas permits up
        to half a cent of rounding per field when several share one rate.
    """
    cents = usd_cents(amount)
    if (amount != cents_usd(cents) or cents < 0
            or (count <= 1 and cents != placement_cents([(rate, area)]))
            or abs(amount - rate * area) > .005 * count + 1e-9):
        raise ValueError("Plan total disagrees with field rates or placement rounding")
    return cents


def check_accounts(ledger, design, schedules):
    """Reconcile both accounting experiments in a verified all-program review.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Complete account grid returned by the program loader.
    design : dict
        Independent acreage and public funding limits.
    schedules : dict
        Verified county reference and 590 payment alternatives.
    """
    cap, limit = design["public_budget_usd"], design["area_limit_acres"]
    fixed = ledger.experiment.eq("same_treatment")
    county = ledger.loc[~fixed & ledger.price_case.eq(DEFAULT_SCHEDULE)].set_index(PLAN, verify_integrity=True)
    if ledger.duplicated(["price_case", "experiment", *PLAN]).any() or ledger.net_farm_usd.notna().any():
        raise ValueError("Expected one account per plan and no estimated farm costs")
    # Within each schedule a reused treatment must have one public cost.
    by_booking = ledger.groupby(["price_case", *PLAN, "physical_sha256"]).public_usd
    if by_booking.nunique().gt(1).any():
        raise ValueError("Conflicting public costs for the same treatment")
    reference = county.reindex(pd.MultiIndex.from_frame(ledger[PLAN]))
    if reference.physical_sha256.isna().any():
        raise ValueError("Missing county reference plan")
    for row, base in zip(ledger.itertuples(index=False), reference.itertuples(index=False), strict=True):
        pids = [] if pd.isna(row.ordered_pids) else str(row.ordered_pids).split()
        original = [] if pd.isna(base.ordered_pids) else str(base.ordered_pids).split()
        if (len(pids) != row.count or len(set(pids)) != row.count or not isfinite(row.crop_ha)
                or row.crop_ha < 0 or bool(pids) != (row.crop_ha > 0)
                or not isclose(row.acres, row.crop_ha / ACRE_HA, rel_tol=0, abs_tol=1e-9)):
            raise ValueError("Inconsistent enrolled fields or acreage")
        settings = schedules[row.price_case]
        rates = settings["pricing"]["rates"][str(row.cps)]
        public = _charge(row.public_usd, rates["public_usd_ha"], row.crop_ha, row.count)
        gross = _charge(row.gross_usd, rates["resource_usd_ha"] * settings["gross_factor"], row.crop_ha, row.count)
        same = row.physical_sha256 == base.physical_sha256
        rebuild = row.experiment == "reenroll"
        # Higher 590 payments can truncate a queue. All unchanged plans
        # retain county resource costs even if the payment itself changed.
        if (same != (pids == original) or row.changed_from_county != (not same)
                or (same and (row.crop_ha != base.crop_ha or row.gross_usd != base.gross_usd))
                or (not same and (not rebuild or row.cps != 590 or row.limit != "budget"
                                  or pids != original[:len(pids)] or row.crop_ha >= base.crop_ha))):
            raise ValueError("Treatment differs from the county plan or eligible prefix")
        if ((row.cps != 590 and row.public_usd != base.public_usd)
                or row.booked_usd != (row.public_usd if rebuild else base.public_usd)
                or row.benchmark_residual_usd != cents_usd(gross - public)):
            raise ValueError("Booked payment or gross-minus-payment residual disagrees with the plan")
        if row.limit == "matched":
            if (row.area_limit_acres != limit or row.crop_ha > limit * ACRE_HA + 1e-9
                    or not all(pd.isna(v) for v in (row.budget_usd, row.unspent_usd, row.overrun_usd))):
                raise ValueError("Unexpected matched area limit or dollar balance")
        else:
            balance = usd_cents(cap) - public
            if (row.budget_usd != cap or not pd.isna(row.area_limit_acres) or (rebuild and balance < 0)
                    or row.unspent_usd != cents_usd(max(0, balance))
                    or row.overrun_usd != cents_usd(max(0, -balance))):
                raise ValueError("Invalid funding cap, unspent balance or overrun")
