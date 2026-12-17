"""Reprice saved Fivemile treatments and re-enroll the same offers under alternative payments."""

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import yaml

from scripts import east_fork_decisions as decisions
from scripts.east_fork_cost_accounting import PLAN, STRESS, account, price_cases, read_bookings
from scripts.east_fork_decision_inputs import CASES, saved_block_design
from scripts.east_fork_framework_plans import publish_plans
from scripts.east_fork_framework_results import OPTION, read_cases
from scripts.east_fork_nutrient_prices import nutrient_cases, write_sensitivity
from scripts.east_fork_pilot_plans import Design, candidate_table, draw_offers, plans
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE, STATEWIDE, resolve_pricing
from scripts.east_fork_programs import PROGRAM_NAMES, program_cases, verify_programs, write_programs
from scripts.east_fork_review import _digest, _files, check_inputs, verify_review
from scripts.east_fork_stability import CELL, _check_grid


PHYSICAL = [*PLAN, "physical_sha256"]
DRAW = [*CELL, *OPTION, "case", "pollutant"]
SEEDS = ["landscape_seed", "response_seed", "evaluation_seed"]
GROUP = ["price_case", "experiment", *OPTION]
GZIP = {"method": "gzip", "mtime": 0}
PREVIEW = Design(seed=12701, inventories=1, landscapes=1, parameters=1, replicates=1, payment_schedule=STATEWIDE)


def _read(path):
    """Read a recorded design or manifest.

    Parameters
    ----------
    path : pathlib.Path
        UTF-8 JSON file.

    Returns
    -------
    dict
        Saved settings.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def _reference(source):
    """Accept complete decision reviews, including the historical statewide review.

    Parameters
    ----------
    source : pathlib.Path
        Original saved decision study.

    Returns
    -------
    tuple
        Manifest, design and validated annual records.
    """
    decisions.verify(source)
    meta = _read(source / "manifest.json")
    if "summary_of" in meta:
        raise ValueError("Use a complete decision review with saved inventories, not a compact summary")
    design = Design(**{"payment_schedule": STATEWIDE, **meta["design"]})
    data = pd.read_csv(source / "evaluations.csv", dtype=dict.fromkeys(SEEDS, str), float_precision="round_trip")
    _check_grid(data)
    sizes = [meta["blocks"], design.inventories, design.landscapes, design.parameters, design.replicates]
    if list(data[CELL].nunique()) != sizes or meta["all_strategies"] != (data.rule.nunique() > 1):
        raise ValueError("Saved Fivemile design disagrees with the evaluation grid")
    return meta, design, data


def _cohort(source, spec, block, reference):
    """Recover the same candidates, queues and prior-use masks once per independent block.

    Parameters
    ----------
    source : pathlib.Path
        Saved block directory.
    spec : Design
        Independently seeded decision design for this block.
    block : int
        One-based independent repeat.
    reference : pandas.DataFrame
        Annual results for the original selections.

    Returns
    -------
    tuple
        Candidate units, reusable offers, audit table, verified bookings and program names.
    """
    saved = _read(source / "design.json")
    if (saved["block"] != block or Design(**{"payment_schedule": STATEWIDE, **saved["design"]}) != spec
            or saved["landscape_seeds"] != spec.landscape_seeds
            or saved["public_limit_usd"] != spec.public_budget_usd):
        raise ValueError("Wrong saved design or physical seed for this block")
    land = pd.read_csv(source / "fields.csv", float_precision="round_trip")
    pricing = resolve_pricing(spec.payment_schedule, spec.nutrient_scenario)
    fields, cap = candidate_table(land, pricing, public_budget_usd=spec.public_budget_usd)
    # Each decision block has a new root and uses physical stream one.
    offers = draw_offers(spec, 1, fields)
    details, order, _ = plans(spec, 1, fields, cap, offers=offers)
    order["block"] = block
    recorded = pd.read_csv(source / "orders.csv.gz", dtype={"ordered_pids": str})
    if not order.equals(recorded):
        raise ValueError("Reconstructed offers differ from the saved queues")
    for code, available in offers[1].items():
        allowed = {i: " ".join(map(str, fields.pid[mask])) for i, mask in enumerate(available, 1)}
        order[f"available_{code}_pids"] = order.inventory.map(allowed)
    names = saved["strategies"]
    selected = details[OPTION].astype(str).agg("_".join, axis=1).isin(names)
    expected = details.loc[selected].assign(block=block).set_index(PLAN).sort_index()
    actual = pd.read_csv(source / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                         float_precision="round_trip")
    cols = ["ordered_pids", "count", "public_usd", "stop_reason"]
    if not expected[cols].equals(actual.set_index(PLAN).sort_index()[cols]):
        raise ValueError("Saved enrollment disagrees with the original offers, eligibility or prices")
    bookings = read_bookings(source, actual, pricing)
    ids = reference.set_index(PLAN)
    if (set(ids.index) != bookings.keys() or len(names) != len(reference[OPTION].drop_duplicates())
            or reference.landscape_seed.nunique() != spec.landscapes
            or set(reference.landscape_seed) != set(map(str, spec.landscape_seeds))):
        raise ValueError("Saved physical or landscape grid differs from the annual studies")
    return land, offers, order, bookings, names


def _rebuild(folder, source, spec, block, land, offers, names, settings):
    """Publish independently funded inventories against the original parcel package.

    Parameters
    ----------
    folder, source : pathlib.Path
        New funding case and original block.
    spec : Design
        Offer streams, simulation sizes and matched acreage.
    block : int
        Independent repeat identifier.
    land : pandas.DataFrame
        Saved units in original order.
    offers : tuple
        Common queues and prior-use masks.
    names : list of str
        Programs in the original decision review.
    settings : dict
        Applied public and resource prices and spending limit.

    Returns
    -------
    tuple
        Verified inventory records and inputs for the packaged annual model.
    """
    inputs = folder / "inputs"
    inputs.mkdir(parents=True)
    for file in ("parcels.gpkg", "domain.gpkg"):
        shutil.copyfile(source / "inputs" / file, inputs / file)
    pricing = settings["pricing"]
    budget = settings["budget_usd"]
    fields, cap = candidate_table(land, pricing, public_budget_usd=budget)
    details, _, _ = plans(spec, 1, fields, cap, offers=offers)
    entries = publish_plans(inputs, fields, details, spec.seed, pricing, include=names)
    details = details.loc[details[OPTION].astype(str).agg("_".join, axis=1).isin(names)].assign(block=block)
    design = dict(asdict(spec), payment_schedule=pricing["payment_schedule"], public_budget_usd=budget,
                  nutrient_scenario=pricing["rates"]["590"]["scenario"])
    info = dict(design=design, landscape_seeds=spec.landscape_seeds, block=block, **settings)
    (folder / "design.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return read_bookings(folder, details, pricing), entries, details


def _evaluate(folder, source, block, entries, details, pending, workers):
    """Run each scientific case for strategies with newly enrolled treatments.

    Parameters
    ----------
    folder, source : pathlib.Path
        New funding case and original block.
    block : int
        Independent repeat identifier.
    entries : list of dict
        Standalone framework inventory sources.
    details : pandas.DataFrame
        Actual physical plans for these sources.
    pending : set of str
        Strategies with at least one new physical plan.
    workers : int
        Number of independent studies allowed in parallel.

    Returns
    -------
    pandas.DataFrame
        Retained annual results tied to the booked inventory digests.
    """
    inputs = folder / "inputs"
    selected = [s for s in entries if s["name"] in pending]
    shared = ("outlets.gpkg", "parcels_stochastic.gpkg", "parcels_neighborhood.gpkg",
              "efficiency_stochastic.csv", "neighborhoods.csv")
    for file in shared:
        shutil.copyfile(source / "inputs" / file, inputs / file)
    for case in CASES:
        for kind in ("evaluation", "formulation"):
            file = f"{kind}_{case}.yaml"
            shutil.copyfile(source / "inputs" / file, inputs / file)
        file = f"study_{case}.yaml"
        study = yaml.safe_load((source / "inputs" / file).read_text(encoding="utf-8"))
        study["strategies"] = selected
        (inputs / file).write_text(yaml.safe_dump(study, sort_keys=False), encoding="utf-8")
    decisions._studies(folder, CASES, workers)
    data, _, _ = read_cases(folder, CASES, selected, details, response_cases=CASES)
    return data.assign(block=block).astype(dict.fromkeys(SEEDS, str))


def _bind(data, ledger, label):
    """Match actual booked inventory hashes before comparing draws across prices.

    Parameters
    ----------
    data : pandas.DataFrame
        Complete evaluations for one or more strategies.
    ledger : pandas.DataFrame
        Bookings for the corresponding funding case.
    label : str
        Run that produced the annual records.

    Returns
    -------
    pandas.DataFrame
        Native results identified by physical treatment and evaluation source.
    """
    joined = data.merge(ledger[[*PHYSICAL, "inventory_sha256", "booked_usd", "crop_ha"]],
                        on=PLAN, how="left", validate="many_to_one", suffixes=("", "_booked"))
    if (not joined.inventory_sha256.eq(joined.inventory_sha256_booked).all()
            or not joined.public_usd.eq(joined.booked_usd).all()
            or not np.allclose(joined.crop_ha, joined.crop_ha_booked, rtol=1e-9, atol=1e-9)):
        raise ValueError("Annual results differ from the booked inventory hash, area or payment")
    return data.assign(physical_sha256=joined.physical_sha256.to_numpy(), evaluation_source=label)


def _paired(reference, data):
    """Verify matching annual inputs and identical outcomes for any unchanged treatments.

    Parameters
    ----------
    reference, data : pandas.DataFrame
        Original grid and a subset of newly evaluated strategies.
    """
    programs = pd.MultiIndex.from_frame(data[OPTION].drop_duplicates())
    expected = pd.MultiIndex.from_frame(reference[OPTION]).isin(programs)
    if expected.sum() != len(data):
        raise ValueError("Incomplete annual comparison for a rebuilt program")
    base = reference.set_index(DRAW, verify_integrity=True)
    other = data.set_index(DRAW, verify_integrity=True)
    base = base.reindex(other.index)
    coords = [*SEEDS, "bmp_fail_rate", "parameter_set_id"]
    if (not base[coords].equals(other[coords])
            or not np.allclose(base.baseline_kg_yr, other.baseline_kg_yr, rtol=0, atol=1e-7)):
        raise ValueError("Unpaired landscape, response, implementation draw or baseline")
    same = base.physical_sha256.eq(other.physical_sha256)
    outcomes = ["scenario_kg_yr", "avoided_kg_yr"]
    if not np.allclose(base.loc[same, outcomes], other.loc[same, outcomes], rtol=0, atol=1e-7):
        raise ValueError("Identical treatments changed annual outcomes across prices")


def _block(stage, source, spec, block, reference, cases, plans_only, workers, *,
           uniform_only=False, all_programs=False):
    """Account for all schedules from a common set of verifiable physical offers.

    Parameters
    ----------
    stage, source : pathlib.Path
        Comparison workspace and original decision block.
    spec : Design
        Block-specific seed and constraints.
    block : int
        Independent repeat number.
    reference : pandas.DataFrame
        Annual grid for this block.
    cases : dict
        Named funding specifications.
    plans_only : bool
        Leave new treatments unevaluated during a planning check.
    workers : int
        Maximum number of simultaneous annual studies.
    uniform_only : bool
        Use just the six matched and budget programs after verifying the full source.
    all_programs : bool
        Use the 24 county programs as the reference, even for a six-program source.

    Returns
    -------
    tuple
        Plan accounts, unique annual results and ordered offers.
    """
    land, offers, order, original, names = _cohort(source, spec, block, reference)
    if uniform_only:
        names = [name for name in names if name.startswith(("uniform_matched_", "uniform_budget_"))]
        original = {k: v for k, v in original.items() if k[1] == "uniform" and k[2] in ("matched", "budget")}
        reference = reference.loc[reference.rule.eq("uniform") & reference.limit.isin(("matched", "budget"))]
    prices = resolve_pricing(spec.payment_schedule, spec.nutrient_scenario)
    baseline = dict(pricing=prices, budget_usd=spec.public_budget_usd, gross_factor=1.)
    booked = account(original, original, "source", baseline, "reenroll", spec.area_limit_acres)
    base = _bind(reference, booked, "source")
    if all_programs:
        # A six-program review retains all three queues. Never represent its
        # missing strategies, or a different payment list, as county results.
        county = cases[DEFAULT_SCHEDULE]
        if set(names) != set(PROGRAM_NAMES) or baseline != county:
            names = PROGRAM_NAMES
            folder = stage / DEFAULT_SCHEDULE / f"block_{block}"
            original, entries, details = _rebuild(folder, source, spec, block, land, offers, names, county)
            baseline = county
            booked = account(original, original, DEFAULT_SCHEDULE, county, "reenroll", spec.area_limit_acres)
            if not plans_only:
                print(f"Block {block}, all county programs", flush=True)
                data = _evaluate(folder, source, block, entries, details, set(names), workers)
                current = _bind(data, booked, DEFAULT_SCHEDULE)
                _paired(current, base)
                base = current
        if plans_only:
            # Keep enrollment-only output independent of source coverage.
            base = base.iloc[:0]
    ledgers, annual = [], [base]
    known = booked.set_index(PHYSICAL).index
    reused = {k: original for k, case in cases.items() if case == baseline}
    for name, settings in cases.items():
        print(f"Block {block}, {name}", flush=True)
        fixed = account(original, original, name, settings, "same_treatment", spec.area_limit_acres)
        if name in reused:
            inventories = reused[name]
        else:
            folder = stage / name / f"block_{block}"
            inventories, entries, details = _rebuild(folder, source, spec, block, land, offers, names, settings)
        if name == DEFAULT_SCHEDULE:
            # Gross stress always shares the complete county booking, including cents.
            reused[STRESS] = inventories
        rebuilt = account(inventories, original, name, settings, "reenroll", spec.area_limit_acres)
        ledgers.extend((fixed, rebuilt))
        new = ~rebuilt.set_index(PHYSICAL).index.isin(known)
        if not plans_only and new.any():
            if name in reused:
                raise ValueError("A shared booking unexpectedly changed physical treatment")
            pending = set(rebuilt.loc[new, OPTION].astype(str).agg("_".join, axis=1))
            data = _evaluate(folder, source, block, entries, details, pending, workers)
            if len(data) * len(names) != len(base) * len(pending):
                raise ValueError("Missing annual evaluations for a rebuilt strategy")
            data = _bind(data, rebuilt, name)
            _paired(base, data)
            # Framework studies include the whole inventory axis. An unchanged
            # member may already have a verified result in a different study.
            annual.append(data)
            known = known.append(rebuilt.loc[new].set_index(PHYSICAL).index)
    return pd.concat(ledgers, ignore_index=True), pd.concat(annual, ignore_index=True), order


def _write(stage, results, plans_only):
    """Report costs once per physical plan and reductions once per scientific comparison.

    Parameters
    ----------
    stage : pathlib.Path
        Staging directory.
    results : list of tuple
        Per-block ledgers, native annual records and offers.
    plans_only : bool
        Suppress reduction summaries when the new plans have not been simulated.

    Returns
    -------
    tuple
        Verified accounts, unique annual outcomes and offer queues.
    """
    ledger, annual, orders = (pd.concat(parts, ignore_index=True) for parts in zip(*results))
    keys = [*DRAW, "physical_sha256"]
    repeated = annual.loc[annual.duplicated(keys, keep=False)]
    if not repeated.empty:
        values = repeated.groupby(keys)[["scenario_kg_yr", "avoided_kg_yr"]]
        if (values.max() - values.min()).gt(1e-7).any().any():
            raise ValueError("Repeated physical treatment changed annual results across funding cases")
        annual = annual.drop_duplicates(keys)
    native = annual[[*PHYSICAL, "evaluation_source", "inventory_sha256"]].drop_duplicates()
    native = native.rename(columns={"inventory_sha256": "evaluated_inventory_sha256"})
    ledger = ledger.merge(native, on=PHYSICAL, how="left", validate="many_to_one")
    pending = ledger.evaluation_source.isna()
    if not (plans_only and annual.empty) and (pending & (~ledger.changed_treatment | (not plans_only))).any():
        raise ValueError("Missing annual results for a paired cost comparison")
    county_keys = ["experiment", *PLAN]
    county = ledger.loc[ledger.price_case == DEFAULT_SCHEDULE, county_keys + ["physical_sha256", "acres"]]
    ledger = ledger.merge(county, on=county_keys, validate="many_to_one", suffixes=("", "_county"))
    ledger["changed_from_county"] = ledger.physical_sha256 != ledger.pop("physical_sha256_county")
    ledger["acre_change_from_county"] = ledger.acres - ledger.pop("acres_county")
    ledger.to_csv(stage / "accounting.csv", index=False)
    orders.to_csv(stage / "offers.csv.gz", index=False, compression=GZIP)
    annual.to_csv(stage / "annual.csv.gz", index=False, compression=GZIP)
    summary = ledger.groupby(GROUP, sort=False).agg(
        plans=("inventory", "size"), changed_plans=("changed_treatment", "sum"),
        changed_from_county_plans=("changed_from_county", "sum"),
        mean_acres=("acres", "mean"), mean_acre_change_from_county=("acre_change_from_county", "mean"),
        mean_public_usd=("public_usd", "mean"),
        mean_gross_usd=("gross_usd", "mean"), mean_residual_usd=("benchmark_residual_usd", "mean"),
        mean_unspent_usd=("unspent_usd", "mean"), mean_overrun_usd=("overrun_usd", "mean"),
        overruns=("overrun_usd", lambda values: (values > 0).sum() if values.notna().any() else None))
    summary.to_csv(stage / "summary.csv")
    if not plans_only:
        # Average the balanced scientific grid within each physical plan first.
        by_plan = annual.groupby([*PHYSICAL, "case", "pollutant"]).avoided_kg_yr.mean().unstack(["case", "pollutant"])
        paired = by_plan.reindex(ledger.set_index(PHYSICAL).index)
        if paired.isna().any().any():
            raise ValueError("Incomplete annual outcome grid")
        paired.index = pd.MultiIndex.from_frame(ledger[GROUP])
        means = paired.groupby(level=GROUP, sort=False).mean().stack(["case", "pollutant"], future_stack=True)
        table = means.rename("mean_avoided_kg_yr").reset_index()
        keys = ["price_case", *OPTION, "case", "pollutant"]
        fixed = table.loc[table.experiment == "same_treatment", [*keys, "mean_avoided_kg_yr"]]
        table = table.merge(fixed.rename(columns={"mean_avoided_kg_yr": "source_avoided_kg_yr"}),
                            on=keys, validate="many_to_one")
        table["change_from_source_kg_yr"] = table.mean_avoided_kg_yr - table.source_avoided_kg_yr
        keys = ["experiment", *OPTION, "case", "pollutant"]
        county = table.loc[table.price_case == DEFAULT_SCHEDULE, [*keys, "mean_avoided_kg_yr"]]
        table = table.merge(county.rename(columns={"mean_avoided_kg_yr": "county_avoided_kg_yr"}),
                            on=keys, validate="many_to_one")
        table["change_from_county_kg_yr"] = table.mean_avoided_kg_yr - table.county_avoided_kg_yr
        table.to_csv(stage / "reductions.csv", index=False)
    return ledger, annual, orders


def verify(folder):
    """Check saved comparison tables and all retained study artifacts.

    Parameters
    ----------
    folder : pathlib.Path
        Completed comparison directory.

    Returns
    -------
    tuple or None
        Verified accounts and annual observations for a 24-program price review.
        Earlier review formats only check the recorded artifacts.
    """
    folder = Path(folder)
    meta = _read(folder / "manifest.json")
    required = ["accounting.csv", "summary.csv", "annual.csv.gz", "offers.csv.gz"]
    if not meta["plans_only"]:
        required.append("reductions.csv")
    budget = Design(**meta["design"]).public_budget_usd
    if meta["cost_format"] == 3:
        cases = program_cases(budget)
        if (not meta["all_strategies"] or meta.get("experiment") != "all_programs"
                or meta.get("reference_case") != DEFAULT_SCHEDULE):
            raise ValueError("Expected all 24 programs under the county reference")
        required.extend(["programs.csv", "price_screen.csv.gz", "crossings.csv"])
        if not meta["plans_only"]:
            required.append("program_blocks.csv")
    elif meta["cost_format"] == 2:
        required.extend(["price_screen.csv.gz", "crossings.csv"])
        if not meta["plans_only"]:
            required.extend(["tp_block_contrasts.csv", "tp_contrasts.csv"])
        cases = nutrient_cases(budget)
        if meta["all_strategies"] or meta.get("experiment") != "nutrient_prices":
            raise ValueError("Expected six uniform programs for the nutrient price comparison")
    elif meta["cost_format"] == 1:
        cases = price_cases(budget)
    else:
        raise ValueError("Unknown cost comparison format")
    if meta["cases"] != cases:
        raise ValueError("Unexpected cost comparison format or price settings")
    verify_review(folder, required)
    if meta["cost_format"] == 3:
        return verify_programs(folder, meta)


def run(output, *, source=None, plans_only=False, study_workers=1, nutrient_prices=False, all_programs=False):
    """Compare funding cases on a new preview or a saved decision review.

    Parameters
    ----------
    output : pathlib.Path
        New comparison destination.
    source : pathlib.Path, optional
        Read-only complete decision review. Omit for a one-cell preview.
    plans_only : bool
        Check enrollment and spending using an existing review without new annual runs.
    study_workers : int
        Number of concurrent single-worker studies.
    nutrient_prices : bool
        Screen 590 payments and compare selected prices on the six uniform programs.
    all_programs : bool
        Compare the full 24-program county grid and selected 590 payment changes.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    if type(study_workers) is not int or study_workers < 1:
        raise ValueError("Expected a positive study worker count")
    if all_programs and nutrient_prices:
        raise ValueError("Choose the full program comparison or the six-program nutrient screen")
    if source is not None:
        source = Path(source).resolve()
        if output.is_relative_to(source):
            raise ValueError("Choose a directory outside the source review")
    elif plans_only:
        raise ValueError("Supply a complete decision review for a plans-only comparison")
    inputs = check_inputs()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "comparison"
        stage.mkdir()
        if source is None:
            source = stage / "source"
            preview = replace(PREVIEW, payment_schedule=DEFAULT_SCHEDULE) if all_programs else PREVIEW
            decisions.run(source, preview, blocks=1, study_workers=study_workers, all_strategies=all_programs)
        digest = _digest(source / "manifest.json")
        meta, design, annual = _reference(source)
        select = nutrient_cases if nutrient_prices else price_cases
        if all_programs:
            select = program_cases
        cases = select(design.public_budget_usd)
        results = [_block(stage, source / f"block_{b}", saved_block_design(design, b, meta), b,
                          annual.loc[annual.block == b], cases, plans_only, study_workers,
                          uniform_only=nutrient_prices, all_programs=all_programs)
                   for b in range(1, meta["blocks"] + 1)]
        ledger, outcomes, orders = _write(stage, results, plans_only)
        if nutrient_prices:
            write_sensitivity(stage, source, design, cases, orders, ledger, outcomes, plans_only)
        elif all_programs:
            write_programs(stage, source, design, meta["blocks"], cases, orders, ledger, outcomes, plans_only)
        decisions.verify(source)
        if _digest(source / "manifest.json") != digest:
            raise ValueError("Source decision review changed during comparison")
        manifest = dict(cost_format=2 if nutrient_prices else 1, source_manifest_sha256=digest,
                        inputs=inputs, design=asdict(design), blocks=meta["blocks"], plans_only=plans_only,
                        all_strategies=meta["all_strategies"] and not nutrient_prices,
                        source_seed_policy=meta.get("seed_policy", "archived-east-fork"),
                        cases=cases, results=_files(stage),
                        scripts={p.name: _digest(p, True) for p in sorted(Path(__file__).parent.glob("east_fork_*.py"))})
        if nutrient_prices:
            manifest.update(experiment="nutrient_prices", source_all_strategies=meta["all_strategies"])
        elif all_programs:
            county = replace(design, payment_schedule=DEFAULT_SCHEDULE, nutrient_scenario=370)
            manifest.update(cost_format=3, experiment="all_programs", reference_case=DEFAULT_SCHEDULE,
                            design=asdict(county), source_design=asdict(design),
                            all_strategies=True, source_all_strategies=meta["all_strategies"])
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify(stage)
        stage.rename(output)


def main():
    """Run the Fivemile funding comparison or verify a completed result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--from-review", type=Path, help="use a complete saved decision review as the reference")
    parser.add_argument("--plans-only", action="store_true", help="skip new annual studies, requires --from-review")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--nutrient-prices", action="store_true",
                      help="screen each cent and test six 590 payments with uniform offers")
    mode.add_argument("--all-programs", action="store_true",
                      help="compare all 24 programs under county prices and two 590 sensitivities")
    parser.add_argument("--study-workers", type=int, help="concurrent annual studies")
    parser.add_argument("--verify", action="store_true", help="check a saved comparison without simulation")
    args = parser.parse_args()
    if args.verify:
        if (args.from_review or args.plans_only or args.nutrient_prices or args.all_programs
                or args.study_workers is not None):
            parser.error("Verification cannot change the experiment")
        verify(args.output)
        print("Verified the funding cases, comparison tables and retained results.")
    else:
        if args.plans_only and not args.from_review:
            parser.error("--plans-only requires --from-review")
        run(args.output, source=args.from_review, plans_only=args.plans_only, nutrient_prices=args.nutrient_prices,
            all_programs=args.all_programs, study_workers=1 if args.study_workers is None else args.study_workers)
        table = "programs.csv" if args.all_programs else "summary.csv"
        if args.nutrient_prices:
            table = "crossings.csv" if args.plans_only else "tp_contrasts.csv"
        print(f"Open {args.output / table}")


if __name__ == "__main__":
    main()
