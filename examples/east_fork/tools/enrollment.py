"""Derive whole-field limits, eligibility and replayable plans using BMPStrategy."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sqlite3
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from math import fsum, isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.bmp_generation.strategy import SEED_POLICY as INVENTORY_SEED_POLICY
from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.money import placement_cents, usd_cents
from basin_bmp_sim.common.provenance import (
    scientific_software_manifest,
    source_file_sha256,
)
from basin_bmp_sim.common.random_streams import scoped_seed
from basin_bmp_sim.config.annual.settings import resolve_config_paths
from basin_bmp_sim.config.replications import replication_seeds
from basin_bmp_sim.config.strategy import absolute_strategy_paths, resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.outputs.inventories import (
    publish_inventory_ensemble,
    stage_inventory_ensemble,
)
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from basin_bmp_sim.outputs.streaming import (
    iter_retained_evaluations,
    iter_retained_inventories,
)
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.land import adoption_sensitivity
from examples.east_fork.tools.rates import (
    DEFAULT_AREA_ACRES,
    DEFAULT_BUDGET_USD,
    DEFAULT_SCHEDULE,
    SOURCE,
    quantile_mean,
    resolve_pricing,
    validate_selection,
)
from examples.east_fork.tools.records import (
    CASES,
    CODES,
    PROGRAMS,
    ROOT,
    RULES,
    verify_case,
)

SEED_POLICY = "framework-evaluation-root-v1"

EXAMPLE = Path("examples/east_fork")

MATCHED = (ROOT / "science/matched").resolve()

BASE_SEED = 901

VARIANTS = {"statistical": ("fixed", "variable", "mean_loads", "vary_loads_only"),
            "plet_rusle": ("fixed", "variable")}


@dataclass(frozen=True)
class Design:
    """Paired plans, response draws per map, conditional repeats and load maps."""

    inventories: int = 8
    parameters: int = 2
    replicates: int = 2
    seed: int = 901
    landscapes: int = 4
    payment_schedule: str = DEFAULT_SCHEDULE
    public_budget_usd: float = DEFAULT_BUDGET_USD
    area_limit_acres: float = DEFAULT_AREA_ACRES
    nutrient_scenario: int = 370

    def __post_init__(self):
        """Allow a one-cell check and enforce the evaluator seed domain."""
        validate_selection(self.payment_schedule, self.nutrient_scenario)
        for amount in (self.public_budget_usd, self.area_limit_acres):
            if type(amount) not in (int, float) or not isfinite(amount) or amount <= 0:
                raise ValueError("Expected a positive finite public budget and acreage limit")
        if usd_cents(self.public_budget_usd) / 100 != self.public_budget_usd:
            raise ValueError("Public budget must be specified in whole cents")
        for key in ("seed", "inventories", "parameters", "replicates", "landscapes"):
            value = getattr(self, key)
            if type(value) is not int or value < (0 if key == "seed" else 1) or (key == "seed" and value >= 2**64):
                raise ValueError(f"Invalid {key} for the crossed comparison")

    @property
    def landscape_seeds(self):
        """Address each map independently of the enrollment and response sample sizes.

        Returns
        -------
        list of int
            Exact unsigned seeds, stable when extending the grid.
        """
        return [scoped_seed(self.seed, "parameter_set", i, "landscape_seed")
                for i in range(1, self.landscapes + 1)]


INPUTS = ("study.yaml", "evaluation.yaml", "formulation.yaml", "payments.csv", "prior_use.csv",
          "bmp_efficiency.csv", "domain.gpkg", "outlets.gpkg", "parcels.gpkg")

IDS = (1, 2)

ACRE_HA = Decimal("0.40468564224")

SELECTION = "BMPStrategy"

DECISIONS = SOURCE.parent / "science" / "decisions"


def block_design(design, block):
    """Preserve the pilot as block one and redraw every axis for later blocks.

    Parameters
    ----------
    design : Design
        Pilot dimensions and root seed.
    block : int
        One-based independent repeat number.

    Returns
    -------
    Design
        A new root for offers, prior use, landscapes, response and implementation.
    """
    if type(block) is not int or block < 1:
        raise ValueError("Expected a positive block number")
    # Fivemile needs a fresh set of offers before publishing inventory_source.
    # The pilot uses one root for its distinct physical and scientific streams.
    roots = replication_seeds({"evaluation_base_seed": design.seed}, {},
                              {"count": block, "redraw_crossed_seed": None}, block)
    return replace(design, seed=roots["evaluation_base_seed"])


def saved_block_design(design, block, manifest):
    """Recover a saved cohort without assigning new random streams to old data.

    Parameters
    ----------
    design : Design
        Root design from a verified review.
    block : int
        One-based block within the saved run.
    manifest : dict
        Source metadata. Reviews predating framework replication had no seed tag.

    Returns
    -------
    Design
        Physical and scientific settings to check against the recorded cohort.
    """
    if "seed_policy" not in manifest:
        # Read-only replay of the original decision reviews.
        seed = design.seed if block == 1 else scoped_seed(design.seed, "ensemble", "east_fork_decisions", block)
        return replace(design, seed=seed)
    if manifest["seed_policy"] != SEED_POLICY:
        raise ValueError("Unknown decision seed policy")
    return block_design(design, block)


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
            generate_inventories(path, folder / name)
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


def _matched_grid(inputs):
    """Verify identical host order across the three shared inventory sources.

    Parameters
    ----------
    inputs : pathlib.Path
        Prepared directory with a saved ensemble for each practice.

    Returns
    -------
    dict
        Indexed and validated interventions.
    """
    physical = []
    for code in CODES:
        source = load_inventory_source(inputs / f"cps_{code}")
        for rid in source.ids:
            inv, _ = source.read_inventory(rid)
            if any(p["cps"] != code for p in inv["placements"]):
                raise ValueError("Unexpected practice in matched inventory source")
            physical.append(inv)
    return _index(physical)


def prepare_matched(output, pairs=24, *, replay=None, legacy_costs=False):
    """Generate the physical ensembles once and share them across six studies.

    Parameters
    ----------
    output : pathlib.Path
        New parent for the input and result directories.
    pairs : int, optional
        Independent ten-host draws per practice. Ignored for fixed replays.
    replay : pathlib.Path or None, optional
        Archived inventories.json supplying exact placements and booked costs.
    legacy_costs : bool, optional
        Reproduce the original component expectations on new draws.

    Returns
    -------
    list of tuple
        Study files and corresponding output directories.
    """
    if replay is not None and legacy_costs:
        raise ValueError("Replay preserves booked prices")
    archived = _index(json.loads(replay.read_text(encoding="utf-8"))) if replay is not None else None
    count = len(archived) // len(CODES) if archived is not None else pairs
    if type(count) is not int or count < 1:
        raise ValueError("Expected a positive number of paired draws")
    output.mkdir(parents=True)
    inputs = output / "inputs"
    _inputs(inputs, count, legacy_costs, archived)
    plans = _matched_grid(inputs)
    if len(plans) != count * len(CODES) or (archived is not None and plans != archived):
        raise ValueError("Matched design differs from requested draws")
    return [(inputs / f"study_{model}_{case}.yaml", output / f"{model}_{case}")
            for model, cases in VARIANTS.items() for case in cases]


def collect_matched(output):
    """Export the two historical CSVs after checking all six retained studies.

    Parameters
    ----------
    output : pathlib.Path
        Root containing the prepared inventories and all completed study directories.
    """
    inputs = output / "inputs"
    physical = _matched_grid(inputs)
    for model, cases in VARIANTS.items():
        rows, baselines = {}, {}
        for case in cases:
            directory = output / f"{model}_{case}"
            verify_case(inputs / f"study_{model}_{case}.yaml", directory)
            for code in CODES:
                root = directory / "runs" / f"cps_{code}"
                plans = iter_retained_inventories(root)
                evaluations = iter_retained_evaluations(root)
                for inv, record in zip(plans, evaluations, strict=True):
                    rid = inv["realization_id"]
                    if (record["realization_id"] != rid or physical.get((code, rid)) != inv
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
        if len(rows) != len(physical) * len(cases):
            raise ValueError("Incomplete matched evaluation grid")
        with (output / f"{model}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(next(iter(rows.values()))))
            writer.writeheader()
            writer.writerows(rows[code, rid, case] for code, rid in sorted(physical) for case in cases)
    inventories = [physical[key] for key in sorted(physical)]
    with (output / "inventories.json").open("x", encoding="utf-8") as stream:
        json.dump(inventories, stream, indent=2)


def candidate_table(land, pricing=None, *, public_budget_usd=DEFAULT_BUDGET_USD):
    """Price each whole cropped unit once and compute initial proposal probabilities.

    Parameters
    ----------
    land : pandas.DataFrame
        Mapped units in persistent pid order with cultivated and tile hectares.
    pricing : dict, optional
        Field rates resolved before any placements are selected.
    public_budget_usd : float
        Independent dollar limit, unchanged when the payment schedule changes.

    Returns
    -------
    tuple
        Candidate table and common program budget in cents.
    """
    fields = land[["pid", "crop_ha", "tile_crop_ha"]].reset_index(drop=True).copy()
    if (fields.empty or not fields.pid.is_unique or not fields.pid.is_monotonic_increasing
            or not np.isfinite(fields).all().all() or (fields.crop_ha <= 0).any()
            or (fields.tile_crop_ha < 0).any() or fields.tile_crop_ha.sum() <= 0
            or (fields.tile_crop_ha > fields.crop_ha + 1e-8).any()):
        raise ValueError("Expected ordered unique units and nested mapped tile area")
    fields["uniform"] = 1. / len(fields)
    fields["area"] = fields.crop_ha / fields.crop_ha.sum()
    fields["drainage"] = .5 * (fields.area + fields.tile_crop_ha / fields.tile_crop_ha.sum())
    if pricing is None:
        pricing = resolve_pricing()
    for code in CODES:
        row = pricing["rates"][str(code)]
        gross = row["resource_usd_ha"]
        for key, rate in (("public", row["public_usd_ha"]), ("gross", gross),
                          ("stress", gross * pricing["stress_factor"])):
            fields[f"{key}_{code}_cents"] = [placement_cents([(rate, ha)]) for ha in fields.crop_ha]
    return fields, usd_cents(public_budget_usd)


def eligibility(design, fields):
    """Draw conditional availability scenarios independently of field selection.

    Parameters
    ----------
    design : Design
        Physical seed and inventory count for this independent block.
    fields : pandas.DataFrame
        Candidate crop fields in persistent numerical order.

    Returns
    -------
    dict
        Eligible field IDs by practice and original inventory ID.
    """
    size = (design.inventories, len(fields))
    proxies = adoption_sensitivity(fields.crop_ha.sum()).query("proxy_geography == 'six_counties'").set_index("practice")
    result = {}
    for code, label in ((329, "no_till"), (340, "cover_crop")):
        # Preserve the original (block, prior-use axis, practice) stream within each physical root.
        sequence = np.random.SeedSequence(design.seed, spawn_key=(1, 2, code))
        available = np.random.Generator(np.random.PCG64(sequence)).random(size) >= proxies.at[label, "proxy_fraction"]
        result[code] = {i: set(fields.pid[mask].astype(str)) for i, mask in enumerate(available, 1)}
    return result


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


def prepare(source, output, acres, *, redraw_masks=False):
    """Write ready-to-run studies in a fresh directory, leaving the source intact.

    Parameters
    ----------
    source : pathlib.Path
        Original equal-budget input directory with the two prior-use scenarios.
    output : pathlib.Path
        New destination for the portable input set.
    acres : Decimal
        Nonnegative matched area ceiling in acres.
    redraw_masks : bool, optional
        Apply a fresh prior-use draw from the staged physical base seed.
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
            if redraw_masks and name == "prior_use.csv":
                continue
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
        if redraw_masks:

            redraw_prior_use(folder, defaults["base_seed"])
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


def _base(folder, design, fields, code, rate):
    """Resolve complete physical dimensions and an unrounded payment from the study assets.

    Parameters
    ----------
    folder : pathlib.Path
        Portable study inputs with cropped parcels and domain.
    design : Design
        Physical root and inventory count.
    fields : pandas.DataFrame
        Prices and targeting weights indexed by textual field ID.
    code : int
        Single allowed practice.
    rate : float
        Public payment per hectare.

    Returns
    -------
    dict
        Complete strategy with geometry supplied by the package resolver.
    """
    config = dict(
        schema_version=1, base_seed=design.seed, n_realizations=design.inventories,
        max_placements=len(fields), deterministic_design=True,
        practices=[dict(cps=code, weight=1, cost_components=[
            dict(unit="usd/ha", statistics=dict(value=float(rate)))])],
        parcel_source=dict(path="parcels.gpkg", domain_path="domain.gpkg",
                           downstream_table="parcel_down", default_eligible_cps=[code]),
    )
    resolved = resolve_strategy(config, folder)
    if {p["pid"] for p in resolved["parcels"]} != set(fields.index):
        raise ValueError("Physical strategy and Fivemile candidates differ")
    for p in resolved["parcels"]:
        if not isclose(p["area_ha"], fields.at[p["pid"], "crop_ha"], rel_tol=1e-8, abs_tol=1e-9):
            raise ValueError("Candidate and physical parcel areas differ")
    return resolved


def _generate(config, rid):
    """Run the package selector with the original inventory ID and native worker seed.

    Parameters
    ----------
    config : dict
        Fully resolved strategy for this draw.
    rid : int
        One-based inventory identifier.

    Returns
    -------
    dict
        Original inventory, including the framework's stopping reason.
    """
    strategy = BMPStrategy(config)
    return strategy.generate(rid, strategy.worker_seed(rid))


def verify_generation(pilot):
    """Regenerate every physical draw consumed by the pilot's fixed study in memory.

    Parameters
    ----------
    pilot : pathlib.Path
        Completed pilot with its original inventory sources and generation inputs.
    """
    plan, _ = load_completed_study(pilot / "fixed")
    names = {f"{rule}_{limit}_{code}" for rule, limit, code in PROGRAMS}
    if {s["name"] for s in plan["strategies"]} != names:
        raise ValueError("Expected the complete set of Fivemile pilot programs")
    for entry in plan["strategies"]:
        directory = pilot / "inputs/inventories" / entry["name"]
        source = load_inventory_source(directory)
        if source.identity != entry.get("inventory_source_identity") or list(source.ids) != entry["inventory_ids"]:
            raise ValueError("Pilot inventory source differs from the completed study")
        info = json.loads((directory / "run_manifest.json").read_bytes())["enrollment"]
        recipes = info["generation_sha256"]
        if info["selector"] != SELECTION or set(recipes) != {f"generation/{rid}.yaml" for rid in source.ids}:
            raise ValueError("Missing or unexpected pilot generation inputs")
        for rid in source.ids:
            key = f"generation/{rid}.yaml"
            path = directory / key
            if source_file_sha256(path) != recipes[key]:
                raise ValueError(f"Changed pilot strategy {entry['name']}/{key}")
            if _generate(json.loads(path.read_bytes()), rid) != source.read_inventory(rid)[0]:
                raise ValueError(f"Pilot inventory did not reproduce for {entry['name']}/{rid}")


def _publish(folder, name, common, configs, records, pricing, sources, software):
    """Freeze generated records and each exact per-draw strategy for later verification.

    Parameters
    ----------
    folder : pathlib.Path
        Study input directory.
    name : str
        Program name.
    common : dict
        Shared landscape and practice for the saved-inventory reader.
    configs, records : list
        Settings and untouched native result for each realization.
    pricing, sources, software : dict
        Price definitions, source identities and installed software versions.

    Returns
    -------
    dict
        Relative inventory source for the annual studies.
    """
    source = Path("inventories") / name
    root = folder / source
    rule, limit, code = name.split("_")
    # The ensemble reader checks all draws against one complete landscape.
    # Acreage counts and prior-use masks can differ by realization.
    header = ("# Shared physical domain. Replay the completed inventory_source.\n"
              "# generation/<id>.yaml contains the actual strategy for that inventory.\n")
    staged = stage_inventory_ensemble(
        root, records, strategy_bytes=(header + yaml.safe_dump(common, sort_keys=False)).encode(),
        resolved_strategy=common, base_seed=common["base_seed"], seed_policy=INVENTORY_SEED_POLICY,
        requested=len(records), landscape_sha256=records[0]["landscape_sha256"],
        software=software, sources=sources, gis_tables=False,
    )
    (root / "generation").mkdir()
    recipes = {}
    for rid, config in enumerate(configs, 1):
        path = root / "generation" / f"{rid}.yaml"
        # JSON is a YAML subset and preserves unrounded numeric input values.
        path.write_text(json.dumps(config, allow_nan=False) + "\n", encoding="utf-8")
        recipes[path.relative_to(root).as_posix()] = source_file_sha256(path)
    staged["enrollment"] = dict(selector=SELECTION, rule=rule, limit=limit, cps=int(code),
                                pricing=pricing, generation_sha256=recipes)
    publish_inventory_ensemble(root, staged)
    return dict(name=name, inventory_source=source.as_posix())


def _describe(inv, fields, rule, limit, code):
    """Account once for the placements the framework actually selected.

    Parameters
    ----------
    inv : dict
        Generated physical inventory.
    fields : pandas.DataFrame
        Candidate areas and per-field price checks indexed by field ID.
    rule, limit : str
        Targeting and constraint labels.
    code : int
        Practice code.

    Returns
    -------
    dict
        Per-inventory area, price and ordered field records.
    """
    ids = [p["pid"] for p in inv["placements"]]
    if len(ids) != len(set(ids)) or any(
            p["cps"] != code or usd_cents(p["cost_usd"]) != fields.at[p["pid"], f"public_{code}_cents"]
            for p in inv["placements"]):
        raise ValueError("Unexpected field, practice or public payment")
    chosen = fields.loc[ids]
    gross = int(chosen[f"gross_{code}_cents"].sum())
    stress = int(chosen[f"stress_{code}_cents"].sum())
    public = usd_cents(inv["total_cost_usd"])
    return dict(block=1, rule=rule, limit=limit, cps=code, inventory=inv["realization_id"],
                stop_reason=inv["stop_reason"], count=inv["bmp_count"],
                crop_ha=fsum(p["design"]["cost_quantity_ha"] for p in inv["placements"]),
                tile_ha=fsum(chosen.tile_crop_ha), public_usd=inv["total_cost_usd"],
                gross_usd=gross / 100, benchmark_residual_usd=(gross - public) / 100,
                stress_benchmark_residual_usd=(stress - public) / 100, net_farm_usd=float("nan"),
                ordered_pids=" ".join(ids))


def generate_plans(folder, design, fields, pricing, *, include=None, publish=True):
    """Generate each funded inventory independently, including eligible-pool selection.

    Parameters
    ----------
    folder : pathlib.Path
        Input directory containing the physical landscape.
    design : Design
        Paired physical seed, number of realizations and constraints.
    fields : pandas.DataFrame
        Persistent crop units with targeting weights and price checks.
    pricing : dict
        Per-practice unrounded payments used to prepare the price checks.
    include : collection of str, optional
        Subset of programs required by this evaluation.
    publish : bool, optional
        Write reusable inventory sources. Disable to check an existing cohort.

    Returns
    -------
    tuple
        Saved sources, program accounts, uncapped orders and inclusion frequencies.
    """
    candidates = fields.set_index(fields.pid.astype(str), verify_integrity=True)
    allowed = eligibility(design, fields)
    base = {c: _base(folder, design, candidates, c, pricing["rates"][str(c)]["public_usd_ha"]) for c in CODES}
    sources = {f"{kind}_source": dict(path=f"../../{name}", sha256=source_file_sha256(folder / name))
               for kind, name in (("domain", "domain.gpkg"), ("parcel", "parcels.gpkg"))}
    software = scientific_software_manifest() if publish else None
    entries, plans, orders, inclusion = [], [], [], []
    for rule in RULES:
        weighted = {c: dict(cfg, parcels=[dict(p, weight=1. if rule == "uniform" else
                                               float(candidates.at[p["pid"], rule])) for p in cfg["parcels"]])
                    for c, cfg in base.items()}
        counts, queues = {}, {}
        for rid in range(1, design.inventories + 1):
            full = _generate(weighted[329], rid)["placements"]
            queues[rid] = [p["pid"] for p in full]
            if len(full) != len(fields) or set(queues[rid]) != set(candidates.index):
                raise ValueError("Incomplete native whole-field order")
            counts[rid] = field_count(full, Decimal(str(design.area_limit_acres)))
            available = {f"available_{c}_pids": " ".join(pid for pid in candidates.index if pid in masks[rid])
                         for c, masks in allowed.items()}
            orders.append(dict(block=1, inventory=rid, rule=rule, ordered_pids=" ".join(queues[rid]), **available))
        for target, limit, code in PROGRAMS:
            name = f"{rule}_{limit}_{code}"
            if target != rule or (include is not None and name not in include):
                continue
            common = weighted[code]
            if limit != "matched":
                common = dict(common, budget_usd=design.public_budget_usd, max_placements=len(fields) + 1)
            configs, records = [], []
            frequencies = dict.fromkeys(candidates.index, 0)
            for rid, order in queues.items():
                cfg = common
                if limit == "matched":
                    cfg = dict(common, max_placements=counts[rid])
                elif limit == "prior":
                    cfg = dict(common, parcels=[p if p["pid"] in allowed[code][rid] else dict(p, eligible_cps=[])
                                                for p in common["parcels"]])
                inv = _generate(cfg, rid)
                chosen = [p["pid"] for p in inv["placements"]]
                if limit == "prior":
                    if not set(chosen) <= allowed[code][rid]:
                        raise ValueError("Native prior-use plan included an excluded field")
                elif chosen != order[:counts[rid] if limit == "matched" else len(chosen)]:
                    raise ValueError("Native enrollment order changed across practices")
                for pid in chosen:
                    frequencies[pid] += 1
                plans.append(_describe(inv, candidates, rule, limit, code))
                configs.append(cfg)
                records.append(inv)
            inclusion.extend(dict(block=1, rule=rule, limit=limit, cps=code, pid=int(pid), included=n)
                             for pid, n in frequencies.items())
            if publish:
                entries.append(_publish(folder, name, common, configs, records, pricing, sources, software))
    if include is not None and len(plans) != len(set(include)) * design.inventories:
        raise ValueError("Unknown Fivemile program")
    return entries, pd.DataFrame(plans), pd.DataFrame(orders), pd.DataFrame(inclusion)


def _write(path, config):
    """Write relative study inputs as ordinary framework YAML.

    Parameters
    ----------
    path : pathlib.Path
        New or staged input file.
    config : dict
        Settings for a single study, evaluation or formulation.
    """
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def redraw_prior_use(folder, seed):
    """Write fresh six-county masks keyed by physical root, code and inventory.

    Parameters
    ----------
    folder : pathlib.Path
        Staged equal-budget study containing measured crop areas.
    seed : int
        Physical base seed from this block's native replication schedule.
    """
    with closing(sqlite3.connect((folder / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        fields = pd.read_sql_query("SELECT pid, crop_ha FROM weight_drainage ORDER BY pid", db)
    allowed = eligibility(Design(seed=seed, inventories=len(IDS)), fields)
    flags = fields[["pid"]].copy()
    for rid in IDS:
        for code in (329, 340):
            flags[f"prior_{code}_{rid}"] = (~fields.pid.astype(str).isin(allowed[code][rid])).astype(int)
    flags.to_csv(folder / "prior_use.csv", index=False)


def prepare_blocks(output, masks=None, *, acres=Decimal("1400"), redraw_masks=False):
    """Recalculate acreage counts for each block using its native seed schedule.

    Parameters
    ----------
    output : pathlib.Path
        New output directory for the prepared inputs.
    masks : sequence of pathlib.Path, optional
        One prior-use CSV per block, in order. The default uses the two
        archived sets for the supplied study designs.
    acres : Decimal, optional
        Whole-field cap for the matched alternatives only.
    redraw_masks : bool, optional
        Draw new masks from each physical seed instead of using archived CSVs.
    """
    if output.exists():
        raise FileExistsError(output)
    if masks is not None and redraw_masks:
        raise ValueError("Specify prior-use CSVs or draw fresh masks")
    if masks is None and not redraw_masks:
        masks = [SOURCE / "prior_use.csv", DECISIONS / "prior_use_block_2.csv"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        ready = stage / "blocks"
        ready.mkdir()
        schedules, models = [], {}
        base = yaml.safe_load((SOURCE / "evaluation.yaml").read_bytes())
        _, _, reference, _, _ = prepare_study(SOURCE / "study.yaml", stage / "reference")
        expected = {s["name"]: yaml.safe_load(s["inline_strategy"]) for s in reference["strategies"]}
        for case in CASES:
            path = DECISIONS / f"study_{case}.yaml"
            _, _, plan, _, _ = prepare_study(path, stage / "check")
            # The enrollment helper reads the original budget defaults. Never
            # pair them with a changed price, placement rule or physical root.
            actual = {}
            for row in plan["strategies"]:
                strategy = Path(row["strategy"])
                cfg = yaml.safe_load(strategy.read_bytes())
                actual[row["name"]] = absolute_strategy_paths(cfg, strategy.parent)
            if actual != expected:
                raise ValueError(f"Match all {case} strategies to the equal-budget study before preparing blocks")
            schedules.append(plan["replication_seeds"])
            evpath = Path(plan["evaluation"])
            ev = yaml.safe_load(evpath.read_bytes())
            model = evpath.parent / ev.pop("input_files")["model_config"]
            if ev != {k: v for k, v in base.items() if k != "input_files"}:
                raise ValueError(f"Unpaired scientific settings for {case}")
            cfg = yaml.safe_load(model.read_bytes())
            for key in ("domain", "parcels", "outlets", "bmp_efficiency"):
                asset = (model.parent / cfg[key]).resolve(strict=True)
                if asset.parent != SOURCE or asset.name not in INPUTS:
                    raise ValueError(f"Unexpected asset for {case}: {asset}")
                cfg[key] = asset.name
            models[case] = cfg
        schedule = schedules[0]
        if any(s != schedule for s in schedules) or (masks is not None and len(masks) != len(schedule)):
            raise ValueError("Use the same block schedule for all cases and one prior-use CSV per block")
        source = stage / "source"
        source.mkdir()
        for name in INPUTS:
            shutil.copyfile(SOURCE / name, source / name)
        budget = yaml.safe_load((SOURCE / "study.yaml").read_bytes())
        for seeds in schedule:
            block = ready / f"block_{seeds['index']}"
            physical, = set(seeds["strategy_base_seeds"].values())
            budget["strategy_defaults"]["base_seed"] = physical
            _write(source / "study.yaml", budget)
            base["evaluation_base_seed"] = seeds["evaluation_base_seed"]
            draws = base["experiment"]["parameter_draws"]
            draws["landscape_seed"]["values"] = seeds["crossed_values"]["landscape_seed"]
            _write(source / "evaluation.yaml", base)
            if redraw_masks:
                redraw_prior_use(source, physical)
            else:
                shutil.copyfile(masks[seeds["index"] - 1], source / "prior_use.csv")
            prepare(source, block, acres)
            for case, model in models.items():
                formulation = f"formulation_{case}.yaml"
                _write(block / formulation, model)
                for rid in IDS:
                    study = yaml.safe_load((block / f"study_enrollment_{rid}.yaml").read_bytes())
                    ev = yaml.safe_load((block / f"evaluation_enrollment_{rid}.yaml").read_bytes())
                    ev["input_files"]["model_config"] = formulation
                    study["evaluation"] = f"evaluation_{case}_{rid}.yaml"
                    _write(block / study["evaluation"], ev)
                    _write(block / f"study_{case}_{rid}.yaml", study)
            # Retain only the eight enrollment studies and the inputs they use.
            for path in block.glob("*_enrollment_*.yaml"):
                path.unlink()
            for name in ("study.yaml", "evaluation.yaml", "formulation.yaml"):
                (block / name).unlink()
        ready.rename(output)


def main():
    """Materialize matched and prior-use inputs without running annual studies."""

    parser = argparse.ArgumentParser(description="Prepare whole-field counts and prior-use eligibility")
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", type=Path, default=SOURCE, help="equal-budget input folder")
    mode.add_argument("--blocks", action="store_true", help="use all published decision blocks")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--masks", type=Path, nargs="+", help="one CSV per block in block order")
    flags.add_argument("--redraw-masks", action="store_true", help="sample masks from each physical seed")
    parser.add_argument("--area-acres", type=Decimal, default=Decimal("1400"))
    args = parser.parse_args()
    if args.masks and not args.blocks:
        parser.error("--masks requires --blocks")
    output = args.output.resolve()
    if args.blocks:
        prepare_blocks(output, args.masks, acres=args.area_acres, redraw_masks=args.redraw_masks)
    else:
        prepare(args.source.resolve(), output, args.area_acres, redraw_masks=args.redraw_masks)
    with (output / "studies.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("study", "output"))
        for study in sorted(output.rglob("study*.yaml")):
            source = study.relative_to(output)
            name = study.stem.removeprefix("study_") if study.stem != "study" else "budget"
            writer.writerow((source.as_posix(), (Path("runs") / source.parent / name).as_posix()))


if __name__ == "__main__":
    main()
