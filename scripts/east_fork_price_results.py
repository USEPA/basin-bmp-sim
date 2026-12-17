"""Bind Fivemile prices to retained annual records and native decision summaries."""

from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import json
from math import fsum

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import placement_cents, usd_cents
from scripts.east_fork_cost_accounting import PLAN, account, physical_record
from scripts.east_fork_cost_checks import check_accounts
from scripts.east_fork_cost_effectiveness import comparison_tables, cost_tables
from scripts.east_fork_decision_metrics import run as decision_metrics
from scripts.east_fork_framework_results import scientific_draws
from scripts.east_fork_pilot_plans import DEFAULT_AREA_ACRES, TARGETS
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE
from scripts.east_fork_precision import PAIR, precision
from scripts.east_fork_programs import program_summary
from scripts.east_fork_stability import TOL, _check_grid, enrollment_comparisons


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


def _collect(case, block, strategy, folder, data, *, root, rates, bookings, rows):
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
        Per-practice payment and gross benchmark definitions.
    bookings : dict
        Unique physical plans across all four scientific cases.
    rows : list
        Output records, one per pollutant and evaluation.
    """
    rule, limit, code = strategy.split("_")
    code = int(code)
    experiment = data.configuration["experiment"]
    maps = experiment["parameter_draws"]["landscape_seed"]["values"]
    draws = scientific_draws(data, maps, experiment["parameter_sets"] // len(maps))
    rate = rates[str(code)]["public_usd_ha"]
    source = folder.relative_to(root).as_posix()
    for rid, inv in data.inventories.items():
        key = block, rule, limit, code, rid
        record = next(r for r in data.records if r["realization_id"] == rid)
        plan = _booking(inv, code, rate, record["inventory_sha256"])
        if plan != bookings.setdefault(key, plan):
            raise ValueError("Changed physical treatment across scientific cases")
    for record in data.records:
        key = block, rule, limit, code, record["realization_id"]
        inv, digest, physical = bookings[key]
        if record["inventory_sha256"] != digest or record["total_cost_usd"] != inv["total_cost_usd"]:
            raise ValueError("Annual result does not belong to its booking")
        parameter = record["parameter_set_id"]
        common = dict(zip(PLAN, key))
        common.update(case=case, parameter_set_id=parameter, replicate_id=record["replicate_id"],
                      **draws[parameter], evaluation_seed=str(record["evaluation_seed"]),
                      inventory_seed=str(record["inventory_seed"]), inventory_sha256=digest,
                      physical_sha256=physical, public_usd=inv["total_cost_usd"],
                      crop_ha=fsum(p["design"]["cost_quantity_ha"] for p in inv["placements"]),
                      run=source, run_manifest_sha256=data.manifest_sha256)
        for pol in TARGETS:
            pair = record["values"][pol + "_export"]["1"]
            rows.append(dict(**common, pollutant=pol, baseline_kg_yr=pair["baseline"],
                             scenario_kg_yr=pair["scenario"], avoided_kg_yr=-pair["change"]))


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
    # The historical East Fork contrast is higher CPS minus lower CPS.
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
    """Keep the historical comparison sign when moving between scientific cases.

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
        # The earlier scientific comparison orients each pair in the opposite order.
        summary = summary.rename(columns={"left_cps": "right_cps", "right_cps": "left_cps"})
        changes.append(summary.assign(price_case=name, gap=-summary["mean"], step_kg_yr=-summary.step_kg_yr))
    steps = pd.concat(changes, ignore_index=True)
    keys = ["price_case", *PAIR]
    _align(steps, gaps, keys, {"gap": "mean_kg_yr", "mcse_kg_yr": "mcse_kg_yr"})
    fields = ["previous", "step_kg_yr", "step_mcse_kg_yr", "step_reversals", "step_reversal_rate"]
    return gaps.join(steps.set_index(keys)[fields], on=keys, validate="one_to_one")


def _schedule(name, settings, *, root, output):
    """Read one complete payment schedule using the framework's retained results.

    Parameters
    ----------
    name, settings : str, dict
        Payment schedule and rates.
    root, output : pathlib.Path
        Completed studies and new decision summary directory.

    Returns
    -------
    tuple
        Verified plans, annual results and package summaries for one schedule.
    """
    folder = root / name
    rows, bookings = [], {}
    capture = partial(_collect, root=root, rates=settings["pricing"]["rates"], bookings=bookings, rows=rows)
    block, paired = decision_metrics(output / name, folder / "budget", folder / "enrollment",
                                     budget_usd=settings["budget_usd"], on_run=capture)
    frame = pd.DataFrame(rows)
    _check_grid(frame)
    return bookings, frame, block.assign(price_case=name), paired.assign(price_case=name)


def collect(root, output, schedules, *, all_programs=False, study_workers=1):
    """Collect a complete native cost experiment without selecting or altering fields.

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
    read = partial(_schedule, root=root, output=output)
    if study_workers == 1:
        results = list(map(read, schedules, schedules.values()))
    else:
        with ProcessPoolExecutor(max_workers=min(study_workers, len(schedules))) as pool:
            results = list(pool.map(read, schedules, schedules.values()))
    plans, annual, metrics, estimates = zip(*results)
    bookings, frames = dict(zip(schedules, plans)), dict(zip(schedules, annual))
    ledger = _accounts(bookings, schedules)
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
