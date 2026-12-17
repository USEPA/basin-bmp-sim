"""Prepare portable Fivemile studies for payment and funding changes."""

import argparse
import csv
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import yaml

from scripts.east_fork_cost_accounting import price_cases
from scripts.east_fork_nutrient_prices import nutrient_cases
from scripts.east_fork_programs import program_cases
from scripts.prepare_east_fork_blocks import CASES, DECISIONS, IDS, SOURCE, _write, prepare_blocks


def price_settings(*, all_programs=False, nutrient_prices=False):
    """Resolve the payment schedules against the distributed county cap.

    Parameters
    ----------
    all_programs : bool, optional
        Use the three prices for all 24 programs.
    nutrient_prices : bool, optional
        Use six 590 prices for the six uniform programs.

    Returns
    -------
    dict
        Pricing, resource factor and cap by schedule in study order.
    """
    if all_programs and nutrient_prices:
        raise ValueError("Select only one price experiment")
    budget = yaml.safe_load((SOURCE / "study.yaml").read_bytes())["strategy_defaults"]["budget_usd"]
    factory = program_cases if all_programs else nutrient_cases if nutrient_prices else price_cases
    return factory(budget)


def _payments(folder, name, settings):
    """Supply the unrounded per-acre rate to the native cost reader.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing one or more standard study inputs.
    name : str
        Payment sensitivity label.
    settings : dict
        Price schedule and coverage assumptions.
    """
    with (folder / "payments.csv").open("w", newline="", encoding="utf-8") as stream:
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(["cps", "cost_component", "unit", "value"])
        for cps, row in settings["pricing"]["rates"].items():
            out.writerow([cps, name, "usd/ac", row["public_usd_ac"]])


def _evaluation(source, target, case, reduced):
    """Keep crossed landscape levels and the original block and inventory IDs.

    Parameters
    ----------
    source, target : pathlib.Path
        Prepared evaluation and new portable copy.
    case : str
        Case-specific formulation name.
    reduced : bool
        Keep just one response draw per landscape and one replicate.
    """
    ev = yaml.safe_load(source.read_bytes())
    ev["input_files"]["model_config"] = f"formulation_{case}.yaml"
    if reduced:
        experiment = ev["experiment"]
        values = experiment["parameter_draws"]["landscape_seed"]["values"]
        experiment.update(parameter_sets=len(values), replicates=1)
    _write(target, ev)


def _budget(folder, prepared, settings, cases, all_programs, reduced):
    """Write replicated budget studies with matching generation and analysis caps.

    Parameters
    ----------
    folder, prepared : pathlib.Path
        New budget inputs and first block with local formulation paths.
    settings : dict
        Rates and applicable public cap.
    cases : tuple of str
        Selected annual evaluations.
    all_programs, reduced : bool
        Include all targeting rules and trim the response grid, respectively.
    """
    folder.mkdir()
    _payments(folder, folder.parent.name, settings)
    for asset in ("domain.gpkg", "parcels.gpkg", "bmp_efficiency.csv", "outlets.gpkg"):
        shutil.copyfile(SOURCE / asset, folder / asset)
    for case in cases:
        study = yaml.safe_load((DECISIONS / f"study_{case}.yaml").read_bytes())
        evaluation = f"evaluation_{case}.yaml"
        _evaluation(DECISIONS / study["evaluation"], folder / evaluation, case, reduced)
        model = f"formulation_{case}.yaml"
        shutil.copyfile(prepared / model, folder / model)
        study["evaluation"] = evaluation
        study["analysis"]["budget_usd"] = settings["budget_usd"]
        selected = []
        for row in study["strategies"]:
            if all_programs or row["name"].startswith("uniform_"):
                cfg = yaml.safe_load((DECISIONS / row["strategy"]).read_bytes())
                cfg.update(budget_usd=settings["budget_usd"], cost_table="payments.csv")
                cfg["parcel_source"].update(path="parcels.gpkg", domain_path="domain.gpkg")
                strategy = row["name"] + ".yaml"
                _write(folder / strategy, cfg)
                selected.append(dict(name=row["name"], strategy=strategy))
        study["strategies"] = selected
        names = {s["name"] for s in selected}
        rep = study["independent_replications"]
        rep["comparisons"] = [pair for pair in rep["comparisons"]
                              if pair["left"] in names and pair["right"] in names]
        _write(folder / f"study_{case}.yaml", study)


def _enrollment(folder, source, settings, cases, all_programs, reduced):
    """Preserve the paired counts and masks and apply the cap only to prior use.

    Parameters
    ----------
    folder, source : pathlib.Path
        Enrollment destination and prepared native block inputs.
    settings : dict
        Rates and applicable public cap.
    cases : tuple of str
        Selected annual evaluations.
    all_programs, reduced : bool
        Include every offered program and trim the response grid, respectively.
    """
    for original in sorted(source.glob("block_*")):
        block = folder / original.name
        block.mkdir(parents=True)
        _payments(block, folder.parent.name, settings)
        for asset in original.iterdir():
            if asset.suffix != ".yaml" and asset.name != "payments.csv":
                shutil.copyfile(asset, block / asset.name)
        for case in cases:
            model = f"formulation_{case}.yaml"
            shutil.copyfile(original / model, block / model)
            for rid in IDS:
                name = f"study_{case}_{rid}.yaml"
                study = yaml.safe_load((original / name).read_bytes())
                evaluation = study["evaluation"]
                _evaluation(original / evaluation, block / evaluation, case, reduced)
                study["strategies"] = [s for s in study["strategies"]
                                       if all_programs or s["name"].startswith("uniform_matched_")]
                for row in study["strategies"]:
                    if "_prior_" in row["name"]:
                        row["budget_usd"] = settings["budget_usd"]
                _write(block / name, study)


def prepare_prices(output, *, all_programs=False, nutrient_prices=False, cases=CASES, reduced=False):
    """Prepare every schedule from a single native enrollment design.

    Parameters
    ----------
    output : pathlib.Path
        Fresh root for the rate index, budget studies and enrollment blocks.
    all_programs : bool, optional
        Include all targeting rules, matched and prior-use treatments.
    nutrient_prices : bool, optional
        Use the six-price 590 experiment instead of six funding cases.
    cases : sequence of str, optional
        Scientific cases to prepare in every schedule.
    reduced : bool, optional
        Keep the maps, blocks and inventories with one response and replicate.

    Returns
    -------
    dict
        Price settings by schedule, also saved in rates.json.
    """
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    cases = tuple(cases)
    if not cases or len(set(cases)) != len(cases) or not set(cases).issubset(CASES):
        raise ValueError("Expected distinct Fivemile scientific cases")
    prices = price_settings(all_programs=all_programs, nutrient_prices=nutrient_prices)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        source = Path(scratch) / "blocks"
        prepare_blocks(source)
        stage = Path(scratch) / "prices"
        stage.mkdir()
        (stage / "rates.json").write_text(json.dumps(prices, indent=2) + "\n", encoding="utf-8")
        for name, settings in prices.items():
            folder = stage / name
            folder.mkdir()
            _budget(folder / "budget", source / "block_1", settings, cases, all_programs, reduced)
            _enrollment(folder / "enrollment", source, settings, cases, all_programs, reduced)
        stage.rename(output)
    return prices


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all-programs", action="store_true")
    group.add_argument("--nutrient-prices", action="store_true")
    parser.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    parser.add_argument("--reduced", action="store_true")
    prepare_prices(**vars(parser.parse_args()))
