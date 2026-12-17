"""Isolate surface sediment bypass at hypothetical Fivemile grassed waterways."""

from contextlib import closing
from math import fsum
from pathlib import Path
import sqlite3

import pandas as pd
import yaml

from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_framework_inputs import _stochastic_parcels
from scripts.east_fork_practice_study import _geometry
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_sources import _close
from scripts.east_fork_structure_prices import check_price, write_prices


# The last three cases have the same population mean, 0.8 * 0.625 = 0.5.
CONTACT = {
    "none": 0., "full": 1., "half": .5,
    "beta": dict(zero_probability=0., mean_when_positive=.5, concentration=12),
    "mixture": dict(zero_probability=.2, mean_when_positive=.625, concentration=12),
}
# A round number for tracing mass. No calibration to net field effectiveness.
CONDITIONAL_REMOVAL = .4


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
    scenario : int or None
        Ohio price case or legacy reproduction.
    """
    formulation = waterway_inputs(folder, median_site(land), scenario=scenario)
    for case, fraction in CONTACT.items():
        waterway_study(folder, case, seeds, formulation, [dict(fraction=fraction)])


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
    scenario : int or None
        Ohio price case or legacy reproduction.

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


def waterway_study(folder, case, seeds, formulation, contacts):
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
        Annual waterway configuration.
    contacts : list of dict
        Fraction specifications and optional source IDs.
    """
    rules = [dict(cps=412, pollutant="TSS", pathway="surface", efficiency_basis="conditional_on_contact", **c)
             for c in contacts]
    formulation = dict(formulation, bmp_exposure=rules)
    control = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    experiment = dict(parameter_sets=len(seeds), replicates=1)
    if len(seeds) > 1:
        experiment["parameter_draws"] = dict(
            landscape_seed=dict(classification="epistemic", distribution="crossed", values=seeds))
    evaluation = dict(schema_version=1, evaluation_base_seed=901, factory=control["factory"],
                      input_files=dict(model_config=f"formulation_{case}.yaml"), diagnostics=True,
                      metrics=[m for m in control["metrics"] if m["name"] == "TSS_export"],
                      experiment=experiment)
    if len(seeds) == 1:
        evaluation["parameters"] = dict(landscape_seed=seeds[0])
    study = dict(schema_version=1, evaluation=f"evaluation_{case}.yaml",
                 strategies=[dict(name="waterway", inventory_source="inventory")],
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
    scenario : int or None
        Selected price case.
    """
    rows = []
    for placement in placements:
        meta = placement["design"]["metadata"]
        rows.append(dict(host_pid=placement["pid"], linear_length_m=meta["linear_length_m"],
                         width_m=meta["width_m"], portion_treated=meta["portion_treated"],
                         contributing_ha=meta["contributing_area_ha"], **check_price(placement, scenario)))
    pd.DataFrame(rows).to_csv(output / "installation.csv", index=False)


def run_contact(output, land, landscape_seeds, *, scenario=2):
    """Run five matched waterway studies and export the diagnostic mass balance.

    Parameters
    ----------
    output : pathlib.Path
        New output directory for this isolated example.
    land : geopandas.GeoDataFrame
        Projected Fivemile crop footprints with parent parcel IDs.
    landscape_seeds : iterable of int
        One or more landscape seeds, reused to sample hydraulic contact.
    scenario : int or None
        Ohio price case or legacy reproduction.

    Returns
    -------
    pandas.DataFrame
        Surface TSS diagnostic rows by case and landscape, in kg/yr.
    """
    seeds = list(landscape_seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("Expected distinct landscape seeds for the contact study")
    output = Path(output)
    output.mkdir()
    inputs = output / "inputs"
    inputs.mkdir()
    _inputs(inputs, land, seeds, scenario=scenario)
    rows = []
    for case in CONTACT:
        run_study(inputs / f"study_{case}.yaml", output / case)
        results = load_retained_stream_results(output / case / "runs/waterway")
        for record in results.records:
            rows.extend(waterway_rows(case, record, results.inventories[1]["placements"]))
    data = pd.DataFrame(rows)
    if (data.inventory_sha256.nunique() != 1 or data.cost_usd.nunique() != 1
            or data.design_kg_yr.nunique() != 1 or len(data) != len(CONTACT) * len(seeds)
            or any(set(group.landscape_seed) != set(seeds) for _, group in data.groupby("case"))):
        raise ValueError("Waterway design, costs, sediment supply or landscape pairing changed")
    installations(output, results.inventories[1]["placements"], scenario)
    data.to_csv(output / "contact.csv", index=False)
    return data
