"""Build small scientific test fixtures shared across the example checks."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.execution.study import run_study
from examples.east_fork.tools.archive import BOOKING_KEY, _bind, _cohort, _reference
from examples.east_fork.tools.cases import _prepare
from examples.east_fork.tools.cost_metrics import (
    PROGRAM_NAMES,
    _check_areas,
    crossings,
    program_blocks,
    program_summary,
    screen_block,
    tp_contrasts,
)
from examples.east_fork.tools.decisions import _publish, _summarize
from examples.east_fork.tools.enrollment import (
    SEED_POLICY,
    SELECTION,
    Design,
    block_design,
    candidate_table,
    generate_plans,
)
from examples.east_fork.tools.ledgers import account, read_bookings
from examples.east_fork.tools.rates import (
    DEFAULT_SCHEDULE,
    STRESS,
    nutrient_cases,
    price_cases,
    program_cases,
    resolve_pricing,
)
from examples.east_fork.tools.records import (
    CASES,
    LIMITS,
    OPTION,
    PLAN,
    RULES,
    SEEDS,
    TARGETS,
    _close,
    check_paired_outcomes,
    read_cases,
)
from examples.east_fork.tools.verify import _digest, _files, check_inputs


def _read(path):
    """Load an existing pilot configuration.

    Parameters
    ----------
    path : pathlib.Path
        YAML specification.

    Returns
    -------
    dict
        Decoded settings.
    """
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def prepare_cases(source, folder, *, all_strategies):
    """Copy only the needed inputs and layer one scientific change at a time.

    Parameters
    ----------
    source : pathlib.Path
        Pilot inputs with published physical inventories.
    folder : pathlib.Path
        New self-contained study input directory.
    all_strategies : bool
        Include all enrollment rules and prior-use scenarios.

    Returns
    -------
    list of dict
        Ordered strategies included in every study.
    """
    folder.mkdir()
    study = _read(source / "study_stochastic.yaml")
    selected = [s for s in study["strategies"] if all_strategies or
                s["name"].startswith(("uniform_matched_", "uniform_budget_"))]
    evaluation = _read(source / "evaluation_stochastic.yaml")
    reference = _read(source / "formulation_stochastic.yaml")
    paths = _read(source / "formulation_paths_wide.yaml")
    sharing = _read(source / "formulation_neighborhood.yaml")
    exposure = _read(source / "formulation_susceptible.yaml")
    combined = dict(reference, pathway_uncertainty=paths["pathway_uncertainty"])
    clustered = dict(combined, parcels=sharing["parcels"], load_group_probability=sharing["load_group_probability"])
    models = dict(stochastic=reference, combined=combined, clustered=clustered,
                  susceptible=dict(clustered, bmp_exposure=exposure["bmp_exposure"]))
    # Include the fixed parcel package used to generate the saved inventories.
    files = {"parcels.gpkg", "neighborhoods.csv", clustered["parcels"]}
    files.update(reference[key] for key in ("domain", "outlets", "parcels", "bmp_efficiency"))
    for name in files:
        shutil.copyfile(source / name, folder / name)
    for entry in selected:
        relative = Path(entry["inventory_source"])
        shutil.copytree(source / relative, folder / relative)
    for case, model in models.items():
        inputs = dict(evaluation, input_files=dict(model_config=f"formulation_{case}.yaml"))
        definition = dict(study, evaluation=f"evaluation_{case}.yaml", strategies=selected)
        for kind, cfg in (("formulation", model), ("evaluation", inputs), ("study", definition)):
            (folder / f"{kind}_{case}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return selected


def _checksums(root):
    """Write checksums for the synthetic extracted tables.

    Parameters
    ----------
    root : pathlib.Path
        Temporary archive root.
    """
    rates = root / "rates.json"
    files = [rates, *(root / "review").glob("*.csv*")]
    lines = [f"{_digest(path)}  {path.relative_to(root).as_posix()}\n" for path in files]
    (root / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def _export(tmp_path):
    """Write a complete, synthetic Cost 06a tables export.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh directory for the source tables.

    Returns
    -------
    tuple
        Original design, pricing schedules and annual observations.
    """
    folder = tmp_path / "review"
    folder.mkdir()
    spec = Design(seed=742, inventories=2, landscapes=1, parameters=1, replicates=1,
                  public_budget_usd=30000., area_limit_acres=750.)
    cases = program_cases(spec.public_budget_usd)
    annual = _trials(full=True)
    annual["physical_sha256"] = annual.inventory_sha256
    annual["evaluation_source"] = "source"
    plans = annual.drop_duplicates(PLAN)[[*PLAN, "public_usd", "physical_sha256", "evaluation_source"]]
    matched = plans.limit.eq("matched")
    plans = plans.assign(evaluated_inventory_sha256=plans.physical_sha256,
                         budget_usd=np.where(matched, np.nan, spec.public_budget_usd),
                         area_limit_acres=np.where(matched, spec.area_limit_acres, np.nan),
                         overrun_usd=np.where(matched, np.nan, 0.),
                         unspent_usd=np.where(matched, np.nan, spec.public_budget_usd - plans.public_usd),
                         stop_reason=np.where(matched, "placement_limit", "budget_limit"),
                         count=1, acres=2., gross_usd=4000., benchmark_residual_usd=4000. - plans.public_usd,
                         changed_from_county=False, changed_treatment=False, acre_change_from_county=0.)
    ledger = pd.concat([plans.assign(price_case=name, experiment=mode)
                        for name in cases for mode in ("same_treatment", "reenroll")], ignore_index=True)
    ledger.to_csv(folder / "accounting.csv", index=False)
    annual.to_csv(folder / "annual.csv.gz", index=False)
    program_summary(ledger, cases, 2, 2).to_csv(folder / "programs.csv", index=False)
    program_blocks(ledger, annual, spec, 2).to_csv(folder / "program_blocks.csv", index=False)
    (tmp_path / "rates.json").write_text(json.dumps(cases), encoding="utf-8")
    _checksums(tmp_path)
    return spec, cases, annual


def _booked(folder, source, strategies, design, block, *, shared_reference):
    """Save the actual cohort and study dimensions for a single decision block.

    Parameters
    ----------
    folder, source : pathlib.Path
        New block directory and corresponding pilot directory.
    strategies : list of dict
        Physical inventories included in this comparison.
    design : Design
        Draw counts and seed for this independent block.
    block : int
        Repeat identifier across independently seeded pilot designs.
    shared_reference : bool
        Read the existing pilot's reference results in the integrated demo.

    Returns
    -------
    dict
        Field price selection used by this block.
    """
    info = json.loads((source / "design.json").read_text(encoding="utf-8"))
    if info.get("selector") != SELECTION:
        raise ValueError("New decision blocks require a BMPStrategy pilot. Reanalyze older reviews separately.")
    if info["design"] != asdict(design) or info["landscape_seeds"] != design.landscape_seeds:
        raise ValueError("Pilot and decision designs do not match")
    settings = {k: info[k] for k in ("design", "landscape_seeds", "area_limit_ha", "public_limit_usd", "pricing",
                                     "reference", "thresholds_kg_yr", "candidate_units")}
    names = [entry["name"] for entry in strategies]
    settings.update(block=block, strategies=names, studies=list(CASES), reference_from_pilot=shared_reference,
                    selector=SELECTION)
    (folder / "design.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(source / "fields.csv", folder / "fields.csv")
    orders = pd.read_csv(source / "orders.csv.gz", keep_default_na=False, dtype={"ordered_pids": str})
    orders.assign(block=block).to_csv(folder / "orders.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    details = pd.read_csv(source / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                          float_precision="round_trip")
    selected = details[OPTION].astype(str).agg("_".join, axis=1).isin(names)
    details = details.loc[selected].assign(block=block)
    matched = details[details.limit == "matched"]
    if (len(details) != len(names) * design.inventories
            or not matched.groupby(["rule", "inventory"]).ordered_pids.nunique().eq(1).all()):
        raise ValueError("Incomplete or unmatched decision inventories")
    details.to_csv(folder / "plans.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return info["pricing"]


def _read_block(folder, block, *, pilot=None):
    """Check the packaged variance partition against retained paired reductions.

    Parameters
    ----------
    folder : pathlib.Path
        Completed study block.
    block : int
        Independent repeat identifier.
    pilot : pathlib.Path, optional
        Source of the stochastic reference in the integrated demonstration.

    Returns
    -------
    tuple
        Evaluation rows and the finest available variance partition.
    """
    settings = json.loads((folder / "design.json").read_text(encoding="utf-8"))
    design = Design(**settings["design"])
    strategies = [dict(name=s) for s in settings["strategies"]]
    plans = pd.read_csv(folder / "plans.csv.gz", keep_default_na=False, dtype={"ordered_pids": str},
                        float_precision="round_trip")
    if settings["block"] != block or not plans.block.eq(block).all():
        raise ValueError("Physical plan and decision block identifiers differ")
    data, ordinary, crossed = read_cases(folder, CASES, strategies, plans, response_cases=CASES, pilot=pilot)
    if (data.inventory.nunique() != design.inventories or data.replicate_id.nunique() != design.replicates
            or data.landscape_id.nunique() != design.landscapes or data.response_id.nunique() != design.parameters):
        raise ValueError("Decision results differ from the requested grid")
    keys = ["case", *OPTION, "pollutant"]
    variance = crossed if design.landscapes > 1 else ordinary.assign(
        levels=1, response_sets=design.parameters, rms_within_factor_inventory_sd=np.nan)
    total = data.groupby(keys).avoided_kg_yr.var(ddof=0)
    _close(variance.groupby(keys).variance.sum().reindex(total.index), total, "decision variance")
    if design.landscapes > 1:
        # A map's inventory spread is computed after averaging response and failure draws.
        means = data.groupby([*keys, "landscape_id", "inventory"]).avoided_kg_yr.mean()
        rms = means.groupby(level=[*keys, "landscape_id"]).var(ddof=0).groupby(level=keys).mean().pow(.5)
        _close(variance.groupby(keys).rms_within_factor_inventory_sd.first().reindex(rms.index), rms,
               "inventory spread on a fixed map")
    # Separate blocks may have signed or unsigned native dtypes. Never promote a seed to float.
    return data.astype({"evaluation_seed": "uint64"}).assign(block=block), variance.assign(block=block)


def build_decision_fixture(output, design=Design(), *, blocks=2, all_strategies=False, pilot=None):
    """Construct a tiny archived-layout fixture with native studies.

    Parameters
    ----------
    output : pathlib.Path
        New fixture directory.
    design : Design
        Test inventory and annual grid.
    blocks : int
        Independent repetitions.
    all_strategies : bool
        Include all programs.
    pilot : pathlib.Path, optional
        Existing reference for the first block.
    """
    if type(blocks) is not int or blocks < 1:
        raise ValueError("Expected positive block count")
    if output.exists():
        raise FileExistsError(output)
    inputs = check_inputs()
    results = []
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "decisions"
        for block in range(1, blocks + 1):
            folder = stage / f"block_{block}"
            folder.mkdir(parents=True)
            spec = block_design(design, block)
            reference = pilot if block == 1 else None
            source = reference or Path(temp) / f"source_{block}"
            if reference is None:
                source.mkdir()
                _prepare(source, spec)
            selected = prepare_cases(source / "inputs", folder / "inputs", all_strategies=all_strategies)
            rates = _booked(folder, source, selected, spec, block, shared_reference=reference is not None)
            assert rates["sha256"] == inputs[rates["source"]]
            for case in CASES if reference is None else CASES[1:]:
                run_study(folder / "inputs" / f"study_{case}.yaml", folder / case)
            results.append(_read_block(folder, block, pilot=reference))
        _summarize(stage, results, all_strategies=all_strategies)
        _publish(stage, output, inputs=inputs, design=asdict(design), pricing=rates, blocks=blocks,
                 seed_policy=SEED_POLICY, all_strategies=all_strategies, reference_from_pilot=pilot is not None)


@pytest.fixture
def fields(monkeypatch):
    """Use real pilot preparation and enrollment on three synthetic parcels.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Substitute geometry only.
    """
    land = gpd.GeoDataFrame(dict(pid=[10, 11, 12], crop_ha=[1.] * 3, tile_crop_ha=[0., .25, .5]),
                            crs=32617, geometry=[box(x, 4335522, x + 100, 4335622)
                                                 for x in (232085, 232205, 232325)])
    monkeypatch.setattr("examples.east_fork.tools.cases.pilot_land", lambda: land)


def _trials(full=False):
    """Cross two independent blocks and two inventory draws with each option.

    Parameters
    ----------
    full : bool
        Include all enrollment rules and the reduced prior-use comparison.

    Returns
    -------
    pandas.DataFrame
        Retained evaluation schema with one landscape and response per block.
    """
    original = [(10, 6), (10, 6), (10, 10), (10, 11)]
    changed = [(6, 10), (8, 8), (10, 12), (12, 10)]
    rules, limits = (RULES, (*LIMITS, "prior")) if full else (["uniform"], LIMITS)
    rows = []
    for case, pol, rule, limit, i in product(CASES, TARGETS, rules, limits, range(4)):
        block, inventory = i // 2 + 1, i % 2 + 1
        a, b = (original if case == "stochastic" else changed)[i]
        values = {329: a + 1990., 340: b + 1990., 590: -1. - i}
        if limit == "prior":
            del values[590]
        total = 3000. + 100. * (case in ("clustered", "susceptible"))
        for cps, value in values.items():
            rows.append(dict(case=case, rule=rule, limit=limit, cps=cps, pollutant=pol, block=block,
                             inventory=inventory, inventory_sha256=f"{i * 1000 + cps:064x}",
                             landscape_id=1, response_id=1, replicate_id=1, parameter_set_id=1,
                             landscape_seed=str(2**64 - block), response_seed=str(2**63 + block),
                             evaluation_seed=2**64 - 1 - i, bmp_fail_rate=.1 * block,
                             crop_ha=100. if limit == "matched" else float(cps), public_usd=1000. * i,
                             baseline_kg_yr=total, scenario_kg_yr=total - value, avoided_kg_yr=value))
    return pd.DataFrame(rows)


def rebuild_fixture(folder, source, spec, block, land, offers, names, settings):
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
    offers : pandas.DataFrame
        Verified native orders and prior-use scenarios.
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
    fields, _ = candidate_table(land, pricing, public_budget_usd=budget)
    funded = replace(spec, public_budget_usd=budget)
    entries, details, order, _ = generate_plans(inputs, funded, fields, pricing, include=names)
    if not order.assign(block=block).equals(offers):
        raise ValueError("Payment change altered field order or prior-use scenarios")
    details = details.assign(block=block)
    info = dict(design=asdict(funded), landscape_seeds=spec.landscape_seeds, block=block, **settings)
    (folder / "design.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return read_bookings(folder, details, pricing), entries, details


def evaluate_fixture(folder, source, block, entries, details, pending):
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
        run_study(inputs / file, folder / case)
    data, _, _ = read_cases(folder, CASES, selected, details, response_cases=CASES)
    return data.assign(block=block).astype(dict.fromkeys(SEEDS, str))


def compare_saved(output, *, source, plans_only=False, nutrient_prices=False, all_programs=False):
    """Make the archived one-draw fixture used to exercise cohort and payment checks.

    Parameters
    ----------
    output, source : pathlib.Path
        Fresh fixture directory and single-block synthetic decision review.
    plans_only, nutrient_prices, all_programs : bool, optional
        Omit annual runs or exercise the six-price or expanded format.
    """
    if output.is_relative_to(source):
        raise ValueError("Choose a folder outside the source")
    if output.exists():
        raise FileExistsError(output)
    meta, spec, data = _reference(source)
    assert meta["blocks"] == spec.inventories == 1
    folder = source / "block_1"
    land, order, reference, names = _cohort(folder, spec, 1, data)
    output.mkdir()
    select = program_cases if all_programs else nutrient_cases if nutrient_prices else price_cases
    cases = select(spec.public_budget_usd)
    original = dict(pricing=resolve_pricing(spec.payment_schedule, spec.nutrient_scenario),
                    budget_usd=spec.public_budget_usd, gross_factor=1.)
    if nutrient_prices:
        names = [n for n in names if n.startswith(("uniform_budget_", "uniform_matched_"))]
        reference = {k: v for k, v in reference.items() if k[1] == "uniform" and k[2] != "prior"}
        data = data.loc[data.rule.eq("uniform") & data.limit.ne("prior")]
    baseline = account(reference, reference, "source", original, "reenroll", spec.area_limit_acres)
    base = _bind(data, baseline, "source")
    if all_programs:
        names = PROGRAM_NAMES
        base = base.iloc[:0]
    annual, accounts = [base], []
    county = None
    known = set(base[BOOKING_KEY].itertuples(index=False, name=None))
    for name, rates in cases.items():
        target = output / name / "block_1"
        if name == STRESS:
            plans = county
        elif not all_programs and rates == original:
            plans = reference
        else:
            plans, entries, details = rebuild_fixture(target, folder, spec, 1, land, order, names, rates)
        if name == DEFAULT_SCHEDULE:
            county = plans
            if all_programs:
                reference = plans
        for mode, cohort in (("same_treatment", reference), ("reenroll", plans)):
            ledger = account(cohort, reference, name, rates, mode, spec.area_limit_acres)
            accounts.append(ledger)
        missing = [idx for idx, key in enumerate(ledger[BOOKING_KEY].itertuples(index=False, name=None))
                   if key not in known]
        if missing and not plans_only:
            pending = set(ledger.iloc[missing][OPTION].astype(str).agg("_".join, axis=1))
            records = _bind(evaluate_fixture(target, folder, 1, entries, details, pending), ledger, name)
            if base.empty:
                base = records
            else:
                check_paired_outcomes(base, records)
            annual.append(records)
            known.update(records[BOOKING_KEY].itertuples(index=False, name=None))
    outcomes = pd.concat(annual, ignore_index=True)
    index = outcomes[[*BOOKING_KEY, "evaluation_source", "inventory_sha256"]].drop_duplicates()
    ledger = pd.concat(accounts, ignore_index=True).merge(
        index.rename(columns={"inventory_sha256": "evaluated_inventory_sha256"}),
        on=BOOKING_KEY, how="left", validate="many_to_one")
    ref = ledger.loc[ledger.price_case == DEFAULT_SCHEDULE].set_index(["experiment", *PLAN])
    aligned = ref.reindex(pd.MultiIndex.from_frame(ledger[["experiment", *PLAN]]))
    ledger["changed_from_county"] = ledger.physical_sha256 != aligned.physical_sha256.to_numpy()
    ledger["acre_change_from_county"] = ledger.acres - aligned.acres.to_numpy()
    ledger.to_csv(output / "accounting.csv", index=False)
    order.to_csv(output / "offers.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    outcomes.to_csv(output / "annual.csv.gz", index=False)
    group = ["price_case", "experiment", *OPTION]
    ledger.groupby(group).acres.mean().to_csv(output / "summary.csv")
    if not plans_only:
        by = [*group, "case", "pollutant"]
        joined = ledger.merge(outcomes[[*BOOKING_KEY, "case", "pollutant", "avoided_kg_yr"]], on=BOOKING_KEY)
        assert len(joined) == len(ledger) * 12
        means = joined.groupby(by).avoided_kg_yr.mean()
        delta = means - means.xs("same_treatment", level="experiment")
        change = means - means.xs(DEFAULT_SCHEDULE, level="price_case")
        pd.DataFrame(dict(change_from_source_kg_yr=delta, change_from_county_kg_yr=change)).to_csv(
            output / "reductions.csv")
    if all_programs or nutrient_prices:
        grid = screen_block(land, order, 1, spec.public_budget_usd)
        _check_areas(grid, ledger, cases)
        grid.to_csv(output / "price_screen.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        crossings(grid).to_csv(output / "crossings.csv", index=False)
    metadata = dict(cost_format=1, design=asdict(spec), inputs=check_inputs(), plans_only=plans_only, blocks=1,
                    source_all_strategies=meta["all_strategies"], cases=cases, source_seed_policy=meta["seed_policy"],
                    all_strategies=meta["all_strategies"])
    if all_programs:
        metadata.update(cost_format=3, experiment="all_programs", reference_case=DEFAULT_SCHEDULE,
                        source_design=asdict(spec), design=asdict(replace(spec, payment_schedule=DEFAULT_SCHEDULE)),
                        all_strategies=True)
        program_summary(ledger, cases, 1, 1).to_csv(output / "programs.csv", index=False)
        if not plans_only:
            program_blocks(ledger, outcomes, spec, 1).to_csv(output / "program_blocks.csv", index=False)
    elif nutrient_prices:
        metadata.update(cost_format=2, experiment="nutrient_prices", all_strategies=False)
        if not plans_only:
            contrasts, blocks = tp_contrasts(ledger, outcomes, cases, spec)
            contrasts.to_csv(output / "tp_contrasts.csv", index=False)
            blocks.to_csv(output / "tp_block_contrasts.csv", index=False)
    (output / "manifest.json").write_text(json.dumps(dict(metadata, results=_files(output))), encoding="utf-8")
