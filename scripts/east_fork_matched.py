"""Run paired East Fork controls on identical crop hosts with common pricing."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
from hashlib import sha256
import json
import logging
from math import fsum, isclose, isfinite
from pathlib import Path

import shutil
import sqlite3

import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.provenance import scientific_software_manifest
from basin_bmp_sim.config.annual.settings import resolve_config_paths
from basin_bmp_sim.config.strategy import absolute_strategy_paths, resolve_strategy
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventories import publish_inventory_ensemble, stage_inventory_ensemble
from basin_bmp_sim.outputs.streaming import iter_retained_evaluations, iter_retained_inventories

LOGGER = logging.getLogger(__name__)
CODES = (329, 340, 590)
CASES = ("statistical", "plet_rusle")
EXAMPLE = Path("examples/east_fork")
MATCHED = Path(__file__).resolve().parents[1] / "examples" / "east_fork" / "science" / "matched"
BASE_SEED = 901
VARIANTS = {"statistical": ("fixed", "variable", "mean_loads", "vary_loads_only"),
            "plet_rusle": ("fixed", "variable")}


def quantile_mean(row):
    """Integrate the example's piecewise linear quantile function exactly.

    Parameters
    ----------
    row : mapping
        One stochastic component with endpoints and optional pNN ordinates.

    Returns
    -------
    float
        Expected rate in the original units.
    """
    points = [(0., float(row["min"])), (1., float(row["max"]))]
    for k, v in row.items():
        if k.startswith("p") and k[1:].isdigit() and v not in (None, ""):
            points.append((int(k[1:]) / 100., float(v)))
    points.sort()
    if (not all(isfinite(v) for _, v in points)
            or any(u >= v or a > b for (u, a), (v, b) in zip(points, points[1:]))):
        raise ValueError("Expected ordered percentile inputs")
    return fsum((v - u) * (a + b) / 2 for (u, a), (v, b) in zip(points, points[1:]))


def _strategy(code, count, legacy_costs):
    """Read the native strategy, optionally fixing prices at archived expectations.

    Parameters
    ----------
    code : int
        Active practice.
    count : int
        Number of ten-field draws.
    legacy_costs : bool
        Select archived component means instead of FY 2025 benchmarks.

    Returns
    -------
    dict
        Physical strategy ready for resolution or a file-backed study.
    """
    config = absolute_strategy_paths(read_config(MATCHED / f"strategy_{code}.yaml"), MATCHED)
    config["n_realizations"] = count
    if legacy_costs:
        del config["cost_table"]
        with (MATCHED.parents[1] / "practices/legacy/stochastic.csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        for practice in config["practices"]:
            components = [r for r in rows if int(r["cps"]) == practice["cps"]]
            if not components or any(r["unit"].lower() != "usd/ha" for r in components):
                raise ValueError("Expected archived area-based component prices")
            price = fsum(quantile_mean(r) for r in components)
            practice["cost_components"] = [dict(unit="usd/ha", statistics=dict(value=price))]
    return config


def _index(inventories):
    """Check the complete matched physical grid before replay or export.

    Parameters
    ----------
    inventories : list of dict
        Unmodified generated or archived inventories.

    Returns
    -------
    dict
        Original records keyed by practice and realization ID.
    """
    hosts, index = {}, {}
    for inv in inventories:
        validate_inventory(inv)
        rid = inv["realization_id"]
        placements = inv["placements"]
        pids = tuple(p["pid"] for p in placements)
        if (len(pids) != 10 or len(set(pids)) != 10 or hosts.setdefault(rid, pids) != pids
                or len({p["cps"] for p in placements}) != 1):
            raise ValueError("Expected the same ten distinct hosts for each practice")
        key = placements[0]["cps"], rid
        if key in index:
            raise ValueError("Duplicate matched inventory")
        index[key] = inv
    if not hosts or set(index) != {(c, i) for c in CODES for i in range(1, len(hosts) + 1)}:
        raise ValueError("Incomplete set of matched inventories")
    return index


def paired_inventories(count, *, legacy_costs=False):
    """Use the same native strategies for callers needing only the physical plans.

    Parameters
    ----------
    count : int
        Number of independent ten-site draws per alternative.
    legacy_costs : bool, optional
        Use expectations of the archived stochastic components for reproduction.

    Returns
    -------
    list of dict
        Physical inventories ordered by practice and realization ID.
    """
    rows = []
    for code in CODES:
        strategy = BMPStrategy(resolve_strategy(_strategy(code, count, legacy_costs), MATCHED))
        rows.extend(strategy.generate(i, seed) for i, seed in enumerate(strategy.worker_seeds(), 1))
    _index(rows)
    return rows


def _replay_evaluation(folder, source, model, case):
    """Bind a cross-checkout replay to the working revision's scientific inputs.

    Parameters
    ----------
    folder : pathlib.Path
        New directory for the replay definitions.
    source : pathlib.Path
        Matched evaluation template from the current checkout.
    model : str
        Statistical or PLET/RUSLE formulation.
    case : str
        Matched scientific contrast.

    Returns
    -------
    pathlib.Path
        Evaluation file referencing the comparison revision's inputs.
    """
    base = EXAMPLE.resolve() / model
    mode = "stochastic" if case == "variable" else "deterministic"
    path = base / mode / "formulation.yaml"
    if case in ("mean_loads", "vary_loads_only"):
        config = resolve_config_paths(read_config(path), path)
        variable = base / "stochastic" / "parcels.gpkg"
        if case == "mean_loads":
            # Earlier revisions may have different percentiles. Only replace
            # the three control rates in a copy of their fixed parcel inputs.
            target = folder / "parcels_mean.gpkg"
            shutil.copyfile(config["parcels"], target)
            with closing(sqlite3.connect(variable.as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                rates = [dict(row) for row in db.execute("SELECT * FROM input_pollutant_load_rate")]
            if len(rates) != 3 or {row["pollutant"] for row in rates} != {"TN", "TP", "TSS"}:
                raise ValueError("Expected three aggregate pollutant curves for matched replay")
            with closing(sqlite3.connect(target)) as db, db:
                for row in rates:
                    cursor = db.execute("UPDATE input_pollutant_load_rate SET value=? WHERE pollutant=?",
                                        (quantile_mean(row), row["pollutant"]))
                    if cursor.rowcount != 1:
                        raise ValueError("Expected one fixed background rate per pollutant")
            config["parcels"] = target.name
        else:
            config["parcels"] = str(variable)
        path = folder / f"formulation_{case}.yaml"
        path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    evaluation = read_config(source)
    evaluation["input_files"]["model_config"] = str(path.resolve())
    destination = folder / source.name
    destination.write_text(yaml.safe_dump(evaluation, sort_keys=False), encoding="utf-8")
    return destination


def _inputs(folder, count, legacy_costs, replay):
    """Prepare the six standard study files for nondefault sizes, prices or replay.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh destination for the runnable inputs.
    count : int
        Number of physical draws per practice.
    legacy_costs : bool
        Select archived component expectations.
    replay : dict or None
        Verified records by practice and realization, supplied only for replay.
    """
    folder.mkdir()
    strategies = []
    for code in CODES:
        name = f"cps_{code}"
        config = _strategy(code, count, legacy_costs)
        if replay is None:
            path = folder / f"strategy_{code}.yaml"
            path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
            strategies.append(dict(name=name, strategy=path.name))
        else:
            # Retain the archived placements and costs verbatim. The current
            # physical snapshot is used only to verify host and design compatibility.
            config.pop("cost_table")
            resolved = resolve_strategy(config, MATCHED)
            source = folder / name
            staged = stage_inventory_ensemble(
                source, (replay[code, i] for i in range(1, count + 1)),
                strategy_bytes=yaml.safe_dump(config, sort_keys=False).encode(),
                resolved_strategy=resolved, base_seed=config["base_seed"],
                seed_policy="east-fork-matched-replay", requested=count,
                landscape_sha256=BMPStrategy(resolved).landscape_sha256,
                software=scientific_software_manifest(), sources={}, gis_tables=False)
            publish_inventory_ensemble(source, staged)
            strategies.append(dict(name=name, inventory_source=name))
    for model, cases in VARIANTS.items():
        for case in cases:
            filename = f"study_{model}_{case}.yaml"
            study = read_config(MATCHED / filename)
            evaluation = MATCHED / study["evaluation"]
            if replay is not None and EXAMPLE.is_dir() and EXAMPLE.resolve() != MATCHED.parents[1]:
                evaluation = _replay_evaluation(folder, evaluation, model, case)
            study.update(strategies=strategies, evaluation=str(evaluation))
            (folder / filename).write_text(yaml.safe_dump(study, sort_keys=False), encoding="utf-8")


def collect(output, replay=None):
    """Export the two historical CSVs after checking all six retained studies.

    Parameters
    ----------
    output : pathlib.Path
        Root containing all completed study directories.
    replay : dict or None, optional
        Original physical records to check during replay.
    """
    physical = {} if replay is None else dict(replay)
    for model, cases in VARIANTS.items():
        rows, baselines = {}, {}
        for case in cases:
            for code in CODES:
                root = output / f"{model}_{case}" / "runs" / f"cps_{code}"
                plans = iter_retained_inventories(root)
                evaluations = iter_retained_evaluations(root)
                for inv, record in zip(plans, evaluations, strict=True):
                    rid = inv["realization_id"]
                    if (record["realization_id"] != rid or physical.setdefault((code, rid), inv) != inv
                            or any(p["cps"] != code for p in inv["placements"])):
                        raise ValueError("Matched intervention changed across cases")
                    ids = [p["pid"] for p in inv["placements"]]
                    area = fsum(p["design"]["cost_quantity_ha"] for p in inv["placements"])
                    digest = sha256(json.dumps(inv, sort_keys=True).encode()).hexdigest()
                    row = dict(model=model, case=case, strategy=str(code), inventory_id=rid,
                               parameter_set_id=record["parameter_set_id"], replicate_id=record["replicate_id"],
                               seed=record["evaluation_seed"], inventory_sha256=digest,
                               host_ids="|".join(ids), placements=len(ids), unique_area_ha=area,
                               placement_area_ha=area, cost_usd=inv["total_cost_usd"])
                    for pol in ("TN", "TP", "TSS"):
                        pair = record["values"][pol + "_export"]["1"]
                        reference = baselines.setdefault((rid, case, pol), pair["baseline"])
                        if not isclose(reference, pair["baseline"], abs_tol=1e-8, rel_tol=1e-12):
                            raise ValueError("Changing the intervention changed the paired baseline")
                        row[pol + "_baseline"] = pair["baseline"]
                        row[pol + "_scenario"] = pair["scenario"]
                    if (code, rid, case) in rows:
                        raise ValueError("Expected one evaluation per inventory and case")
                    rows[code, rid, case] = row
        _index(list(physical.values()))
        if len(rows) != len(physical) * len(cases):
            raise ValueError("Incomplete matched evaluation grid")
        with (output / f"{model}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(next(iter(rows.values()))))
            writer.writeheader()
            writer.writerows(rows[code, rid, case] for code, rid in sorted(physical) for case in cases)
    inventories = [physical[key] for key in sorted(physical)]
    with (output / "inventories.json").open("x", encoding="utf-8") as stream:
        json.dump(inventories, stream, indent=2)


def main():
    """Run the matched studies and retain the standard runs behind each scalar table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--pairs", type=int, default=24)
    source.add_argument("--replay", type=Path, help="Use saved inventories from the corrected checkout.")
    parser.add_argument("--legacy-costs", action="store_true", help="Reproduce original component means.")
    args = parser.parse_args()
    if args.replay and args.legacy_costs:
        parser.error("--replay uses the saved inventory prices")
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    output = args.output.resolve()
    replay = _index(json.loads(args.replay.read_text(encoding="utf-8"))) if args.replay else None
    count = len(replay) // len(CODES) if replay is not None else args.pairs
    output.mkdir(parents=True, exist_ok=False)
    inputs = MATCHED
    if count != 1 or replay is not None or args.legacy_costs:
        inputs = output / "inputs"
        _inputs(inputs, count, args.legacy_costs, replay)
    for model, cases in VARIANTS.items():
        for case in cases:
            run_study(inputs / f"study_{model}_{case}.yaml", output / f"{model}_{case}")
    collect(output, replay)


if __name__ == "__main__":
    main()
