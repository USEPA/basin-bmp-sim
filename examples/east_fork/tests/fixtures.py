"""Build small scientific test fixtures shared across the example checks."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.execution.study import run_study
from examples.east_fork.tools.enrollment import (
    candidate_table,
    generate_plans,
)
from examples.east_fork.tools.records import (
    CASES,
    LIMITS,
    RULES,
    SEEDS,
    TARGETS,
    read_cases,
)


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
        Native inventory sources and physical plans for the annual model.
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
    return entries, details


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
