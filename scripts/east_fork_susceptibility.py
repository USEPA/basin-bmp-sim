"""Audit the Fivemile field maps and paired nutrient management sensitivity."""

from math import fsum

import pandas as pd

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_framework_inputs import SUSCEPTIBILITY
from scripts.east_fork_framework_results import scientific_draws
from scripts.east_fork_sources import _close


def _background(tables, seed, maps):
    """Verify that the same map recurs before treatment across all booked plans.

    Parameters
    ----------
    tables : dict
        Packaged model diagnostic tables.
    seed : str
        Expected decimal landscape seed.
    maps : dict
        One copy of each diagnostic map, without the inventory identifier.

    Returns
    -------
    pandas.DataFrame
        Native background rates and masses by unit, pollutant and pathway.
    """
    frame = pd.DataFrame(tables["background_pathways"]).drop(columns="realization_id")
    if set(frame.landscape_seed) != {int(seed)}:
        raise ValueError("Unexpected landscape seed in Fivemile field diagnostics")
    frame = frame.set_index(["pid", "pollutant", "pathway"], verify_integrity=True).sort_index()
    if not maps.setdefault(seed, frame).equals(frame):
        raise ValueError("Fivemile field map changed across inventories")
    return frame


def _balance(record, seed, maps, fractions):
    """Reconcile the modeled shallow TP ledger, including zero-susceptibility fields.

    Parameters
    ----------
    record : dict
        One retained annual evaluation of the variable susceptibility case.
    seed : str
        Exact map identifier.
    maps, fractions : dict
        Shared map and exposure records used to verify persistence.

    Returns
    -------
    dict
        Shallow TP mass totals and mass-weighted susceptibility for this plan.
    """
    tables = record["diagnostics"]["tables"]
    background = _background(tables, seed, maps)
    for pol, total in background.mass_kg_yr.groupby(level="pollutant").sum().items():
        _close(total, record["values"][pol + "_export"]["1"]["baseline"], "field map total")
    rows = tables["bmp_exposure"]
    if len(rows) != record["bmp_count"] or len({r["source_pid"] for r in rows}) != len(rows):
        raise ValueError("Expected one susceptibility record per enrolled unit")
    for row in rows:
        pid = row["source_pid"]
        if (row["basis"] != "susceptible" or row["cps"] != 590 or row["host_pid"] != pid
                or row["pollutant"] != "TP" or row["pathway"] != "shallow subsurface"
                or row["bypassed_kg_yr"] is not None
                or fractions.setdefault((seed, pid), row["fraction"]) != row["fraction"]):
            raise ValueError("Unexpected shallow TP exposure or inconsistent field susceptibility")
        mass = background.at[(pid, "TP", "shallow subsurface"), "mass_kg_yr"]
        _close([row["eligible_kg_yr"], row["design_kg_yr"], row["exposed_kg_yr"] + row["unaffected_kg_yr"],
                row["residual_kg_yr"] + row["removed_kg_yr"], row["exposed_kg_yr"], row["removed_kg_yr"]],
               [mass, mass, mass, mass, mass * row["fraction"], row["exposed_kg_yr"] * row["efficiency_after_failure"]],
               "shallow TP susceptibility")
    totals = {k: fsum(r[k] for r in rows) for k in
              ("design_kg_yr", "exposed_kg_yr", "unaffected_kg_yr", "removed_kg_yr", "residual_kg_yr")}
    design = totals["design_kg_yr"]
    return dict(**totals, susceptible_fraction=totals["exposed_kg_yr"] / design if design else None,
                units=len(rows), zero_units=sum(r["fraction"] == 0. for r in rows))


def summarize_susceptibility(folder, evaluations, seeds):
    """Pair the two shallow TP tests with the identical nominal plan and map.

    Parameters
    ----------
    folder : pathlib.Path
        Completed pilot including both sensitivity studies.
    evaluations : pandas.DataFrame
        Main study records including the unmodified load-map reference.
    seeds : list of int
        Ordered shared landscape seeds.

    Returns
    -------
    pandas.DataFrame
        Validated field diagnostic rows shared by all persistent-load studies.
    """
    reference = evaluations.query("case == 'loads' and rule == 'uniform' and limit == 'matched' and cps == 590")
    keys = ["inventory", "landscape_seed"]
    controls = {key: group.set_index("pollutant", verify_integrity=True) for key, group in reference.groupby(keys)}
    maps, fractions, rows = {}, {}, {}
    for case in SUSCEPTIBILITY:
        results = load_retained_stream_results(folder / case / "runs/uniform_matched_590")
        draws = scientific_draws(results, seeds, 0)
        observed = set()
        for record in results.records:
            draw = draws[record["parameter_set_id"]]
            seed, i = draw["landscape_seed"], record["realization_id"]
            key = (i, seed)
            if key in observed or key not in controls:
                raise ValueError("Unpaired susceptibility evaluation")
            observed.add(key)
            control = controls[key]
            tp = control.loc["TP"]
            if (record["inventory_sha256"] != tp.inventory_sha256 or record["total_cost_usd"] != tp.public_usd
                    or record["evaluation_seed"] != tp.evaluation_seed):
                raise ValueError("Susceptibility case changed a paired plan, cost or evaluation seed")
            for pol, original in control.iterrows():
                pair = record["values"][pol + "_export"]["1"]
                _close(pair["baseline"], original.baseline_kg_yr, "susceptibility baseline")
                if pol != "TP":
                    _close(pair["scenario"], original.scenario_kg_yr, "unaffected pollutant")
            row = rows.setdefault(key, dict(inventory=i, landscape_id=draw["landscape_id"], landscape_seed=seed,
                                            inventory_sha256=tp.inventory_sha256, public_usd=tp.public_usd,
                                            nominal_tp_avoided_kg_yr=tp.avoided_kg_yr))
            row[case + "_tp_avoided_kg_yr"] = -record["values"]["TP_export"]["1"]["change"]
            if case == "susceptible":
                row.update(_balance(record, seed, maps, fractions))
        if observed != set(controls):
            raise ValueError("Incomplete Fivemile susceptibility grid")
    pd.DataFrame(rows.values()).to_csv(folder / "susceptibility.csv", index=False)
    # Preserve integer seeds exactly even when the maps include both signed and
    # unsigned integer column types. Avoid concatenating them as floats.
    fields = pd.concat([maps[str(seed)].assign(landscape_seed=str(seed)) for seed in seeds]).reset_index()
    fields.to_csv(folder / "background_pathways.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    return fields
