"""Prepare two small, replayable annual wetland experiments."""

from contextlib import closing
import sqlite3

import geopandas as gpd
import pandas as pd
from shapely.geometry import box
import yaml

from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from scripts.east_fork_contact import CONDITIONAL_REMOVAL, CONTACT
from scripts.east_fork_framework_inputs import _stochastic_parcels
from scripts.east_fork_landscape import CRS, HA
from scripts.east_fork_practice_study import _geometry
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_structure_prices import write_prices


DELIVERY = {"TN": .8, "TP": .8, "TSS": .6}
FIXED_CASES = ("none", "half", "full", "disconnected")
CONTACTS = {**{k: CONTACT[k] for k in ("none", "half", "full", "beta")},
            "disconnected": 1., "variable": CONTACT["mixture"]}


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
    scenario : int or None
        FY 2025 pool design, or None to reproduce the original prices.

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
    scenario : int or None
        FY 2025 pool design, or None for the archived components.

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
    control = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    paths = cfg["pollutant_load_rate_pathway_fractions"]
    active = [(pol, path) for pol in DELIVERY for path, share in paths[pol].items()
              if share > 0 and path in ("surface", "shallow subsurface")]
    pd.DataFrame([dict(cps=656, pollutant=pol, pathway=path, units="fraction",
                       value=CONDITIONAL_REMOVAL if (pol, path) in active else 0.)
                  for pol in DELIVERY for path in paths[pol]]).to_csv(folder / "conditional.csv", index=False)
    experiment = dict(parameter_sets=len(seeds), replicates=1)
    if len(seeds) > 1:
        experiment["parameter_draws"] = dict(
            landscape_seed=dict(classification="epistemic", distribution="crossed", values=seeds))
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
        evaluation = dict(schema_version=1, evaluation_base_seed=901, factory=control["factory"],
                          input_files=dict(model_config=f"formulation_{case}.yaml"), diagnostics=True,
                          metrics=[dict(m, location_ids=["upper", "host", "lower"]) for m in control["metrics"]],
                          experiment=experiment)
        if len(seeds) == 1:
            evaluation["parameters"] = dict(landscape_seed=seeds[0])
        study = dict(schema_version=1, evaluation=f"evaluation_{case}.yaml",
                     strategies=[dict(name="wetland", inventory_source="inventory")],
                     execution=dict(retention="detailed", workers=1), analysis=dict(analysis_mode="records"))
        for kind, data in (("formulation", model), ("evaluation", evaluation), ("study", study)):
            (folder / f"{kind}_{case}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return sites, cases
