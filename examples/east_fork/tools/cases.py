"""Write portable East Fork studies and summarize completed scientific grids."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.common.provenance import source_file_sha256
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.contact import (
    collect_waterways,
    collect_wetland,
    prepare_ranked,
    prepare_waterways,
    prepare_wetland,
)
from examples.east_fork.tools.delivery import (
    STAT,
    STOCHASTIC,
    _geometry,
    _stochastic_parcels,
    collect_transport,
    practice_responses,
    prepare_transport,
)
from examples.east_fork.tools.enrollment import (
    SELECTION,
    Design,
    candidate_table,
    collect_matched,
    generate_plans,
    prepare_matched,
    verify_generation,
)
from examples.east_fork.tools.land import (
    ACRE_HA,
    adoption_sensitivity,
    pilot_land,
    write_neighborhoods,
)
from examples.east_fork.tools.rates import SCHEDULES, STATEWIDE, resolve_pricing
from examples.east_fork.tools.records import (
    CODES,
    PATHWAYS,
    SENSITIVITIES,
    SHARING,
    STUDIES,
    SUSCEPTIBILITY,
    TARGETS,
    collect_balance,
    enrolled_loads,
    extract,
    prepare_balance,
    verify_case,
)
from examples.east_fork.tools.responses import (
    collect_practices,
    prepare_practices,
    summarize_outcomes,
    summarize_sensitivities,
    summarize_susceptibility,
)

CASES = ("fixed", "loads", "stochastic", *SENSITIVITIES)

AUDITS = tuple(f"audit_{case}" for case in SENSITIVITIES)

PILOT_STUDIES = (*CASES, *SUSCEPTIBILITY, *AUDITS)


def _case_list(root, pairs, filename="studies.csv"):
    """List relocatable source and output paths for ordinary framework commands.

    Parameters
    ----------
    root : pathlib.Path
        Input preparation directory.
    pairs : iterable
        Source YAML and proposed output directory pairs.
    filename : str, optional
        File to create in the preparation directory.
    """
    paths = [(src.resolve().relative_to(root).as_posix(), dest.resolve().relative_to(root).as_posix())
             for src, dest in pairs]
    if not paths or len({dest for _, dest in paths}) != len(paths):
        raise ValueError("Expected distinct destinations for all prepared studies")
    with (root / filename).open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("study", "output"))
        writer.writerows(paths)


def _response_ranges(fixed: pd.DataFrame) -> pd.DataFrame:
    """Preserve nominal signed effects using the widest symmetric control bounds.

    Parameters
    ----------
    fixed : pandas.DataFrame
        Nominal fractions by practice, pollutant and pathway.

    Returns
    -------
    pandas.DataFrame
        Uniform min/max inputs, with explicit constants for zero-width ranges.
    """
    keys = ["cps", "pollutant", "pathway"]
    limits = pd.read_csv(STOCHASTIC / "bmp_efficiency.csv")
    limits = limits.loc[limits.cps.isin(CODES), keys + ["mean", "min", "max", "units"]]
    table = fixed.merge(limits, on=keys + ["units"], how="outer", validate="one_to_one")
    if (not np.isfinite(table[["value", "mean", "min", "max"]]).all().all()
            or not table.units.eq("fraction").all() or not np.allclose(table.value, table["mean"])
            or (table["min"] < -1).any() or (table["max"] > 1).any()):
        raise ValueError("Expected matching control and stochastic efficiency rows")
    radius = np.minimum(table.value - table["min"], table["max"] - table.value)
    if (radius < 0).any():
        raise ValueError("Nominal efficiency outside control bounds")
    # Including a mean would select the packaged truncated normal sampler.
    table["min"] = (table.value - radius).where(radius > 0)
    table["max"] = (table.value + radius).where(radius > 0)
    table["value"] = table.value.where(radius == 0)
    return table.drop(columns="mean")


def build_inputs(folder: Path, units: gpd.GeoDataFrame) -> None:
    """Create fixed and stochastic crop-only formulations with unit delivery.

    Parameters
    ----------
    folder : pathlib.Path
        New input directory with an existing parent.
    units : geopandas.GeoDataFrame
        Fivemile crop polygons with integer parent parcel IDs.
    """
    folder.mkdir()
    _geometry(folder, units[["pid", "geometry"]])
    _stochastic_parcels(folder)
    fixed = practice_responses()["control"]
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    for key in ("animal_operations", "feedlot_bmp_cps", "manure_loading"):
        del cfg[key]
    cfg.update(cps=list(CODES), bmp_fail_rate=0.)
    stochastic = yaml.safe_load((STOCHASTIC / "formulation.yaml").read_text(encoding="utf-8"))
    if cfg["pollutant_load_rate_pathway_fractions"] != stochastic["pollutant_load_rate_pathway_fractions"]:
        raise ValueError("The two input controls must agree on pathway fractions")
    fixed.to_csv(folder / "efficiency_fixed.csv", index=False, float_format="%.12g")
    _response_ranges(fixed).to_csv(folder / "efficiency_stochastic.csv", index=False, float_format="%.12g")
    cfg["bmp_efficiency"] = "efficiency_fixed.csv"
    loads = dict(cfg, parcels="parcels_stochastic.gpkg")
    formulations = dict(
        fixed=cfg, loads=loads,
        stochastic=dict(loads, bmp_efficiency="efficiency_stochastic.csv",
                        bmp_fail_reduction=stochastic["bmp_fail_reduction"]),
    )
    write_neighborhoods(folder, units)
    for case, concentration in PATHWAYS.items():
        split = {pol: dict(surface_concentration=concentration,
                           shallow_given_subsurface_concentration=concentration)
                 for pol in ("TN", "TP")}
        source = cfg if case == "paths_uniform" else loads
        formulations[case] = dict(source, pathway_uncertainty=split)
    for case, probability in SHARING.items():
        formulations[case] = dict(loads, parcels=f"parcels_{case}.gpkg", load_group_probability=probability)
    for case, fraction in SUSCEPTIBILITY.items():
        # Reinterpret the nominal 0.25 only in this hypothetical sensitivity.
        # No exposure multiplier belongs on an observed whole-field effect.
        rule = dict(cps=590, pollutant="TP", pathway="shallow subsurface",
                    efficiency_basis="conditional_on_susceptible_mass", fraction=fraction)
        formulations[case] = dict(loads, bmp_exposure=[rule])
    for case, formulation in formulations.items():
        note = "# Crop sources with unit delivery. The evaluation supplies any shared seeds.\n"
        if case in SUSCEPTIBILITY:
            note += "# Illustrative CPS 590 effect conditional on susceptible shallow TP only.\n"
        (folder / f"formulation_{case}.yaml").write_text(
            note + yaml.safe_dump(formulation, sort_keys=False), encoding="utf-8")


def _definitions(folder, strategies, design):
    """Write ordinary, relocatable study and evaluation YAML for each scientific case.

    Parameters
    ----------
    folder : pathlib.Path
        Input folder containing the annual formulations.
    strategies : list of dict
        Shared standalone inventory sources.
    design : Design
        Enrollment sample size and stochastic design.
    """
    control = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    stochastic = yaml.safe_load((STOCHASTIC / "evaluation.yaml").read_text(encoding="utf-8"))
    failure = stochastic["experiment"]["parameter_draws"]["bmp_fail_rate"]
    for case in PILOT_STUDIES:
        draws, parameters = {}, {}
        maps = 1 if case == "fixed" else design.landscapes
        experiment = dict(parameter_sets=maps, replicates=1, parameter_draws=draws)
        if maps > 1:
            draws["landscape_seed"] = dict(classification="epistemic", distribution="crossed",
                                           values=design.landscape_seeds)
        elif case != "fixed":
            # A single map is a fixed input, not a crossed parameter.
            parameters["landscape_seed"] = design.landscape_seeds[0]
        if case == "stochastic":
            experiment.update(parameter_sets=maps * design.parameters, replicates=design.replicates)
            draws.update(response_seed=dict(classification="epistemic", distribution="seed"),
                         bmp_fail_rate=failure)
        # No watershed targets, livestock settings or budget trajectories belong
        # to this crop-only study. A reduction is a negative framework change.
        evaluation = dict(
            schema_version=1, factory=control["factory"], evaluation_base_seed=design.seed,
            input_files=dict(model_config=f"formulation_{case.removeprefix('audit_')}.yaml"),
            metrics=control["metrics"], experiment=experiment, parameters=parameters,
            diagnostics=case == "susceptible" or case in AUDITS,
            targets=[dict(name=f"{pol}_reduction", metric=f"{pol}_export", location="1",
                          quantity="change", operator="<=", threshold=-threshold)
                     for pol, threshold in TARGETS.items()],
        )
        selected = strategies
        if case in SUSCEPTIBILITY:
            selected = [s for s in strategies if s["name"] == "uniform_matched_590"]
        if case in AUDITS:
            # Replay one strategy with full field diagnostics, keeping the
            # large per-parcel ledgers out of the other 23 strategy results.
            selected = [s for s in strategies if s["name"] == "uniform_matched_340"]
        study = dict(
            schema_version=1, evaluation=f"evaluation_{case}.yaml", strategies=selected,
            execution=dict(retention="detailed", workers=1, batch_size=8),
            analysis=dict(analysis_mode="records"),
        )
        for name, data in (("evaluation", evaluation), ("study", study)):
            (folder / f"{name}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _prepare(out, design):
    """Freeze the selected crop units, designs and booked prices before simulation.

    Parameters
    ----------
    out : pathlib.Path
        Empty pilot output directory.
    design : Design
        Physical sample size, seed and scientific dimensions.

    Returns
    -------
    tuple
        Strategy definitions, booked plans and the screened crop units.
    """
    pricing = resolve_pricing(design.payment_schedule, design.nutrient_scenario)
    land = pilot_land()
    fields, budget = candidate_table(land, pricing, public_budget_usd=design.public_budget_usd)
    inputs = out / "inputs"
    build_inputs(inputs, land[["pid", "geometry"]])
    strategies, details, order, inclusion = generate_plans(inputs, design, fields, pricing)
    _definitions(inputs, strategies, design)
    manifest = dict(design=asdict(design), candidate_units=len(fields), pricing=pricing, selector=SELECTION,
                    area_limit_ha=design.area_limit_acres * ACRE_HA,
                    public_limit_usd=budget / 100, reference="crop source, unit delivery",
                    thresholds_kg_yr=TARGETS, strategies=len(strategies), studies=list(CASES),
                    landscape_seeds=design.landscape_seeds, susceptibility=list(SUSCEPTIBILITY),
                    diagnostic_replays=list(AUDITS))
    (out / "design.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    land.to_file(out / "fields.gpkg", layer="fields", engine="pyogrio", index=False)
    fields.to_csv(out / "fields.csv", index=False)
    adoption_sensitivity(fields.crop_ha.sum()).to_csv(out / "prior_use.csv", index=False)
    inclusion["frequency"] = inclusion.included / design.inventories
    inclusion.to_csv(out / "inclusion.csv", index=False)
    for name, frame in (("plans", details), ("orders", order)):
        frame.to_csv(out / f"{name}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return strategies, details, land


def add_design_arguments(parser):
    """Expose the physical and scientific axes of the pilot input design.

    Parameters
    ----------
    parser : argparse.ArgumentParser
        Command parser for any Fivemile run.
    """
    descriptions = dict(inventories="paired plans per strategy", landscapes="persistent field maps",
                        parameters="shared response and failure probability draws per map",
                        replicates="placement failure replicates per stochastic combination", seed="root seed")
    descriptions.update(payment_schedule="FY2025 EQIP payment list",
                        public_budget_usd="fixed public spending cap in USD",
                        area_limit_acres="separate matched-land limit in acres",
                        nutrient_scenario="590 pricing only, 369 requires a county list and leaves responses unchanged")
    choices = dict(payment_schedule=SCHEDULES, nutrient_scenario=(370, 369))
    for key, value in asdict(Design()).items():
        parser.add_argument("--" + key.replace("_", "-"), type=type(value), choices=choices.get(key),
                            default=value, help=descriptions[key])


def prepare_pilot(output, design=Design()):
    """Publish the complete eight-case design and seven separate diagnostic studies.

    Parameters
    ----------
    output : pathlib.Path
        New folder for the inputs, study list and physical plan ledgers.
    design : Design, optional
        Dimensions, funding and base seed. Default is the seed-901 pilot.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "pilot"
        stage.mkdir()
        _prepare(stage, design)
        with (stage / "studies.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("study", "output"))
            writer.writerows((f"inputs/study_{case}.yaml", case) for case in PILOT_STUDIES)
        stage.rename(output)


def summarize_pilot(output):
    """Reconcile saved strategies, detailed evaluations and field diagnostics.

    Parameters
    ----------
    output : pathlib.Path
        Pilot folder containing all completed studies listed in studies.csv.
    """
    folder = Path(output).resolve()
    manifest = json.loads((folder / "design.json").read_bytes())
    design = Design(**manifest["design"])
    if manifest["landscape_seeds"] != design.landscape_seeds or manifest["studies"] != list(CASES):
        raise ValueError("Pilot design and recorded study grid disagree")
    inputs = folder / "inputs"
    for case in PILOT_STUDIES:
        plan, saved = load_completed_study(folder / case)
        if (source_file_sha256(inputs / f"study_{case}.yaml") != saved["study_sha256"]
                or source_file_sha256(inputs / f"evaluation_{case}.yaml") != plan["configuration_sha256"][plan["evaluation"]]):
            raise ValueError(f"Pilot configuration changed for {case}")
        # Bind the movable input set by content, never by the original absolute paths.
        for name, assets in plan["assets"].items():
            if name.startswith("evaluation:"):
                for asset in assets:
                    filename = asset["path"].replace("\\", "/").split("/")[-1]
                    if source_file_sha256(inputs / filename) != asset["sha256"]:
                        raise ValueError(f"Pilot asset changed for {case}: {filename}")
    verify_generation(folder)
    strategies = yaml.safe_load((inputs / "study_fixed.yaml").read_bytes())["strategies"]
    details = pd.read_csv(folder / "plans.csv.gz", dtype={"ordered_pids": str},
                          keep_default_na=False, float_precision="round_trip")
    evaluations = summarize_outcomes(folder, CASES, strategies, details)
    fields = summarize_susceptibility(folder, evaluations, design.landscape_seeds)
    enrolled = enrolled_loads(fields, details)
    enrolled.to_csv(folder / "enrolled_loads.csv", index=False)
    summarize_sensitivities(folder, evaluations, details, fields, enrolled, design.landscape_seeds)


def prepare_control(root, name, *, legacy_costs=False):
    """Stage a detailed copy of an original study for the installed commands.

    Parameters
    ----------
    root : pathlib.Path
        New output directory.
    name : str
        Example key in STUDIES.
    legacy_costs : bool, optional
        Stage the archived fixed or stochastic component table for reproduction.
    """
    source = Path(__file__).resolve().parents[1] / STUDIES[name][0]
    folder = root / ("copy_" + name)
    shutil.copytree(source, folder)
    if legacy_costs:
        archive = Path(__file__).resolve().parents[1] / "practices/legacy"
        shutil.copyfile(archive / f"{source.name}.csv", folder / "bmp_cost.csv")
    path = folder / "study.yaml"
    study = yaml.safe_load(path.read_text(encoding="utf-8"))
    execution = study["execution"]
    execution.update(retention="detailed", workers=1)
    if name == "full":
        execution.update(workers=2, batch_size=10)
    path.write_text(yaml.safe_dump(study, sort_keys=False), encoding="utf-8")


def collect_control(root, name):
    """Export one complete control including run and inventory identities.

    Parameters
    ----------
    root : pathlib.Path
        Detailed study collection.
    name : str
        Original control key.
    """
    verify_case(root / ("copy_" + name) / "study.yaml", root / name)
    plan, _ = load_completed_study(root / name)
    strategies = [entry["name"] for entry in plan["strategies"]]
    if sorted(strategies) != sorted(STUDIES[name][2]):
        raise ValueError("Unexpected strategies for control " + name)
    rows = []
    for entry in plan["strategies"]:
        values = extract(root / name / entry["directory"], name)
        expected = STUDIES[name][1]
        if len(values) != int(np.prod(expected)):
            raise ValueError("Incomplete control grid for " + entry["name"])
        rows.extend(values)
    with (root / (name + ".csv")).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    """Prepare studies or collect their results without launching simulations."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="group", required=True)
    for name in ("controls", "matched", "balance", "transport", "practices", "pilot", "wetland", "waterways", "ranked"):
        command = sub.add_parser(name)
        command.add_argument("output", type=Path)
        if name != "ranked":
            command.add_argument("--collect", action="store_true", help="read completed native studies")
        if name in ("controls", "matched"):
            command.add_argument("--legacy-costs", action="store_true")
        if name == "controls":
            command.add_argument("--study", choices=STUDIES, action="append")
        if name == "matched":
            command.add_argument("--pairs", type=int, default=24)
            command.add_argument("--replay", type=Path)
        if name == "practices":
            command.add_argument("--payment-schedule", choices=SCHEDULES, default=STATEWIDE)
        if name == "pilot":
            add_design_arguments(command)
        if name in ("wetland", "waterways"):
            command.add_argument("--landscapes", type=int, default=4)
            command.add_argument("--seed", type=int, default=901)
            group = command.add_mutually_exclusive_group()
            group.add_argument("--scenario", type=int, default=2)
            group.add_argument("--legacy-costs", dest="scenario", action="store_const", const=None)
    args = parser.parse_args()
    folder = args.output.resolve()
    name = args.group
    if name == "ranked":
        _case_list(folder, prepare_ranked(folder / "load_contact"), "ranked.csv")
        return
    if args.collect:
        if name == "controls":
            for key in args.study or STUDIES:
                collect_control(folder, key)
        elif name == "wetland":
            collect_wetland(folder, scenario=args.scenario)
        elif name == "waterways":
            collect_waterways(folder, scenario=args.scenario)
        else:
            readers = {"matched": collect_matched, "balance": collect_balance, "transport": collect_transport,
                       "practices": collect_practices, "pilot": summarize_pilot}
            readers[name](folder)
        return
    if folder.exists():
        raise FileExistsError(folder)
    if name in ("wetland", "waterways", "pilot"):
        design = Design(**{k: getattr(args, k) for k in Design.__dataclass_fields__ if hasattr(args, k)})
        if name == "pilot":
            prepare_pilot(folder, design)
            return
        build = prepare_wetland if name == "wetland" else prepare_waterways
        pairs = build(folder, design, scenario=args.scenario)
    elif name == "controls":
        folder.mkdir(parents=True)
        pairs = []
        for key in args.study or STUDIES:
            prepare_control(folder, key, legacy_costs=args.legacy_costs)
            pairs.append((folder / ("copy_" + key) / "study.yaml", folder / key))
    elif name == "matched":
        pairs = prepare_matched(folder, args.pairs, replay=args.replay, legacy_costs=args.legacy_costs)
    elif name == "practices":
        pairs = prepare_practices(folder, payment_schedule=args.payment_schedule)
    else:
        builders = {"balance": prepare_balance, "transport": prepare_transport}
        pairs = builders[name](folder)
    _case_list(folder, pairs)


if __name__ == "__main__":
    main()
