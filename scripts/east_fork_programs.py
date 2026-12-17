"""Compare all Fivemile enrollment programs under selected county payment schedules."""

from dataclasses import replace

import numpy as np
import pandas as pd

from scripts.east_fork_cost_accounting import PLAN
from scripts.east_fork_framework_results import OPTION
from scripts.east_fork_nutrient_prices import nutrient_cases, write_screen
from scripts.east_fork_pilot_plans import PROGRAMS, Design
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_stability import CELL, _check_grid


PROGRAM_NAMES = tuple(f"{rule}_{limit}_{code}" for rule, limit, code in PROGRAMS)


def program_cases(budget):
    """Keep the county reference, the archived crossover and the high payment.

    Parameters
    ----------
    budget : float
        Public dollars per independently constrained program.

    Returns
    -------
    dict
        Three price settings with the same gross costs and response assumptions.
    """
    rates = nutrient_cases(budget)
    return {key: rates[key] for key in (DEFAULT_SCHEDULE, "price_2864", "nutrient_369")}


def program_summary(ledger, cases, blocks, inventories):
    """Require all 24 options under both accounting experiments at every price.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Bookings checked against inventory files and physical treatment identities.
    cases : dict
        Selected price cases in the order presented.
    blocks, inventories : int
        Number of independent blocks and plans per program in each block.

    Returns
    -------
    pandas.DataFrame
        One enrollment summary per schedule and option, counted before response draws.
    """
    keys = ["price_case", "experiment", *PLAN]
    options = set(ledger[OPTION].drop_duplicates().itertuples(index=False, name=None))
    if (len(ledger) != len(cases) * 2 * blocks * len(PROGRAMS) * inventories
            or ledger.duplicated(keys).any() or options != set(PROGRAMS)
            or set(ledger.price_case) != set(cases) or set(ledger.experiment) != {"same_treatment", "reenroll"}
            or set(ledger.block) != set(range(1, blocks + 1))
            or set(ledger.inventory) != set(range(1, inventories + 1))):
        raise ValueError("Incomplete 24-program price or enrollment grid")
    fixed = ledger.experiment.eq("same_treatment")
    sensitive = ledger.limit.eq("budget") & ledger.cps.eq(590) & ~ledger.price_case.eq(DEFAULT_SCHEDULE)
    if (ledger.loc[fixed | ~sensitive, "changed_from_county"].any()
            or not ledger.changed_treatment.equals(ledger.changed_from_county)):
        raise ValueError("Only budget-limited 590 can change treatment from the county reference")
    data = ledger.loc[~fixed].copy()
    matched = data.limit.eq("matched")
    stops = data.stop_reason
    if (not stops.isin(["eligibility_exhausted", "budget_limit", "placement_limit"]).all()
            or (matched & stops.eq("budget_limit")).any() or (~matched & stops.eq("placement_limit")).any()
            or not data.loc[~matched, "overrun_usd"].eq(0).all()
            or data.loc[matched, "unspent_usd"].notna().any()):
        raise ValueError("Unexpected program stop or funding balance")
    data["exhausted"] = stops.eq("eligibility_exhausted")
    data["budget_stop"] = stops.eq("budget_limit")
    data["area_stop"] = stops.eq("placement_limit")
    keys = ["price_case", *OPTION]
    table = data.groupby(keys, sort=False).agg(
        plans=("inventory", "size"), changed_plans=("changed_from_county", "sum"),
        exhausted_eligible=("exhausted", "sum"), stopped_at_budget=("budget_stop", "sum"),
        stopped_at_area=("area_stop", "sum"), mean_fields=("count", "mean"), mean_acres=("acres", "mean"),
        mean_acre_change=("acre_change_from_county", "mean"), mean_public_usd=("public_usd", "mean"),
        mean_gross_usd=("gross_usd", "mean"), mean_residual_usd=("benchmark_residual_usd", "mean"),
        mean_unspent_usd=("unspent_usd", "mean")).reset_index()
    rates = [cases[r.price_case]["pricing"]["rates"][str(r.cps)] for r in table.itertuples()]
    table.insert(4, "payment_usd_ac", [r["public_usd_ac"] for r in rates])
    table.insert(5, "gross_usd_ac", [r["resource_usd_ac"] for r in rates])
    return table


def program_draws(ledger, annual, design, blocks):
    """Recover the balanced physical outcomes behind each payment schedule.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Checked accounts and native annual observations.
    design : Design
        Original inventory and scientific grid dimensions.
    blocks : int
        Number of independent decision blocks.

    Returns
    -------
    dict
        One verified annual grid per schedule. The evaluated inventory's price
        may differ from the current payment, which remains in the ledger.
    """
    # Costs on reused records belong to the study that evaluated them. Use
    # the physical hash to join, then check that the recorded study agrees.
    keys = [*PLAN, "physical_sha256", "evaluation_source"]
    selected = ledger.loc[ledger.experiment.eq("reenroll"), [*keys, "price_case", "evaluated_inventory_sha256"]]
    observations = annual.rename(columns={"inventory_sha256": "evaluated_inventory_sha256"})
    sizes = [blocks, design.inventories, design.landscapes, design.parameters, design.replicates]
    frames = {}
    for name, plans in selected.groupby("price_case", sort=False):
        data = plans.merge(observations, on=[*keys, "evaluated_inventory_sha256"], how="left",
                           validate="one_to_many").rename(columns={"evaluated_inventory_sha256": "inventory_sha256"})
        if data.isna().any().any() or list(data[CELL].nunique()) != sizes:
            raise ValueError("Missing paired annual records for the expanded comparison")
        _check_grid(data)
        frames[name] = data
    return frames


def program_blocks(ledger, annual, design, blocks):
    """Pair each booked plan with its own native outcome or an identical treatment.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Plan accounts and deduplicated annual observations including evaluated hashes.
    design : Design
        Original inventory and scientific grid dimensions.
    blocks : int
        Number of independent decision blocks.

    Returns
    -------
    pandas.DataFrame
        Block means and paired differences from the county program within each
        rule, limit, practice, scientific case and pollutant.
    """
    by = ["block", *OPTION, "case", "pollutant"]
    records = []
    for name, data in program_draws(ledger, annual, design, blocks).items():
        block = data.groupby(by, sort=False).avoided_kg_yr.agg(draws="size", mean_avoided_kg_yr="mean")
        records.append(block.reset_index().assign(price_case=name))
    result = pd.concat(records, ignore_index=True)
    base = result.loc[result.price_case.eq(DEFAULT_SCHEDULE), [*by, "mean_avoided_kg_yr"]]
    result = result.merge(base.rename(columns={"mean_avoided_kg_yr": "county_avoided_kg_yr"}),
                          on=by, how="left", validate="many_to_one")
    result["change_from_county_kg_yr"] = result.mean_avoided_kg_yr - result.county_avoided_kg_yr
    if not np.isfinite(result.change_from_county_kg_yr).all():
        raise ValueError("Missing county counterpart for a program block")
    return result[["price_case", *by, "draws", "mean_avoided_kg_yr", "county_avoided_kg_yr",
                   "change_from_county_kg_yr"]]


def write_programs(stage, source, design, blocks, cases, orders, ledger, annual, plans_only):
    """Save all program accounts and keep simulated outcomes separate from the price screen.

    Parameters
    ----------
    stage, source : pathlib.Path
        Staging directory and read-only decision review.
    design : Design
        Original grid and independent funding and area limits.
    blocks : int
        Number of independent repeats.
    cases : dict
        Selected public payments.
    orders, ledger, annual : pandas.DataFrame
        Shared queues, funded plans and retained annual results.
    plans_only : bool
        Omit all simulation outcomes for an enrollment-only run.
    """
    summary = program_summary(ledger, cases, blocks, design.inventories)
    summary.to_csv(stage / "programs.csv", index=False)
    write_screen(stage, source, design, cases, orders, ledger)
    if not plans_only:
        program_blocks(ledger, annual, design, blocks).to_csv(stage / "program_blocks.csv", index=False)


def read_program_tables(folder):
    """Load the booking and annual records without rounding unsigned seeds.

    Parameters
    ----------
    folder : pathlib.Path
        Folder containing the exported 24-program tables.

    Returns
    -------
    tuple
        Account table and distinct annual records.
    """
    ledger = pd.read_csv(folder / "accounting.csv", float_precision="round_trip")
    seeds = dict.fromkeys(["landscape_seed", "response_seed", "evaluation_seed"], str)
    annual = pd.read_csv(folder / "annual.csv.gz", dtype=seeds, float_precision="round_trip")
    return ledger, annual


def check_program_tables(folder, ledger, annual, design, blocks, cases, *, plans_only=False):
    """Recompute program coverage and block means from the exported records.

    Parameters
    ----------
    folder : pathlib.Path
        Directory with the cost tables.
    ledger, annual : pandas.DataFrame
        Bookings and retained annual observations.
    design : Design
        Scientific grid dimensions.
    blocks : int
        Independent complete repeats.
    cases : dict
        Verified pricing schedules.
    plans_only : bool
        Check an enrollment-only run without outcomes.
    """
    expected = {"programs.csv": program_summary(ledger, cases, blocks, design.inventories)}
    if plans_only:
        if not annual.empty or ledger.evaluation_source.notna().any():
            raise ValueError("Enrollment-only review cannot claim annual results")
    else:
        expected["program_blocks.csv"] = program_blocks(ledger, annual, design, blocks)
    for name, table in expected.items():
        try:
            pd.testing.assert_frame_equal(pd.read_csv(folder / name), table, check_dtype=False,
                                          rtol=1e-12, atol=1e-10)
        except AssertionError as exc:
            raise ValueError(f"Unexpected program results in {name}") from exc


def verify_programs(folder, meta):
    """Recheck each program's coverage and means against the exported records.

    Parameters
    ----------
    folder : pathlib.Path
        Cost review with verified file digests.
    meta : dict
        Saved grid, funding case and original decision settings.

    Returns
    -------
    tuple
        Verified plan accounts and retained annual observations.
    """
    design = Design(**meta["design"])
    original = Design(**meta["source_design"])
    if design != replace(original, payment_schedule=DEFAULT_SCHEDULE, nutrient_scenario=370):
        raise ValueError("The county reference must keep the original limits and simulation grid")
    ledger, annual = read_program_tables(folder)
    check_program_tables(folder, ledger, annual, design, meta["blocks"], meta["cases"], plans_only=meta["plans_only"])
    return ledger, annual
