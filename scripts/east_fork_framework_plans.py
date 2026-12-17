"""Publish paired Fivemile enrollment lists as reusable framework inventories."""

from math import fsum, isclose
from pathlib import Path

import pandas as pd
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.money import inventory_cost_usd, usd_cents
from basin_bmp_sim.common.provenance import scientific_software_manifest, source_file_sha256
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.outputs.inventories import publish_inventory_ensemble, stage_inventory_ensemble
from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import RULES


def _catalogue(folder, fields, code, rate, seed):
    """Generate one deterministic full-field design and public payment per candidate.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing the cropped parcels and domain.
    fields : pandas.DataFrame
        Candidate areas and cent payments indexed by textual parcel ID.
    code : int
        One in-field practice code.
    rate : float
        Public payment per hectare.
    seed : int
        Root seed for the physical strategy.

    Returns
    -------
    tuple
        Configuration, resolved strategy, landscape digest and placements by ID.
    """
    config = dict(
        schema_version=1, base_seed=seed, n_realizations=1, max_placements=len(fields),
        deterministic_design=True,
        practices=[dict(cps=code, weight=1, cost_components=[
            dict(unit="usd/ha", statistics=dict(value=float(rate)))])],
        parcel_source=dict(path="parcels.gpkg", domain_path="domain.gpkg",
                           downstream_table="parcel_down", default_eligible_cps=[code]),
    )
    resolved = resolve_strategy(config, folder)
    strategy = BMPStrategy(resolved)
    full = strategy.generate(1, strategy.worker_seed(1))
    by_pid = {p["pid"]: p for p in full["placements"]}
    if set(by_pid) != set(fields.index):
        raise ValueError("Framework catalogue and Fivemile candidates differ")
    for pid, placement in by_pid.items():
        if (usd_cents(placement["cost_usd"]) != fields.at[pid, f"public_{code}_cents"]
                or not isclose(placement["design"]["cost_quantity_ha"], fields.at[pid, "crop_ha"],
                               rel_tol=1e-8, abs_tol=1e-9)):
            raise ValueError(f"Fivemile area or public payment changed for {pid}, CPS {code}")
    return config, resolved, strategy.landscape_sha256, by_pid


def _inventory(plan, catalogue, landscape, seed):
    """Keep the externally paired offer order and check every booked plan total.

    Parameters
    ----------
    plan : namedtuple
        Enrollment record with ordered field IDs and booked totals.
    catalogue : dict
        Framework placements indexed by parcel ID for this practice.
    landscape : str
        Fingerprint of the complete cropped landscape.
    seed : int
        Common root of the paired offer and prior-use streams.

    Returns
    -------
    dict
        Validated physical inventory ready for the framework's saved-source reader.
    """
    placements = [dict(catalogue[pid], placement_id=i)
                  for i, pid in enumerate(plan.ordered_pids.split(), 1)]
    result = dict(schema_version=1, kind="bmp_inventory", realization_id=plan.inventory,
                  seed=seed, landscape_sha256=landscape, stop_reason=plan.stop_reason,
                  bmp_count=plan.count, placements=placements, total_cost_usd=plan.public_usd)
    validate_inventory(result)
    area = fsum(p["design"]["cost_quantity_ha"] for p in placements)
    if (not isclose(area, plan.crop_ha, rel_tol=1e-8, abs_tol=1e-9)
            or inventory_cost_usd(result) != plan.public_usd):
        raise ValueError("Framework placements changed Fivemile enrollment or cost")
    return result


def publish_plans(folder: Path, fields: pd.DataFrame, details: pd.DataFrame, seed: int,
                  pricing: dict, *, include=None) -> list[dict]:
    """Build a study entry for each rule, constraint and practice in the paired cohort.

    The physical strategy prices every eligible unit once. Only the Fivemile
    enrollment experiment selects and orders units. Reuse the published sources
    for all scientific cases so a new draw cannot change those decisions.

    Parameters
    ----------
    folder : pathlib.Path
        Portable study input directory with the cropped parcel package.
    fields : pandas.DataFrame
        Candidate units with distinct integer IDs and expected cent payments.
    details : pandas.DataFrame
        Block one plan records from the paired enrollment experiment.
    seed : int
        Physical root seed shared across the alternatives.
    pricing : dict
        The same resolved payment rows used to price the candidate table.
    include : collection of str, optional
        Publish only these strategies from a validated complete cohort.

    Returns
    -------
    list of dict
        Study strategies referencing completed inventory directories relative to the inputs.
    """
    groups = details.groupby(["rule", "limit", "cps"], sort=False)
    expected = {(rule, limit, code) for rule in RULES for code in CODES
                for limit in ("matched", "budget", "prior") if limit != "prior" or code != 590}
    count = details.inventory.nunique()
    if (set(groups.groups) != expected or not details.block.eq(1).all()
            or any(sorted(rows.inventory) != list(range(1, count + 1)) for _, rows in groups)):
        raise ValueError("Expected one complete block of paired Fivemile plans")
    candidates = fields.set_index(fields.pid.astype(str), verify_integrity=True)
    sources = {
        f"{kind}_source": dict(path=f"../../{name}", sha256=source_file_sha256(folder / name))
        for kind, name in (("domain", "domain.gpkg"), ("parcel", "parcels.gpkg"))
    }
    software = scientific_software_manifest()
    catalogues = {code: _catalogue(folder, candidates, code, pricing["rates"][str(code)]["public_usd_ha"], seed)
                  for code in CODES}
    entries = []
    for (rule, limit, cps), rows in groups:
        name = f"{rule}_{limit}_{cps}"
        if include is not None and name not in include:
            continue
        config, resolved, landscape, catalogue = catalogues[cps]
        source = Path("inventories") / name
        records = (_inventory(plan, catalogue, landscape, seed)
                   for plan in rows.sort_values("inventory").itertuples(index=False))
        # Preserve the catalogue recipe as a valid strategy relative to this source.
        recipe = dict(config, parcel_source=dict(config["parcel_source"],
                      path="../../parcels.gpkg", domain_path="../../domain.gpkg"))
        header = (f"# Candidate catalogue for {name}. The paired Fivemile plans select its placements.\n"
                  "# Reuse this directory as inventory_source to retain the selected fields and order.\n")
        staged = stage_inventory_ensemble(
            folder / source, records, strategy_bytes=(header + yaml.safe_dump(recipe, sort_keys=False)).encode(),
            resolved_strategy=resolved, base_seed=seed, seed_policy="fivemile-paired-prefix-v1",
            requested=count, landscape_sha256=landscape, software=software, sources=sources, gis_tables=False,
        )
        staged.update(rng_streams="pcg64-seedsequence-block-axis-cps-v1",
                      enrollment=dict(block=1, rule=rule, limit=limit, cps=int(cps), pricing=pricing))
        publish_inventory_ensemble(folder / source, staged)
        entries.append(dict(name=name, inventory_source=source.as_posix()))
    if include is not None and {entry["name"] for entry in entries} != set(include):
        raise ValueError("Unknown Fivemile strategy in cost comparison")
    return entries
