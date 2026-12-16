"""Isolate surface sediment bypass at one hypothetical Fivemile grassed waterway."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import pandas as pd
import yaml

from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_practice_study import _geometry
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_sources import _close


# The last three cases have the same population mean, 0.8 * 0.625 = 0.5.
CONTACT = {
    "none": 0., "full": 1., "half": .5,
    "beta": dict(zero_probability=0., mean_when_positive=.5, concentration=12),
    "mixture": dict(zero_probability=.2, mean_when_positive=.625, concentration=12),
}
# A round number for tracing mass. No calibration to net field effectiveness.
CONDITIONAL_REMOVAL = .4


def _inputs(folder, land, seeds):
    """Save one deterministic inventory and vary only its surface TSS contact.

    Parameters
    ----------
    folder : pathlib.Path
        Empty directory for reusable inventory and annual study definitions.
    land : geopandas.GeoDataFrame
        Projected crop units with parent IDs.
    seeds : list of int
        Distinct landscape seeds shared by all five contact assumptions.
    """
    # Choose the median area without consulting any simulated flow or load.
    ranked = land.assign(area_m2=land.area).sort_values(["area_m2", "pid"])
    _geometry(folder, ranked.iloc[[len(ranked) // 2]][["pid", "geometry"]])
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db, db:
        db.execute("DELETE FROM input_pollutant_load_rate WHERE pollutant != 'TSS'")
    shutil.copyfile(STAT / "bmp_cost.csv", folder / "bmp_cost.csv")
    # Keep East Fork's strategy seed 42 and evaluation seed 901 fixed. The
    # site, design, rate and effect are deterministic. Only the map varies.
    strategy = dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=1,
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
    formulation = dict(domain="domain.gpkg", parcels="parcels.gpkg", outlets="outlets.gpkg",
                       bmp_efficiency="conditional.csv", pollutants=["TSS"], cps=[412], bmp_fail_rate=0.,
                       load_generation=cfg["load_generation"], pollutant_load_rate_pathway_fractions={"TSS": paths})
    control = yaml.safe_load((STAT / "evaluation.yaml").read_text(encoding="utf-8"))
    experiment = dict(parameter_sets=len(seeds), replicates=1)
    if len(seeds) > 1:
        experiment["parameter_draws"] = dict(
            landscape_seed=dict(classification="epistemic", distribution="crossed", values=seeds))
    for case, fraction in CONTACT.items():
        formulation["bmp_exposure"] = [dict(cps=412, pollutant="TSS", pathway="surface",
                                           efficiency_basis="conditional_on_contact", fraction=fraction)]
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


def _record(case, record, placement):
    """Check each diagnostic against the physical design and paired export.

    Parameters
    ----------
    case : str
        Contact assumption.
    record : dict
        Retained annual evaluation including pre-treatment and exposure diagnostics.
    placement : dict
        Saved grassed waterway design.

    Returns
    -------
    dict
        One contribution, including the mass remaining on the original pathway.
    """
    tables = record["diagnostics"]["tables"]
    source, = (r for r in tables["background_pathways"] if r["pathway"] == "surface")
    row, = tables["bmp_exposure"]
    meta = placement["design"]["metadata"]
    pair = record["values"]["TSS_export"]["1"]
    if (row["basis"] != "contact" or row["pathway"] != "surface" or row["pollutant"] != "TSS"
            or not row["source_pid"] == row["host_pid"] == source["pid"] == placement["pid"]):
        raise ValueError("Expected one local waterway receiving surface sediment")
    eligible, design, exposed = row["eligible_kg_yr"], row["design_kg_yr"], row["exposed_kg_yr"]
    _close([eligible, eligible, eligible, design, design, exposed, row["removed_kg_yr"],
            row["removed_kg_yr"], row["residual_kg_yr"]],
           [source["mass_kg_yr"], pair["baseline"], row["outside_design_kg_yr"] + design,
            eligible * meta["portion_treated"], exposed + row["bypassed_kg_yr"], design * row["fraction"],
            exposed * CONDITIONAL_REMOVAL, -pair["change"], pair["scenario"]], "waterway contact")
    return dict(case=case, landscape_seed=source["landscape_seed"], inventory_sha256=record["inventory_sha256"],
                cost_usd=record["total_cost_usd"], **meta, **row)


def run_contact(output, land, landscape_seeds):
    """Run five matched waterway studies and export the diagnostic mass balance.

    Parameters
    ----------
    output : pathlib.Path
        New output directory for this isolated example.
    land : geopandas.GeoDataFrame
        Projected Fivemile crop footprints with parent parcel IDs.
    landscape_seeds : iterable of int
        One or more landscape seeds, reused to sample hydraulic contact.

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
    _inputs(inputs, land, seeds)
    rows = []
    for case in CONTACT:
        run_study(inputs / f"study_{case}.yaml", output / case)
        results = load_retained_stream_results(output / case / "runs/waterway")
        placement, = results.inventories[1]["placements"]
        rows.extend(_record(case, r, placement) for r in results.records)
    data = pd.DataFrame(rows)
    if (data.inventory_sha256.nunique() != 1 or data.cost_usd.nunique() != 1
            or data.design_kg_yr.nunique() != 1 or len(data) != len(CONTACT) * len(seeds)
            or any(set(group.landscape_seed) != set(seeds) for _, group in data.groupby("case"))):
        raise ValueError("Waterway design, costs, sediment supply or landscape pairing changed")
    data.to_csv(output / "contact.csv", index=False)
    return data
