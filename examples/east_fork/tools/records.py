"""Read verified study records and reconcile mass, physical identities and draws."""

from __future__ import annotations

import csv
import json
import logging
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from itertools import product
from math import fsum, isclose, isfinite, prod
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from shapely import union_all

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.delivery import _load_delivery_ratios
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.config.annual.settings import resolve_config_paths
from basin_bmp_sim.config.annual.spatial import _load_domain, _load_parcels
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study

ROOT = Path(__file__).resolve().parents[1]

PLET = ROOT / "plet_rusle/deterministic"

POLLUTANTS = ("TN", "TP", "TSS")

# These scenarios have no fitted probability weights. Both beta draws keep
# their control means. Only their concentration and the rate source change.
PATHWAYS = {"paths_uniform": 8, "paths_narrow": 80, "paths_wide": 8}

SHARING = {"neighborhood": .7, "regional": 1.}

SENSITIVITIES = (*PATHWAYS, *SHARING)

SUSCEPTIBILITY = {
    "half": .5,
    "susceptible": dict(zero_probability=.2, mean_when_positive=.625, concentration=12),
}

CASES = ("stochastic", "combined", "clustered", "susceptible")

CODES = (329, 340, 590)

RULES = ("uniform", "area", "drainage")

LIMITS = ("matched", "budget")

PROGRAMS = tuple((rule, limit, code) for rule in RULES for code in CODES
                 for limit in (*LIMITS, "prior") if limit != "prior" or code in (329, 340))

# Sensitivity thresholds for simulation precision. No local regulatory interpretation.
TARGETS = {"TN": 2000., "TP": 100., "TSS": 40000.}

# Results directory, example directory and expected grid per strategy.
STUDIES = {
    "full": ("statistical/stochastic", (100, 5, 2), ("mixed_100", "mixed_300", "cover_300")),
    "statistical_deterministic": ("statistical/deterministic", (3, 1, 1),
                                  ("up_to_10_placements", "up_to_20_placements")),
    "plet_rusle_deterministic": ("plet_rusle/deterministic", (3, 1, 1), ("cover_20",)),
    "plet_rusle_stochastic": ("plet_rusle/stochastic", (3, 2, 2), ("cover_20",)),
}

DRAW = ["inventory", "parameter_set_id", "replicate_id"]

OPTION = ["rule", "limit", "cps"]

CROSSED_COLUMNS = ["case", *OPTION, "pollutant", "levels", "response_sets", "component",
                   "variance", "fraction", "rms_within_factor_inventory_sd"]

BALANCE = ROOT / "science/balance"

LOGGER = logging.getLogger(__name__)

SEED = 1234

CELL = ["block", "inventory", "landscape_id", "response_id", "replicate_id"]

PLAN = ["block", *OPTION, "inventory"]

PAIRED_DRAW = [*CELL, *OPTION, "case", "pollutant"]

SEEDS = ["landscape_seed", "response_seed", "evaluation_seed"]


def _close(actual, expected, label):
    """Reject nonfinite results and discrepancies above numerical tolerance.

    Parameters
    ----------
    actual : array_like
        Reported quantity.
    expected : array_like
        Independent reconstruction in the same units.
    label : str
        Diagnostic description.
    """
    if (not np.isfinite(actual).all() or not np.isfinite(expected).all()
            or not np.allclose(actual, expected, rtol=1e-10, atol=1e-7)):
        raise ValueError(f"Source budget mismatch for {label}")


def verify_case(source, directory):
    """Bind a result to the current study, strategies and scientific inputs.

    Parameters
    ----------
    source : pathlib.Path
        Expected study file in its original run location.
    directory : pathlib.Path
        Completed study with detailed records.
    """
    actual, _ = load_completed_study(directory)
    _, _, expected, _, _ = prepare_study(source.resolve(strict=True), directory.resolve())
    if actual != expected:
        raise ValueError(f"Study identity or inputs changed for {source}")


def footprint(inventory):
    """Count a full-field host once in the spatial union and once per placement otherwise.

    Parameters
    ----------
    inventory : dict
        Physical inventory from one of the field-only examples.

    Returns
    -------
    dict
        Host identifiers, count and both area totals in hectares.
    """
    areas = {}
    placements = inventory["placements"]
    for placement in placements:
        pid = placement["pid"]
        design = placement["design"]
        area = design["cost_quantity_ha"]
        if (design["family"] != "infield" or not isfinite(area) or area <= 0
                or design["treated"] != [{"pid": pid, "fraction": 1.0}]
                or areas.setdefault(pid, area) != area):
            raise ValueError("Expected consistent whole-field treatment on the host parcel")
    return dict(host_ids="|".join(areas), placements=len(placements),
                unique_area_ha=fsum(areas.values()),
                placement_area_ha=fsum(p["design"]["cost_quantity_ha"] for p in placements))


def extract(directory, study):
    """Check the archived study decisions and flatten one detailed strategy.

    Parameters
    ----------
    directory : pathlib.Path
        A completed strategy directory.
    study : str
        Example study key in STUDIES.

    Returns
    -------
    list of dict
        One scalar row per evaluation, preserving the original accounting.
    """
    results = load_retained_stream_results(directory)
    model, case = STUDIES[study][0].split("/")
    decisions = results.summary["decisions"]
    target, budget = (42000, 600000) if study == "full" else (100, 20000)
    definition = dict(name="nitrogen_reduction", metric="TN_export", location="1",
                      quantity="change", operator="<=", threshold=-target)
    if (results.configuration["targets"] != [definition] or decisions["budget_usd"] != budget
            or not results.inventories):
        raise ValueError("Expected the East Fork targets, budgets and detailed retention")
    rows = []
    footprints = {i: footprint(inv) for i, inv in results.inventories.items()}
    hits = affordable = joint = 0
    for record in results.records:
        i = record["realization_id"]
        inventory = results.inventories[i]
        # Preserve historical sub-cent totals even when the post hoc reader books cents.
        cost = inventory["total_cost_usd"]
        row = dict(model=model, case=case, strategy=directory.name, inventory_id=i,
                   parameter_set_id=record["parameter_set_id"], replicate_id=record["replicate_id"],
                   seed=record["evaluation_seed"], inventory_sha256=record["inventory_sha256"],
                   **footprints[i], cost_usd=cost, inventory_seed=record["inventory_seed"],
                   manifest_sha256=results.manifest_sha256)
        for pol in POLLUTANTS:
            metric = pol + "_export"
            value = record["values"][metric]["1"]
            row[pol + "_baseline"] = value["baseline"]
            row[pol + "_scenario"] = value["scenario"]
            effects = fsum(x["changes"][metric]["1"] for x in record["bmp_impacts"])
            if not isclose(effects, value["scenario"] - value["baseline"], abs_tol=1e-6, rel_tol=1e-10):
                raise ValueError("Ordered BMP impacts do not reconcile with delivered export")
        success = row["TN_baseline"] - row["TN_scenario"] >= target
        hits += success
        affordable += cost <= budget
        joint += success and cost <= budget
        rows.append(row)
    for key, total in (("all_targets", hits), ("within_budget", affordable),
                       ("joint_budget_all_targets", joint)):
        event = decisions[key]
        if event["n"] != len(rows) or event["attained"] != total or event["unknown"]:
            raise ValueError(f"Decision count disagrees with the retained grid for {key}")
    return rows


def scientific_draws(results, seeds, responses):
    """Read exact map and response identities, including the fixed single-map case.

    Parameters
    ----------
    results : RetainedStreamResults
        Verified output of one strategy.
    seeds : list of int
        Ordered landscape seeds. Empty for the uniform fixed reference.
    responses : int
        Number of shared response profiles per map, zero for nominal effects.

    Returns
    -------
    dict
        Scientific coordinates keyed by the one-based framework parameter set ID.
    """
    sampled = results.manifest["sampled_parameters"]
    parameters = results.configuration.get("parameters", {})
    draws, profiles = {}, {}
    for level, seed in enumerate(seeds or [None]):
        for j in range(responses or 1):
            key = len(draws) + 1
            row = {**parameters, **sampled[str(key)]}
            profile = (row.get("response_seed"), row.get("bmp_fail_rate"))
            if (row.get("landscape_seed") != seed or profile != profiles.setdefault(j, profile)
                    or any((v is not None) != bool(responses) for v in profile)):
                raise ValueError("Unexpected Fivemile landscape or response pairing")
            # Nullable integer columns would round some uint64s in a float64 frame.
            draws[key] = dict(landscape_id=level + 1 if seeds else 0, response_id=j + 1 if responses else 0,
                              landscape_seed=str(seed) if seeds else "",
                              response_seed=str(profile[0]) if responses else "", bmp_fail_rate=profile[1] or 0.)
    if len(draws) != len(sampled):
        raise ValueError("Unexpected number of Fivemile scientific draws")
    return draws


def _describe(values):
    """Describe the observed ensemble, without assuming independent cells.

    Parameters
    ----------
    values : pandas.Series
        Annual reductions or paired differences, in kg/yr.

    Returns
    -------
    dict
        Count, arithmetic mean and empirical percentiles.
    """
    p05, p50, p95 = np.percentile(values, [5, 50, 95])
    return dict(n=len(values), mean=values.mean(), p05=p05, p50=p50, p95=p95)


def enrolled_loads(fields, details):
    """Sum untreated diagnostic mass on the whole units booked by each plan.

    Parameters
    ----------
    fields : pandas.DataFrame
        Packaged model diagnostics, one record per map, unit, pollutant and pathway.
    details : pandas.DataFrame
        Paired program inventories with their ordered field lists.

    Returns
    -------
    pandas.DataFrame
        Mass on enrolled units before any susceptibility, failure or removal.
        The same table applies to the load-only and stochastic studies.
    """
    keys = [*OPTION, "inventory"]
    # Sum in canonical field order so identical sets give identical mass even
    # when their offer sequences differ. The physical plans retain their order.
    details = details.reset_index(drop=True)
    joined = details[keys].assign(pid=details.ordered_pids.str.split().map(sorted)).explode("pid")
    if joined.duplicated(keys + ["pid"]).any():
        raise ValueError("Duplicate unit in a Fivemile plan")
    rows = []
    for level, (seed, group) in enumerate(fields.groupby("landscape_seed", sort=False), 1):
        by_field = group.pivot(index="pid", columns=["pollutant", "pathway"], values="mass_kg_yr")
        if by_field.isna().any().any() or not joined.pid.dropna().isin(by_field.index).all():
            raise ValueError("Incomplete Fivemile map for the enrolled units")
        # An empty plan has a single missing ID after explode and no source mass.
        selected = by_field.reindex(joined.pid, fill_value=0.).set_axis(joined.index)
        for pol in TARGETS:
            mass = selected[pol].groupby(level=0).sum()
            rows.append(details[keys].assign(
                landscape_id=level, landscape_seed=seed, pollutant=pol,
                surface_kg_yr=mass["surface"], shallow_kg_yr=mass["shallow subsurface"],
                deep_kg_yr=mass["deep subsurface"], enrolled_kg_yr=mass.sum(axis=1)))
    return pd.concat(rows, ignore_index=True)


def read_cases(folder, cases, strategies, details, *, response_cases=("stochastic",), pilot=None):
    """Check the retained studies and read signed changes and framework variance components.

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
    response_cases : sequence of str
        Studies that cross maps with response profiles and implementation draws.
    pilot : pathlib.Path, optional
        Completed pilot providing the historical stochastic reference.

    Returns
    -------
    tuple
        Annual evaluations and the ordinary and crossed variance tables.
    """
    design = json.loads((folder / "design.json").read_text(encoding="utf-8"))
    plans = details.set_index(OPTION + ["inventory"], verify_integrity=True)
    records, variance, crossed = [], [], []
    identities = {}
    for case in cases:
        parameters = None
        root = pilot if pilot is not None and case == "stochastic" else folder
        study, manifest = load_completed_study(root / case)
        if not {row["name"] for row in strategies} <= {row["name"] for row in study["strategies"]}:
            raise ValueError("Unexpected Fivemile study strategies")
        for strategy in strategies:
            name = strategy["name"]
            rule, limit, code = name.split("_")
            code = int(code)
            results = load_retained_stream_results(root / case / "runs" / name)
            if results.manifest_sha256 != manifest["runs"].get(f"runs/{name}/run_manifest.json"):
                raise ValueError("Fivemile run differs from the completed study")
            draws = scientific_draws(results, [] if case == "fixed" else design["landscape_seeds"],
                                     design["design"]["parameters"] if case in response_cases else 0)
            if parameters is None:
                parameters = draws
            elif draws != parameters:
                raise ValueError("Shared scientific parameters differ across Fivemile strategies")
            label = dict(case=case, rule=rule, limit=limit, cps=code)
            for i, inventory in results.inventories.items():
                booked = plans.loc[rule, limit, code, i]
                placements = inventory["placements"]
                area = fsum(p["design"]["cost_quantity_ha"] for p in placements)
                if ([p["pid"] for p in placements] != booked.ordered_pids.split()
                        or not isclose(area, booked.crop_ha, rel_tol=1e-10, abs_tol=1e-8)):
                    raise ValueError("Saved Fivemile units differ from the booked order or area")
            for record in results.records:
                i = record["realization_id"]
                digest = record["inventory_sha256"]
                if digest != identities.setdefault((name, i), digest):
                    raise ValueError("Physical inventory changed between Fivemile studies")
                plan = plans.loc[rule, limit, code, i]
                if record["total_cost_usd"] != plan.public_usd or record["bmp_count"] != plan["count"]:
                    raise ValueError("Retained Fivemile inventory differs from the priced plan")
                for pol in TARGETS:
                    pair = record["values"][pol + "_export"]["1"]
                    records.append(dict(**label, **draws[record["parameter_set_id"]],
                                        pollutant=pol, inventory=i, inventory_sha256=digest,
                                        run_manifest_sha256=results.manifest_sha256,
                                        parameter_set_id=record["parameter_set_id"],
                                        replicate_id=record["replicate_id"], evaluation_seed=record["evaluation_seed"],
                                        crop_ha=plan.crop_ha, public_usd=record["total_cost_usd"],
                                        baseline_kg_yr=pair["baseline"], scenario_kg_yr=pair["scenario"],
                                        avoided_kg_yr=-pair["change"]))
            for pol in TARGETS:
                # Variance is unchanged when converting change to avoided mass.
                change = results.summary["metrics"][pol + "_export"]["1"]["change"]
                parts = change["variance"]
                for key, value in parts["components"].items():
                    variance.append(dict(**label, pollutant=pol, component=key, variance=value,
                                         fraction=parts["fractions"][key]))
                if case != "fixed" and len(design["landscape_seeds"]) > 1:
                    split = change["crossed_factor_variance"]
                    for key, value in split["components"].items():
                        crossed.append(dict(**label, pollutant=pol, component=key, variance=value,
                                            levels=split["levels"], response_sets=split["response_sets"],
                                            fraction=split["fractions"][key],
                                            rms_within_factor_inventory_sd=split["rms_within_factor_inventory_sd"]))
    return pd.DataFrame(records), pd.DataFrame(variance), pd.DataFrame(crossed, columns=CROSSED_COLUMNS)


def check_pilot_summary(summary, cases):
    """Check signed results and crossed sample sizes for all 24 programs.

    Parameters
    ----------
    summary : pandas.DataFrame
        One row per scientific case, pollutant and physical program.
    cases : sequence of str
        Expected experiment names.
    """
    keys = ["case", "pollutant", *OPTION]
    grid = {(case, pol, *program) for case, pol, program in product(cases, TARGETS, PROGRAMS)}
    if len(summary) != len(grid) or set(summary[keys].itertuples(index=False, name=None)) != grid:
        raise ValueError("Missing, duplicate or unknown Fivemile alternative")
    dimensions = ["inventories", "landscapes", "responses", "replicates"]
    if (not np.isfinite(summary[["mean", "p05", "p50", "p95", "crop_ha", "public_usd", *dimensions]]).all().all()
            or not (summary.p05.le(summary.p50) & summary.p50.le(summary.p95)).all()):
        raise ValueError("Invalid Fivemile result or unordered percentiles")
    if ((summary[dimensions] < 1).any().any() or not summary[dimensions].prod(axis=1).eq(summary.n).all()
            or not (summary.landscapes * summary.responses).eq(summary.parameter_sets).all()
            or summary.inventories.nunique() != 1 or summary[summary.case != "fixed"].landscapes.nunique() > 1
            or summary.groupby("case")[dimensions].nunique().gt(1).any().any()):
        raise ValueError("Inconsistent Fivemile evaluation counts")


def huc_delivery():
    """Calculate the large-watershed PLET ratio for each workbook drainage area.

    Returns
    -------
    dict
        Workbook HUC identifiers mapped to areas and ratios.
    """
    book = ROOT / "plet_rusle/reference/EastFork_plet_inputs.xlsx"
    table = pd.read_excel(book, sheet_name="1. Watershed Land Use", engine="calamine")
    ratios = {}
    for record in table.itertuples():
        huc = str(record.WATERSHED).split()[0]
        acres = float(record.TOTAL)
        if len(huc) != 12 or not huc.isdigit() or huc in ratios or not acres > 200:
            raise ValueError("Expected distinct workbook HUC12s with more than 200 acres")
        # EPA PLET User's Guide (2024), Appendix C, Eq. 23. The branch
        # uses acres, while the area in the power law is square miles.
        mi2 = acres / 640.
        ratio = .417662 * mi2 ** (-.134958) - .127097
        if not 0 < ratio < 1:
            raise ValueError(f"Unsupported delivery ratio for {huc}")
        ratios[huc] = dict(huc_id=huc, workbook_acres=acres, drainage_mi2=mi2,
                           delivery_ratio=ratio)
    if len(ratios) != 18:
        raise ValueError("Expected the 18 East Fork workbook drainage areas")
    return ratios


def sensitivity_copy(source, destination, ratios):
    """Apply each drainage ratio only to sheet and rill erosion in a scratch copy.

    Parameters
    ----------
    source : pathlib.Path
        Unmodified PLET parcel GeoPackage with unit delivery.
    destination : pathlib.Path
        New temporary parcel GeoPackage.
    ratios : dict
        HUC-scale sensitivity records from the workbook.

    Returns
    -------
    dict
        Parcel IDs mapped to the expected internal delivery ratio.
    """
    values = _erosion_ratios(source, ratios)
    if destination.exists():
        raise FileExistsError(destination)
    shutil.copyfile(source, destination)
    with closing(sqlite3.connect(destination)) as db, db:
        db.executemany("INSERT INTO input_sediment_delivery_ratio (pid,value,units) "
                       "VALUES (?,?,'fraction')", values.items())
    return values


def _erosion_ratios(source, ratios):
    """Assign workbook factors to nonurban parcels in the original PLET control.

    Parameters
    ----------
    source : pathlib.Path
        Unmodified parcel GeoPackage.
    ratios : dict
        Drainage areas and erosion factors by HUC.

    Returns
    -------
    dict
        Target internal delivery by parcel.
    """
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT h.pid,h.huc_id,l.value FROM parcel_huc AS h "
            "JOIN input_land_cover AS l ON h.pid=l.pid"
        ).fetchall()
        if (len(rows) != 2563 or len({r[0] for r in rows}) != len(rows)
                or {r[1] for r in rows} != ratios.keys()):
            raise ValueError("East Fork parcel assignments and workbook HUCs differ")
        control = db.execute("SELECT pid,value FROM input_sediment_delivery_ratio").fetchall()
        if control != [(None, 1.)]:
            raise ValueError("Expected one unit-delivery fallback in the example")
        return {str(pid): ratios[huc]["delivery_ratio"] for pid, huc, cover in rows
                if cover != "urban"}


def _check_balance(actual, expected, label):
    """Check annual mass closure with a small allowance for summation order.

    Parameters
    ----------
    actual : float
        Reported mass in kg/yr.
    expected : float
        Independently summed or calculated mass in kg/yr.
    label : str
        Balance being checked.
    """
    if not isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-7):
        raise ValueError(f"{label} differs, got {actual} and expected {expected}")


def _sediment(parameters, areas, operations, expected_sdr):
    """Reconstruct source masses after removing occupied feedlot area.

    Parameters
    ----------
    parameters : list of dict
        Realized PLET diagnostic rows for the original parcel states.
    areas : dict
        Clipped host hectares by parcel ID.
    operations : list of dict
        Illustrative animal operations with physical footprints.
    expected_sdr : dict
        Parcel-specific HUC ratio overrides. Omitted entries use unit delivery.

    Returns
    -------
    dict
        Pairs of gross and delivered background masses in kg/yr by pollutant.
        TN and TP values here are exclusively sediment-bound.
    """
    field = areas.copy()
    for op in operations:
        field[str(op["pid"])] -= float(op["feedlot_area_ha"])
    masses = defaultdict(list)
    for row in parameters:
        pid = row["pid"]
        _check_balance(row.get("initial_sdr", 1.), expected_sdr.get(pid, 1.), f"internal delivery on {pid}")
        if row.get("initial_r") is None:
            _check_balance(row["initial_sediment_load_rate_kg_ha_yr"], 0., "non-RUSLE sediment")
            continue
        # The recorded rate already includes delivery. Undo only that step
        # for the gross diagnostic, leaving the sampled erosion multiplier intact.
        delivered = row["initial_sediment_load_rate_kg_ha_yr"]
        _check_balance(row["initial_sediment_delivery_multiplier"], 1., f"delivery multiplier on {pid}")
        delivery = row["initial_sdr"] * row["initial_sediment_delivery_multiplier"]
        if delivery <= 0.:
            raise ValueError(f"Gross erosion cannot be recovered for {pid}")
        gross = delivered / delivery
        # Independent dimensional check only. No reconstructed rate feeds
        # either the delivered masses or the outlet response.
        factors = prod(row["initial_" + k] for k in ("r", "k", "ls", "c", "p"))
        _check_balance(gross, factors * 907.18474 / .40468564224 * row["initial_sediment_multiplier"],
               f"gross sediment on {pid}")
        for pol in ("TN", "TP", "TSS"):
            label = pol.lower()
            fraction = 1.
            if pol in ("TN", "TP"):
                soil_pct = row["initial_sediment_n_pct" if pol == "TN" else "initial_sediment_p_pct"]
                fraction = soil_pct * row["initial_enrichment_ratio"] / 100.
            scale = field[pid] * fraction * row["initial_load_multiplier_" + label]
            masses[pol].append((gross * scale, delivered * scale))
    return {pol: tuple(map(fsum, zip(*pairs))) for pol, pairs in masses.items()}


def reconcile_balance(values, tables, areas, operations, fractions, expected_sdr):
    """Verify baseline, removal and final outlet mass for the matched controls.

    Parameters
    ----------
    values : dict
        Paired model outputs at the example's single outlet.
    tables : dict
        Diagnostics from the same evaluation as the export metrics.
    areas : dict
        Clipped host hectares by string parcel ID.
    operations : list of dict
        Feedlot footprints for the PLET erosion calculation.
    fractions : dict or None
        Statistical pathway splits, or None for PLET.
    expected_sdr : dict
        Internal ratio overrides for the area sensitivity.

    Returns
    -------
    list of dict
        Baseline components, treatment and outlet exports by pollutant.
    """
    parameters = tables.get("load_parameters", [])
    sediment = _sediment(parameters, areas, operations, expected_sdr)
    parcels = tables["parcels"]
    if len(areas) != 2563 or {r["pid"] for r in parcels} != areas.keys():
        raise ValueError("Incomplete modeled parcel domain")
    rows = []
    for pol in ("TN", "TP", "TSS"):
        key = pol.lower()
        outlet = values[pol + "_export"]["1"]
        direct, manure = (fsum(r[f"baseline_{source}_surface_kg_yr"]
                               for r in tables["afo_load_components"] if r["pollutant"] == pol)
                          for source in ("direct_feedlot", "manure_field"))
        baseline, final = (fsum(areas[r["pid"]] * r[f"{stage}_load_rate_{pol}_kg_ha_yr"]
                                for r in parcels) for stage in ("baseline", "final"))
        removed = fsum(r[f"direct_bmp_removed_{pol}_kg_yr"] for r in tables["bmps"])
        _check_balance(outlet["baseline"], baseline, pol + " baseline")
        _check_balance(outlet["scenario"], final, pol + " final")
        _check_balance(baseline - final, removed, pol + " treatment")
        _check_balance(-outlet["change"], removed, pol + " reported change")
        background = baseline - direct - manure
        if parameters:
            surface, subsurface = (
                fsum(areas[r["pid"]] * r[f"initial_{path}_{key}_load_rate_kg_ha_yr"]
                     for r in parameters) for path in ("surface", "subsurface")
            )
            urban = fsum(areas[r["pid"]] * r[f"initial_surface_{key}_load_rate_kg_ha_yr"]
                         for r in parameters if r["initial_land_cover"] == "urban" and r.get("initial_r") is None)
            surface -= direct + manure
            gross, bound = sediment[pol]
            if pol == "TSS":
                _check_balance(urban + bound, surface, "urban plus eroded sediment")
        else:
            # Aggregate statistical background excludes separate surface AFO sources.
            split = fractions.get(pol, fractions)
            surface = background * split["surface"]
            subsurface = background * fsum(v for k, v in split.items() if k != "surface")
            gross = bound = urban = None
        _check_balance(surface + subsurface, background, pol + " background")
        rows.append(dict(pollutant=pol, background_surface_kg_yr=surface,
                         background_subsurface_kg_yr=subsurface, background_kg_yr=background,
                         direct_feedlot_kg_yr=direct, manure_field_kg_yr=manure,
                         gross_erosion_component_kg_yr=gross, delivered_erosion_component_kg_yr=bound,
                         urban_surface_kg_yr=urban, baseline_export_kg_yr=outlet["baseline"],
                         treatment_kg_yr=-outlet["change"], scenario_export_kg_yr=outlet["scenario"]))
    return rows


def _cover_study(case, folder, ratios):
    """Copy the scientific assets into a portable study and set its delivery input.

    Parameters
    ----------
    case : pathlib.Path
        New study folder beside the shared cover inventory.
    folder : pathlib.Path
        Distributed scientific formulation and assets.
    ratios : dict or None
        Optional HUC delivery adjustment for PLET/RUSLE.

    Returns
    -------
    pathlib.Path
        Study file in the fresh input directory.
    """
    case.mkdir()
    model = read_config(folder / "formulation.yaml")
    if ratios is not None and model["load_generation"]["mode"] != "plet_rusle":
        raise ValueError("The erosion sensitivity requires PLET/RUSLE")
    files = [model[key] for key in ("domain", "outlets", "parcels", "bmp_efficiency",
                                    "animal_operations", "huc_parameters") if key in model]
    files.append(model["manure_loading"]["excretion_factors"])
    for filename in files:
        if Path(filename).name != filename:
            raise ValueError("Balance studies require the distributed local scientific assets")
        if ratios is not None and filename == model["parcels"]:
            sensitivity_copy(folder / filename, case / filename, ratios)
        else:
            shutil.copyfile(folder / filename, case / filename)
    shutil.copyfile(folder / "formulation.yaml", case / "formulation.yaml")
    study = read_config(BALANCE / "study.yaml")
    study["strategies"] = [dict(name="cover_20", inventory_source="../cover")]
    evaluation = read_config(BALANCE / "evaluation.yaml")
    evaluation["input_files"]["model_config"] = "formulation.yaml"
    for path, config in (("study.yaml", study), ("evaluation.yaml", evaluation)):
        (case / path).write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return case / "study.yaml"


def _cover_balances(case, delivery, expected, inventory, folder):
    """Reconcile the retained diagnostics of one native study.

    Parameters
    ----------
    case : pathlib.Path
        Prepared case directory with its own study and scientific inputs.
    delivery : str
        Unit control or HUC scale sensitivity label.
    expected : dict
        Expected erosion delivery overrides by PID, empty for the control.
    inventory : dict
        Common inventory for checking the physical pairing.
    folder : pathlib.Path
        Original formulation directory supplying model and parameterization labels.

    Returns
    -------
    list of dict
        One mass balance per pollutant, including the retained outlet results.
    """
    out = case.parent.parent / case.name
    verify_case(case / "study.yaml", out)
    result = load_retained_stream_results(out / "runs/cover_20")
    record, = result.records
    if result.inventories != {1: inventory}:
        raise ValueError("Matched cover inventory changed")

    # Area, feedlot footprints and the delivery boundary are physical metadata.
    # The annual solver supplies all outlet exports and treatment changes.
    path = case / "formulation.yaml"
    cfg = resolve_config_paths(read_config(path), path)
    ratios = _load_delivery_ratios(cfg, LOGGER)
    if ratios is not None and not ratios[list(GPKG_DELIVERY_RATIO_TABLES)].eq(1.).all().all():
        raise ValueError("Comparison requires unit field-to-stream and stream-to-outlet factors")
    domain = _load_domain(cfg, LOGGER)
    parcels = _load_parcels(cfg, domain, LOGGER)
    domain_ha = union_all(domain.geometry).area / 10000
    union_ha = union_all(parcels.geometry).area / 10000
    areas = dict(zip(map(str, parcels.pid), map(float, parcels.area_ha)))
    if not isclose(fsum(areas.values()), union_ha, rel_tol=1e-9):
        raise ValueError("Overlapping parcel areas require separate coverage accounting")
    with closing(sqlite3.connect(Path(cfg["animal_operations"]).as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        operations = db.execute("SELECT pid,feedlot_area_ha FROM afo_operations").fetchall()
    rows = reconcile_balance(record["values"], record["diagnostics"]["tables"], areas, operations,
                     cfg.get("pollutant_load_rate_pathway_fractions"), expected)
    return [dict(formulation=folder.parent.name, parameterization=folder.name, delivery=delivery,
                 science_seed=result.configuration["evaluation_base_seed"], evaluation_seed=record["evaluation_seed"],
                 inventory_seed=inventory["seed"], inventory_sha256=record["inventory_sha256"],
                 parcel_count=len(areas), source_ha=union_ha, domain_ha=domain_ha,
                 domain_coverage_pct=100 * union_ha / domain_ha,
                 placements=inventory["bmp_count"], cost_usd=inventory["total_cost_usd"], **row)
            for row in rows]


def _write_csv(path, rows):
    """Export a verified balance or its HUC-scale assumptions.

    Parameters
    ----------
    path : pathlib.Path
        New CSV file.
    rows : list of dict
        Nonempty records with the same columns.
    """
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _cover_grid():
    """Limit the HUC erosion adjustment to the two PLET controls.

    Yields
    ------
    tuple
        Study key, original formulation directory and delivery label.
    """
    for mode in ("deterministic", "stochastic"):
        for model, delivery in (("statistical", "unit_control"), ("plet_rusle", "unit_control"),
                                ("plet_rusle", "huc_area")):
            yield f"{model}_{mode}_{delivery}", ROOT / model / mode, delivery


def prepare_balance(output):
    """Prepare six portable studies sharing the first generated cover inventory.

    Parameters
    ----------
    output : pathlib.Path
        Fresh directory to contain the study inputs.

    Returns
    -------
    list of tuple
        Input YAML and suggested destination for each annual study.
    """
    output.mkdir(parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    strategy = read_config(BALANCE / "study.yaml")["strategies"][0]["strategy"]
    source = inputs / "cover"
    generate_inventories(BALANCE / strategy, source)
    _, hashes, _ = inventory_source(source)
    inventory, _ = read_inventory(source, 1, hashes)
    if inventory["bmp_count"] != 20 or any(p["cps"] != 340 for p in inventory["placements"]):
        raise ValueError("Expected 20 cover crop placements")
    ratios = huc_delivery()
    _write_csv(output / "huc_delivery.csv", list(ratios.values()))
    return [(_cover_study(inputs / name, folder, ratios if delivery == "huc_area" else None), output / name)
            for name, folder, delivery in _cover_grid()]


def collect_balance(output):
    """Check the six retained cover runs and export their 18 pollutant balances.

    Parameters
    ----------
    output : pathlib.Path
        Common parent of the prepared inputs and completed studies.

    Returns
    -------
    list of dict
        Reconciled outlet masses and annual source components.
    """
    inputs = output / "inputs"
    source = inputs / "cover"
    _, hashes, _ = inventory_source(source)
    inventory, _ = read_inventory(source, 1, hashes)
    ratios = huc_delivery()
    rows = []
    for name, folder, delivery in _cover_grid():
        expected = _erosion_ratios(folder / "parcels.gpkg", ratios) if delivery == "huc_area" else {}
        rows.extend(_cover_balances((inputs / name).resolve(), delivery, expected, inventory, folder))
    _write_csv(output / "source_balance.csv", rows)
    return rows


def check_paired_outcomes(reference, data):
    """Verify matching annual inputs and identical outcomes for any unchanged treatments.

    Parameters
    ----------
    reference, data : pandas.DataFrame
        Original grid and a subset of newly evaluated strategies.
    """
    programs = pd.MultiIndex.from_frame(data[OPTION].drop_duplicates())
    expected = pd.MultiIndex.from_frame(reference[OPTION]).isin(programs)
    if expected.sum() != len(data):
        raise ValueError("Incomplete annual comparison for a rebuilt program")
    base = reference.set_index(PAIRED_DRAW, verify_integrity=True)
    other = data.set_index(PAIRED_DRAW, verify_integrity=True)
    base = base.reindex(other.index)
    coords = [*SEEDS, "bmp_fail_rate", "parameter_set_id"]
    if (not base[coords].equals(other[coords])
            or not np.allclose(base.baseline_kg_yr, other.baseline_kg_yr, rtol=0, atol=1e-7)):
        raise ValueError("Unpaired landscape, response, implementation draw or baseline")
    same = base.physical_sha256.eq(other.physical_sha256)
    outcomes = ["scenario_kg_yr", "avoided_kg_yr"]
    if not np.allclose(base.loc[same, outcomes], other.loc[same, outcomes], rtol=0, atol=1e-7):
        raise ValueError("Identical treatments changed annual outcomes across prices")
