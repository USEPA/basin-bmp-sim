"""Generate Fivemile plans with BMPStrategy and publish unmodified inventories for replay."""

from decimal import Decimal
import json
from math import fsum, isclose
from pathlib import Path

import pandas as pd
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy, SEED_POLICY
from basin_bmp_sim.common.money import usd_cents
from basin_bmp_sim.common.provenance import scientific_software_manifest, source_file_sha256
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.outputs.inventories import publish_inventory_ensemble, stage_inventory_ensemble
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import PROGRAMS, RULES, eligibility
from scripts.prepare_east_fork_enrollment import field_count


SELECTION = "BMPStrategy"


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
        resolved_strategy=common, base_seed=common["base_seed"], seed_policy=SEED_POLICY,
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
