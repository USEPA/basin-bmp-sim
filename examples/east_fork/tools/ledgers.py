"""Reconcile verified outcomes with fixed-treatment and new-enrollment accounts."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from importlib.metadata import version
from math import fsum, isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.common.money import cents_usd, placement_cents, usd_cents
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.cost_metrics import (
    COLUMNS,
    _blocks,
    comparison_tables,
    cost_tables,
    program_summary,
    validate_costs,
)
from examples.east_fork.tools.decisions import (
    PAIR,
    TOL,
    _check_grid,
    compare_programs,
    decision_rows,
    enrollment_comparisons,
    precision,
)
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.rates import (
    DEFAULT_AREA_ACRES,
    DEFAULT_SCHEDULE,
    price_settings,
)
from examples.east_fork.tools.records import CASES, PLAN, TARGETS
from examples.east_fork.tools.verify import _digest, _files, check_inputs, verify_review

REQUIRED = ("fixed_treatment.csv", "reenrollment.csv", "annual.csv.gz", "block_means.csv",
            "practice_gaps.csv", "cost_effectiveness.csv", "schedules.json", "primary_tp.csv")


def physical_record(inventory):
    """Keep the landscape, ordered designs, quantities, connections and treatment fractions.

    Parameters
    ----------
    inventory : dict
        Verified framework inventory.

    Returns
    -------
    dict
        Physical content only. Price, accounting totals and stop metadata are excluded.
    """
    return dict(landscape_sha256=inventory["landscape_sha256"],
                placements=[{k: v for k, v in p.items() if k != "cost_usd"} for p in inventory["placements"]])


def account(bookings, original, name, settings, experiment, area_limit):
    """Extend each per-hectare rate once per saved placement, rounding at the placement.

    Parameters
    ----------
    bookings, original : dict
        Booked inventories for this cohort and the source decision study.
    name : str
        Price case identifier.
    settings : dict
        Rates and independent budget for this price case.
    experiment : str
        Same treatment or re-enrollment.
    area_limit : float
        Independent acreage limit for the matched experiment.

    Returns
    -------
    pandas.DataFrame
        One cost record per plan, independent of response draws and pollutants.
    """
    if bookings.keys() != original.keys() or experiment not in ("same_treatment", "reenroll"):
        raise ValueError("Expected paired Fivemile cost experiments")
    rows = []
    for key, (inv, digest, physical) in bookings.items():
        _, _, limit, code, _ = key
        source, original_digest, original_physical = original[key]
        same = physical == original_physical
        if not same:
            a, b = physical_record(source), physical_record(inv)
            n = min(len(a["placements"]), len(b["placements"]))
            if (experiment == "same_treatment" or limit == "matched"
                    or a["landscape_sha256"] != b["landscape_sha256"]
                    or a["placements"][:n] != b["placements"][:n]):
                raise ValueError("Changed Fivemile treatment, landscape or common eligible prefix")
        rates = settings["pricing"]["rates"][str(code)]
        gross_rate = rates["resource_usd_ha"] * settings["gross_factor"]
        quantities = [p["design"]["cost_quantity_ha"] for p in inv["placements"]]
        public = sum(placement_cents([(rates["public_usd_ha"], ha)]) for ha in quantities)
        gross = sum(placement_cents([(gross_rate, ha)]) for ha in quantities)
        area = fsum(quantities)
        matched = limit == "matched"
        balance = usd_cents(settings["budget_usd"]) - public
        if matched and area > area_limit * ACRE_HA + 1e-9:
            raise ValueError("Matched treatment exceeds the acreage limit")
        if experiment == "reenroll" and (cents_usd(public) != inv["total_cost_usd"]
                                         or (not matched and balance < 0)):
            raise ValueError("Rebuilt public payment exceeds its cap or differs from booked cost")
        rows.append(dict(price_case=name, experiment=experiment, **dict(zip(PLAN, key)),
                         stop_reason=inv["stop_reason"], count=len(quantities), crop_ha=area, acres=area / ACRE_HA,
                         budget_usd=None if matched else settings["budget_usd"],
                         area_limit_acres=area_limit if matched else None,
                         booked_usd=inv["total_cost_usd"], public_usd=cents_usd(public), gross_usd=cents_usd(gross),
                         benchmark_residual_usd=cents_usd(gross - public), net_farm_usd=None,
                         unspent_usd=None if matched else cents_usd(max(0, balance)),
                         overrun_usd=None if matched else cents_usd(max(0, -balance)),
                         original_inventory_sha256=original_digest, inventory_sha256=digest,
                         physical_sha256=physical, changed_treatment=not same,
                         ordered_pids=" ".join(p["pid"] for p in inv["placements"])))
    return pd.DataFrame(rows)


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


def _booking(inv, code, rate, digest):
    """Check individual placement charges before counting a plan once.

    Parameters
    ----------
    inv : dict
        Verified physical inventory retained by the framework.
    code : int
        Expected practice.
    rate : float
        Public payment per hectare in the prepared study.
    digest : str
        Full inventory hash from its verified annual record.

    Returns
    -------
    tuple
        Original booking, inventory hash and price-independent treatment hash.
    """
    sites = set()
    for p in inv["placements"]:
        ha = p["design"]["cost_quantity_ha"]
        if (p["cps"] != code or p["pid"] in sites or p["design"]["family"] != "infield"
                or p["design"]["treated"] != [dict(pid=p["pid"], fraction=1.)]
                or usd_cents(p["cost_usd"]) != placement_cents([(rate, ha)])):
            raise ValueError("Unexpected Fivemile placement, practice or payment")
        sites.add(p["pid"])
    raw = json.dumps(physical_record(inv), sort_keys=True, separators=(",", ":"))
    return inv, digest, sha256(raw.encode()).hexdigest()


def _reuse_plan(source, target):
    """Accept a rebooked response only for the identical ordered treatment and physical draw.

    Parameters
    ----------
    source, target : tuple
        Verified retained plan and the regenerated plan at the target payment.

    Returns
    -------
    tuple
        The actual target booking after verifying its response can be shared.
    """
    if (source[0]["seed"] != target[0]["seed"] or source[2] != target[2]
            or physical_record(source[0]) != physical_record(target[0])):
        raise ValueError("Cannot reuse annual responses for a changed treatment or inventory seed")
    return target


def _collect(case, block, strategy, folder, data, *, root, rates, bookings, rows, projected=None):
    """Join the verified decision input to plan identity and signed annual endpoints.

    Parameters
    ----------
    case, strategy : str
        Scientific case and program name.
    block : int
        Independent replication number.
    folder, root : pathlib.Path
        Individual run directory and common run root.
    data : RetainedStreamResults
        The same detailed result used in the package decision analysis.
    rates : dict
        Per-schedule, per-practice payment definitions.
    projected : dict, optional
        Regenerated target-price bookings for the compact program comparison.
    bookings : dict
        Unique physical plans across all four scientific cases.
    rows : list
        Output records, one per pollutant and evaluation.
    """
    rule, limit, code = strategy.split("_")
    code = int(code)
    source = folder.relative_to(root)
    evaluated = source.parts[0]
    rate = rates[evaluated][str(code)]["public_usd_ha"]
    for rid, inv in data.inventories.items():
        key = block, rule, limit, code, rid
        record = next(r for r in data.records if r["realization_id"] == rid)
        plan = _booking(inv, code, rate, record["inventory_sha256"])
        if projected is not None:
            target = _reuse_plan(plan, projected[key])
            if evaluated == DEFAULT_SCHEDULE:
                plan = target
        if plan != bookings.setdefault(key, plan):
            raise ValueError("Changed physical treatment across scientific cases")
    for row in decision_rows(case, block, strategy, data):
        key = tuple(row[field] for field in PLAN)
        inv, digest, physical = bookings[key]
        rows.append(dict(row, run=source.as_posix(), physical_sha256=physical,
                         evaluated_price_case=evaluated, evaluated_inventory_sha256=row["inventory_sha256"],
                         evaluated_public_usd=row["public_usd"], inventory_sha256=digest,
                         public_usd=inv["total_cost_usd"]))


def _accounts(bookings, schedules):
    """Price county fields separately from each newly generated plan.

    Parameters
    ----------
    bookings : dict
        Verified plans by schedule, block, program and inventory ID.
    schedules : dict
        Payment, cap and resource settings used to generate each study.

    Returns
    -------
    pandas.DataFrame
        Two distinct accounts per price and physical draw.
    """
    county = bookings[DEFAULT_SCHEDULE]
    parts = []
    for name, settings in schedules.items():
        for key, (inv, _, _) in bookings[name].items():
            if key not in county or inv["seed"] != county[key][0]["seed"]:
                raise ValueError("Different physical draw across payment schedules")
        for mode, plans in (("same_treatment", county), ("reenroll", bookings[name])):
            frame = account(plans, county, name, settings, mode, DEFAULT_AREA_ACRES)
            frame["evaluated_price_case"] = DEFAULT_SCHEDULE if mode == "same_treatment" else name
            parts.append(frame)
    ledger = pd.concat(parts, ignore_index=True)
    base = ledger.loc[(ledger.price_case == DEFAULT_SCHEDULE) & (ledger.experiment == "reenroll")]
    baseline = base.set_index(PLAN, verify_integrity=True).acres.rename("county_acres")
    ledger = ledger.join(baseline, on=PLAN, validate="many_to_one")
    ledger["acre_change_from_county"] = ledger.acres - ledger.pop("county_acres")
    ledger["changed_from_county"] = ledger.changed_treatment
    matched = ledger.loc[ledger.limit == "matched"]
    if matched.groupby(["rule", "block", "inventory"]).ordered_pids.nunique().ne(1).any():
        raise ValueError("Matched programs must use identical ordered fields")
    return ledger


def _align(actual, reported, keys, columns):
    """Align native values to independent accounting checks and reject missing keys.

    Parameters
    ----------
    actual, reported : pandas.DataFrame
        Results of the accounting checks and the package summaries.
    keys : list of str
        Unique comparison or program key.
    columns : dict
        Accounting output columns and matching standard report columns.
    """
    index = actual.set_index(keys, verify_integrity=True).index
    native = reported.set_index(keys, verify_integrity=True)
    if len(native) != len(index) or not index.isin(native.index).all():
        raise ValueError("Incomplete framework and cost comparison keys")
    aligned = native.reindex(index)
    for column, source in columns.items():
        values = aligned[source].to_numpy(dtype=float)
        if not np.allclose(actual[column].astype(float), values, atol=1e-9, rtol=1e-10,
                           equal_nan=column == "mcse_kg_yr"):
            raise ValueError(f"Framework and accounting disagree on {column}")
        actual[column] = values


def reconcile(ledger, frames, schedules, metrics, estimates):
    """Use the standard means and errors while preserving the East Fork cost estimand.

    Parameters
    ----------
    ledger : pandas.DataFrame
        Fixed and re-enrolled cost accounts.
    frames : dict
        Complete signed annual observations grouped by payment.
    schedules : dict
        Price schedules for the experiment.
    metrics, estimates : pandas.DataFrame
        Framework block summaries and independent-replication estimates.

    Returns
    -------
    tuple
        Program ratios, practice contrasts and checked block means.
    """
    rankings, gaps, blocks = comparison_tables(ledger, frames, schedules)
    keys = ["price_case", "case", "pollutant"]
    for frame in (rankings, blocks):
        frame["strategy"] = frame.rule + "_" + frame.limit + "_" + frame.cps.astype(str)
    _align(blocks, metrics, [*keys, "block", "strategy"],
           {"avoided_kg_yr": "mean_avoided_kg_yr", "public_usd": "mean_public_usd"})
    # Calculate ratio uncertainty from the package's checked block means.
    table, gaps, blocks = cost_tables(rankings, gaps, blocks, schedules)
    individual = estimates[estimates.right == ""].rename(columns={"left": "strategy"})
    _align(table, individual, [*keys, "strategy"],
           {"mean_avoided_kg_yr": "mean_avoided_kg_yr", "mcse_kg_yr": "mcse_kg_yr"})
    # Average the equally sized blocks once. A missing dollar limit stays blank.
    group = [*keys, "strategy"]
    if metrics.groupby(group)[["target_kg_yr", "n_evaluations", "n_inventories"]].nunique().ne(1).any().any():
        raise ValueError("Inconsistent targeting or replication design")
    decisions = metrics.groupby(group)[["target_kg_yr", "target_fraction", "affordable_fraction",
                                       "joint_fraction"]].mean()
    table = table.join(decisions, on=group, validate="one_to_one")
    # The native reports pair lower CPS minus higher CPS in avoided mass.
    # Report higher CPS minus lower CPS throughout the comparison.
    pairs = estimates[estimates.right != ""].copy()
    lower = pairs.left < pairs.right
    pairs["lower"] = pairs.left.where(lower, pairs.right)
    pairs["higher"] = pairs.right.where(lower, pairs.left)
    pairs["gap"] = pairs.mean_avoided_kg_yr.where(~lower, -pairs.mean_avoided_kg_yr)
    prefix = gaps.rule + "_" + gaps.limit + "_"
    gaps["lower"] = prefix + gaps.right_cps.astype(str)
    gaps["higher"] = prefix + gaps.left_cps.astype(str)
    _align(gaps, pairs, [*keys, "lower", "higher"], {"mean_kg_yr": "gap", "mcse_kg_yr": "mcse_kg_yr"})
    gaps.drop(columns=["lower", "higher"], inplace=True)
    for basis in ("public", "gross"):
        denominator = table.mean_avoided_kg_yr.where(table.mean_avoided_kg_yr > TOL)
        ratio = table[f"mean_{basis}_usd"] / denominator
        if not np.allclose(table[f"{basis}_usd_kg"], ratio, equal_nan=True, atol=1e-9, rtol=1e-10):
            raise ValueError("Cost per kg disagrees with the signed mean reduction")
    return table, gaps, blocks


def _case_changes(frames, gaps):
    """Keep the comparison sign when moving between scientific cases.

    Parameters
    ----------
    frames : dict
        Annual records for each payment schedule.
    gaps : pandas.DataFrame
        Higher CPS minus lower CPS in avoided mass, verified against the package.

    Returns
    -------
    pandas.DataFrame
        Paired gaps with adjacent-case changes and strict rank reversals.
    """
    changes = []
    for name, data in frames.items():
        summary, _, _ = precision(data)
        # Decision precision uses lower CPS minus higher CPS. Reverse it to match the cost tables.
        summary = summary.rename(columns={"left_cps": "right_cps", "right_cps": "left_cps"})
        changes.append(summary.assign(price_case=name, gap=-summary["mean"], step_kg_yr=-summary.step_kg_yr))
    steps = pd.concat(changes, ignore_index=True)
    keys = ["price_case", *PAIR]
    _align(steps, gaps, keys, {"gap": "mean_kg_yr", "mcse_kg_yr": "mcse_kg_yr"})
    fields = ["previous", "step_kg_yr", "step_mcse_kg_yr", "step_reversals", "step_reversal_rate"]
    return gaps.join(steps.set_index(keys)[fields], on=keys, validate="one_to_one")


def _check_reuse_inputs(reference, target):
    """Require identical scientific files, strategy inputs, masks, IDs, seeds and analysis.

    Only the payment tables and the separate reduced work list may differ. All original
    studies remain available to reconstruct the target plan with the native generator.

    Parameters
    ----------
    reference, target : pathlib.Path
        Prepared county inputs and the higher-payment schedule being reconciled.
    """
    base, offer = _files(reference), _files(target)
    for case in CASES:
        changed = f"budget/changed_{case}.yaml"
        if changed in offer:
            study = yaml.safe_load((reference / f"budget/study_{case}.yaml").read_bytes())
            study["strategies"] = [r for r in study["strategies"] if r["name"].endswith("_budget_590")]
            study["independent_replications"]["comparisons"] = []
            if yaml.safe_load((target / changed).read_bytes()) != study:
                raise ValueError("Unexpected input change in the reduced 590 budget study")
            del offer[changed]
    if base.keys() != offer.keys() or any(base[k] != offer[k] for k in base if Path(k).name != "payments.csv"):
        raise ValueError("Cannot reuse annual responses with different scientific or enrollment inputs")


def _schedule(name, settings, *, root, output, rates, reuse):
    """Read one complete payment schedule using the framework's retained results.

    Parameters
    ----------
    name, settings : str, dict
        Payment schedule and rates.
    root, output : pathlib.Path
        Completed studies and new decision summary directory.
    rates : dict
        Public payments by schedule.
    reuse : set
        Schedules with fresh budget-limited 590 runs and shared county controls.

    Returns
    -------
    tuple
        Verified plans, annual results and package summaries for one schedule.
    """
    folder = root / name
    rows, bookings = [], {}
    changed, projected = None, None
    if name in reuse:
        from examples.east_fork.tools.prices import _project

        inputs = root.parent / "inputs"
        _check_reuse_inputs(inputs / DEFAULT_SCHEDULE, inputs / name)
        projected, _ = _project(inputs / name, settings, CASES[0])
        changed, folder = folder / "budget", root / DEFAULT_SCHEDULE
    capture = partial(_collect, root=root, rates=rates, bookings=bookings, rows=rows, projected=projected)
    block, paired = compare_programs(output / name, folder / "budget", folder / "enrollment",
                                     budget_usd=settings["budget_usd"], on_run=capture, replacements=changed)
    frame = pd.DataFrame(rows)
    _check_grid(frame)
    if projected is not None:
        if projected.keys() != bookings.keys():
            raise ValueError("Incomplete re-enrollment verification")
        # Matched 590 has no affordability threshold. Its funded area is unchanged but
        # its mean booked payment must be reported at the new rate. Keep both values.
        block["evaluated_mean_public_usd"] = block.mean_public_usd
        for rule in set(frame.rule):
            strategy = f"{rule}_matched_590"
            for b in set(frame.block):
                amounts = [item[0]["total_cost_usd"] for key, item in bookings.items()
                           if key[:4] == (b, rule, "matched", 590)]
                block.loc[(block.block == b) & (block.strategy == strategy), "mean_public_usd"] = (
                    fsum(amounts) / len(amounts))
        block.to_csv(output / name / "block_metrics.csv", index=False)
    return bookings, frame, block.assign(price_case=name), paired.assign(price_case=name)


def collect(root, output, schedules, *, all_programs=False, study_workers=1):
    """Collect a complete cost comparison and verify the enrollment behind any reused effects.

    Parameters
    ----------
    root : pathlib.Path
        Parent of the completed runs by payment schedule.
    output : pathlib.Path
        New decision metrics destination.
    schedules : dict
        Applied price definitions and spending limits.
    all_programs : bool, optional
        Require all 24 programs and perform the county 590 sensitivity checks.
    study_workers : int, optional
        Maximum parallel readers for separate schedules.

    Returns
    -------
    tuple
        Accounts, annual tables, cost estimates, paired differences and block means.
    """
    reuse = {name for name in schedules if (root.parent / "inputs" / name / "budget/changed_stochastic.yaml").exists()}
    if reuse and (not all_programs or reuse != set(schedules) - {DEFAULT_SCHEDULE}):
        raise ValueError("Incomplete expanded price design")
    rates = {name: item["pricing"]["rates"] for name, item in schedules.items()}
    read = partial(_schedule, root=root, output=output, rates=rates, reuse=reuse)
    if study_workers == 1:
        results = list(map(read, schedules, schedules.values()))
    else:
        with ProcessPoolExecutor(max_workers=min(study_workers, len(schedules))) as pool:
            results = list(pool.map(read, schedules, schedules.values()))
    plans, annual, metrics, estimates = zip(*results)
    bookings, frames = dict(zip(schedules, plans)), dict(zip(schedules, annual))
    ledger = _accounts(bookings, schedules)
    shared = ledger.price_case.isin(reuse) & ~((ledger.limit == "budget") & (ledger.cps == 590))
    ledger.loc[shared, "evaluated_price_case"] = DEFAULT_SCHEDULE
    if all_programs:
        design = dict(public_budget_usd=schedules[DEFAULT_SCHEDULE]["budget_usd"],
                      area_limit_acres=DEFAULT_AREA_ACRES)
        check_accounts(ledger, design, schedules)
        programs = program_summary(ledger, schedules, ledger.block.nunique(), ledger.inventory.nunique())
        programs.to_csv(output.parent / "programs.csv", index=False)
        comparisons = [enrollment_comparisons(data).assign(price_case=name) for name, data in frames.items()]
        pd.concat(comparisons, ignore_index=True).to_csv(output.parent / "enrollment_comparisons.csv", index=False)
    elif set(ledger.rule) != {"uniform"} or set(ledger.limit) != {"budget", "matched"}:
        raise ValueError("Expected exactly six uniform programs")
    table, gaps, blocks = reconcile(ledger, frames, schedules, pd.concat(metrics, ignore_index=True),
                                     pd.concat(estimates, ignore_index=True))
    return ledger, frames, table, _case_changes(frames, gaps), blocks


def _mode(schedules):
    """Recognize the entire funding design, including the unrounded per-acre rates.

    Parameters
    ----------
    schedules : dict
        Exact payment and resource settings stored with the prepared studies.

    Returns
    -------
    str
        Name of the selected experiment.
    """
    for name, options in (("all_programs", dict(all_programs=True)),
                          ("nutrient_prices", dict(nutrient_prices=True)), ("funding", {})):
        if schedules == price_settings(**options):
            return name
    raise ValueError("The saved prices differ from the East Fork schedules")


def _study_inputs(plan, relative, prepared):
    """Match portable input files to the hashes actually consumed by the native studies.

    Parameters
    ----------
    plan : dict
        Verified framework study plan.
    relative : pathlib.Path
        Top-level study directory within the completed run tree.
    prepared : dict
        Digests indexed by path within the prepared input tree.
    """
    files = list(plan["configuration_sha256"].items())
    files.extend((a["path"], a["sha256"]) for group in plan["assets"].values() for a in group)
    for source, digest in files:
        # Each prepared study keeps all inputs in a single portable directory.
        filename = source.replace("\\", "/").split("/")[-1]
        key = (relative.parent / filename).as_posix()
        if prepared.get(key) != digest:
            raise ValueError(f"Study differs from the prepared input {key}")


def _studies(runs, decisions, schedules, prepared):
    """Check each parent report against the joined analysis and bind the study manifests.

    Parameters
    ----------
    runs, decisions : pathlib.Path
        Completed native studies and summaries containing all alternatives.
    schedules, prepared : dict
        Applied payments by name and digests of the prepared inputs.

    Returns
    -------
    dict
        Digests of completed studies and their replication reports.
    """
    digests = {}
    for name in schedules:
        for case in CASES:
            root = runs / name / "budget" / case
            report = root / "report"
            combined = json.loads((decisions / name / f"{case}.json").read_bytes())
            source = json.loads((report / "replication_summary.json").read_bytes())
            subset = [r for r in combined["estimates"] if "_budget_" in r["left"]]
            if f"{name}/budget/changed_{case}.yaml" in prepared:
                subset = [r for r in subset if r["left"].endswith("_590") and r["right"] is None]
            if subset != source["estimates"]:
                raise ValueError("Budget estimates differ from the native replication report")
            manifest = json.loads((report / "report_manifest.json").read_bytes())
            for key, path in (("study_manifest", root / "study_manifest.json"),
                              ("replication_summary", report / "replication_summary.json"),
                              ("replication_estimates", report / "replication_estimates.csv")):
                if manifest[key + "_sha256"] != _digest(path):
                    raise ValueError("Changed budget report")
            marker = report / "report_manifest.json"
            digests[marker.relative_to(runs).as_posix()] = _digest(marker)
    for path in runs.rglob("study_manifest.json"):
        plan, _ = load_completed_study(path.parent)
        relative = path.parent.relative_to(runs)
        if "replications" not in relative.parts:
            _study_inputs(plan, relative, prepared)
        digests[path.relative_to(runs).as_posix()] = _digest(path)
    return digests


def _publish(folder, schedules, mode, prepared, ledger, frames, table, gaps, blocks, *, studies, holdout):
    """Keep annual observations separate from price-only accounting and signed ratios.

    Parameters
    ----------
    folder : pathlib.Path
        Temporary report directory containing the completed decision summaries.
    schedules : dict
        Price settings used in the studies.
    mode : str
        Funding, nutrient payment or expanded comparison.
    prepared, studies : dict
        Digests of the inputs and completed study manifests.
    holdout : pathlib.Path or None
        Optional independent predictions and costs, checked without model fitting.
    ledger, table, gaps, blocks : pandas.DataFrame
        Plan accounts, cost estimates, paired contrasts and block means.
    frames : dict
        Checked annual records for each independently executed price schedule.
    """
    annual = pd.concat([frame.assign(price_case=name) for name, frame in frames.items()], ignore_index=True)
    annual.to_csv(folder / "annual.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    primary = gaps.query("case == 'susceptible' and pollutant == 'TP' and limit == 'budget' "
                         "and left_cps == 590 and right_cps == 329")
    for name, frame in (("fixed_treatment", ledger[ledger.experiment == "same_treatment"]),
                        ("reenrollment", ledger[ledger.experiment == "reenroll"]),
                        ("cost_effectiveness", table), ("practice_gaps", gaps),
                        ("block_means", blocks), ("primary_tp", primary)):
        frame.to_csv(folder / f"{name}.csv", index=False)
    (folder / "schedules.json").write_text(json.dumps(schedules, indent=2) + "\n", encoding="utf-8")
    digest = _digest(holdout) if holdout is not None else None
    evidence, validation = validate_costs(holdout)
    if holdout is not None and _digest(holdout) != digest:
        raise ValueError("Holdout file changed during scoring")
    validation.to_csv(folder / "validation.csv", index=False)
    pd.DataFrame(columns=COLUMNS).to_csv(folder / "holdout_template.csv", index=False)
    meta = dict(source="native East Fork studies", mode=mode, reference=DEFAULT_SCHEDULE, prepared=prepared,
                studies=studies, packages={p: version(p) for p in ("numpy", "pandas")},
                blocks=int(annual.block.nunique()), inventories_per_block=int(annual.inventory.nunique()),
                evaluations=len(annual) // len(TARGETS), holdout_sha256=digest,
                holdout_records=len(evidence), validation_status="scored" if len(evidence) else "pending",
                annual_unit="kg/yr at crop source", positive_gap="more mass avoided by the left practice",
                cost_basis="mean dollars divided by mean signed avoided mass", inputs=check_inputs(),
                results=_files(folder))
    if "evaluated_price_case" in annual:
        executed = annual.price_case.eq(annual.evaluated_price_case).sum() // len(TARGETS)
        meta["native_evaluations"] = int(executed)
        meta["reused_evaluations"] = meta["evaluations"] - int(executed)
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def report(root, study_workers=1, *, holdout=None):
    """Publish a new report from completed runs without rerunning the annual model.

    Parameters
    ----------
    root : pathlib.Path
        Experiment with the original inputs and completed runs.
    study_workers : int, optional
        Upper bound on independent schedule readers.
    holdout : pathlib.Path, optional
        Independent cost predictions and observations for validation.
    """
    destination = root / "report"
    if destination.exists():
        raise FileExistsError(destination)
    prepared = _files(root / "inputs")
    settings = json.loads((root / "inputs/rates.json").read_bytes())
    mode = _mode(settings)
    with TemporaryDirectory(dir=root) as scratch:
        stage = Path(scratch) / "report"
        values = collect(root / "runs", stage / "decisions", settings, all_programs=mode == "all_programs",
                         study_workers=study_workers)
        studies = _studies(root / "runs", stage / "decisions", settings, prepared)
        if prepared != _files(root / "inputs"):
            raise ValueError("Prepared inputs changed during reporting")
        _publish(stage, settings, mode, prepared, *values, studies=studies, holdout=holdout)
        verify_review(stage, REQUIRED)
        stage.rename(destination)


def verify(root):
    """Verify the report and the identity of every contributing strategy run.

    Parameters
    ----------
    root : pathlib.Path
        Complete saved native experiment.
    """
    folder = root / "report"
    verify_review(folder, REQUIRED)
    meta = json.loads((folder / "manifest.json").read_bytes())
    if "holdout_records" in meta:
        scores = pd.read_csv(folder / "validation.csv")
        if (scores.n.sum() != meta["holdout_records"]
                or meta["validation_status"] != ("scored" if len(scores) else "pending")
                or (len(scores) and not meta["holdout_sha256"])):
            raise ValueError("Inconsistent holdout evidence")
    if meta["prepared"] != _files(root / "inputs"):
        raise ValueError("Changed prepared inputs")
    schedules = json.loads((folder / "schedules.json").read_bytes())
    if schedules != json.loads((root / "inputs/rates.json").read_bytes()):
        raise ValueError("Prepared and reported price schedules differ")
    if (_mode(schedules) != meta["mode"]
            or meta["studies"] != _studies(root / "runs", folder / "decisions", schedules, meta["prepared"])):
        raise ValueError("Changed study or payment design")
    index = pd.read_csv(folder / "annual.csv.gz", usecols=["run", "run_manifest_sha256"]).drop_duplicates()
    runs = (root / "runs").resolve()
    for row in index.itertuples(index=False):
        path = (runs / row.run).resolve()
        if not path.is_relative_to(runs):
            raise ValueError("Unexpected East Fork run path")
        _, _, digest = load_streaming_summary(path)
        if digest != row.run_manifest_sha256:
            raise ValueError("Changed East Fork run")


def sizing(gaps, pollutant, target):
    """Estimate the number of fresh independent blocks for a selected absolute MCSE.

    Parameters
    ----------
    gaps : pandas.DataFrame
        Verified paired practice gaps with independent-block standard deviations.
    pollutant : str
        One of TN, TP or TSS.
    target : float
        Requested MCSE in kg/yr, for planning only.

    Returns
    -------
    pandas.DataFrame
        Paired projections at unchanged block dimensions. No extrapolation from zero spread.
    """
    if pollutant not in TARGETS or not isfinite(target) or target <= 0:
        raise ValueError("Choose TN, TP or TSS and a positive finite MCSE in kg/yr")
    keys = ["price_case", "case", "pollutant", "rule", "limit", "left_cps", "right_cps",
            "blocks", "draws", "sd_kg_yr", "mcse_kg_yr"]
    rows = gaps.loc[gaps.pollutant.eq(pollutant), keys].copy()
    rows["target_mcse_kg_yr"] = target
    counts = [_blocks(sd ** 2, target) if sd > TOL else None for sd in rows.sd_kg_yr]
    rows["fresh_blocks"] = pd.array(counts, dtype="Int64")
    rows["pair_evaluations"] = pd.array(
        [None if n is None else n * 2 * (d // b) for n, d, b in zip(counts, rows.draws, rows.blocks)], dtype=object)
    return rows


def main():
    """Join completed native runs, verify a prior review or size paired replications."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="experiment directory with inputs/ and runs/")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--holdout", type=Path, help="optional independent cost observations for a new report")
    group.add_argument("--verify", action="store_true", help="check published tables and underlying databases")
    group.add_argument("--plan", nargs=2, metavar=("POLLUTANT", "MCSE"),
                       help="print fresh block projections in CSV for a target MCSE in kg/yr")
    parser.add_argument("--readers", type=int, default=1)
    args = parser.parse_args()
    root = args.output.resolve()
    if args.readers < 1 or ((args.verify or args.plan) and args.readers != 1):
        parser.error("Use a positive reader count only for new reports")
    if args.verify or args.plan:
        verify(root)
        if args.plan:
            gaps = pd.read_csv(root / "report/practice_gaps.csv", float_precision="round_trip")
            print(sizing(gaps, args.plan[0], float(args.plan[1])).to_csv(index=False), end="")
        return
    report(root, args.readers, holdout=args.holdout)
    print(root / "report/primary_tp.csv")


if __name__ == "__main__":
    main()
