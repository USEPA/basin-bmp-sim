"""Prepare priced study grids and inspect plans before annual evaluation."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import yaml

from basin_bmp_sim.common.json_io import artifact_json_bytes
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.cost_metrics import _check_areas, crossings, screen_block
from examples.east_fork.tools.enrollment import (
    DECISIONS,
    IDS,
    _generate,
    _write,
    prepare_blocks,
)
from examples.east_fork.tools.ledgers import _accounts, _booking, account
from examples.east_fork.tools.rates import (
    DEFAULT_AREA_ACRES,
    DEFAULT_SCHEDULE,
    SOURCE,
    price_settings,
)
from examples.east_fork.tools.records import CASES, RULES
from examples.east_fork.tools.verify import study_index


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


def _project(folder, settings, case, *, screen=False):
    """Generate each selected physical draw once, with no annual response estimates.

    Parameters
    ----------
    folder : pathlib.Path
        One fully prepared payment schedule.
    settings : dict
        Payment rates and constraints.
    case : str
        Any prepared case. All cases share the same physical definition.
    screen : bool, optional
        Also record unrestricted county offers for the analytical cent grid.

    Returns
    -------
    tuple
        Checked bookings by plan ID and optional queues by rule and draw.
    """

    folder = folder.resolve()
    budget = folder / "budget"
    plan = prepare_study(budget / f"study_{case}.yaml", folder.parent / "preview")[2]
    bookings, queues = {}, []
    for seeds in plan["replication_seeds"]:
        block = seeds["index"]
        seed, = set(seeds["strategy_base_seeds"].values())
        for rid in IDS:
            area = folder / "enrollment" / f"block_{block}"
            enrollment = prepare_study(area / f"study_{case}_{rid}.yaml", folder.parent / "preview")[2]
            experiment = yaml.safe_load(Path(enrollment["evaluation"]).read_bytes())["experiment"]
            if experiment["inventory_ids"] != [rid]:
                raise ValueError("Mismatched projected inventory ID")
            for row in plan["strategies"] + enrollment["strategies"]:
                rule, limit, code = row["name"].split("_")
                code = int(code)
                if limit == "budget":
                    raw = yaml.safe_load(Path(row["strategy"]).read_bytes())
                    cfg = resolve_strategy(dict(raw, base_seed=seed), budget)
                else:
                    cfg = resolve_strategy(yaml.safe_load(row["inline_strategy"]), area)
                    if cfg["base_seed"] != seed:
                        raise ValueError("Price projection has mismatched enrollment seeds or inventory IDs")
                inv = _generate(cfg, rid)
                digest = sha256(artifact_json_bytes(inv)).hexdigest()
                rate = settings["pricing"]["rates"][str(code)]["public_usd_ha"]
                bookings[block, rule, limit, code, rid] = _booking(inv, code, rate, digest)
            if screen:
                for rule in RULES:
                    raw = yaml.safe_load((DECISIONS.parent / f"strategies/{rule}_budget_590.yaml").read_bytes())
                    raw.pop("budget_usd")
                    cfg = resolve_strategy(dict(raw, base_seed=seed), DECISIONS.parent / "strategies")
                    queue = _generate(cfg, rid)
                    queues.append(dict(block=block, rule=rule, inventory=rid,
                                       ordered_pids=" ".join(p["pid"] for p in queue["placements"])))
    return bookings, queues


def _preview_prices(stage, prices, case, screen):
    """Check new enrollments and fixed-field repricing separately from evaluated ledgers.

    Parameters
    ----------
    stage : pathlib.Path
        Prepared schedules and new preview folder.
    prices : dict
        Selected payment schedules and caps.
    case : str
        First prepared case, used only for the shared enrollment definitions.
    screen : bool
        Add analytical TP sensitivities to the 793 possible whole-cent payments.
    """

    bookings = {}
    for name, settings in prices.items():
        plans, orders = _project(stage / name, settings, case, screen=screen and name == DEFAULT_SCHEDULE)
        bookings[name] = plans
        if orders:
            queues = pd.DataFrame(orders)
    ledger = _accounts(bookings, prices).drop(columns="evaluated_price_case")
    folder = stage / "plans"
    folder.mkdir()
    ledger.to_csv(folder / "accounting.csv", index=False)
    if screen:
        parcel_uri = (SOURCE / "parcels.gpkg").resolve().as_uri()
        with closing(sqlite3.connect(parcel_uri + "?mode=ro", uri=True)) as db:
            fields = pd.read_sql_query("SELECT pid,crop_ha,tile_crop_ha FROM weight_drainage ORDER BY pid", db)
        cap = prices[DEFAULT_SCHEDULE]["budget_usd"]
        grid = pd.concat([screen_block(fields, rows, block, cap)
                          for block, rows in queues.groupby("block")], ignore_index=True)
        _check_areas(grid, ledger, prices)
        grid.to_csv(folder / "price_screen.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        crossings(grid).to_csv(folder / "crossings.csv", index=False)


def prepare_prices(output, *, all_programs=False, nutrient_prices=False, cases=CASES, reduced=False,
                   plans_only=False, independent_prices=False):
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
    plans_only : bool, optional
        Also project the payment ledger with the native generator and no evaluations.
    independent_prices : bool, optional
        For the expanded comparison, run every schedule independently as a cross-check.

    Returns
    -------
    dict
        Price settings by schedule, also saved in rates.json.
    """
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    if independent_prices and not all_programs:
        raise ValueError("Independent payment cross-check applies only to --all-programs")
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
        # Relative paths survive moves. The shell loop invokes the installed commands.
        with (stage / "studies.tsv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            for path in sorted(stage.rglob("study_*.yaml")):
                source = path.relative_to(stage)
                target = source.parent / path.stem.removeprefix("study_")
                # Keep the complete schedule inputs for plan reconstruction and independent QA.
                # Only unrestricted, capped 590 can switch fields when its price changes.
                if all_programs and not independent_prices and source.parts[0] != DEFAULT_SCHEDULE:
                    if path.parent.name != "budget":
                        continue
                    study = yaml.safe_load(path.read_bytes())
                    study["strategies"] = [r for r in study["strategies"] if r["name"].endswith("_budget_590")]
                    study["independent_replications"]["comparisons"] = []
                    source = source.with_name("changed_" + target.name + ".yaml")
                    _write(stage / source, study)
                writer.writerow((source.as_posix(), target.as_posix(), int(path.parent.name == "budget")))
        if plans_only:
            _preview_prices(stage, prices, cases[0], all_programs or nutrient_prices)
        stage.rename(output)
    return prices


def reprice_study(study, output, schedules):
    """Price retained county-standard budget fields without regenerating any inventory.

    Parameters
    ----------
    study, output : pathlib.Path
        Completed budget study or replication parent and fresh accounting directory.
    schedules : dict
        Prepared funding scenarios including the original county reference.
    """

    if output.exists() or output.resolve().is_relative_to(study.resolve()):
        raise ValueError("Use a new folder outside the original study")
    parent = load_completed_study(study)
    entries = study_index(study)
    county = schedules[DEFAULT_SCHEDULE]
    bookings = {}
    for entry in entries:
        path = Path(entry["study"])
        block = 1 if path == Path(".") else int(path.name)
        if path not in (Path("."), Path("replications") / str(block)):
            raise ValueError("Expected a single study or one replication parent")
        rule, limit, code = entry["strategy"].split("_")
        run = load_retained_stream_results(study / entry["run"])
        if (limit != "budget" or rule not in RULES or run.strategy.get("budget_usd") != county["budget_usd"]
                or run.manifest_sha256 != entry["run_manifest_sha256"]):
            raise ValueError("Expected verified county budget plans")
        rate = county["pricing"]["rates"][code]["public_usd_ha"]
        for rid, inv in run.inventories.items():
            key = block, rule, limit, int(code), rid
            digest = next(r["inventory_sha256"] for r in run.records if r["realization_id"] == rid)
            if key in bookings:
                raise ValueError("Duplicate county plan")
            bookings[key] = _booking(inv, int(code), rate, digest)
    ledger = pd.concat([account(bookings, bookings, name, spec, "same_treatment", DEFAULT_AREA_ACRES)
                        for name, spec in schedules.items()], ignore_index=True)
    if parent != load_completed_study(study):
        raise ValueError("Original study changed during repricing")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "accounts"
        folder.mkdir()
        ledger.to_csv(folder / "fixed_treatment.csv", index=False)
        pd.DataFrame(entries).to_csv(folder / "sources.csv", index=False)
        (folder / "rates.json").write_text(json.dumps(schedules, indent=2) + "\n", encoding="utf-8")
        folder.rename(output)


def main():
    """Write portable price studies, a batch list and optional plan-only accounts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all-programs", action="store_true")
    group.add_argument("--nutrient-prices", action="store_true")
    parser.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    parser.add_argument("--reduced", action="store_true")
    parser.add_argument("--independent-prices", action="store_true",
                        help="rerun all 24 programs per schedule as an independent QA check")
    parser.add_argument("--plans-only", action="store_true", help="also check fixed and re-enrolled plans")
    parser.add_argument("--fixed-study", type=Path, help="reprice retained county budget fields only")
    args = parser.parse_args()
    study = vars(args).pop("fixed_study")
    if study is None:
        prepare_prices(**vars(args))
    else:
        if args.plans_only or args.reduced or args.independent_prices or args.cases != CASES:
            parser.error("Repricing cannot change the saved design")
        schedules = price_settings(all_programs=args.all_programs, nutrient_prices=args.nutrient_prices)
        reprice_study(study, args.output, schedules)


if __name__ == "__main__":
    main()
