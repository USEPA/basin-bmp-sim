"""Trace connected wetland bypass through two nested annual studies."""

import argparse
from itertools import product
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_contact import CONDITIONAL_REMOVAL
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_sources import _close
from scripts.east_fork_structure_prices import check_price
from scripts.east_fork_wetland_inputs import CONTACTS, DELIVERY, FIXED_CASES, benchmark_network, build_inputs
from scripts.east_fork_wetland_network import east_fork_network
from scripts.east_fork_wetland_report import write_wetland_report


def _check_design(placement, sites, *, scenario=2):
    """Check the physical inventory against the complete upstream footprint.

    Parameters
    ----------
    placement : dict
        The one saved wetland installation.
    sites : pandas.DataFrame
        Projected areas, links and group membership.
    scenario : int or None
        Selected FY 2025 pool design, or None for legacy prices.

    Returns
    -------
    dict
        Area and cost attributes common to all contact cases.
    """
    host, = sites.loc[sites.role == "wetland", "pid"]
    sources = sites[sites.role != "lower"]
    design = placement["design"]
    meta = design["metadata"]
    treated = design["treated"]
    area, total = meta["wetland_area_ha"], sources.area_ha.sum()
    if (placement["pid"] != str(host) or placement["cps"] != 656 or design["family"] != "wetland"
            or not 0 < area <= sites.loc[sites.pid == host, "area_ha"].item()
            or len(treated) != len(sources) or {t["pid"] for t in treated} != set(sources.pid.astype(str))):
        raise ValueError("Wetland inventory must cover exactly the contributing network")
    # The packaged catchment ratio excludes the wetland footprint itself.
    _close([t["fraction"] for t in treated], 1., "complete wetland design coverage")
    _close([area * (1 + meta["catchment_to_wetland_ratio"]), design["cost_quantity_ha"]],
           [total, area], "wetland area and capacity")
    price = check_price(placement, scenario)
    return dict(host_pid=placement["pid"], contributing_ha=total, **price)


def _check_routes(sites, case, record, seed):
    """Verify every treatment record before attributing any downstream credit.

    Parameters
    ----------
    sites : pandas.DataFrame
        Source groups for this network.
    case : str
        Hydraulic contact scenario.
    record : dict
        One retained detailed evaluation.
    seed : int
        Exact paired landscape seed.

    Returns
    -------
    tuple
        Verified source masses by route and retained contact records.
    """
    tables = record["diagnostics"]["tables"]
    background, routes = tables["background_pathways"], tables["bmp_exposure"]
    paths = ("surface", "shallow subsurface", "deep subsurface")
    masses = {(r["pid"], r["pollutant"], r["pathway"]): r["mass_kg_yr"] for r in background}
    if (len(masses) != len(background) or set(masses) != set(product(sites.pid.astype(str), DELIVERY, paths))
            or {r["landscape_seed"] for r in background} != {seed}):
        raise ValueError("Missing, duplicate or unpaired wetland source")
    areas = dict(zip(sites.pid.astype(str), sites.area_ha))
    _close(list(masses.values()), [r["load_rate_kg_ha_yr"] * areas[r["pid"]] for r in background],
           "wetland parcel masses")
    upstream = set(sites.loc[sites.role != "lower", "pid"].astype(str))
    host, = sites.loc[sites.role == "wetland", "pid"].astype(str)
    indirect, = sites.loc[sites.pid_down.isin(sites.loc[sites.role == "upper", "pid"]), "pid"].astype(str)
    expected = {(pid, pol, path) for pid, pol, path in masses if pid in upstream and
                (path == "surface" or (path == "shallow subsurface" and pol != "TSS"))}
    keys = [(r["source_pid"], r["pollutant"], r["pathway"]) for r in routes]
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError("Incomplete or unexpected wetland treatment routes")
    fractions = {}
    for key, row in zip(keys, routes):
        pid, _, path = key
        fraction = row["fraction"]
        if (row["cps"] != 656 or row["host_pid"] != host or row["basis"] != "contact"
                or not 0 <= fraction <= 1 or fraction != fractions.setdefault((pid, path), fraction)):
            raise ValueError("Inconsistent wetland host or pathway contact")
        if case in FIXED_CASES:
            _close(fraction, 0. if case == "disconnected" and pid == indirect else CONTACTS[case], "contact case")
        mass, exposed, removed = masses[key], row["exposed_kg_yr"], row["removed_kg_yr"]
        _close([row["eligible_kg_yr"], row["design_kg_yr"], row["outside_design_kg_yr"], exposed,
                exposed + row["bypassed_kg_yr"], row["efficiency_after_failure"], removed,
                row["residual_kg_yr"] + removed],
               [mass, mass, 0., mass * fraction, mass, CONDITIONAL_REMOVAL, exposed * CONDITIONAL_REMOVAL, mass],
               f"wetland contact for {key}")
    return masses, routes


def _balances(sites, record, masses, routes, common):
    """Compare retained annual results with the audited contact and delivery totals.

    Parameters
    ----------
    sites : pandas.DataFrame
        Reporting groups in this network.
    record : dict
        Detailed annual evaluation.
    masses : dict
        Untreated kg per year by source, pollutant and pathway.
    routes : list of dict
        Checked exposure rows for the active pathways.
    common : dict
        Shared identifiers, areas and inventory price.

    Returns
    -------
    tuple
        Contact totals by pollutant and paired outcomes by reporting point.
    """
    groups = dict(zip(sites.pid.astype(str), sites.role))
    contacts, outcomes = [], []
    for pol, delivery in DELIVERY.items():
        active = [r for r in routes if r["pollutant"] == pol]
        totals = {key: fsum(r[key] for r in active) for key in
                  ("design_kg_yr", "exposed_kg_yr", "bypassed_kg_yr", "removed_kg_yr")}
        loads = [(groups[pid], path, v) for (pid, p, path), v in masses.items() if p == pol]
        above = fsum(v for group, _, v in loads if group == "upper")
        extra = fsum(v for group, _, v in loads if group == "lower")
        deep = fsum(v for group, path, v in loads if group != "lower" and path == "deep subsurface")
        at_host = fsum(v for group, _, v in loads if group != "lower")
        _close(at_host, totals["design_kg_yr"] + deep, "deep and treatable source loads")
        contacts.append(dict(**common, pollutant=pol, **totals, deep_kg_yr=deep, lower_local_kg_yr=extra))
        removed = totals["removed_kg_yr"]
        for location, baseline, avoided in (("upper", above, 0.), ("host", at_host, removed),
                                            ("lower", at_host * delivery + extra, removed * delivery)):
            pair = record["values"][pol + "_export"][location]
            _close([pair["baseline"], pair["scenario"], -pair["change"]],
                   [baseline, baseline - avoided, avoided], f"{pol} at {location}")
            outcomes.append(dict(**common, pollutant=pol, location=location, baseline_kg_yr=pair["baseline"],
                                 scenario_kg_yr=pair["scenario"], avoided_kg_yr=-pair["change"] or 0.))
    return contacts, outcomes


def _evaluate(folder, network, upper, seeds, *, variable_loads, scenario=2):
    """Run a matched experiment and retain its auditable mass ledgers.

    Parameters
    ----------
    folder : pathlib.Path
        Empty output folder.
    network : tuple
        Source geometry, host and reporting parcel.
    upper : int
        Upstream accounting point.
    seeds : list of int
        Paired landscape seeds.
    variable_loads : bool
        Use the Fivemile distributions instead of the fixed benchmark rates.
    scenario : int or None
        Pool rate applied once to the generated wetland footprint.
    """
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Expected distinct wetland landscape seeds")
    inputs = folder / "inputs"
    inputs.mkdir()
    sites, cases = build_inputs(inputs, network, upper, seeds, variable_loads=variable_loads, scenario=scenario)
    sites.to_csv(folder / "sites.csv", index=False)
    contact, outcomes, exposure, sources = [], [], [], []
    reference = {}
    inventories = set()
    for case in cases:
        run_study(inputs / f"study_{case}.yaml", folder / case)
        results = load_retained_stream_results(folder / case / "runs/wetland")
        placement, = results.inventories[1]["placements"]
        installation = _check_design(placement, sites, scenario=scenario)
        if case == cases[0]:
            pd.DataFrame([installation]).to_csv(folder / "installation.csv", index=False)
        physical = dict(wetland_ha=installation["quantity_ha"], contributing_ha=installation["contributing_ha"],
                        cost_usd=installation["gross_usd"])
        seen = set()
        for record in results.records:
            index = record["parameter_set_id"]
            if not 1 <= index <= len(seeds) or index in seen:
                raise ValueError("Unexpected wetland parameter set")
            seen.add(index)
            seed = seeds[index - 1]
            inventories.add(record["inventory_sha256"])
            _close(record["total_cost_usd"], physical["cost_usd"], "paired inventory price")
            masses, rows = _check_routes(sites, case, record, seed)
            if masses != reference.setdefault(seed, masses) or len(inventories) != 1:
                raise ValueError("Wetland cases changed the physical design or source loads")
            common = dict(case=case, landscape_id=index, landscape_seed=seed,
                          inventory_sha256=record["inventory_sha256"], **physical)
            summary, points = _balances(sites, record, masses, rows, common)
            contact.extend(summary)
            outcomes.extend(points)
            exposure.extend(dict(**common, **r) for r in rows)
            if case == "none":
                sources.extend(dict(landscape_id=index, **r) for r in record["diagnostics"]["tables"]["background_pathways"])
        if len(seen) != len(seeds):
            raise ValueError("Incomplete wetland landscape pairing")
    for name, data in (("background_pathways", sources), ("routes", exposure), ("contact", contact),
                       ("outcomes", outcomes)):
        pd.DataFrame(data).to_csv(folder / f"{name}.csv", index=False)


def run(output, design=Design(), *, scenario=2):
    """Check the hectare benchmark before running the connected Fivemile example.

    Parameters
    ----------
    output : pathlib.Path
        Fresh review directory.
    design : Design
        Only landscape count and root seed apply to this experiment.
    scenario : int or None
        Choose dense (1), light (2), natural (12) or archived (None) pool pricing.
    """
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new directory, {output} exists")
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "wetland"
        benchmark = stage / "benchmark"
        benchmark.mkdir(parents=True)
        _evaluate(benchmark, benchmark_network(), 102, [design.landscape_seeds[0]],
                  variable_loads=False, scenario=scenario)
        _evaluate(stage, east_fork_network(), 1341, design.landscape_seeds, variable_loads=True, scenario=scenario)
        write_wetland_report(stage)
        stage.rename(output)


def main():
    """Run the connected wetland example on its own."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--landscapes", type=int, default=Design.landscapes)
    parser.add_argument("--seed", type=int, default=Design.seed)
    rates = parser.add_mutually_exclusive_group()
    rates.add_argument("--scenario", type=int, choices=(1, 2, 12), default=2,
                       help="FY 2025 pool price for dense (1), light (2, default) or natural (12) cover")
    rates.add_argument("--legacy-costs", action="store_true", help="use archived wetland prices")
    args = parser.parse_args()
    run(args.output, Design(landscapes=args.landscapes, seed=args.seed),
        scenario=None if args.legacy_costs else args.scenario)
    print(f"Open {args.output / 'index.html'}")


if __name__ == "__main__":
    main()
