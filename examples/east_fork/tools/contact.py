"""Design connected networks and compare ranked contact on the same load map."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from itertools import product
from math import fsum
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml
from shapely import union_all
from shapely.geometry import box

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.random_streams import scoped_rng
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.config.annual.spatial import _build_parcel_down_map
from basin_bmp_sim.config.parcel_geometry import read_parcel_layer
from basin_bmp_sim.domain.parcel_graph import (
    immediate_upstream_indices,
    iter_full_upstream_by_distance,
)
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from examples.east_fork.tools.delivery import STAT, _geometry, _stochastic_parcels
from examples.east_fork.tools.enrollment import Design
from examples.east_fork.tools.land import CRS, FIVEMILE, HA, check_area, pilot_land
from examples.east_fork.tools.records import ROOT, _close
from examples.east_fork.tools.responses import retained_case
from examples.east_fork.tools.structures import candidates, check_price, extend_price, prices, write_prices

# The last three cases have the same population mean, 0.8 * 0.625 = 0.5.
CONTACT = {
    "none": 0., "full": 1., "half": .5,
    "beta": dict(zero_probability=0., mean_when_positive=.5, concentration=12),
    "mixture": dict(zero_probability=.2, mean_when_positive=.625, concentration=12),
}

# A round number for tracing mass. No calibration to net field effectiveness.
CONDITIONAL_REMOVAL = .4

CASES = ("independent", "high_bypass", "low_bypass")

MASS = ("eligible_kg_yr", "design_kg_yr", "exposed_kg_yr", "bypassed_kg_yr", "removed_kg_yr", "residual_kg_yr")

DELIVERY = {"TN": .8, "TP": .8, "TSS": .6}

FIXED_CASES = ("none", "half", "full", "disconnected")

CONTACTS = {**{k: CONTACT[k] for k in ("none", "half", "full", "beta")},
            "disconnected": 1., "variable": CONTACT["mixture"]}


def _inputs(folder, land, seeds, *, scenario=2):
    """Save one deterministic inventory and vary only its surface TSS contact.

    Parameters
    ----------
    folder : pathlib.Path
        Empty directory for reusable inventory and annual study definitions.
    land : geopandas.GeoDataFrame
        Projected crop units with parent IDs.
    seeds : list of int
        Distinct landscape seeds shared by all five contact assumptions.
    scenario : int
        FY 2025 Ohio waterway design number.
    """
    formulation = waterway_inputs(folder, median_site(land), scenario=scenario)
    for case, fraction in CONTACT.items():
        contact_study(folder, case, seeds, formulation, [dict(fraction=fraction)])


def median_site(land):
    """Select by area before any load or contact draw.

    Parameters
    ----------
    land : geopandas.GeoDataFrame
        Fivemile crop units in projected coordinates.

    Returns
    -------
    geopandas.GeoDataFrame
        Single median-ranked unit with ties ordered by parent ID.
    """
    ranked = land.assign(area_m2=land.area).sort_values(["area_m2", "pid"])
    return ranked.iloc[[len(ranked) // 2]]


def waterway_inputs(folder, sites, *, variable_loads=False, scenario=2):
    """Book a single inventory before assigning loads or contact fractions.

    Parameters
    ----------
    folder : pathlib.Path
        New input directory.
    sites : geopandas.GeoDataFrame
        One predetermined installation per projected crop unit.
    variable_loads : bool
        Use the pilot's mean-matched TSS quantile curve instead of a fixed rate.
    scenario : int
        FY 2025 Ohio waterway design number.

    Returns
    -------
    dict
        Annual model configuration without the case-specific exposure rules.
    """
    _geometry(folder, sites[["pid", "geometry"]])
    parcels = "parcels.gpkg"
    if variable_loads:
        _stochastic_parcels(folder)
        parcels = "parcels_stochastic.gpkg"
    with closing(sqlite3.connect(folder / parcels)) as db, db:
        db.execute("DELETE FROM input_pollutant_load_rate WHERE pollutant != 'TSS'")
    write_prices(folder, 412, scenario)
    # Keep East Fork's strategy seed 42 and evaluation seed 901 fixed.
    strategy = dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=len(sites),
        deterministic_design=True, buffer_depth_ft=35, practices=[dict(cps=412, weight=1)],
        cost_table="bmp_cost.csv", parcel_source=dict(path="parcels.gpkg", domain_path="domain.gpkg",
                                                     downstream_table="parcel_down", default_eligible_cps=[412]),
    )
    (folder / "strategy.yaml").write_text(yaml.safe_dump(strategy), encoding="utf-8")
    generate_inventories(folder / "strategy.yaml", folder / "inventory")
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    paths = cfg["pollutant_load_rate_pathway_fractions"]["TSS"]
    pd.DataFrame([dict(cps=412, pollutant="TSS", pathway=p, units="fraction",
                       value=CONDITIONAL_REMOVAL if p == "surface" else 0.)
                  for p in paths]).to_csv(folder / "conditional.csv", index=False)
    return dict(domain="domain.gpkg", parcels=parcels, outlets="outlets.gpkg",
                bmp_efficiency="conditional.csv", pollutants=["TSS"], cps=[412], bmp_fail_rate=0.,
                load_generation=cfg["load_generation"], pollutant_load_rate_pathway_fractions={"TSS": paths})


def contact_study(folder, case, seeds, formulation, contacts=None):
    """Write a replayable study with global or site-specific hydraulic contact.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing the physical inventory and model inputs.
    case : str
        Unique identifier for this study.
    seeds : list of int
        Landscape seeds to evaluate under these contact assumptions.
    formulation : dict
        Annual configuration. Wetland exposures include route-specific bypass.
    contacts : list of dict, optional
        For waterways, contact fraction specifications and optional source IDs.
    """
    control = read_config(STAT / "evaluation.yaml")
    if contacts is None:
        strategy = "wetland"
        metrics = [dict(m, location_ids=["upper", "host", "lower"]) for m in control["metrics"]]
    else:
        strategy = "waterway"
        metrics = [m for m in control["metrics"] if m["name"] == "TSS_export"]
        rules = [dict(cps=412, pollutant="TSS", pathway="surface", efficiency_basis="conditional_on_contact", **c)
                 for c in contacts]
        formulation = dict(formulation, bmp_exposure=rules)
    experiment = dict(parameter_sets=len(seeds), replicates=1)
    if len(seeds) > 1:
        experiment["parameter_draws"] = dict(
            landscape_seed=dict(classification="epistemic", distribution="crossed", values=seeds))
    evaluation = dict(schema_version=1, evaluation_base_seed=901, factory=control["factory"],
                      input_files=dict(model_config=f"formulation_{case}.yaml"), diagnostics=True,
                      metrics=metrics, experiment=experiment)
    if len(seeds) == 1:
        evaluation["parameters"] = dict(landscape_seed=seeds[0])
    study = dict(schema_version=1, evaluation=f"evaluation_{case}.yaml",
                 strategies=[dict(name=strategy, inventory_source="inventory")],
                 execution=dict(retention="detailed", workers=1), analysis=dict(analysis_mode="records"))
    for kind, data in (("formulation", formulation), ("evaluation", evaluation), ("study", study)):
        (folder / f"{kind}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def waterway_rows(case, record, placements):
    """Check each route against the saved design and the sum against annual export.

    Parameters
    ----------
    case : str
        Contact assumption.
    record : dict
        Retained evaluation with background and exposure diagnostics.
    placements : list of dict
        Saved grassed waterway designs.

    Returns
    -------
    list of dict
        Source-level contributions with contact and residual mass.
    """
    tables = record["diagnostics"]["tables"]
    sources = {r["pid"]: r for r in tables["background_pathways"] if r["pathway"] == "surface"}
    designs = {p["pid"]: p for p in placements}
    exposure = tables["bmp_exposure"]
    if (len(exposure) != len(placements) or len(designs) != len(placements)
            or set(designs) != set(sources) or {r["source_pid"] for r in exposure} != set(sources)):
        raise ValueError("Expected one local waterway per source")
    rows = []
    for row in exposure:
        pid = row["source_pid"]
        source, placement = sources[pid], designs[pid]
        meta = placement["design"]["metadata"]
        if (row["basis"] != "contact" or row["pathway"] != "surface" or row["pollutant"] != "TSS"
                or row["host_pid"] != pid or row["cps"] != 412 or placement["cps"] != 412):
            raise ValueError("Expected a local waterway receiving surface sediment")
        eligible, design, exposed = row["eligible_kg_yr"], row["design_kg_yr"], row["exposed_kg_yr"]
        _close([eligible, eligible, design, design, exposed, row["removed_kg_yr"], eligible],
               [source["mass_kg_yr"], row["outside_design_kg_yr"] + design, eligible * meta["portion_treated"],
                exposed + row["bypassed_kg_yr"], design * row["fraction"], exposed * CONDITIONAL_REMOVAL,
                row["removed_kg_yr"] + row["residual_kg_yr"]], "waterway contact")
        rows.append(dict(case=case, landscape_seed=source["landscape_seed"], inventory_sha256=record["inventory_sha256"],
                         cost_usd=placement["cost_usd"], **meta, **row))
    pair = record["values"]["TSS_export"]["1"]
    _close([fsum(r[k] for r in rows) for k in ("eligible_kg_yr", "removed_kg_yr", "residual_kg_yr", "cost_usd")],
           [pair["baseline"], -pair["change"], pair["scenario"], record["total_cost_usd"]], "waterway totals")
    return rows


def installations(output, placements, scenario):
    """Publish one cost per waterway, separate from repeated annual measurements.

    Parameters
    ----------
    output : pathlib.Path
        Contact experiment folder.
    placements : list of dict
        Saved installations common to the annual study cases.
    scenario : int
        Selected price case.
    """
    rows = []
    for placement in placements:
        meta = placement["design"]["metadata"]
        rows.append(dict(host_pid=placement["pid"], linear_length_m=meta["linear_length_m"],
                         width_m=meta["width_m"], portion_treated=meta["portion_treated"],
                         contributing_ha=meta["contributing_area_ha"], **check_price(placement, scenario)))
    pd.DataFrame(rows).to_csv(output / "installation.csv", index=False)


def contact_seeds(path):
    """Read the exact unsigned seed or crossed map grid from an annual evaluation.

    Parameters
    ----------
    path : pathlib.Path
        One evaluation YAML.

    Returns
    -------
    list of int
        Expected distinct landscape seeds, in study order.
    """
    config = read_config(path)
    experiment = config["experiment"]
    if "parameter_draws" in experiment:
        seeds = experiment["parameter_draws"]["landscape_seed"]["values"]
    else:
        seeds = [config["parameters"]["landscape_seed"]]
    if not seeds or len(set(seeds)) != len(seeds) or len(seeds) != experiment["parameter_sets"]:
        raise ValueError("Expected distinct landscape seeds")
    return seeds


def prepare_contact(output, land, landscape_seeds, *, scenario=2):
    """Prepare five matched waterway studies on the same installation.

    Parameters
    ----------
    output : pathlib.Path
        New output directory for this isolated example.
    land : geopandas.GeoDataFrame
        Projected Fivemile crop footprints with parent parcel IDs.
    landscape_seeds : iterable of int
        One or more landscape seeds, reused to sample hydraulic contact.
    scenario : int
        FY 2025 Ohio waterway design number.

    Returns
    -------
    list of tuple
        Study inputs and corresponding output directories.
    """
    seeds = list(landscape_seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Expected distinct landscape seeds for the contact study")
    output = Path(output)
    output.mkdir(parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    _inputs(inputs, land, seeds, scenario=scenario)
    return [(inputs / f"study_{case}.yaml", output / case) for case in CONTACT]


def check_contact(data, seeds):
    """Reject missing, duplicate or mismatched one-site contact observations.

    Parameters
    ----------
    data : pandas.DataFrame
        Per-case sediment routes.
    seeds : list of int
        Expected map keys.
    """
    if (set(data.case) != set(CONTACT) or data.inventory_sha256.nunique() != 1 or data.cost_usd.nunique() != 1
            or data.design_kg_yr.nunique() != 1 or len(data) != len(CONTACT) * len(seeds)
            or any(set(group.landscape_seed) != set(seeds) for _, group in data.groupby("case"))):
        raise ValueError("Incomplete Fivemile waterway pairing or changed installation")
    for case in ("none", "half", "full"):
        _close(data[data.case == case].fraction, CONTACT[case], f"fixed contact {case}")


def collect_contact(output, *, scenario=2):
    """Verify and export route balances after all single-site studies finish.

    Parameters
    ----------
    output : pathlib.Path
        Folder containing inputs and completed studies.
    scenario : int
        Booked waterway price case.

    Returns
    -------
    pandas.DataFrame
        Checked surface sediment routes.
    """
    inputs = output / "inputs"
    seeds = contact_seeds(inputs / "evaluation_none.yaml")
    rows = []
    for case in CONTACT:
        results = retained_case(inputs, case, output / case)["waterway"]
        for record in results.records:
            rows.extend(waterway_rows(case, record, results.inventories[1]["placements"]))
    data = pd.DataFrame(rows)
    check_contact(data, seeds)
    installations(output, results.inventories[1]["placements"], scenario)
    data.to_csv(output / "contact.csv", index=False)
    return data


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


def prepare_load_contact(output, land, landscape_seeds, *, scenario=2):
    """Write only independent contact assignments before observing the load maps.

    Parameters
    ----------
    output : pathlib.Path
        Fresh directory for portable studies, retained outputs and paired ledgers.
    land : geopandas.GeoDataFrame
        Projected Fivemile crop units with integer parent IDs.
    landscape_seeds : iterable of int
        Distinct seeds, one per persistent map.
    scenario : int
        FY 2025 Ohio waterway design number.

    Returns
    -------
    list of tuple
        Independent studies and their destinations.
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
    output.mkdir(parents=True)
    inputs = output / "inputs"
    inputs.mkdir()
    formulation = waterway_inputs(inputs, sites, variable_loads=True, scenario=scenario)
    pd.DataFrame({"landscape_seed": seeds}).to_csv(inputs / "maps.csv", index=False)
    pairs = []
    for level, seed in enumerate(seeds, 1):
        fractions = _assign("independent", seed, pids, {})
        contacts = [dict(source_pid=pid, fraction=fractions[pid]) for pid in pids]
        name = f"independent_{level}"
        contact_study(inputs, name, [seed], formulation, contacts)
        pairs.append((inputs / f"study_{name}.yaml", output / name))
    return pairs


def _load_maps(inputs):
    """Keep one independent study for each requested seed.

    Parameters
    ----------
    inputs : pathlib.Path
        Prepared multistudy waterway folder.

    Returns
    -------
    list of int
        The original map order.
    """
    seeds = pd.read_csv(inputs / "maps.csv", dtype=str).landscape_seed.map(int).tolist()
    if (not seeds or len(set(seeds)) != len(seeds)
            or len(list(inputs.glob("study_independent_*.yaml"))) != len(seeds)):
        raise ValueError("Incomplete set of independent waterway maps")
    return seeds


def prepare_ranked(output):
    """Permute contact against incoming design masses from each independent run.

    Parameters
    ----------
    output : pathlib.Path
        Multi-site folder after independent runs.

    Returns
    -------
    list of tuple
        Ranked contact studies and their destinations.
    """
    inputs = output / "inputs"
    pairs = []
    for level, seed in enumerate(_load_maps(inputs), 1):
        independent = f"independent_{level}"
        result = retained_case(inputs, independent, output / independent)["waterway"]
        record, = result.records
        rows = waterway_rows("independent", record, result.inventories[1]["placements"])
        design = {row["source_pid"]: row["design_kg_yr"] for row in rows}
        pids = sorted(design, key=int)
        expected = _assign("independent", seed, pids, {})
        if any(r["landscape_seed"] != seed or r["fraction"] != expected[r["source_pid"]] for r in rows):
            raise ValueError("Unpaired independent waterway map")
        formulation = read_config(inputs / f"formulation_{independent}.yaml")
        for case in CASES[1:]:
            fractions = _assign(case, seed, pids, design)
            contacts = [dict(source_pid=pid, fraction=fractions[pid]) for pid in pids]
            name = f"{case}_{level}"
            contact_study(inputs, name, [seed], formulation, contacts)
            pairs.append((inputs / f"study_{name}.yaml", output / name))
    return pairs


def collect_load_contact(output, *, scenario=2):
    """Reconcile independent and ranked runs on each distinct design map.

    Parameters
    ----------
    output : pathlib.Path
        Multi-site waterway output folder.
    scenario : int
        Booked installation schedule.

    Returns
    -------
    pandas.DataFrame
        Matched mass budgets and weighted contact by map and assignment.
    """
    inputs = output / "inputs"
    summaries, routes = [], []
    for level, seed in enumerate(_load_maps(inputs), 1):
        design, removal = {}, {}
        for case in CASES:
            name = f"{case}_{level}"
            result = retained_case(inputs, name, output / name)["waterway"]
            record, = result.records
            placements = result.inventories[1]["placements"]
            pids = sorted((p["pid"] for p in placements), key=int)
            fractions = _assign(case, seed, pids, design)
            rows = waterway_rows(case, record, placements)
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
            mean_contact = fsum(fractions.values()) / len(rows)
            summaries.append(dict(case=case, landscape_id=level, landscape_seed=seed, sites=len(rows),
                                  inventory_sha256=record["inventory_sha256"], cost_usd=record["total_cost_usd"],
                                  mean_contact=mean_contact,
                                  permutation_mean_removed_kg_yr=supplied * CONDITIONAL_REMOVAL * mean_contact,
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


def prepare_waterways(output, design=Design(), *, scenario=2):
    """Prepare the single-site cases and the independent multi-site maps.

    Parameters
    ----------
    output : pathlib.Path
        New destination.
    design : Design
        Seed and landscape count.
    scenario : int
        One installation price case.

    Returns
    -------
    list of tuple
        Initial study paths and destinations.
    """
    output.mkdir(parents=True)
    land, seeds = pilot_land(), design.landscape_seeds
    return [*prepare_contact(output / "waterway", land, seeds, scenario=scenario),
            *prepare_load_contact(output / "load_contact", land, seeds, scenario=scenario)]


def collect_waterways(output, *, scenario=2):
    """Write both verified waterway ledgers after ranked runs finish.

    Parameters
    ----------
    output : pathlib.Path
        Completed waterway folder.
    scenario : int
        Booked installation schedule.
    """
    collect_contact(output / "waterway", scenario=scenario)
    collect_load_contact(output / "load_contact", scenario=scenario)


def east_fork_network():
    """Trace all contributors in the full control before cutting the outlet link.

    Returns
    -------
    tuple
        Whole projected parcel geometries with integer pid and nullable Int64
        pid_down, wetland host PID and downstream reporting PID.
    """
    host, report = 1365, 1374
    source = STAT / "parcels.gpkg"
    parcels = read_parcel_layer(source, "parcels")
    parcels["pid"] = parcels.pid.astype("int64")
    if not parcels.pid.is_unique or report not in set(parcels.pid):
        raise ValueError("Expected unique parcel IDs including the Fivemile reporting parcel")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        links = pd.read_sql_query("SELECT pid, pid_down FROM parcel_down", db)
        eligible = {pid for pid, in db.execute(
            "SELECT pid FROM field_eligibility_cover WHERE cps=340")}
        fivemile = {pid for pid, in db.execute(
            "SELECT pid FROM parcel_huc WHERE huc_id=? AND abs(area_fraction-1)<1e-9", (FIVEMILE,))}
    if read_config(STAT / "formulation.yaml").get("animal_operations"):
        raise ValueError("The Fivemile control must exclude AFO sources")

    # Filtering by HUC or eligibility first could hide a contributing branch.
    ids = parcels.pid.astype(str).tolist()
    down = _build_parcel_down_map(links, ids)
    index = {pid: i for i, pid in enumerate(ids)}
    upstream = immediate_upstream_indices(down, index)
    contributors = iter_full_upstream_by_distance(index[str(report)], upstream, ids)
    selected = {report} | {int(ids[i]) for i in contributors}
    # Detect even a changed indirect link or an additional contributing parcel.
    edges = {pid: down[str(pid)] for pid in selected}
    if edges != {1322: "1341", 1341: "1365", 1348: "1365", 1358: "1374",
                 host: "1374", 1367: "1374", report: "1389"}:
        raise ValueError("Fivemile contributing network changed in the East Fork control")
    if not selected <= eligible & fivemile:
        raise ValueError("Expected only crop-dominant Fivemile parcels")

    land = parcels.loc[parcels.pid.isin(selected), ["pid", "geometry"]].to_crs(CRS)
    land = land.sort_values("pid").reset_index(drop=True)
    if not land.is_valid.all() or not (land.area > 0).all():
        raise ValueError("Invalid Fivemile parcel geometry")
    check_area("Fivemile whole parcels", land.area.sum(), union_all(land.geometry).area, tolerance=1e-4)
    land["pid_down"] = land.pid.map(edges).mask(land.pid == report).astype("Int64")
    return land, host, report


def benchmark_network():
    """Build four adjacent hectare squares aligned with the control CRS.

    Returns
    -------
    tuple
        Projected synthetic parcels, host and downstream reporting PID.
    """
    return (gpd.GeoDataFrame(
        dict(pid=[101, 102, 103, 104], pid_down=pd.array([102, 103, 104, None], dtype="Int64")),
        geometry=[box(x, 4335522, x + 100, 4335622) for x in range(232085, 232485, 100)],
        crs=CRS), 103, 104)


def _package(folder, land, host, lower, upper):
    """Assign nested accounting points and preserve the physical downstream links.

    Parameters
    ----------
    folder : pathlib.Path
        New inputs directory.
    land : geopandas.GeoDataFrame
        Projected contributors, including host and lower parcel.
    host, lower, upper : int
        PIDs at the three accounting points.

    Returns
    -------
    pandas.DataFrame
        Source identities, areas and reporting groups.
    """
    _geometry(folder, land[["pid", "geometry"]])
    sites = land[["pid", "pid_down"]].copy()
    sites["area_ha"] = land.area / HA
    sites["role"] = "lower"
    sites.loc[sites.pid_down == host, "role"] = "tributary"
    sites.loc[(sites.pid == upper) | (sites.pid_down == upper), "role"] = "upper"
    sites.loc[sites.pid == host, "role"] = "wetland"
    points = dict(upper=upper, host=host, lower=lower)
    geometry = land.set_index("pid").loc[list(points.values())].representative_point().reset_index(drop=True)
    outlets = gpd.GeoDataFrame(dict(oid=list(points)), geometry=geometry)
    (folder / "outlets.gpkg").unlink()
    outlets.to_crs(4326).to_file(folder / "outlets.gpkg", layer="outlets", engine="pyogrio", index=False)
    contributing = sites.loc[sites.role != "lower", "pid"].tolist()
    groups = dict(upper=sites.loc[sites.role == "upper", "pid"].tolist(), host=contributing, lower=sites.pid.tolist())
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executemany("INSERT INTO parcel_down(pid,pid_down) VALUES (?,?)",
                       [(int(r.pid), int(r.pid_down)) for r in sites.dropna().itertuples()])
        db.execute("DROP TABLE parcel_outlets")
        db.execute("CREATE TABLE parcel_outlets (id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), "
                   "oid TEXT NOT NULL, UNIQUE(pid,oid))")
        db.executemany("INSERT INTO parcel_outlets(pid,oid) VALUES (?,?)",
                       [(pid, oid) for oid, ids in groups.items() for pid in ids])
        db.execute("CREATE TABLE bmp_eligibility (id INTEGER PRIMARY KEY, pid INTEGER, cps INTEGER)")
        db.execute("INSERT INTO bmp_eligibility(pid,cps) VALUES (?,656)", (host,))
        db.execute("INSERT INTO gpkg_contents(table_name,data_type,identifier) "
                   "VALUES ('bmp_eligibility','attributes','bmp_eligibility')")
        for key, factor in (("ndr_s_to_o", DELIVERY["TN"]), ("sdr_s_to_o", DELIVERY["TSS"])):
            table = GPKG_DELIVERY_RATIO_TABLES[key]
            db.executemany(f"INSERT INTO {table}(pid,oid,value,units) VALUES (?,'lower',?,'fraction')",
                           [(pid, factor) for pid in contributing])
    return sites


def _strategy(folder, *, scenario=2):
    """Specify a single design before loading or contact is sampled.

    Parameters
    ----------
    folder : pathlib.Path
        GeoPackage input directory.
    scenario : int
        FY 2025 Ohio pool design number.

    Returns
    -------
    dict
        Standard physical strategy for a single eligible host.
    """
    write_prices(folder, 656, scenario)
    # Only the unit price is fixed. The connected design needs the upstream network.
    return dict(schema_version=1, base_seed=1, n_realizations=1, max_placements=1,
                deterministic_design=False, practices=[dict(cps=656, weight=1)], cost_table="bmp_cost.csv",
                parcel_source=dict(path="parcels.gpkg", domain_path="domain.gpkg",
                                   downstream_table="parcel_down", eligibility_table="bmp_eligibility"))


def build_inputs(folder, network, upper, seeds, *, variable_loads, scenario=2):
    """Book one design, then vary only hydraulic contact across studies.

    Parameters
    ----------
    folder : pathlib.Path
        Empty directory for reusable annual inputs.
    network : tuple
        Projected network, host and downstream reporting PID.
    upper : int
        Reporting point on the two-parcel branch.
    seeds : list of int
        Paired landscape identifiers.
    variable_loads : bool
        Use mean-matched aggregate curves and include both stochastic contact cases.
    scenario : int
        FY 2025 Ohio pool design number.

    Returns
    -------
    tuple
        Site roster and generated case names.
    """
    land, host, lower = network
    sites = _package(folder, land, host, lower, upper)
    source, = sites.loc[sites.pid_down == upper, "pid"]
    (folder / "strategy.yaml").write_text(yaml.safe_dump(_strategy(folder, scenario=scenario)), encoding="utf-8")
    generate_inventories(folder / "strategy.yaml", folder / "inventory")
    if variable_loads:
        _stochastic_parcels(folder)
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    paths = cfg["pollutant_load_rate_pathway_fractions"]
    active = [(pol, path) for pol in DELIVERY for path, share in paths[pol].items()
              if share > 0 and path in ("surface", "shallow subsurface")]
    pd.DataFrame([dict(cps=656, pollutant=pol, pathway=path, units="fraction",
                       value=CONDITIONAL_REMOVAL if (pol, path) in active else 0.)
                  for pol in DELIVERY for path in paths[pol]]).to_csv(folder / "conditional.csv", index=False)
    cases = tuple(CONTACTS) if variable_loads else FIXED_CASES
    for case in cases:
        rules = [dict(cps=656, pollutant=pol, pathway=path, efficiency_basis="conditional_on_contact",
                      fraction=CONTACTS[case]) for pol, path in active]
        if case == "disconnected":
            rules += [dict(rule, source_pid=str(source), host_pid=str(host), fraction=0.) for rule in rules]
        model = dict(domain="domain.gpkg", parcels="parcels_stochastic.gpkg" if variable_loads else "parcels.gpkg",
                     outlets="outlets.gpkg", bmp_efficiency="conditional.csv", pollutants=list(DELIVERY),
                     cps=[656], bmp_fail_rate=0., bmp_exposure=rules, load_generation=cfg["load_generation"],
                     pollutant_load_rate_pathway_fractions=paths)
        contact_study(folder, case, seeds, model)
    return sites, cases


def _check_design(placement, sites, *, scenario=2):
    """Check the physical inventory against the complete upstream footprint.

    Parameters
    ----------
    placement : dict
        The one saved wetland installation.
    sites : pandas.DataFrame
        Projected areas, links and group membership.
    scenario : int
        Selected FY 2025 pool design.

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


def prepare_wetland(output, design=Design(), *, scenario=2):
    """Prepare a hand-check benchmark and a complete connected Fivemile network.

    Parameters
    ----------
    output : pathlib.Path
        Fresh experiment directory.
    design : Design
        Number of landscape seeds and root seed.
    scenario : int
        FY 2025 pool schedule.

    Returns
    -------
    list of tuple
        Four fixed benchmark and six Fivemile study/destination pairs.
    """
    output.mkdir(parents=True)
    pairs = []
    seeds = design.landscape_seeds
    for folder, network, upper, variable in ((output / "benchmark", benchmark_network(), 102, False),
                                             (output, east_fork_network(), 1341, True)):
        inputs = folder / "inputs"
        inputs.mkdir(parents=True)
        sites, cases = build_inputs(inputs, network, upper, seeds if variable else seeds[:1],
                                    variable_loads=variable, scenario=scenario)
        sites.to_csv(folder / "sites.csv", index=False)
        pairs.extend((inputs / f"study_{case}.yaml", folder / case) for case in cases)
    return pairs


def _cell_screen(sites, sources, scenario):
    """Bound land conversion and pool sizing on the same seven-parcel draws.

    Parameters
    ----------
    sites : pandas.DataFrame
        Audited network and host areas.
    sources : list of dict
        One copy of the paired baseline masses per landscape.
    scenario : int
        FY 2025 pool price to apply to the assumed wetted area only.

    Returns
    -------
    pandas.DataFrame
        Analytical bounds. Hydraulic throughput is a separate diagnostic
        and supplies no removal coefficient.
    """
    # Nietch et al. (2024), Table 3, fourth candidate. Annual system inflow
    # here is a scale analogue, not flow measured on the seven parcels.
    candidate = candidates().set_index("site").loc[4]
    _close([candidate.system_ha, candidate.catchment_ha], [.8, 45.], "wetland analogue")
    host = sites[sites.role == "wetland"].iloc[0]
    if candidate.system_ha > host.area_ha:
        raise ValueError("System footprint exceeds the host")
    annual = pd.read_csv(ROOT / "empirical/response/cell_balance.csv", dtype={"period": str})
    years = annual[annual.period.isin(["2015", "2016"])].set_index(["period", "quantity"], verify_integrity=True)
    if set(years.index) != set(product(("2015", "2016"), DELIVERY)):
        raise ValueError("Expected both full calendar years for each constituent")
    _close(years.mass_to_cell_fraction, years.cell_in_kg / years.system_in_kg, "cell contact")
    _close(years.cell_removal_fraction, 1 - years.cell_out_kg / years.cell_in_kg, "signed cell effect")
    background = pd.DataFrame(sources)
    background["role"] = background.pid.astype(int).map(sites.set_index("pid").role)
    contributing = background[background.role != "lower"]
    selected = prices(656, scenario)
    rows = []
    for (index, pol), group in contributing.groupby(["landscape_id", "pollutant"]):
        inlet = group.mass_kg_yr.sum()
        local = group[group.role == "wetland"].mass_kg_yr.sum()
        displaced = local * candidate.system_ha / host.area_ha
        eligible = group[group.pathway != "deep subsurface"].mass_kg_yr.sum()
        for year in ("2015", "2016"):
            record = years.loc[(year, pol)]
            contact = record.mass_to_cell_fraction
            if (not 0 <= inlet * contact <= eligible + 1e-8
                    or not 0 < record.water_to_cell_fraction <= 1):
                raise ValueError("Cell intake exceeds available supply")
            # Keep all baseline production or retire only the footprint.
            # Remove displaced mass before applying the cell coefficient.
            coefficient = record.cell_removal_fraction
            retained = (inlet - displaced) * contact * coefficient
            throughput = 208271. * record.water_to_cell_fraction
            for share in (.5, 1.):
                pool = candidate.system_ha * share
                cost = extend_price(selected, pool)["gross_usd"]
                rows.append(dict(landscape_id=index, landscape_seed=group.landscape_seed.iloc[0],
                                 pollutant=pol, record_year=year, scenario=scenario,
                                 system_ha=candidate.system_ha, pool_ha=pool, gross_usd=cost,
                                 cell_water_m3_yr=throughput, nominal_days_at_half_m=365 * pool * HA * .5 / throughput,
                                 inlet_kg_yr=inlet, contact=contact, conditional_removal=coefficient,
                                 unchanged_avoided_kg_yr=inlet * contact * coefficient,
                                 displaced_kg_yr=displaced, cell_after_conversion_kg_yr=retained,
                                 converted_avoided_kg_yr=displaced + retained,
                                 lower_converted_avoided_kg_yr=(displaced + retained) * DELIVERY[pol]))
    return pd.DataFrame(rows)


def _collect_network(folder, cases, scenario):
    """Check each source and reporting point against the retained network.

    Parameters
    ----------
    folder : pathlib.Path
        Prepared network inputs and completed annual runs.
    cases : tuple of str
        Contact assumptions for this network.
    scenario : int
        Booked pool schedule.
    """
    inputs = folder / "inputs"
    seeds = contact_seeds(inputs / "evaluation_none.yaml")
    sites = pd.read_csv(folder / "sites.csv", float_precision="round_trip")
    contact, outcomes, exposure, sources = [], [], [], []
    reference = {}
    inventories = set()
    for case in cases:
        results = retained_case(inputs, case, folder / case)["wetland"]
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
    if "variable" in cases:
        _cell_screen(sites, sources, scenario).to_csv(folder / "cell_screen.csv", index=False)
    for name, data in (("background_pathways", sources), ("routes", exposure), ("contact", contact),
                       ("outcomes", outcomes)):
        pd.DataFrame(data).to_csv(folder / f"{name}.csv", index=False)


def wetland_summary(folder):
    """Pair Fivemile maps before estimating mass-weighted contact and lower export.

    Parameters
    ----------
    folder : pathlib.Path
        Directory containing the sites, outcomes and contact ledgers.

    Returns
    -------
    pandas.DataFrame
        Contact as share of total design mass and mean annual mass avoided.
    """
    sites, outcomes, contact = (pd.read_csv(folder / f"{name}.csv")
                                for name in ("sites", "outcomes", "contact"))
    inventory = pd.concat([outcomes.inventory_sha256, contact.inventory_sha256])
    if inventory.isna().any() or inventory.nunique() != 1:
        raise ValueError("Expected one shared wetland inventory")
    keys = ["landscape_id", "landscape_seed", "case", "pollutant"]
    expected = set(product(CONTACTS, DELIVERY))
    samples = outcomes[keys[:2]].drop_duplicates()
    fields = ["wetland_ha", "contributing_ha", "design_kg_yr", "exposed_kg_yr", "bypassed_kg_yr"]
    if (samples.empty or samples.isna().any().any() or not samples.landscape_id.is_unique
            or not samples.landscape_seed.is_unique
            or contact.duplicated(keys).any() or outcomes.duplicated(keys + ["location"]).any()
            or set(contact[keys[2:]].itertuples(index=False, name=None)) != expected
            or len(contact) != len(samples) * len(expected)
            or len(outcomes) != len(contact) * 3
            or set(outcomes.location) != {"upper", "host", "lower"}
            or not outcomes.set_index(keys).index.isin(contact.set_index(keys).index).all()
            or contact.wetland_ha.nunique() != 1 or contact.contributing_ha.nunique() != 1
            or not np.isfinite(contact[fields]).all().all()
            or (contact[fields] < 0).any().any()
            or not (contact[contact.pollutant == "TN"].design_kg_yr > 0).all()
            or not np.allclose(contact.exposed_kg_yr + contact.bypassed_kg_yr, contact.design_kg_yr)
            or outcomes.cost_usd.nunique() != 1
            or not np.isfinite(outcomes[["baseline_kg_yr", "scenario_kg_yr", "avoided_kg_yr", "cost_usd"]]).all().all()):
        raise ValueError("Expected a complete paired wetland experiment with fixed cost")
    links = sites.set_index("pid").pid_down.dropna().to_dict()
    if (len(sites) != 7 or set(sites.pid) != {1322, 1341, 1348, 1365, 1358, 1367, 1374}
            or links != {1322: 1341, 1341: 1365, 1348: 1365, 1365: 1374, 1358: 1374, 1367: 1374}):
        raise ValueError("Expected the seven Fivemile parcels and their modeled links")
    group = ["case", "pollutant"]
    avoided = outcomes[outcomes.location == "lower"].groupby(group).avoided_kg_yr.mean()
    mass = contact.groupby(group)[["exposed_kg_yr", "design_kg_yr"]].sum()
    share = mass.exposed_kg_yr / mass.design_kg_yr.where(mass.design_kg_yr > 0)
    return pd.DataFrame({"contact_share": share, "lower_avoided_kg_yr": avoided,
                         "landscapes": len(samples)}).reset_index()


def collect_wetland(output, *, scenario=2):
    """Reconcile both networks and publish a paired Fivemile table.

    Parameters
    ----------
    output : pathlib.Path
        Prepared experiment with completed native study results.
    scenario : int
        Booked pool schedule.
    """
    _collect_network(output / "benchmark", FIXED_CASES, scenario)
    _collect_network(output, tuple(CONTACTS), scenario)
    wetland_summary(output).to_csv(output / "paired_contact.csv", index=False)
