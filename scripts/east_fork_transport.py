"""Compare East Fork BMP benefits on the same fields under alternative transport assumptions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_landscape import landscape
from scripts.east_fork_matched import CODES, _index, paired_inventories
from scripts.east_fork_source_transfer import control_rates
from scripts.east_fork_sources import POLLUTANTS, _close
from scripts.east_fork_transport_inputs import STUDIES, prepare_variants
from scripts.east_fork_transport_figure import draw_transport
from scripts.east_fork_transport_routes import prepare_delivery, read_delivery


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


def _parts(row, parameters):
    """Label retained masses and partition PLET surface diagnostics for display.

    Parameters
    ----------
    row : dict
        A single exposure record from the annual model.
    parameters : dict
        PLET initial load diagnostics by parcel, empty for statistical studies.

    Returns
    -------
    tuple
        Component name, share of the recorded pathway, and applied internal SDR.
    """
    if not parameters:
        return ((row["pathway"], 1., 1.),)
    if row["pathway"] == "subsurface":
        return (("groundwater", 1., 1.),)
    p = parameters[row["host_pid"]]
    pol = row["pollutant"].lower()
    # The annual model reports one combined surface response. The sediment
    # rate already includes the SDR. Split the recorded masses only for audit.
    sediment = p["initial_sediment_load_rate_kg_ha_yr"] * p[f"initial_load_multiplier_{pol}"]
    if pol in ("tn", "tp"):
        sediment *= p[f"initial_sediment_{pol[-1]}_pct"] / 100 * p["initial_enrichment_ratio"]
    surface = p[f"initial_surface_{pol}_load_rate_kg_ha_yr"]
    share = sediment / surface if surface else 0.
    if not 0 <= share <= 1 or (not surface and sediment):
        raise ValueError("Inconsistent sediment share in surface diagnostics")
    return (("runoff", 1 - share, 1.), ("bound", share, p["initial_sdr"]))


def read_case(folder, case, formulation, inventories, pollutants=POLLUTANTS):
    """Read a completed whole-host study and reconcile signed changes.

    Parameters
    ----------
    folder : pathlib.Path
        Completed three-strategy study.
    case, formulation : str
        Sensitivity case name and packaged load generation mode.
    inventories : dict
        First inventory per practice, reused to verify exact physical pairing.
    pollutants : iterable of str
        Constituents affected by this substitution.

    Returns
    -------
    tuple
        Diagnostic components, paired outlet values and placement impacts.
    """
    components, pairs, impacts = [], [], []
    for code in CODES:
        strategy = f"cps_{code}"
        data = load_retained_stream_results(folder / "runs" / strategy)
        record, = data.records
        inv = data.inventories[1]
        if inv != inventories.setdefault(code, inv):
            raise ValueError(f"Changed whole-host inventory for {case} {code}")
        tables = record["diagnostics"]["tables"]
        parameters = ({r["pid"]: r for r in tables["load_parameters"]}
                      if formulation == "plet_rusle" else {})
        routes = {}
        for row in tables["bmp_exposure"]:
            if (row["cps"] != code or row["source_pid"] != row["host_pid"] or row["fraction"] != 1.):
                raise ValueError("Expected full exposure on each whole host")
            routes.setdefault((row["placement_id"], row["pollutant"]), []).append(row)
        for pol in pollutants:
            key = pol + "_export"
            label = dict(formulation=formulation, case=case, cps=code, pollutant=pol)
            total = 0.
            for plan, impact in zip(inv["placements"], record["bmp_impacts"], strict=True):
                pid = plan["pid"]
                if plan["cps"] != code or plan["placement_id"] != impact["placement_id"]:
                    raise ValueError("Physical placement and response order differ")
                change = -impact["changes"][key]["1"]
                impacts.append(dict(**label, pid=pid, placement_id=plan["placement_id"], reduction_kg_yr=change))
                total += change
                rows = routes[plan["placement_id"], pol]
                if (len({r["pathway"] for r in rows}) != len(rows)
                        or len(rows) != (2 if parameters else 3) or any(r["host_pid"] != pid for r in rows)):
                    raise ValueError("Incomplete or mismatched pathway diagnostics")
                _close(sum(r["removed_kg_yr"] for r in rows), change, f"{case} {pol} on {pid}")
                for row in rows:
                    for name, share, factor in _parts(row, parameters):
                        components.append(dict(**label, pid=pid, component=name, pathway=row["pathway"],
                                               internal_factor=factor, baseline_kg_yr=share * row["eligible_kg_yr"],
                                               efficiency=row["efficiency_after_failure"],
                                               reduction_kg_yr=share * row["removed_kg_yr"],
                                               scenario_kg_yr=share * row["residual_kg_yr"]))
            pair = record["values"][key]["1"]
            _close([pair["baseline"] - pair["scenario"], total], -pair["change"], f"{case} paired {pol}")
            pairs.append(dict(**label, baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                              reduction_kg_yr=-pair["change"], strategy=strategy,
                              evaluation_seed=record["evaluation_seed"], inventory_sha256=record["inventory_sha256"]))
    _index(list(inventories.values()))
    return components, pairs, impacts


def read_transport(whole, paths):
    """Collect one copy of each affected pollutant from the completed studies.

    Parameters
    ----------
    whole : pathlib.Path
        Root containing one whole-host study per case.
    paths : pandas.DataFrame
        Statistical allocation cases.

    Returns
    -------
    tuple
        Diagnostic components, outlet metrics, host impacts and physical plans.
    """
    inventories, ledger, pairs, impacts = {}, [], [], []
    cases = {name: ("statistical", group.pollutant.unique()) for name, group in paths.groupby("case", sort=False)}
    for name in ("unit_erosion", "huc_erosion"):
        cases[name] = ("plet_rusle", POLLUTANTS)
    for case, (mode, pollutants) in cases.items():
        records, results, hosts = read_case(whole / case, case, mode, inventories, pollutants)
        ledger.extend(records)
        pairs.extend(results)
        impacts.extend(hosts)
    metrics = pd.DataFrame(pairs)
    # Only internal erosion delivery changes total mass before treatment.
    baseline = metrics.case.where(metrics.formulation != "statistical", "statistical")
    for _, group in metrics.groupby([baseline, "pollutant"]):
        _close(group.baseline_kg_yr, group.baseline_kg_yr.iloc[0], "paired baselines")
    return pd.DataFrame(ledger), metrics, pd.DataFrame(impacts), list(inventories.values())


def run(output, *, prepare_only=False):
    """Run the whole-host and crop experiments and retain both sets of studies.

    Parameters
    ----------
    output : pathlib.Path
        Fresh destination.
    prepare_only : bool, optional
        Stop after preparing all substitutions for standalone execution.
    """
    if output.exists():
        raise FileExistsError(f"Choose a fresh directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = pathway_cases()
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "transport"
        whole = stage / "whole"
        inputs = stage / "inputs"
        crop = stage / "crop_studies"
        plans = paired_inventories(1)
        hosts = tuple(p["pid"] for p in plans[0]["placements"])
        prepare_variants(inputs, paths, hosts)
        hucs, pieces, _, mask = landscape(all_crops=True)
        areas, fields, cases = prepare_delivery(hosts, hucs, pieces, mask, paths=paths, output=crop)
        if prepare_only:
            stage.rename(output)
            return
        run_study(STUDIES / "study_statistical.yaml", whole / "control")
        run_study(STUDIES / "study_plet_rusle.yaml", whole / "unit_erosion")
        for study in sorted(inputs.glob("study_*.yaml")):
            run_study(study, whole / study.stem.removeprefix("study_"))
        ledger, pairs, impacts, inventories = read_transport(whole, paths)
        if inventories != plans:
            raise ValueError("Prepared and evaluated whole-host inventories differ")
        for key in cases:
            run_study(crop / "inputs" / f"study_{key}.yaml", crop / "runs" / key)
        tables = read_delivery(impacts, areas, fields, crop)
        tables.update(pathway_inputs=paths, components=ledger, evaluator=pairs, host_impacts=impacts)
        draw_transport(tables, hucs, pieces, stage / "transport.svg")
        (stage / "inventories.json").write_text(json.dumps(inventories, indent=2), encoding="utf-8")
        for name, frame in tables.items():
            frame.to_csv(stage / f"{name}.csv", index=False, float_format="%.14g")
        stage.rename(output)


def main():
    """Run the transport comparison from the repository root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh report directory")
    parser.add_argument("--prepare-only", action="store_true", help="write standalone studies and exit")
    args = parser.parse_args()
    output = args.output
    run(output, prepare_only=args.prepare_only)
    if args.prepare_only:
        print(f"Prepared whole-host and cropped studies under {output}")
        return
    print(f"Verified paired annual changes. Open {output / 'transport.svg'}")
    print("See examples/east_fork/transport/readme.md for the separate reporting locations.")


if __name__ == "__main__":
    main()
