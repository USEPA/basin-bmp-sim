"""Compare East Fork BMP benefits on the same fields under alternative transport assumptions."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.inputs import load_and_validate_all
from basin_bmp_sim.config.annual.settings import normalize_config, resolve_config_paths, validate_config
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from scripts.east_fork_balance import LOGGER, ROOT, SEED, huc_delivery, sensitivity_copy
from scripts.east_fork_landscape import landscape
from scripts.east_fork_matched import paired_inventories
from scripts.east_fork_source_transfer import STAT, control_rates
from scripts.east_fork_source_water import water_budget
from scripts.east_fork_sources import PLET, POLLUTANTS, _close
from scripts.east_fork_transport_figure import draw_transport
from scripts.east_fork_transport_routes import route


def pathway_cases():
    """Allocate fixed annual totals under separate TN and TP hypotheses.

    Returns
    -------
    pandas.DataFrame
        Long-form input table with one row per affected pollutant and case.
    """
    rates = control_rates()
    paths = ["surface", "shallow subsurface", "deep subsurface"]
    rows = []
    for pol in POLLUTANTS:
        total = rates.loc[pol].sum()
        shares = rates.loc[pol, paths].to_numpy() / total
        cases = {"control": shares}
        if pol == "TN":
            # USDA CEAP, HUC 0509, Table B2. Only losses to water enter the denominator.
            surface = 13.9 / (13.9 + 15.5)
            for case, shallow in (("ceap_split", shares[1] / sum(shares[1:])),
                                  ("ceap_shallow", 1.), ("ceap_deep", 0.)):
                cases[case] = (surface, (1 - surface) * shallow, (1 - surface) * (1 - shallow))
        if pol == "TP":
            # S37 measured two outlets. Test the proxy separately from a deep reserve.
            for case, tile in (("tile_low", .69 - .27), ("tile_mean", .69), ("tile_high", .69 + .27)):
                cases[case] = (1 - tile, tile, 0.)
            deep = shares[2]
            cases["tile_reserve"] = ((1 - deep) * .31, (1 - deep) * .69, deep)
        for case, fractions in cases.items():
            _close(sum(fractions), 1., "pathway fractions")
            if min(fractions) < 0 or max(fractions) > 1:
                raise ValueError("Invalid pathway fraction")
            for path, share in zip(paths, fractions):
                rows.append(dict(case=case, pollutant=pol, pathway=path, fraction=share,
                                 rate_kg_ha_yr=total * share))
    return pd.DataFrame(rows)


def _prepare(folder, parcels=None):
    """Use the fixed no-failure formulation without the two teaching operations.

    Parameters
    ----------
    folder : pathlib.Path
        Distributed formulation directory.
    parcels : pathlib.Path, optional
        Temporary parcel file with HUC-scale internal sediment delivery.

    Returns
    -------
    tuple
        Scientific configuration and prepared annual inputs.
    """
    path = folder / "formulation.yaml"
    cfg = normalize_config(read_config(path))
    for key in ("animal_operations", "manure_loading", "feedlot_bmp_cps"):
        cfg.pop(key)
    resolve_config_paths(cfg, path)
    if parcels:
        cfg["parcels"] = str(parcels.resolve())
    validate_config(cfg)
    data = PreparedAnnualInputs.from_loaded(cfg, load_and_validate_all(cfg, LOGGER), LOGGER)
    if (cfg["bmp_fail_rate"] != 0 or data.outlet_oids != ("1",) or data.pollutants != POLLUTANTS
            or len(data.delivery_coeffs) != len(data.parcel_ids)
            or any(f != 1 for link in data.delivery_coeffs.values() for f in link.values())):
        raise ValueError("Expected fixed controls with unit downstream delivery")
    return cfg, data


def _selected_rates(data, splits, selected):
    """Change only the pathway distribution of selected statistical hosts.

    Parameters
    ----------
    data : PreparedAnnualInputs
        Aggregate statistical reference.
    splits : dict
        Control rates with one pollutant replaced, keyed by pollutant and pathway.
    selected : set
        Host IDs shared by the three inventories.

    Returns
    -------
    PreparedAnnualInputs
        Explicit pathway inputs for the same domain.
    """
    rows = []
    for pid, entries in zip(data.parcel_ids, data.pollutant_load_rate_stats):
        values = []
        for pol, entry in zip(data.pollutants, entries):
            base = entry["value"]
            if pid in selected:
                by_path = splits[pol]
            else:
                fractions = data.pollutant_load_rate_pathway_fractions[pol]
                by_path = {path: base * frac for path, frac in fractions.items()}
            if set(by_path) != set(data.pathway_names) or abs(sum(by_path.values()) - base) > 1e-10:
                raise ValueError("Statistical pathway reassignment changed a parcel total")
            values.append({path: {"value": rate} for path, rate in by_path.items()})
        rows.append(tuple(values))
    return replace(data, pollutant_load_rate_stats=tuple(rows), pollutant_load_rate_is_aggregate=False,
                   pollutant_load_rate_pathway_fractions={})


def _evaluate(case, cfg, data, inventories, rates=None, sdr=None):
    """Compare each actual paired impact against an independent component sum.

    Parameters
    ----------
    case : str
        Named input case.
    cfg : dict
        Resolved deterministic settings.
    data : PreparedAnnualInputs
        Prepared source and response inputs.
    inventories : list
        Fixed alternatives on identical whole hosts.
    rates : dict, optional
        Statistical baseline rates by pollutant and pathway.
    sdr : dict, optional
        Expected PLET internal sediment factor by nonurban parcel.

    Returns
    -------
    tuple
        Component records and paired evaluator totals on the full hosts.
    """
    components, pairs = [], []
    areas = dict(zip(data.parcel_ids, data.parcel_area_ha))
    water = None
    for inv in inventories:
        values, impacts, diag = evaluate_annual_inventory(
            cfg, data, inv, np.random.default_rng(SEED), LOGGER, feedlot_practice_codes=[], diagnostics=True)
        if rates is None and water is None:
            parameters = diag["tables"]["load_parameters"]
            water = water_budget(parameters, areas).set_index("pid")
            for row in parameters:
                _close(row.get("initial_sdr", 1.), sdr.get(row["pid"], 1.), "internal sediment delivery")
        code = inv["placements"][0]["cps"]
        for index, pol in enumerate(data.pollutants):
            key = pol + "_export"
            label = dict(formulation=data.load_generation_mode, case=case, cps=code, pollutant=pol)
            efficiencies = data.bmp_efficiency_stats[code][index]
            total = 0.
            for placement, impact in zip(inv["placements"], impacts, strict=True):
                pid = placement["pid"]
                if impact["placement_id"] != placement["placement_id"] or placement["cps"] != code:
                    raise ValueError("Physical placement and response order differ")
                if rates is not None:
                    terms = [(path, path, rate * areas[pid]) for path, rate in rates[pol].items()]
                else:
                    terms = [(source, "subsurface" if source == "groundwater" else "surface",
                              water.at[pid, f"{pol.lower()}_{source}_kg_yr"])
                             for source in ("runoff", "bound", "groundwater")]
                reduction = 0.
                for source, path, mass in terms:
                    efficiency = efficiencies[path]["value"]
                    removed = mass * efficiency
                    reduction += removed
                    components.append(dict(**label, pid=pid, component=source, pathway=path,
                                           internal_factor=sdr[pid] if source == "bound" else 1.,
                                           baseline_kg_yr=mass, efficiency=efficiency,
                                           reduction_kg_yr=removed, scenario_kg_yr=mass - removed))
                _close(reduction, -impact["changes"][key]["1"], f"{case} {pol} on {pid}")
                total += reduction
            pair = values[key]["1"]
            _close(pair["baseline"] - pair["scenario"], total, f"{case} paired {pol}")
            pairs.append(dict(**label, baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                              reduction_kg_yr=total))
    return components, pairs


def evaluate_cases(inventories, paths, scratch):
    """Run all named cases, retaining each unaffected response only once.

    Parameters
    ----------
    inventories : list
        Saved alternatives from the matched experiment.
    paths : pandas.DataFrame
        Statistical allocation cases.
    scratch : pathlib.Path
        Temporary directory for the internal erosion sensitivity.

    Returns
    -------
    tuple
        Per-host component ledger and whole-domain paired metrics.
    """
    components, pairs = [], []
    cfg, data = _prepare(STAT)
    selected = {p["pid"] for p in inventories[0]["placements"]}
    if any({p["pid"] for p in i["placements"]} != selected for i in inventories):
        raise ValueError("Alternatives must use the same hosts")
    control = paths[paths.case == "control"].pivot(index="pollutant", columns="pathway", values="rate_kg_ha_yr")
    for case, fields in paths.groupby("case", sort=False):
        rates = control.to_dict("index")
        for pol, rows in fields.groupby("pollutant"):
            rates[pol] = dict(zip(rows.pathway, rows.rate_kg_ha_yr))
        prepared = data if case == "control" else _selected_rates(data, rates, selected)
        records, results = _evaluate(case, cfg, prepared, inventories, rates)
        keep = set(fields.pollutant)
        components.extend(r for r in records if r["pollutant"] in keep)
        pairs.extend(r for r in results if r["pollutant"] in keep)
    for case in ("unit_erosion", "huc_erosion"):
        print(f"Checking PLET/RUSLE {case}", flush=True)
        parcel_file = None
        if case == "huc_erosion":
            parcel_file = scratch / "parcels.gpkg"
            sdr = sensitivity_copy(PLET / "parcels.gpkg", parcel_file, huc_delivery())
        cfg, prepared = _prepare(PLET, parcel_file)
        if case == "unit_erosion":
            sdr = dict.fromkeys(prepared.parcel_ids, 1.)
        records, results = _evaluate(case, cfg, prepared, inventories, sdr=sdr)
        components.extend(records)
        pairs.extend(results)
    metrics = pd.DataFrame(pairs)
    # Only internal erosion delivery changes the total mass before treatment.
    baseline = metrics.case.where(metrics.formulation != "statistical", "statistical")
    for _, group in metrics.groupby([baseline, "pollutant"]):
        _close(group.baseline_kg_yr, group.baseline_kg_yr.iloc[0], "paired baselines")
    return pd.DataFrame(components), metrics


def run(output):
    """Write a complete transport experiment offline without changing the studies.

    Parameters
    ----------
    output : pathlib.Path
        Fresh destination.
    """
    if output.exists():
        raise FileExistsError(f"Choose a fresh directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    inventories = paired_inventories(1)
    paths = pathway_cases()
    with TemporaryDirectory(dir=output.parent) as temp:
        scratch = Path(temp)
        stage = scratch / "transport"
        stage.mkdir()
        print("Checking statistical pathway cases", flush=True)
        ledger, pairs = evaluate_cases(inventories, paths, scratch)
        print("Intersecting the treated hosts with crop and drainage boundaries", flush=True)
        hucs, pieces, _, mask = landscape(all_crops=True)
        tables = route(ledger, hucs, pieces, mask)
        tables.update(pathway_inputs=paths, components=ledger, evaluator=pairs)
        draw_transport(tables, hucs, pieces, stage / "transport.svg")
        (stage / "inventories.json").write_text(json.dumps(inventories, indent=2), encoding="utf-8")
        for name, frame in tables.items():
            frame.to_csv(stage / f"{name}.csv", index=False, float_format="%.14g")
        stage.rename(output)


def main():
    """Run the transport comparison from the repository root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh report directory")
    output = parser.parse_args().output
    run(output)
    print(f"Verified paired annual changes. Open {output / 'transport.svg'}")
    print("See examples/east_fork/transport/readme.md for the separate reporting locations.")


if __name__ == "__main__":
    main()
