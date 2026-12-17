"""Run paired Fivemile studies and isolated exposure tests with the batch engine."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from basin_bmp_sim.execution.study import run_study
from scripts.east_fork_contact import CONTACT, run_contact
from scripts.east_fork_framework_inputs import SENSITIVITIES, STOCHASTIC, SUSCEPTIBILITY, build_inputs
from scripts.east_fork_framework_plans import publish_plans
from scripts.east_fork_framework_results import enrolled_loads, summarize
from scripts.east_fork_landscape import ACRE_HA, adoption_sensitivity
from scripts.east_fork_load_contact import CASES as LOAD_CONTACT, run_load_contact
from scripts.east_fork_pilot_land import pilot_land
from scripts.east_fork_pilot_plans import TARGETS, Design, candidate_table, plans
from scripts.east_fork_practice_costs import SCHEDULES, resolve_pricing
from scripts.east_fork_sensitivities import summarize_sensitivities
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_susceptibility import summarize_susceptibility


CASES = ("fixed", "loads", "stochastic", *SENSITIVITIES)
AUDITS = tuple(f"audit_{case}" for case in SENSITIVITIES)
STUDIES = (*CASES, *SUSCEPTIBILITY, *AUDITS)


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
    for case in STUDIES:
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
    details, order, inclusion = plans(design, 1, fields, budget)
    strategies = publish_plans(inputs, fields, details, design.seed, pricing)
    _definitions(inputs, strategies, design)
    manifest = dict(design=asdict(design), candidate_units=len(fields), pricing=pricing,
                    area_limit_ha=design.area_limit_acres * ACRE_HA,
                    public_limit_usd=budget / 100, reference="crop source, unit delivery",
                    thresholds_kg_yr=TARGETS, strategies=len(strategies), studies=list(CASES),
                    landscape_seeds=design.landscape_seeds, susceptibility=list(SUSCEPTIBILITY),
                    contact=list(CONTACT), load_contact=list(LOAD_CONTACT), diagnostic_replays=list(AUDITS))
    (out / "design.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    land.to_file(out / "fields.gpkg", layer="fields", engine="pyogrio", index=False)
    fields.to_csv(out / "fields.csv", index=False)
    adoption_sensitivity(fields.crop_ha.sum()).to_csv(out / "prior_use.csv", index=False)
    inclusion["frequency"] = inclusion.included / design.inventories
    inclusion.to_csv(out / "inclusion.csv", index=False)
    for name, frame in (("plans", details), ("orders", order)):
        frame.to_csv(out / f"{name}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return strategies, details, land


def _run_case(out, case):
    """Execute an independent framework study after all shared inputs are frozen.

    Parameters
    ----------
    out : pathlib.Path
        Staging directory with the shared study inputs.
    case : str
        Study identifier and output subdirectory.
    """
    print(f"Fivemile study: {case}", flush=True)
    run_study(out / "inputs" / f"study_{case}.yaml", out / case)


def run(output, design=Design(), *, study_workers=1):
    """Reuse physical plans across maps and run a separate waterway contact test.

    Parameters
    ----------
    output : pathlib.Path
        New directory for portable inputs, retained studies and paired results.
    design : Design
        Inventory count, stochastic parameter sets, replicates and base seed.
    study_workers : int
        Maximum simultaneous studies. Each uses one framework worker.
    """
    if type(study_workers) is not int or study_workers < 1:
        raise ValueError("Expected a positive study worker count")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new output directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        out = Path(tmp) / "pilot"
        out.mkdir()
        strategies, details, land = _prepare(out, design)
        if study_workers == 1:
            for case in STUDIES:
                _run_case(out, case)
        else:
            with ProcessPoolExecutor(max_workers=min(study_workers, len(STUDIES))) as pool:
                jobs = [pool.submit(_run_case, out, case) for case in STUDIES]
                for job in jobs:
                    job.result()
        evaluations = summarize(out, CASES, strategies, details)
        fields = summarize_susceptibility(out, evaluations, design.landscape_seeds)
        enrolled = enrolled_loads(fields, details)
        enrolled.to_csv(out / "enrolled_loads.csv", index=False)
        summarize_sensitivities(out, evaluations, details, fields, enrolled, design.landscape_seeds)
        run_contact(out / "contact", land, design.landscape_seeds)
        run_load_contact(out / "load_contact", land, design.landscape_seeds)
        out.rename(output)


def add_design_arguments(parser, *, defaults=True):
    """Use the same dimension names for the standalone pilot and the offline demo.

    Parameters
    ----------
    parser : argparse.ArgumentParser
        Command parser for any Fivemile run.
    defaults : bool
        For review or replay, distinguish omitted inputs from explicit changes.
    """
    parser.add_argument("--study-workers", type=int, default=1 if defaults else None,
                        help="concurrent independent framework studies")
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
                            default=value if defaults else None, help=descriptions[key])


def main():
    """Run the standard studies without the whole-host comparison or figures."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("output", type=Path, help="new output directory")
    add_design_arguments(parser)
    args = vars(parser.parse_args())
    output = args.pop("output")
    workers = args.pop("study_workers")
    run(output, Design(**args), study_workers=workers)
    print(f"Fivemile pilot saved in {output}")


if __name__ == "__main__":
    main()
