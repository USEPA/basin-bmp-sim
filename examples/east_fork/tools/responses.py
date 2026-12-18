"""Prepare conditional practice inputs and reconcile weighted, paired responses."""

from __future__ import annotations

import json
import shutil
from itertools import combinations, product
from math import fsum
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from basin_bmp_sim.analysis.attributed_trajectories import trajectory
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.money import inventory_cost_usd
from basin_bmp_sim.common.provenance import (
    scientific_software_manifest,
    source_file_sha256,
)
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.outputs.inventories import (
    publish_inventory_ensemble,
    stage_inventory_ensemble,
)
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from examples.east_fork.tools.delivery import (
    STAT,
    _geometry,
    control_rates,
    practice_responses,
)
from examples.east_fork.tools.enrollment import paired_inventories
from examples.east_fork.tools.land import HA, drainage, landscape
from examples.east_fork.tools.rates import STATEWIDE, costs, reprice, resolve_pricing
from examples.east_fork.tools.records import (
    CODES,
    DRAW,
    LIMITS,
    OPTION,
    PATHWAYS,
    POLLUTANTS,
    ROOT,
    RULES,
    SENSITIVITIES,
    SHARING,
    SUSCEPTIBILITY,
    TARGETS,
    _close,
    _describe,
    check_pilot_summary,
    enrolled_loads,
    read_cases,
    scientific_draws,
)

PRACTICE_CASES = ("control", "surface_only", "plet_surface")


def crop_units():
    """Recover the same ten hosts and dissolve their cultivated pieces by parent ID.

    Returns
    -------
    tuple
        Projected crop polygons and hectares on the original, cultivated and tile screens.
    """
    hosts = {tuple(int(p["pid"]) for p in inv["placements"]) for inv in paired_inventories(1)}
    if len(hosts) != 1:
        raise ValueError("Expected one common field selection")
    ids = hosts.pop()
    hucs, pieces, _, mask = landscape(all_crops=True)
    _, fields = drainage(hucs, pieces, mask)
    areas = fields.groupby("pid")[["source_ha", "candidate_ha", "tile_crop_ha"]].sum()
    areas = areas.loc[list(map(str, ids))].rename(columns={"candidate_ha": "crop_ha"})
    selected = mask.loc[mask.pid.isin(ids), ["pid", "geometry"]].dissolve("pid").loc[list(ids)]
    if not selected.is_valid.all() or (selected.area <= 0).any():
        raise ValueError("Every selected cropped unit needs a valid positive footprint")
    _close(selected.area.to_numpy() / HA, areas.crop_ha, "dissolved crop units")
    return selected.reset_index(), areas


def build(folder, units, prices):
    """Create three standard study definitions that differ only in treatment response.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh destination with an existing parent directory.
    units : geopandas.GeoDataFrame
        Cultivated geometry from the matched experiment.
    prices : pandas.DataFrame
        Nominal rates by practice and cost case, including the selected public payments.

    Returns
    -------
    dict
        Response inputs by case for the independent mass calculation.
    """
    folder.mkdir()
    _geometry(folder, units)
    shutil.copyfile(ROOT / "practices/portable.txt", folder / "README.txt")
    rates = prices[prices.case == "fy25_eqip"]
    for column in ("resource", "public"):
        price = rates[["cps", f"{column}_usd_ha"]].rename(columns={f"{column}_usd_ha": "value"})
        price.assign(cost_component=f"fy25_{column}", unit="USD/ha").to_csv(
            folder / f"price_{column}.csv", index=False)

    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    for key in ("animal_operations", "feedlot_bmp_cps", "manure_loading"):
        del cfg[key]
    cfg["cps"] = list(CODES)
    # Unit exposure makes the signed pathway diagnostics available for all fields.
    cfg["bmp_exposure"] = [
        dict(cps=code, pollutant=pol, pathway=path, fraction=1.,
             efficiency_basis="conditional_on_susceptible_mass")
        for code in CODES for pol, paths in cfg["pollutant_load_rate_pathway_fractions"].items()
        for path in paths
    ]
    evaluation = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    evaluation["parameters"]["feedlot_practice_codes"] = []
    evaluation["diagnostics"] = True
    evaluation["experiment"]["inventory_ids"] = [1]
    study = yaml.safe_load((STAT / "study.yaml").read_text(encoding="utf-8"))
    study["execution"]["retention"] = "detailed"
    study["analysis"]["analysis_mode"] = "records"
    study["strategy_defaults"] = dict(schema_version=1, base_seed=42, n_realizations=1,
                                      max_placements=len(units), deterministic_design=True,
                                      cost_table="price_public.csv")
    study["strategies"] = [
        dict(name=f"cps_{code}", practices=[dict(cps=code, weight=1)],
             parcel_source=dict(path="parcels.gpkg", parcel_table="parcels", domain_path="domain.gpkg",
                                downstream_table="parcel_down", default_eligible_cps=[code]))
        for code in CODES
    ]
    tables = practice_responses()
    for case, table in tables.items():
        cfg["bmp_efficiency"] = f"efficiency_{case}.csv"
        table.to_csv(folder / cfg["bmp_efficiency"], index=False)
        evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
        study["evaluation"] = f"evaluation_{case}.yaml"
        for key, data in (("formulation", cfg), ("evaluation", evaluation), ("study", study)):
            (folder / f"{key}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return tables


def write_response(folder, case, study, efficiency, *, exposure=None):
    """Prepare a fixed coefficient or exposure substitution on the original crop units.

    Parameters
    ----------
    folder : pathlib.Path
        Portable ten-unit inputs.
    case : str
        Unique suffix for the study, evaluation, formulation and efficiency table.
    study : dict
        Control study with the selected generated or saved alternatives.
    efficiency : pandas.DataFrame
        Signed efficiencies supplied to the packaged model.
    exposure : list of dict, optional
        Override unit exposure with parcel-specific susceptibility.

    """
    evaluation = read_config(folder / study["evaluation"])
    model = read_config(folder / evaluation["input_files"]["model_config"])
    if exposure is not None:
        model["bmp_exposure"] = exposure
        # The additional TP cases have no nitrogen objective.
        evaluation["targets"] = []
        evaluation.pop("trajectory", None)
        study = dict(study, analysis=dict(analysis_mode="records"))
    model["bmp_efficiency"] = f"efficiency_{case}.csv"
    efficiency.to_csv(folder / model["bmp_efficiency"], index=False)
    evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
    study = dict(study, evaluation=f"evaluation_{case}.yaml")
    for key, data in (("formulation", model), ("evaluation", evaluation), ("study", study)):
        (folder / f"{key}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def retained_case(folder, case, root):
    """Bind a completed annual result to its prepared study and input files.

    Parameters
    ----------
    folder : pathlib.Path
        Prepared portable study inputs.
    case : str
        Case suffix from the study filename.
    root : pathlib.Path
        Result folder for this case.

    Returns
    -------
    dict
        Verified detailed stream by strategy name.
    """
    from hashlib import sha256
    from pathlib import PureWindowsPath

    from basin_bmp_sim.common.provenance import source_file_sha256

    plan, manifest = load_completed_study(root)
    source = folder / f"study_{case}.yaml"
    config = read_config(source)
    evaluation = folder / config["evaluation"]
    if (sha256(source.read_bytes()).hexdigest() != manifest["study_sha256"]
            or sha256(evaluation.read_bytes()).hexdigest() != plan["configuration_sha256"][plan["evaluation"]]):
        raise ValueError(f"Changed study or evaluation for {case}")
    # Generated inputs live beside the evaluation. Its former parent may
    # have moved with the complete experiment (including across platforms).
    original = PureWindowsPath(plan["evaluation"]).parent
    for records in plan["assets"].values():
        for item in records:
            relative = PureWindowsPath(item["path"]).relative_to(original)
            if ".." in relative.parts or source_file_sha256(folder.joinpath(*relative.parts)) != item["sha256"]:
                raise ValueError(f"Changed input for {case}: {relative}")
    return {s["name"]: load_retained_stream_results(root / "runs" / s["name"]) for s in config["strategies"]}


def crop_results(folder, tables, areas):
    """Independently balance every retained placement in the three response studies.

    Parameters
    ----------
    folder : pathlib.Path
        Portable input directory.
    tables : dict
        Response tables keyed by study.
    areas : pandas.DataFrame
        Area of each crop unit keyed by original parcel ID.

    Returns
    -------
    tuple
        Paired results, pathway rates, physical inventories and ordered budget steps.
    """
    totals, terms, saved, prefixes = [], [], {}, []
    rates = control_rates()
    for case in PRACTICE_CASES:
        result = folder.parent / "studies" / case
        data_by_code = retained_case(folder, case, result)
        for code in CODES:
            data = data_by_code[f"cps_{code}"]
            record, = data.records
            inventory = data.inventories[record["realization_id"]]
            if inventory != saved.setdefault(str(code), inventory):
                raise ValueError("Price, placement or area changed across response cases")
            plans = inventory["placements"]
            if (len(plans) != len(areas) or {p["pid"] for p in plans} != set(areas.index)
                    or any(p["cps"] != code for p in plans)):
                raise ValueError("Expected one treatment per cropped unit for each practice")
            curve = trajectory(inventory, record)
            if curve["semantics"] != "sequential_model_states":
                raise ValueError("Expected retained annual states after each placement")
            hectares = 0.
            for i, cost in enumerate(curve["cost_usd"]):
                if i:
                    p = plans[i - 1]
                    _close(p["design"]["cost_quantity_ha"], areas.at[p["pid"], "crop_ha"], "priced area")
                    hectares += p["design"]["cost_quantity_ha"]
                avoided = {pol: -curve["changes"][pol + "_export"]["1"][i] for pol in POLLUTANTS}
                prefixes.append(dict(response=case, cps=str(code), count=i, crop_ha=hectares,
                                     public_usd=cost, **avoided))
            effects = tables[case].set_index(["cps", "pollutant", "pathway"]).value
            for pol in POLLUTANTS:
                key = pol + "_export"
                label = dict(response=case, cps=str(code), pollutant=pol)
                benefit = 0.
                for path, rate in rates.loc[pol].items():
                    fraction = effects.at[(code, pol, path)]
                    benefit += rate * fraction
                    observed = [r for r in record["diagnostics"]["tables"]["bmp_exposure"]
                                if r["pathway"] == path and r["pollutant"] == pol]
                    if len(observed) != len(plans):
                        raise ValueError("Missing crop pathway diagnostics")
                    supplied = fsum(r["design_kg_yr"] for r in observed) / hectares
                    removed = fsum(r["removed_kg_yr"] for r in observed) / hectares
                    _close([supplied, removed], [rate, rate * fraction], f"{key} {path}")
                    terms.append(dict(**label, pathway=path, baseline_kg_ha_yr=supplied,
                                      efficiency=fraction, avoided_kg_ha_yr=removed))
                for plan, impact in zip(plans, record["bmp_impacts"], strict=True):
                    if plan["placement_id"] != impact["placement_id"]:
                        raise ValueError("Unexpected order of placement effects")
                    _close(-impact["changes"][key]["1"], benefit * areas.at[plan["pid"], "crop_ha"], key)
                pair = record["values"][key]["1"]
                total = -pair["change"]
                _close(pair["baseline"], rates.loc[pol].sum() * areas.crop_ha.sum(), "baseline")
                _close(total, benefit * areas.crop_ha.sum(), "annual reduction")
                _close(total, avoided[pol], "final ordered reduction")
                totals.append(dict(**label, crop_ha=areas.crop_ha.sum(), baseline_kg_yr=pair["baseline"],
                                   scenario_kg_yr=pair["scenario"], avoided_kg_yr=total,
                                   booked_public_usd=inventory["total_cost_usd"]))
    if len({tuple(p["pid"] for p in inv["placements"]) for inv in saved.values()}) != 1:
        raise ValueError("Expected the same ordering of crop units across practices")
    return pd.DataFrame(totals), pd.DataFrame(terms), saved, pd.DataFrame(prefixes)


def _failure_cases():
    """Read the two teaching conventions and construct matched sensitivity cases.

    Returns
    -------
    list of tuple
        Failure probability and fraction of signed efficiency retained on failure.
    """
    draws, retained = [], [0.]
    for model in ("statistical", "plet_rusle"):
        folder = STAT.parents[1] / model / "stochastic"
        evaluation = yaml.safe_load((folder / "evaluation.yaml").read_text(encoding="utf-8"))
        draws.append(evaluation["experiment"]["parameter_draws"]["bmp_fail_rate"])
        cfg = yaml.safe_load((folder / "formulation.yaml").read_text(encoding="utf-8"))
        retained.append(cfg["bmp_fail_reduction"])
    low, high = draws[0]["low"], draws[0]["high"]
    if (draws[0] != draws[1] or draws[0]["distribution"] != "uniform" or not 0 < low < high <= 1
            or not all(0 < r < 1 for r in retained[1:])):
        raise ValueError("Expected a common failure range and partial response fractions")
    return [(0., 0.), *product((low, (low + high) / 2, high), sorted(set(retained)))]


def _weights(codes, probability, retained, shared):
    """Assign probabilities to fixed study outcomes without simulating treatment.

    Parameters
    ----------
    codes : list of str
        Practices on the one common cropped host.
    probability, retained : float
        Conditional probability of performance stress and retained fraction.
    shared : bool
        Use one event for both practices on the host.

    Returns
    -------
    dict
        Fixed performance states and their conditional weights.
    """
    result = {}
    for failures in product((False, True), repeat=1 if shared else len(codes)):
        weight = np.prod([probability if f else 1 - probability for f in failures])
        if weight == 0:
            continue
        mask = failures * len(codes) if shared else failures
        failed = sorted(code for code, event in zip(codes, mask, strict=True) if event)
        key = ("+".join(failed), retained) if failed else ("none", 1.)
        result[key] = weight
    return result


def stacks(states):
    """Compute conditional means and spatial spreads from retained annual states.

    Parameters
    ----------
    states : pandas.DataFrame
        First-host annual outcomes for each fixed performance event.

    Returns
    -------
    pandas.DataFrame
        Probability-weighted means and conditional standard deviations per unique hectare.
    """
    rows = []
    columns = [name for name in states if name.endswith("_kg_ha_yr")]
    for (order, pol), group in states.groupby(["cps_order", "pollutant"], sort=False):
        codes = order.split(">")
        observed = group.set_index(["reduced_cps", "retained_fraction"])[columns]
        if not observed.index.is_unique:
            raise ValueError("Duplicate first-host performance state")
        for p, retained in _failure_cases():
            for shared in ([False, True] if len(codes) > 1 and p > 0 else [False]):
                weights = _weights(codes, p, retained, shared)
                values = observed.loc[list(weights)]
                w = np.array(list(weights.values()))
                if not np.isfinite(values).all().all() or not np.isclose(w.sum(), 1.):
                    raise ValueError("Incomplete first-host performance states")
                means = values.T @ w
                variance = w @ (values.avoided_kg_ha_yr - means.avoided_kg_ha_yr) ** 2
                rows.append(dict(cps_order=order, pollutant=pol, unique_ha=1, practice_ha=len(codes),
                                 failure_probability=p, retained_fraction=retained,
                                 within_field="shared" if shared else "independent", **means.to_dict(),
                                 sd_two_independent_fields_kg_ha_yr=np.sqrt(variance / 2),
                                 sd_two_shared_fields_kg_ha_yr=np.sqrt(variance)))
    return pd.DataFrame(rows)


def nitrate_contrasts():
    """Compare published Illinois tile nitrate loads within each rotation phase.

    Returns
    -------
    pandas.DataFrame
        Annual contrasts in kg nitrate-N per hectare and fractions of the relevant baseline.
    """
    data = pd.read_csv(ROOT / "practices/tile_nitrate.csv").set_index("program")
    if not data.index.is_unique or not data.source_id.eq("S50").all():
        raise ValueError("Expected distinct fertilizer programs from S50")
    loads = data[["corn_kg_n_ha_yr", "soybean_kg_n_ha_yr"]].copy()
    if not np.isfinite(loads).all().all() or (loads <= 0).any().any():
        raise ValueError("Check the annual tile nitrate-N measurements")
    loads.columns = ["corn", "soybean"]
    loads["equal_area"] = loads.mean(axis=1)
    comparisons = [
        ("spring_rate_cut", "100S", "75S"),
        ("fall_to_split", "100F", "50S/50SD"),
        ("cover_given_split", "50S/50SD", "50S/50SD CC"),
        ("package", "100F", "50S/50SD CC"),
    ]
    rows = []
    for phase in loads:
        for name, before, after in comparisons:
            initial = loads.at[before, phase]
            final = loads.at[after, phase]
            rows.append(dict(contrast=name, phase=phase, reference=before, treatment=after,
                             reference_kg_n_ha_yr=initial, treatment_kg_n_ha_yr=final,
                             avoided_kg_n_ha_yr=initial - final, avoided_fraction=1 - final / initial))
    result = pd.DataFrame(rows)
    ratios = result.pivot(index="phase", columns="contrast", values="avoided_fraction")
    _close(1 - (1 - ratios.fall_to_split) * (1 - ratios.cover_given_split), ratios.package, "S50 package")
    return result


def no_till_fraction(dissolved):
    """Transfer two apparent component ratios from the Coshocton comparison.

    Parameters
    ----------
    dissolved : float
        Dissolved share of initial surface TP.

    Returns
    -------
    float
        Signed reduction relative to surface TP, conditional on the transferred ratios.
    """
    if not 0 <= dissolved <= 1:
        raise ValueError("Expected a fraction of surface phosphorus")
    # S34 means in kg P/ha/yr. Other P is total minus dissolved in each treatment.
    return dissolved * (1 - .32 / .21) + (1 - dissolved) * (1 - (.79 - .32) / (.84 - .21))


def component_inputs(areas, terms):
    """Expose only the mass matching each additional practice mechanism.

    Parameters
    ----------
    areas : pandas.DataFrame
        Mapped crop and likely tile overlap per parent parcel.
    terms : pandas.DataFrame
        Per-hectare rates and efficiencies from the paired experiments.

    Returns
    -------
    list of tuple
        Code, contrast, signed surface and shallow TP efficiencies, recent
        share of tile-proxy TP susceptible to treatment and source.
    """
    crop = areas.crop_ha.sum()
    if (not np.isfinite(areas[["crop_ha", "tile_crop_ha"]]).all().all()
            or (areas.crop_ha <= 0).any() or (areas.tile_crop_ha < 0).any()
            or (areas.tile_crop_ha > areas.crop_ha + 1e-8).any() or crop <= 0):
        raise ValueError("Expected a positive crop area and nested tile area")
    cases = terms.set_index(["response", "cps", "pollutant", "pathway"]).efficiency
    high_till = cases.at[("plet_surface", "340", "TP", "surface")]
    generic = cases.at[("control", "590", "TP", "shallow subsurface")]
    bounds = pd.read_csv(STAT.parent / "stochastic/bmp_efficiency.csv").set_index(["cps", "pollutant", "pathway"])
    adverse = bounds.at[(340, "TP", "shallow subsurface"), "min"]
    if not np.isfinite(adverse) or adverse >= 0:
        raise ValueError("Expected a negative cover crop TP sensitivity")
    # S21 reports 5% of annual *tile TP* from recent applications. Test complete
    # interception of that component as a limit, leaving legacy losses untouched.
    return [
        (590, "shallow_control_on_tile", 0., generic, 1., "control"),
        (590, "all_recent_tile_p_avoided", 0., 1., .05, "S21"),
        (340, "high_till_only", high_till, 0., 1., "S18"),
        (340, "high_till_and_tile_increase", high_till, adverse, 1., "S18 + control minimum (S19 sign)"),
        (340, "tile_increase_only", 0., adverse, 1., "control minimum (S19 sign)"),
        (340, "high_till_unverified", 0., 0., 1., "S18"),
        (329, "study_mix", no_till_fraction(.21 / .84), 0., 1., "S34"),
        (329, "equal_p_forms", no_till_fraction(.5), 0., 1., "S34"),
    ]


def prepare_phosphorus(folder, areas, terms):
    """Write the eight signed TP cases with tile susceptibility by source.

    Parameters
    ----------
    folder : pathlib.Path
        Portable ten-host inputs.
    areas : pandas.DataFrame
        Crop and tile hectares per parent.
    terms : pandas.DataFrame
        Control and surface response coefficients.
    """
    study = read_config(folder / "study_control.yaml")
    for code, label, surface, shallow, share, basis in component_inputs(areas, terms):
        case = "tp_" + label
        selected = [s for s in study["strategies"] if s["name"] == f"cps_{code}"]
        table = pd.read_csv(folder / "efficiency_control.csv")
        table["value"] = 0.
        target = (table.cps == code) & (table.pollutant == "TP")
        table.loc[target & (table.pathway == "surface"), "value"] = surface
        table.loc[target & (table.pathway == "shallow subsurface"), "value"] = shallow
        exposure = [dict(cps=code, pollutant="TP", pathway="surface", fraction=1.,
                         efficiency_basis="conditional_on_susceptible_mass")]
        for pid, field in areas.iterrows():
            fraction = min(1., field.tile_crop_ha / field.crop_ha) * share
            exposure.append(dict(cps=code, pollutant="TP", pathway="shallow subsurface", source_pid=pid,
                                 fraction=float(fraction), efficiency_basis="conditional_on_susceptible_mass"))
        write_response(folder, case, dict(study, strategies=selected), table, exposure=exposure)


def phosphorus(folder, areas, terms, inventories):
    """Reconcile signed annual TP endpoints with the supplied pathway components.

    Parameters
    ----------
    folder : pathlib.Path
        Portable crop-study inputs.
    areas : pandas.DataFrame
        Cropped area and likely tile overlap indexed by parcel ID.
    terms : pandas.DataFrame
        Verified pathway rates and efficiencies from the comparison studies.
    inventories : dict
        Ten-unit plans against which each sensitivity is checked.

    Returns
    -------
    pandas.DataFrame
        Outlet response, eligible supply and removal by pathway for each case.
    """
    rows = []
    rates = control_rates()
    crop, tile = areas.crop_ha.sum(), areas.tile_crop_ha.sum()
    for code, label, surface, shallow, share, basis in component_inputs(areas, terms):
        case = "tp_" + label
        (name, data), = retained_case(folder, case, folder.parent / "studies" / case).items()
        record, = data.records
        if data.inventories[record["realization_id"]] != inventories[str(code)]:
            raise ValueError("A TP sensitivity changed the control plan")
        impacts = record["diagnostics"]["tables"]["bmp_exposure"]
        top = [r for r in impacts if r["pathway"] == "surface"]
        sub = [r for r in impacts if r["pathway"] == "shallow subsurface"]
        supplied = fsum(r["design_kg_yr"] for r in top)
        exposed = fsum(r["exposed_kg_yr"] for r in sub)
        removed = fsum(r["removed_kg_yr"] for r in top)
        tile_removed = fsum(r["removed_kg_yr"] for r in sub)
        avoided = -record["values"]["TP_export"]["1"]["change"]
        _close([supplied, exposed, removed, tile_removed, avoided],
               [crop * rates.at["TP", "surface"], tile * rates.at["TP", "shallow subsurface"] * share,
                supplied * surface, exposed * shallow, removed + tile_removed], label)
        rows.append(dict(cps=str(code), contrast=label, surface_avoided_kg_yr=removed, tile_avoided_kg_yr=tile_removed,
                         basis=basis, avoided_tp_kg_yr=avoided, crop_ha=crop, tile_crop_ha=tile,
                         surface_tp_kg_yr=supplied, tile_exposed_tp_kg_yr=exposed, run=f"studies/{case}/runs/{name}"))
    result = pd.DataFrame(rows)
    reference = result.contrast == "shallow_control_on_tile"
    result["tile_proxy_tp_kg_yr"] = result.loc[reference, "tile_exposed_tp_kg_yr"].item()
    return result


def _sources(folder, inventories, study):
    """Select and renumber already booked placements on the same cropped host.

    Parameters
    ----------
    folder : pathlib.Path
        Portable study inputs.
    inventories : dict
        Ten-host inventories generated by the three framework strategies.
    study : dict
        Control study defining the physical catalogue and prices.

    Returns
    -------
    list of dict
        Strategies pointing at the five saved inventories.
    """
    defaults = study["strategy_defaults"]
    first = {code: plan["placements"][0] for code, plan in inventories.items()}
    if len({p["pid"] for p in first.values()}) != 1:
        raise ValueError("Stack comparison requires the same first crop unit")
    files = {"domain": "domain.gpkg", "parcel": "parcels.gpkg", "cost": defaults["cost_table"]}
    sources = {f"{key}_source": dict(path=f"../{name}", sha256=source_file_sha256(folder / name))
               for key, name in files.items()}
    software = scientific_software_manifest()
    entries = []
    for order in (("340", "590"), ("590", "340"), ("329",), ("340",), ("590",)):
        name = "cps_" + "_".join(order)
        root = folder / name
        root.mkdir()
        placements = [dict(first[code], placement_id=i) for i, code in enumerate(order, 1)]
        plan = dict(inventories[order[0]], placements=placements, bmp_count=len(order))
        plan["total_cost_usd"] = inventory_cost_usd(plan)
        codes = list(map(int, order))
        catalogue = dict(defaults, practices=[dict(cps=c, weight=1) for c in codes],
                         max_placements=len(order), cost_table=f"../{files['cost']}",
                         parcel_source=dict(path="../parcels.gpkg", domain_path="../domain.gpkg",
                                            downstream_table="parcel_down", default_eligible_cps=codes))
        note = "# Source catalogue only. Replay the saved first-host placements in inventory_1.json.\n"
        staged = stage_inventory_ensemble(
            root, [plan], strategy_bytes=(note + yaml.safe_dump(catalogue)).encode(),
            resolved_strategy=resolve_strategy(catalogue, root), base_seed=defaults["base_seed"],
            seed_policy="east-fork-first-crop-host", requested=1, landscape_sha256=plan["landscape_sha256"],
            software=software, sources=sources, gis_tables=False)
        publish_inventory_ensemble(root, staged)
        entries.append(dict(name=name, inventory_source=name))
    return entries


def _conditions(entries):
    """Group first-host treatments by the coefficients they require.

    Parameters
    ----------
    entries : list of dict
        Single practices and both stack orders.

    Yields
    ------
    tuple
        Case name, practices at reduced performance, retained fraction and alternatives.
    """
    yield "stacks", (), 1., entries
    orders = [row for row in entries if row["name"].count("_") == 2]
    for retained in sorted({r for p, r in _failure_cases() if p > 0}):
        prefix = f"stacks_r{round(100 * retained):02d}"
        yield prefix + "_all", (329, 340, 590), retained, entries
        for code in (340, 590):
            yield f"{prefix}_{code}", (code,), retained, orders


def prepare_stacks(folder):
    """Use the packaged generator to book the first host before annual evaluation.

    Parameters
    ----------
    folder : pathlib.Path
        Prepared ten-host study directory.
    """
    from basin_bmp_sim.bmp_generation.strategy import BMPStrategy

    study = read_config(folder / "study_control.yaml")
    inventories = {}
    for row in study["strategies"]:
        physical = dict(study["strategy_defaults"], **row)
        code = physical.pop("name").removeprefix("cps_")
        strategy = BMPStrategy(resolve_strategy(physical, folder))
        inventories[code] = strategy.generate(1, strategy.worker_seed(1))
    entries = _sources(folder, inventories, study)
    del study["strategy_defaults"]
    original = pd.read_csv(folder / "efficiency_control.csv")
    for case, failed, retained, selected in _conditions(entries):
        # The performance event is fixed in the input. The annual model evaluates
        # residual treatment in the specified order without a second random failure.
        table = original.copy()
        table.loc[table.cps.isin(failed), "value"] *= retained
        write_response(folder, case, dict(study, strategies=selected), table)


def replay_stacks(folder, inventories):
    """Read signed increments and pathway effects from fixed annual runs.

    Parameters
    ----------
    folder : pathlib.Path
        Portable inputs for the three response studies.
    inventories : dict
        Verified ten-host inventories keyed by practice code.

    Returns
    -------
    pandas.DataFrame
        Native annual outcomes per treated hectare, one row per state and pollutant.
    """
    entries = read_config(folder / "study_stacks.yaml")["strategies"]
    rows, saved = [], {}
    for case, failed, retained, selected in _conditions(entries):
        streams = retained_case(folder, case, folder.parent / "studies" / case)
        if set(streams) != {s["name"] for s in selected}:
            raise ValueError("Missing or unexpected performance state")
        for name, data in streams.items():
            record, = data.records
            plan = data.inventories[record["realization_id"]]
            if plan != saved.setdefault(name, plan):
                raise ValueError("Physical placement changed between performance states")
            placements = plan["placements"]
            codes = [p["cps"] for p in placements]
            expected = [dict(inventories[code]["placements"][0], placement_id=i)
                        for i, code in enumerate(name.split("_")[1:], 1)]
            if placements != expected:
                raise ValueError("Stack differs from the booked first-host order")
            reduced = sorted(set(codes).intersection(failed))
            area = placements[0]["design"]["cost_quantity_ha"]
            sequence = record["diagnostics"]["sequence"]
            tables = record["diagnostics"]["tables"]
            if ([s["placement_id"] for s in sequence] != [p["placement_id"] for p in placements]
                    or any(p["failed"] for p in tables["bmps"])
                    or any(r["fraction"] != 1 for r in tables["bmp_exposure"])):
                raise ValueError("Unexpected first-host sequence, exposure or failure")
            for pol in POLLUTANTS:
                metric = pol + "_export"
                pair = record["values"][metric]["1"]
                first = pair["baseline"] - sequence[0]["scenario"][metric]["1"]
                second = sequence[0]["scenario"][metric]["1"] - sequence[-1]["scenario"][metric]["1"]
                path = [r for r in tables["bmp_exposure"] if r["pollutant"] == pol]
                shallow = fsum(r["removed_kg_yr"] for r in path if r["pathway"] == "shallow subsurface")
                mass = fsum(r["design_kg_yr"] for r in path if r["placement_id"] == 1)
                residual = fsum(r["residual_kg_yr"] for r in path if r["placement_id"] == len(codes))
                _close([first + second, mass - residual], [-pair["change"]] * 2, f"{name} {pol}")
                rows.append(dict(cps_order=">".join(map(str, codes)), pollutant=pol,
                                 reduced_cps="+".join(map(str, reduced)) or "none", retained_fraction=retained,
                                 baseline_kg_ha_yr=mass / area, first_kg_ha_yr=first / area,
                                 second_kg_ha_yr=second / area, avoided_kg_ha_yr=-pair["change"] / area,
                                 residual_kg_ha_yr=residual / area, shallow_avoided_kg_ha_yr=shallow / area,
                                 run=f"studies/{case}/runs/{name}", treated_ha=area))
    return pd.DataFrame(rows)


def prepare_practices(output, *, payment_schedule=STATEWIDE):
    """Write the ten-host, component and sequence studies without annual runs.

    Parameters
    ----------
    output : pathlib.Path
        Fresh destination for inputs and later results.
    payment_schedule : str
        Historical statewide control or a county price sensitivity.

    Returns
    -------
    list of tuple
        Standard study files and fresh result directories.
    """
    output = Path(output).resolve()
    output.mkdir(parents=True)
    units, areas = crop_units()
    areas.to_csv(output / "fields.csv")
    pricing = resolve_pricing(payment_schedule)
    folder = output / "inputs"
    tables = build(folder, units, costs(pricing))
    (folder / "pricing.json").write_text(json.dumps(pricing, indent=2) + "\n", encoding="utf-8")
    terms = pd.concat([t.assign(response=case, cps=t.cps.astype(str)) for case, t in tables.items()])
    prepare_phosphorus(folder, areas, terms.rename(columns={"value": "efficiency"}))
    prepare_stacks(folder)
    return [(p, output / "studies" / p.stem.removeprefix("study_")) for p in sorted(folder.glob("study_*.yaml"))]


def collect_practices(output):
    """Check the paired interventions before weighting fixed performance states.

    Parameters
    ----------
    output : pathlib.Path
        Prepared directory with all 21 completed studies.
    """
    folder = output / "inputs"
    areas = pd.read_csv(output / "fields.csv", dtype={"pid": str}, float_precision="round_trip").set_index("pid")
    raw = (folder / "pricing.json").read_bytes()
    pricing = json.loads(raw)
    if pricing != resolve_pricing(pricing["payment_schedule"]):
        raise ValueError("Changed public price schedule")
    prices = costs(pricing)
    pairs, terms, inventories, prefixes = crop_results(folder, practice_responses(), areas)
    totals = reprice(prices, inventories)
    positive = pairs.avoided_kg_yr.where(pairs.avoided_kg_yr > 0)
    pairs["public_usd_per_kg"] = pairs.booked_public_usd / positive
    states = replay_stacks(folder, inventories)
    results = dict(rates=prices, plan_costs=totals, benefits=pairs, prefixes=prefixes, components=terms,
                   phosphorus=phosphorus(folder, areas, terms, inventories), nitrate=nitrate_contrasts(),
                   stack_states=states, stacks=stacks(states))
    if len(results["stacks"]) != 204 or len(results["phosphorus"]) != 8:
        raise ValueError("Incomplete crop comparison")
    for name, data in results.items():
        data.to_csv(output / f"{name}.csv", index=False, float_format="%.14g")
    (output / "pricing.json").write_bytes(raw)
    (output / "inventories.json").write_text(json.dumps(inventories, indent=2), encoding="utf-8")


def _replay(folder, case, evaluations, seeds):
    """Require diagnostic replays to recover the corresponding program results.

    Parameters
    ----------
    folder : pathlib.Path
        Completed pilot studies.
    case : str
        Scientific assumption under audit.
    evaluations : pandas.DataFrame
        Outcomes of the main studies.
    seeds : list of int
        Persistent maps in study order.

    Returns
    -------
    pandas.DataFrame
        One copy of each unique pre-treatment map.
    """
    reference = evaluations.loc[(evaluations.case == case) & (evaluations.rule == "uniform")
                                & (evaluations.limit == "matched") & (evaluations.cps == 340)]
    expected = reference.set_index(["inventory", "landscape_seed", "pollutant"], verify_integrity=True)
    results = load_retained_stream_results(folder / f"audit_{case}" / "runs/uniform_matched_340")
    draws = scientific_draws(results, seeds, 0)
    maps, observed = {}, set()
    for record in results.records:
        seed = draws[record["parameter_set_id"]]["landscape_seed"]
        fields = _background(record["diagnostics"]["tables"], seed, maps)
        for pol, total in fields.mass_kg_yr.groupby(level="pollutant").sum().items():
            key = (record["realization_id"], seed, pol)
            if key in observed or key not in expected.index:
                raise ValueError(f"Unpaired {case} replay")
            observed.add(key)
            original = expected.loc[key]
            pair = record["values"][pol + "_export"]["1"]
            if (original.inventory_sha256 != record["inventory_sha256"]
                    or original.public_usd != record["total_cost_usd"]
                    or original.evaluation_seed != record["evaluation_seed"]):
                raise ValueError(f"Changed plan, price or evaluation seed in {case} replay")
            _close([total, pair["baseline"], pair["scenario"]],
                   [original.baseline_kg_yr, original.baseline_kg_yr, original.scenario_kg_yr], case)
    if observed != set(expected.index):
        raise ValueError(f"Incomplete {case} replay")
    return pd.concat([maps[str(s)].assign(landscape_seed=str(s)) for s in seeds]).reset_index()


def _check_map(case, fields, independent, area):
    """Verify the field mass budget before examining practice effects.

    Parameters
    ----------
    case : str
        Sensitivity identifier.
    fields, independent : pandas.DataFrame
        New and reference background pathway ledgers.
    area : pandas.Series
        Field hectares indexed by string parcel ID.
    """
    keys = ["landscape_seed", "pid", "pollutant"]
    paths = fields.set_index(keys + ["pathway"], verify_integrity=True).sort_index()
    original = independent.set_index(keys + ["pathway"], verify_integrity=True).sort_index()
    if (not paths.index.equals(original.index) or fields.mass_kg_yr.lt(0).any()
            or not np.isfinite(fields.mass_kg_yr).all()):
        raise ValueError(f"Invalid {case} field map")
    _close(fields.mass_kg_yr, fields.load_rate_kg_ha_yr * fields.pid.map(area), "rate times area")
    by_field = fields.groupby(keys).mass_kg_yr
    mass = by_field.sum()
    total = by_field.transform("sum")
    positive = total > 0
    if not fields.loc[~positive, "mass_fraction"].isna().all():
        raise ValueError("Undefined pathway shares expected for zero load")
    _close(fields.loc[positive, "mass_fraction"], fields.mass_kg_yr[positive] / total[positive],
           "pathway fractions")
    if case == "paths_uniform":
        rates = control_rates().sum(axis=1)
        _close(fields.groupby(keys).load_rate_kg_ha_yr.sum(), mass.index.get_level_values("pollutant").map(rates),
               "uniform field totals")
    elif case in PATHWAYS:
        _close(mass, independent.groupby(keys).mass_kg_yr.sum(), "unchanged field totals")
    else:
        # A regional or neighborhood draw can change mass, but not its split.
        rates = control_rates()
        nominal = rates.div(rates.sum(axis=1), axis=0).stack()
        observed = paths.mass_fraction.dropna()
        _close(observed, nominal.reindex(observed.index.droplevel([0, 1])), "fixed split under spatial sharing")
        if case == "regional":
            totals = fields.groupby(keys).load_rate_kg_ha_yr.sum()
            _close(totals, totals.groupby(level=[0, 2]).transform("first"), "regional rates")
    sediment = fields.loc[(fields.pollutant == "TSS") & (fields.pathway != "surface")]
    _close(sediment.mass_kg_yr, 0., "surface-only TSS")


def _threshold(evaluations, enrolled):
    """Check the nominal one-third break-even against the actual paired exports.

    Parameters
    ----------
    evaluations, enrolled : pandas.DataFrame
        Program reductions and native background masses on enrolled fields.

    Returns
    -------
    pandas.DataFrame
        Matched cover crop minus nutrient management TN by plan and map.
    """
    keys = ["case", "rule", "inventory", "landscape_id", "landscape_seed"]
    select = (evaluations.case.isin(enrolled.case.unique()) & evaluations.limit.eq("matched")
              & evaluations.pollutant.eq("TN") & evaluations.cps.isin([340, 590]))
    values = evaluations[select].pivot(index=keys, columns="cps", values="avoided_kg_yr")
    selected = enrolled[(enrolled.limit == "matched") & (enrolled.pollutant == "TN")]
    result = selected.loc[selected.cps == 340, keys + ["enrolled_kg_yr", "deep_kg_yr"]].set_index(keys)
    if not result.index.is_unique or set(values.index) != set(result.index):
        raise ValueError("Incomplete matched TN comparison")
    result["difference_kg_yr"] = values[340] - values[590]
    total = result.enrolled_kg_yr
    result["deep_fraction"] = result.deep_kg_yr / total.where(total > 0)
    # Independent identity for the nominal coefficients on identical land.
    # Only the annual model's retained changes determine the winner.
    _close(result.difference_kg_yr, .05 * total - .15 * result.deep_kg_yr, "matched TN contrast")
    delta = result.difference_kg_yr
    result["winner"] = np.select([total == 0, delta > 1e-9, delta < -1e-9],
                                 ["no_mass", "340", "590"], default="tie")
    return result.reset_index()


def check_thresholds(rows, inventories, seeds):
    """Require a complete nitrogen comparison and keep zero-load plans out of wins.

    Parameters
    ----------
    rows : pandas.DataFrame
        Matched nominal nitrogen differences for each offer rule and map.
    inventories, seeds : sequence of int
        Expected inventory numbers and persistent map seeds.
    """
    keys = ["case", "rule", "inventory", "landscape_seed"]
    expected = set(product(("loads", *PATHWAYS), RULES, inventories, map(str, seeds)))
    reported = rows.loc[rows.case.isin(("loads", *PATHWAYS))]
    zero = reported.deep_fraction.isna()
    if (not expected or len(reported) != len(expected)
            or set(reported[keys].itertuples(index=False, name=None)) != expected
            or not np.isfinite(reported.difference_kg_yr).all()
            or not reported.deep_fraction.dropna().between(0, 1).all()
            or reported.loc[zero, "difference_kg_yr"].abs().gt(1e-9).any()
            or not zero.equals(reported.winner.eq("no_mass"))):
        raise ValueError("Incomplete or invalid nitrogen threshold comparison")


def summarize_sensitivities(folder, evaluations, details, independent, enrolled, seeds):
    """Save audit records separately from the paired scientific evaluations.

    Parameters
    ----------
    folder : pathlib.Path
        Staged pilot with completed program and replay results.
    evaluations, details : pandas.DataFrame
        Annual evaluations and common physical plans.
    independent, enrolled : pandas.DataFrame
        Reference ledgers for independent field rates and fixed pathway shares.
    seeds : list of int
        Exact map identifiers in experiment order.
    """
    area = pd.read_csv(folder / "fields.csv", dtype={"pid": str}).set_index("pid").crop_ha
    maps, totals = [], [enrolled.assign(case="loads")]
    for case in SENSITIVITIES:
        fields = _replay(folder, case, evaluations, seeds)
        _check_map(case, fields, independent, area)
        maps.append(fields.assign(case=case))
        totals.append(enrolled_loads(fields, details).assign(case=case))
    ledgers = pd.concat(maps, ignore_index=True)
    loads = pd.concat(totals, ignore_index=True)
    comparisons = _threshold(evaluations, loads)
    check_thresholds(comparisons, details.inventory.unique(), seeds)
    comparisons.to_csv(folder / "tn_threshold.csv", index=False)
    ledgers.to_csv(folder / "sensitivity_pathways.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    loads.to_csv(folder / "sensitivity_enrolled.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})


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


def _comparisons():
    """Vary one enrollment, practice or prior-use assumption at a time.

    Yields
    ------
    tuple
        Comparison name and keys for the left and right options.
    """
    for limit in LIMITS:
        for rule in RULES:
            for a, b in combinations(CODES, 2):
                yield "practice", (rule, limit, a), (rule, limit, b)
        for code in CODES:
            for a, b in combinations(RULES, 2):
                yield "enrollment", (b, limit, code), (a, limit, code)
    for rule in RULES:
        for code in (329, 340):
            yield "prior_use", (rule, "prior", code), (rule, "budget", code)


def _paired_responses(data):
    """Align by physical and scientific IDs before subtracting annual reductions.

    Parameters
    ----------
    data : pandas.DataFrame
        One record per practice, draw, pollutant and case.

    Yields
    ------
    dict
        Statistics of the left minus right reductions in a single study.
    """
    # Splitting a field's load cannot change its total. Spatial sharing
    # changes the draw itself, so each grouping needs its own baseline.
    source = data.case.where(data.case.isin(SHARING), "independent")
    uniform = data.case.isin(["fixed", "paths_uniform"])
    baseline = data.groupby([source.mask(uniform, "uniform"), data.landscape_id.mask(uniform, 0),
                             "pollutant"]).baseline_kg_yr
    if (baseline.max() - baseline.min()).gt(1e-7).any():
        raise ValueError("Unpaired Fivemile baseline loads within a landscape")
    for (case, pollutant), group in data.groupby(["case", "pollutant"]):
        by_draw = group.groupby(DRAW)
        if by_draw.evaluation_seed.nunique().ne(1).any():
            raise ValueError("Unpaired Fivemile evaluation seeds")
        grid = group.pivot(index=DRAW, columns=OPTION, values="avoided_kg_yr")
        if grid.isna().any().any():
            raise ValueError("Incomplete paired Fivemile experiment")
        target = TARGETS[pollutant]
        control = None
        if case in SENSITIVITIES:
            # Compare the exact same plans. Uniform rates have just one
            # control per plan, reused on each possible pathway map.
            control = "fixed" if case == "paths_uniform" else "loads"
            reference = data[(data.case == control) & (data.pollutant == pollutant)]
            keys = ["inventory"] if control == "fixed" else ["inventory", "landscape_seed"]
            ref = reference.pivot(index=keys, columns=OPTION, values="avoided_kg_yr")
            coordinates = group.drop_duplicates(DRAW).set_index(DRAW).reindex(grid.index).reset_index()
            aligned = ref.reindex(coordinates.set_index(keys).index).set_axis(grid.index)
            if aligned.isna().any().any() or not aligned.columns.equals(grid.columns):
                raise ValueError("Unpaired sensitivity reference")
        for kind, left, right in _comparisons():
            a, b = grid[left], grid[right]
            delta = a - b
            sensitivity = {}
            if control:
                nominal = aligned[left] - aligned[right]
                switch = ((delta > 1e-9) & (nominal < -1e-9)) | ((delta < -1e-9) & (nominal > 1e-9))
                sensitivity = dict(reference=control, strict_reversals=int(switch.sum()),
                                   mean_shift_kg_yr=(delta - nominal).mean())
            yield dict(case=case, pollutant=pollutant, comparison=kind, **sensitivity,
                       left="/".join(map(str, left)), right="/".join(map(str, right)),
                       **_describe(delta), win=(delta > 1e-9).mean(), tie=(delta.abs() <= 1e-9).mean(),
                       attainment_gap=(a >= target).mean() - (b >= target).mean())


def summarize_outcomes(folder, cases, strategies, details):
    """Export actual annual loads, signed reductions and framework variance shares.

    Parameters
    ----------
    folder : pathlib.Path
        Pilot directory containing one completed standard study per case.
    cases : sequence of str
        Names of the completed studies.
    strategies : list of dict
        Strategy entries shared by the main studies.
    details : pandas.DataFrame
        Booked enrollment decisions indexed by strategy and inventory ID.

    Returns
    -------
    pandas.DataFrame
        All main study evaluations for pairing with the sensitivity studies.
    """
    data, variance, crossed = read_cases(folder, cases, strategies, details)
    keys = ["case", "pollutant", *OPTION]
    summary = []
    for labels, group in data.groupby(keys):
        pol = labels[1]
        values = group.avoided_kg_yr
        summary.append(dict(zip(keys, labels), **_describe(values), inventories=group.inventory.nunique(),
                            landscapes=group.landscape_id.nunique(), responses=group.response_id.nunique(),
                            parameter_sets=group.parameter_set_id.nunique(), replicates=group.replicate_id.nunique(),
                            crop_ha=group.crop_ha.mean(), public_usd=group.public_usd.mean(),
                            attainment=(values >= TARGETS[pol]).mean(), increase=(values < 0).mean()))
    summary = pd.DataFrame(summary)
    check_pilot_summary(summary, cases)
    pd.DataFrame(_paired_responses(data)).to_csv(folder / "paired.csv", index=False)
    summary.to_csv(folder / "summary.csv", index=False)
    variance.to_csv(folder / "variance.csv", index=False)
    crossed.to_csv(folder / "crossed_variance.csv", index=False)
    data.to_csv(folder / "evaluations.csv", index=False)
    return data
