"""Prepare ordinary Fivemile study inputs for two fixed eligibility scenarios.

The distributed inputs are ready to run. This optional preparation step uses
the framework to obtain full orders, then writes counts and eligibility only.
It never constructs funded inventories or calculates pollutant responses.
"""

import argparse
from contextlib import closing
from copy import deepcopy
import csv
from decimal import Decimal
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study


SOURCE = Path(__file__).resolve().parents[1] / "examples/east_fork/equal_budget"
INPUTS = ("study.yaml", "evaluation.yaml", "formulation.yaml", "payments.csv", "prior_use.csv",
          "bmp_efficiency.csv", "domain.gpkg", "outlets.gpkg", "parcels.gpkg")
IDS = (1, 2)
ACRE_HA = Decimal("0.40468564224")


def field_count(placements, acres):
    """Count consecutive whole fields that fit, including exact equality.

    Parameters
    ----------
    placements : list of dict
        Native ordered full-field placements, one per cropped unit.
    acres : Decimal
        Maximum physical area in acres.

    Returns
    -------
    int
        Number of fields up to the acreage limit, possibly zero.
    """
    remaining = acres * ACRE_HA
    for index, placement in enumerate(placements):
        remaining -= Decimal(str(placement["design"]["cost_quantity_ha"]))
        if remaining < 0:
            return index
    return len(placements)


def _eligibility(folder):
    """Populate practice-specific eligibility tables in the staged parcel copy.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh input directory containing all cropped units and prior-use flags.
    """
    with (folder / "prior_use.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db, db:
        pids = {str(pid) for pid, in db.execute("SELECT pid FROM parcels")}
        if len(rows) != len(pids) or {r["pid"] for r in rows} != pids:
            raise ValueError("Expected one prior-use row per cropped unit")
        for rid in IDS:
            for code in (329, 340):
                key = f"prior_{code}_{rid}"
                table = f"eligible_{code}_{rid}"
                if any(row.get(key) not in ("0", "1") for row in rows):
                    raise ValueError(f"Expected a 0 or 1 flag in {key}")
                db.execute(f"CREATE TABLE IF NOT EXISTS {table} ("
                           "fid INTEGER PRIMARY KEY, pid INTEGER NOT NULL UNIQUE REFERENCES parcels(pid), "
                           "cps INTEGER NOT NULL)")
                db.execute(f"DELETE FROM {table}")
                db.executemany(f"INSERT INTO {table} (pid, cps) VALUES (?, ?)",
                               [(int(row["pid"]), code) for row in rows if row[key] == "0"])
                db.execute("INSERT OR IGNORE INTO gpkg_contents (table_name, data_type, identifier) "
                           "VALUES (?, 'attributes', ?)", (table, table))


def _counts(folder, acres):
    """Derive paired counts from the native generator before any annual study runs.

    Parameters
    ----------
    folder : pathlib.Path
        Staged copy of the equal-budget example.
    acres : Decimal
        Matched area limit per alternative.

    Returns
    -------
    dict
        Field counts keyed by offer rule and original inventory ID.
    """
    _, _, plan, _, _ = prepare_study(folder / "study.yaml", folder.parent / "preflight")
    orders, counts = {}, {}
    for entry in plan["strategies"]:
        rule = entry["name"].split("_", 1)[0]
        cfg = resolve_strategy(yaml.safe_load(entry["inline_strategy"]), folder)
        cfg.pop("budget_usd")
        cfg["max_placements"] = len(cfg["parcels"])
        strategy = BMPStrategy(cfg)
        for rid in IDS:
            full = strategy.generate(rid, strategy.worker_seed(rid))
            placements = full["placements"]
            key = rule, rid
            order = [(p["pid"], p["design"]["cost_quantity_ha"]) for p in placements]
            if len(order) != len(cfg["parcels"]) or order != orders.setdefault(key, order):
                raise ValueError(f"Full field orders or areas disagree for {key}")
            counts[key] = field_count(placements, acres)
    return counts


def prepare(source, output, acres):
    """Write ready-to-run studies in a fresh directory, leaving the source intact.

    Parameters
    ----------
    source : pathlib.Path
        Original equal-budget input directory with the two prior-use scenarios.
    output : pathlib.Path
        New destination for the portable input set.
    acres : Decimal
        Nonnegative matched area ceiling in acres.
    """
    if output.exists():
        raise FileExistsError(output)
    if not acres.is_finite() or acres < 0:
        raise ValueError("Expected a finite nonnegative acreage limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "inputs"
        folder.mkdir()
        for name in INPUTS:
            shutil.copyfile(source / name, folder / name)
        base = yaml.safe_load((folder / "study.yaml").read_text(encoding="utf-8"))
        evaluation = yaml.safe_load((folder / "evaluation.yaml").read_text(encoding="utf-8"))
        defaults = base["strategy_defaults"]
        if defaults["n_realizations"] != len(IDS) or not defaults["deterministic_design"]:
            raise ValueError("This example requires two inventories and deterministic full-field designs")
        expected = {f"{rule}_budget_{code}": [code]
                    for rule in ("uniform", "area", "drainage") for code in (329, 340, 590)}
        if ({row["name"]: row.get("practices") for row in base["strategies"]} != expected
                or any(set(row) != {"name", "practices", "parcel_source"} for row in base["strategies"])):
            raise ValueError("Use the nine single-practice strategies with shared defaults")
        _eligibility(folder)
        counts = _counts(folder, acres)
        for rid in IDS:
            study = deepcopy(base)
            study["evaluation"] = f"evaluation_enrollment_{rid}.yaml"
            evaluation["experiment"]["inventory_ids"] = [rid]
            budget = study["strategy_defaults"].pop("budget_usd")
            for row in study["strategies"]:
                rule = row["name"].split("_")[0]
                row["name"] = row["name"].replace("_budget_", "_matched_")
                row["max_placements"] = counts[rule, rid]
            for row in base["strategies"]:
                if row["practices"][0] == 590:
                    continue
                prior = deepcopy(row)
                prior["name"] = row["name"].replace("_budget_", "_prior_")
                prior["budget_usd"] = budget
                parcel = prior["parcel_source"]
                del parcel["default_eligible_cps"]
                parcel["eligibility_table"] = f"eligible_{row['practices'][0]}_{rid}"
                study["strategies"].append(prior)
            note = f"# Inventory {rid}. Matched counts use {acres} acres. Only prior-use programs have a dollar cap.\n"
            path = folder / f"study_enrollment_{rid}.yaml"
            path.write_text(note + yaml.safe_dump(study, sort_keys=False), encoding="utf-8")
            (folder / study["evaluation"]).write_text(
                yaml.safe_dump(evaluation, sort_keys=False), encoding="utf-8")
            prepare_study(path, folder.parent / f"check_{rid}")
        folder.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--area-acres", type=Decimal, default=Decimal("1400"))
    args = parser.parse_args()
    prepare(args.source.resolve(), args.output.resolve(), args.area_acres)
