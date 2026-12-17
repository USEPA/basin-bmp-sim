"""Compare Fivemile nutrient payments at a fixed public budget and fixed response model."""

from copy import deepcopy

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import usd_cents
from scripts.east_fork_cost_accounting import PLAN
from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_price_screen import crossings, screen_block
from scripts.east_fork_stability import CELL, TOL, decision_errors
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE, resolve_pricing


def nutrient_cases(budget):
    """Vary the 590 public payment while retaining county 329, 340 and synthetic-only costs.

    Parameters
    ----------
    budget : float
        Same public limit for every budget program.

    Returns
    -------
    dict
        County reference and five single-rate sensitivities with their payment basis.
    """
    county = resolve_pricing()
    alternative = resolve_pricing(DEFAULT_SCHEDULE, 369)["rates"]["590"]
    # Ohio EPA draft East Fork TMDL, Table 29, HUC12 050902021102.
    # Keep the pooled obligation ratio unrounded until each placement is booked.
    history = dict(obligated_usd=264227, acres=8260.8, huc12="050902021102")
    rates = [
        ("price_2800", 28., "illustrative", {}),
        ("price_2864", 28.64, "archived analytical crossing", {}),
        ("price_2900", 29., "illustrative", {}),
        ("fivemile_ratio", history["obligated_usd"] / history["acres"], "Ohio EPA draft TMDL Table 29", history),
        ("nutrient_369", alternative["public_usd_ac"], "Ohio EQIP S46 scenario 369",
         dict(s46_pages=alternative["s46_pages"])),
    ]
    cases = {DEFAULT_SCHEDULE: dict(pricing=county, budget_usd=budget, gross_factor=1.)}
    for name, rate, basis, evidence in rates:
        pricing = deepcopy(county)
        pricing.update(nutrient_price_only=True, public_basis="County standard with 590 payment override")
        row = pricing["rates"]["590"]
        row.pop("s46_pages")
        row.update(public_usd_ac=rate, public_usd_ha=rate / ACRE_HA,
                   payment_override=dict(basis=basis, **evidence))
        cases[name] = dict(pricing=pricing, budget_usd=budget, gross_factor=1.)
    return cases


def _check_areas(screen, ledger, cases):
    """Reconcile the analytical screen against independently booked, whole-field plans.

    Parameters
    ----------
    screen, ledger : pandas.DataFrame
        All cent-by-cent enrollments and verified accounts at the selected rates.
    cases : dict
        Selected county and sensitivity payments.
    """
    fixed = ledger.limit.eq("matched") | ledger.cps.ne(590)
    if ledger.loc[fixed, "changed_from_county"].any():
        raise ValueError("A nutrient payment changed a matched plan or another practice")
    budget = ledger.loc[ledger.experiment.eq("reenroll") & ledger.limit.eq("budget")]
    keys = ["rule", "block", "inventory"]
    areas = budget.pivot(index=["price_case", *keys], columns="cps", values="crop_ha")
    grid = screen.loc[screen.rule.isin(budget.rule)].set_index(["price_cents", *keys])
    for name, settings in cases.items():
        if name == "fivemile_ratio":
            continue  # The ratio is deliberately off the integer-cent grid.
        cents = usd_cents(settings["pricing"]["rates"]["590"]["public_usd_ac"])
        actual = areas.loc[name, [329, 590]].sort_index()
        expected = grid.loc[cents, ["ha_329", "ha_590"]].sort_index()
        if not actual.index.equals(expected.index) or not np.allclose(actual, expected, rtol=0, atol=1e-8):
            raise ValueError(f"Analytical area differs from booked enrollment for {name}")


def _direction(contrast, mcse, blocks):
    """Flag a fragile sign without treating a screening rule as a significance test.

    Parameters
    ----------
    contrast, mcse : float
        Mean paired 590 minus 329 difference and between-block Monte Carlo error.
    blocks : pandas.Series
        One mean gap per independent block.

    Returns
    -------
    str
        Descriptive direction only when the gap clears two errors and keeps
        its sign after omitting any single block.
    """
    if len(blocks) < 2 or not np.isfinite(mcse) or abs(contrast) <= max(TOL, 2 * mcse):
        return "unresolved"
    omitted = (blocks.sum() - blocks) / (len(blocks) - 1)
    if (omitted * np.sign(contrast) <= TOL).any():
        return "unresolved"
    return "favors_590" if contrast > 0 else "favors_329"


def tp_contrasts(ledger, annual, cases, design):
    """Pair avoided TP within each draw and changes in that gap against county standard.

    Parameters
    ----------
    ledger, annual : pandas.DataFrame
        Accounts and deduplicated, verified retained evaluations.
    cases : dict
        Selected payment settings.
    design : Design
        Source design with its original rates and dimensions.

    Returns
    -------
    tuple of pandas.DataFrame
        Overall comparisons and their independent block observations. The
        source is a separate check because its other practices can also differ.
    """
    keys = [*PLAN, "physical_sha256"]
    plans = ledger.loc[ledger.limit.eq("budget") & ledger.cps.isin([329, 590])]
    source = plans.loc[plans.price_case.eq(DEFAULT_SCHEDULE) & plans.experiment.eq("same_treatment")]
    selected = pd.concat([source.assign(price_case="source"), plans.loc[plans.experiment.eq("reenroll")]])
    tp = annual.loc[annual.pollutant.eq("TP") & annual.limit.eq("budget") & annual.cps.isin([329, 590])]
    samples = selected[["price_case", *keys]].merge(tp, how="left", on=keys)
    grid = samples.pivot(index=[*CELL, "case"], columns=["price_case", "cps"], values="avoided_kg_yr")
    rates = {"source": resolve_pricing(design.payment_schedule, design.nutrient_scenario)}
    rates.update({name: settings["pricing"] for name, settings in cases.items()})
    counts = [ledger.block.nunique(), design.inventories, design.landscapes, design.parameters, design.replicates]
    if (list(grid.index.to_frame(index=False)[CELL].nunique()) != counts or len(grid) != np.prod(counts) * len(CASES)
            or set(grid.index.get_level_values("case")) != set(CASES)
            or set(grid.columns) != {(name, cps) for name in rates for cps in (329, 590)}
            or not np.isfinite(grid.to_numpy()).all()):
        raise ValueError("Incomplete paired TP grid for the selected payments")
    gaps = grid.xs(590, axis=1, level="cps") - grid.xs(329, axis=1, level="cps")
    rows, observations = [], []
    for case in CASES:
        paired = gaps.xs(case, level="case")
        for name, pricing in rates.items():
            labels = dict(case=case, price_case=name,
                          public_590_usd_ac=pricing["rates"]["590"]["public_usd_ac"],
                          public_329_usd_ac=pricing["rates"]["329"]["public_usd_ac"])
            values = pd.DataFrame(dict(gap_kg_yr=paired[name], change_kg_yr=paired[name] - paired[DEFAULT_SCHEDULE]))
            errors = decision_errors(values)
            blocks = values.groupby(level="block").mean()
            observations.append(blocks.reset_index().assign(**labels))
            mean = blocks.gap_kg_yr.mean()
            rows.append(dict(**labels, blocks=len(blocks), draws=len(values), gap_kg_yr=mean,
                             mcse_kg_yr=errors.gap_kg_yr,
                             direction=_direction(mean, errors.gap_kg_yr, blocks.gap_kg_yr),
                             change_kg_yr=blocks.change_kg_yr.mean(), change_mcse_kg_yr=errors.change_kg_yr))
    return pd.DataFrame(rows), pd.concat(observations, ignore_index=True)


def write_screen(stage, source, design, cases, orders, ledger):
    """Check the price screen against the booked rules and save conditional expectations.

    Parameters
    ----------
    stage, source : pathlib.Path
        Staged cost comparison and verified decision review.
    design : Design
        Root design with the common public cap.
    cases : dict
        Selected nutrient payment scenarios.
    orders, ledger : pandas.DataFrame
        Verified common offers and accounts.
    """
    screens = []
    for block, queues in orders.groupby("block"):
        fields = pd.read_csv(source / f"block_{block}" / "fields.csv", float_precision="round_trip")
        screens.append(screen_block(fields, queues, block, design.public_budget_usd))
    screen = pd.concat(screens, ignore_index=True)
    _check_areas(screen, ledger, cases)
    screen.to_csv(stage / "price_screen.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    crossings(screen).to_csv(stage / "crossings.csv", index=False)


def write_sensitivity(stage, source, design, cases, orders, ledger, annual, plans_only):
    """Write conditional expectations separately from the packaged model's TP results.

    Parameters
    ----------
    stage, source : pathlib.Path
        Staged cost comparison and verified decision review.
    design : Design
        Root design with the common public cap.
    cases : dict
        Six selected nutrient payment scenarios.
    orders, ledger, annual : pandas.DataFrame
        Verified common offers, accounts and native annual outcomes.
    plans_only : bool
        Omit simulation contrasts when new enrollments have no evaluations.
    """
    write_screen(stage, source, design, cases, orders, ledger)
    if not plans_only:
        contrasts, blocks = tp_contrasts(ledger, annual, cases, design)
        contrasts.to_csv(stage / "tp_contrasts.csv", index=False)
        blocks.to_csv(stage / "tp_block_contrasts.csv", index=False)
