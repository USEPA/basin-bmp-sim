"""Pair the same hydraulic contact fractions with different local sediment loads."""

from math import fsum
from pathlib import Path

import numpy as np
import pandas as pd

from basin_bmp_sim.common.random_streams import scoped_rng
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_contact import installations, waterway_inputs, waterway_rows, waterway_study
from scripts.east_fork_sources import _close


CASES = ("independent", "high_bypass", "low_bypass")
MASS = ("eligible_kg_yr", "design_kg_yr", "exposed_kg_yr", "bypassed_kg_yr", "removed_kg_yr", "residual_kg_yr")


def _assign(case, seed, pids, design):
    """Permute a fixed set of contact fractions without changing its mean.

    Parameters
    ----------
    case : str
        Random pairing or an extreme ordering of contact and incoming mass.
    seed : int
        Map key for a permutation stream separate from model load sampling.
    pids : list of str
        Predetermined installation sites in stable order.
    design : dict
        Annual design masses by site, populated only after the random pairing.

    Returns
    -------
    dict
        One fixed hydraulic contact fraction per site for this map.
    """
    fractions = np.linspace(0., 1., len(pids)) if len(pids) > 1 else np.array([.5])
    if case == "independent":
        scoped_rng(seed, "region", "waterway_contact_permutation").shuffle(fractions)
    elif case in ("high_bypass", "low_bypass"):
        pids = sorted(pids, key=design.__getitem__)
        if case == "high_bypass":
            fractions = fractions[::-1]
    else:
        raise ValueError("Unknown load and contact pairing")
    return dict(zip(pids, fractions.tolist(), strict=True))


def run_load_contact(output, land, landscape_seeds, *, scenario=2):
    """Compare three contact assignments on the same installations and sediment maps.

    Parameters
    ----------
    output : pathlib.Path
        Fresh directory for portable studies, retained outputs and paired ledgers.
    land : geopandas.GeoDataFrame
        Projected Fivemile crop units with integer parent IDs.
    landscape_seeds : iterable of int
        Distinct seeds, one per persistent map.
    scenario : int or None
        Ohio price case or legacy reproduction.

    Returns
    -------
    pandas.DataFrame
        Annual TSS mass and mass-weighted contact by map and assignment.
    """
    seeds = list(landscape_seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Expected distinct landscape seeds for the load and contact study")
    if land.empty or not land.pid.is_unique:
        raise ValueError("Expected distinct crop units for waterway placement")
    # Nearby area ranks limit the influence of size. Break area ties by ID.
    ranked = land.assign(area_m2=land.area).sort_values(["area_m2", "pid"])
    first = max(0, len(ranked) // 2 - 6)
    sites = ranked.iloc[first:first + 12].sort_values("pid")
    pids = sites.pid.astype(str).tolist()
    output = Path(output)
    output.mkdir()
    inputs = output / "inputs"
    inputs.mkdir()
    formulation = waterway_inputs(inputs, sites, variable_loads=True, scenario=scenario)
    summaries, routes = [], []
    for level, seed in enumerate(seeds, 1):
        design, removal = {}, {}
        for case in CASES:
            fractions = _assign(case, seed, pids, design)
            contacts = [dict(source_pid=pid, fraction=fractions[pid]) for pid in pids]
            name = f"{case}_{level}"
            waterway_study(inputs, name, [seed], formulation, contacts)
            run_study(inputs / f"study_{name}.yaml", output / name)
            result = load_retained_stream_results(output / name / "runs/waterway")
            record, = result.records
            rows = waterway_rows(case, record, result.inventories[1]["placements"])
            if {r["source_pid"] for r in rows} != set(pids):
                raise ValueError("Waterway inventory does not cover the selected sites")
            for row in rows:
                pid = row["source_pid"]
                if row["landscape_seed"] != seed or row["fraction"] != fractions[pid]:
                    raise ValueError("Unexpected sediment map or contact assignment")
                # Rank only the incoming design masses reported by the annual model.
                mass = row["design_kg_yr"]
                _close(mass, design.setdefault(pid, mass), "paired waterway supply")
                routes.append(dict(landscape_id=level, **row))
            totals = {k: fsum(r[k] for r in rows) for k in MASS}
            supplied = totals["design_kg_yr"]
            removal[case] = totals["removed_kg_yr"]
            summaries.append(dict(case=case, landscape_id=level, landscape_seed=seed, sites=len(rows),
                                  inventory_sha256=record["inventory_sha256"], cost_usd=record["total_cost_usd"],
                                  mean_contact=fsum(fractions.values()) / len(rows),
                                  fraction=totals["exposed_kg_yr"] / supplied if supplied else None, **totals))
        # With constant positive efficiency, sorted pairings bound any permutation.
        _close([removal["high_bypass"], removal["low_bypass"]],
               [min(removal.values()), max(removal.values())], "ordered waterway removal")
    summary = pd.DataFrame(summaries)
    if summary.inventory_sha256.nunique() != 1 or summary.cost_usd.nunique() != 1:
        raise ValueError("Waterway installations or prices changed across comparisons")
    installations(output, result.inventories[1]["placements"], scenario)
    summary.to_csv(output / "load_contact.csv", index=False)
    pd.DataFrame(routes).to_csv(output / "load_contact_routes.csv", index=False)
    return summary
