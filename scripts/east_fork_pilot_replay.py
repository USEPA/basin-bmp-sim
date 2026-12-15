"""Replay selected Fivemile plans and source draws with the annual evaluator."""

from dataclasses import replace
import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.money import cents_usd
from basin_bmp_sim.config.annual.inputs import load_and_validate_all
from basin_bmp_sim.config.annual.settings import normalize_config, resolve_config_paths, validate_config
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from scripts.east_fork_balance import LOGGER
from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_science import CASES, PATHS
from scripts.east_fork_practice_study import _geometry
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_sources import POLLUTANTS, _close


def _inventory(plan, fields, seed):
    """Convert one ordered pilot record to a physical inventory with booked payments.

    Parameters
    ----------
    plan : pandas.Series
        Selected inventory record.
    fields : pandas.DataFrame
        Crop units and practice payments indexed by integer parent ID.
    seed : int
        Pilot root seed, retained as provenance for the supplied order.

    Returns
    -------
    dict
        Validated version-one inventory.
    """
    code = int(plan.cps)
    placements = []
    for i, pid in enumerate(plan.ordered_pids.split(), 1):
        cost = cents_usd(int(fields.at[int(pid), f"public_{code}_cents"]))
        design = dict(family="infield", metadata={}, cost_quantity_ha=float(fields.at[int(pid), "crop_ha"]),
                      treated=[dict(pid=pid, fraction=1.)])
        placements.append(dict(placement_id=i, pid=pid, cps=code, design=design, cost_usd=cost))
    inv = dict(schema_version=1, kind="bmp_inventory", realization_id=int(plan.inventory), seed=seed,
               stop_reason="budget_limit" if plan.limit == "budget" else "placement_limit",
               bmp_count=int(plan["count"]), total_cost_usd=float(plan.public_usd), placements=placements)
    validate_inventory(inv)
    _close(fsum(p["design"]["cost_quantity_ha"] for p in placements), plan.crop_ha, "replayed area")
    return inv


def _inputs(data, case, fields, settings, parameter, loads):
    """Translate a grid cell to deterministic annual inputs in model parcel order.

    For mapped and adverse cases only the mapped fraction of shallow mass
    can respond. Carry its complement in the nonresponsive deep column to
    preserve the entire baseline. This bookkeeping makes no inference about
    physical deep flow. Integrate performance once into each signed effect.

    Parameters
    ----------
    data : PreparedAnnualInputs
        Pilot geometry and unit delivery.
    case : str
        Response and source dependence assumption.
    fields : pandas.DataFrame
        Crop and drainage areas in local draw order.
    settings : tuple
        Reference rates, response table and adverse shallow effect.
    parameter : pandas.Series
        First shared draw.
    loads : dict
        One local multiplier vector per pollutant.

    Returns
    -------
    PreparedAnnualInputs
        Deterministic rates and efficiencies for the selected draw.
    """
    rates, _, table, _, adverse = settings
    order = fields.index.get_indexer([int(pid) for pid in data.parcel_ids])
    if len(order) != len(fields) or (order < 0).any():
        raise ValueError("Replayed fields and input geometry differ")
    _close(data.parcel_area_ha, fields.crop_ha.to_numpy()[order], "replay geometry")
    profile = np.stack([loads[pol] for pol in POLLUTANTS], axis=1)
    if case == "shared_load":
        profile[:] = [parameter[f"shared_{pol}"] for pol in POLLUTANTS]
    mass = profile[:, :, None] * rates.loc[list(POLLUTANTS), list(PATHS)].to_numpy()
    if case in ("mapped", "adverse"):
        fraction = (fields.tile_crop_ha / fields.crop_ha).to_numpy()[:, None]
        mass[:, :, 2] += mass[:, :, 1] * (1 - fraction)
        mass[:, :, 1] *= fraction
    by_field = tuple(tuple({p: {"value": float(v)} for p, v in zip(PATHS, row)}
                           for row in mass[i]) for i in order)
    efficiencies = {}
    for code in CODES:
        values = []
        for pol in POLLUTANTS:
            key = "linked" if case == "linked_response" else "e"
            effect = [parameter[f"{key}_{code}_{pol}_{k}"] for k in range(3)]
            if case == "plet_surface":
                effect = [table.at[(code, pol, PATHS[0]), "plet_surface"], 0., 0.]
            elif case in ("mapped", "adverse"):
                effect[2] = 0.
                if case == "adverse" and code == 340 and pol == "TP":
                    effect[1] = adverse
            values.append({p: {"value": float(v * parameter.performance)} for p, v in zip(PATHS, effect)})
        efficiencies[code] = tuple(values)
    return replace(data, pollutant_load_rate_is_aggregate=False, pollutant_load_rate_pathway_fractions={},
                   pollutant_load_rate_stats=by_field, bmp_efficiency_stats=efficiencies)


def replay(out, land, fields, details, settings, parameter, loads, sample, *, seed=901):
    """Check the first pilot draw against full annual baseline, scenario and placement changes.

    Parameters
    ----------
    out : pathlib.Path
        Staging directory for the replayed inventories.
    land : geopandas.GeoDataFrame
        Projected Fivemile units.
    fields : pandas.DataFrame
        Priced candidates.
    details : pandas.DataFrame
        First block of ordered plans.
    settings : tuple
        Sensitivity inputs shared with the grid.
    parameter : pandas.Series
        First parameter draw.
    loads : dict
        Local multipliers for block, inventory, parameter and replicate one.
    sample : dict
        Corresponding grid reductions by pollutant, case, rule, limit and CPS.
    seed : int, optional
        Root seed of the recorded pilot.

    Returns
    -------
    pandas.DataFrame
        Paired annual changes and independent comparisons in kg/yr.
    """
    with TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        _geometry(folder, land[["pid", "geometry"]])
        path = STAT / "formulation.yaml"
        cfg = normalize_config(read_config(path))
        for key in ("animal_operations", "manure_loading", "feedlot_bmp_cps"):
            del cfg[key]
        cfg.update(cps=list(CODES), bmp_fail_rate=0.)
        resolve_config_paths(cfg, path)
        for key in ("domain", "parcels", "outlets"):
            cfg[key] = str((folder / f"{key}.gpkg").resolve())
        validate_config(cfg)
        data = PreparedAnnualInputs.from_loaded(cfg, load_and_validate_all(cfg, LOGGER), LOGGER)
    if data.pollutants != POLLUTANTS or data.outlet_oids != ("1",):
        raise ValueError("Unexpected annual evaluator reporting grid")
    fields = fields.set_index("pid")
    plans = details[(details.block == 1) & (details.inventory == 1)].set_index(["rule", "limit", "cps"], drop=False)
    inventories, rows = {}, []
    inputs = {case: _inputs(data, case, fields, settings, parameter, loads) for case in (*CASES, "adverse")}
    for rule, limit in (("uniform", "budget"), ("drainage", "matched")):
        for code in CODES:
            inv = _inventory(plans.loc[(rule, limit, code)], fields, seed)
            inventories[f"{rule}_{limit}_{code}"] = inv
            for case, prepared in inputs.items():
                if case == "adverse" and code != 340:
                    continue
                values, impacts = evaluate_annual_inventory(
                    cfg, prepared, inv, np.random.default_rng(seed), LOGGER, attributed_impacts=True)
                for pol in (("TP",) if case == "adverse" else POLLUTANTS):
                    metric = pol + "_export"
                    pair = values[metric]["1"]
                    grid = sample[pol, case, rule, limit, code]
                    avoided = pair["baseline"] - pair["scenario"]
                    attributed = -fsum(item["changes"][metric]["1"] for item in impacts)
                    multiplier = parameter[f"shared_{pol}"] if case == "shared_load" else loads[pol]
                    baseline = settings[0].loc[pol].sum() * (fields.crop_ha.to_numpy() * multiplier).sum()
                    _close([pair["baseline"] - baseline, avoided - grid, attributed - grid], 0.,
                           f"pilot {case} {rule} {limit} {code} {pol}")
                    rows.append(dict(case=case, rule=rule, limit=limit, cps=code, pollutant=pol,
                                     baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                                     grid_kg_yr=grid, avoided_kg_yr=avoided, attributed_kg_yr=attributed))
    (out / "replay_inventories.json").write_text(json.dumps(inventories, indent=2), encoding="utf-8")
    return pd.DataFrame(rows)
