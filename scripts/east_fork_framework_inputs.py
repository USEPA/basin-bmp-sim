"""Write portable Fivemile inputs for the packaged annual statistical model.

Only distribution parameters are prepared here. Sampling, pathway allocation,
failure events and treatment all belong to the annual evaluator.
"""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml

from scripts.east_fork_matched import CODES, quantile_mean
from scripts.east_fork_neighborhoods import write_neighborhoods
from scripts.east_fork_practice_study import _geometry, responses
from scripts.east_fork_source_transfer import STAT


STOCHASTIC = STAT.parent / "stochastic"
# These scenarios have no fitted probability weights. Both beta draws keep
# their control means. Only their concentration and the rate source change.
PATHWAYS = {"paths_uniform": 8, "paths_narrow": 80, "paths_wide": 8}
SHARING = {"neighborhood": .7, "regional": 1.}
SENSITIVITIES = (*PATHWAYS, *SHARING)
SUSCEPTIBILITY = {
    "half": .5,
    "susceptible": dict(zero_probability=.2, mean_when_positive=.625, concentration=12),
}


def _stochastic_parcels(folder: Path) -> None:
    """Scale each control quantile curve to the fixed crop-source expectation.

    Parameters
    ----------
    folder : pathlib.Path
        Study input directory containing the fixed crop parcel package.
    """
    source = (STOCHASTIC / "parcels.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(source, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute("SELECT * FROM input_pollutant_load_rate")]
    target = folder / "parcels_stochastic.gpkg"
    shutil.copyfile(folder / "parcels.gpkg", target)
    with closing(sqlite3.connect(target)) as db, db:
        means = dict(db.execute("SELECT pollutant, value FROM input_pollutant_load_rate"))
        if len(rows) != len(means) or {r["pollutant"] for r in rows} != set(means):
            raise ValueError("Expected one statistical load curve per crop pollutant")
        # Retain the control's percentile grid and independent parcel scope.
        knots = [k for k in rows[0] if k in ("min", "max") or (k.startswith("p") and k[1:].isdigit())]
        for key in knots:
            db.execute(f"ALTER TABLE input_pollutant_load_rate ADD COLUMN {key} REAL")
        assignments = ", ".join(f"{k}=?" for k in knots)
        for row in rows:
            pol = row["pollutant"]
            if (row["units"] != "kg/ha/year" or any(row.get(k) is not None for k in
                    ("pid", "sample_group", "value", "mean", "sd"))):
                raise ValueError(f"Expected an independent aggregate quantile distribution for {pol}")
            expected = quantile_mean(row)
            if expected <= 0 or float(row["min"]) < 0:
                raise ValueError(f"Invalid control load curve for {pol}")
            factor = means[pol] / expected
            scaled = [None if row[k] is None else factor * float(row[k]) for k in knots]
            db.execute(f"UPDATE input_pollutant_load_rate SET value=NULL, {assignments} WHERE pollutant=?",
                       (*scaled, pol))


def _response_ranges(fixed: pd.DataFrame) -> pd.DataFrame:
    """Preserve nominal signed effects using the widest symmetric control bounds.

    Parameters
    ----------
    fixed : pandas.DataFrame
        Nominal fractions by practice, pollutant and pathway.

    Returns
    -------
    pandas.DataFrame
        Uniform min/max inputs, with explicit constants for zero-width ranges.
    """
    keys = ["cps", "pollutant", "pathway"]
    limits = pd.read_csv(STOCHASTIC / "bmp_efficiency.csv")
    limits = limits.loc[limits.cps.isin(CODES), keys + ["mean", "min", "max", "units"]]
    table = fixed.merge(limits, on=keys + ["units"], how="outer", validate="one_to_one")
    if (not np.isfinite(table[["value", "mean", "min", "max"]]).all().all()
            or not table.units.eq("fraction").all() or not np.allclose(table.value, table["mean"])
            or (table["min"] < -1).any() or (table["max"] > 1).any()):
        raise ValueError("Expected matching control and stochastic efficiency rows")
    radius = np.minimum(table.value - table["min"], table["max"] - table.value)
    if (radius < 0).any():
        raise ValueError("Nominal efficiency outside control bounds")
    # Including a mean would select the packaged truncated normal sampler.
    table["min"] = (table.value - radius).where(radius > 0)
    table["max"] = (table.value + radius).where(radius > 0)
    table["value"] = table.value.where(radius == 0)
    return table.drop(columns="mean")


def build_inputs(folder: Path, units: gpd.GeoDataFrame) -> None:
    """Create fixed and stochastic crop-only formulations with unit delivery.

    Parameters
    ----------
    folder : pathlib.Path
        New input directory with an existing parent.
    units : geopandas.GeoDataFrame
        Fivemile crop polygons with integer parent parcel IDs.
    """
    folder.mkdir()
    _geometry(folder, units[["pid", "geometry"]])
    _stochastic_parcels(folder)
    fixed = responses()["control"]
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    for key in ("animal_operations", "feedlot_bmp_cps", "manure_loading"):
        del cfg[key]
    cfg.update(cps=list(CODES), bmp_fail_rate=0.)
    stochastic = yaml.safe_load((STOCHASTIC / "formulation.yaml").read_text(encoding="utf-8"))
    if cfg["pollutant_load_rate_pathway_fractions"] != stochastic["pollutant_load_rate_pathway_fractions"]:
        raise ValueError("The two input controls must agree on pathway fractions")
    fixed.to_csv(folder / "efficiency_fixed.csv", index=False, float_format="%.12g")
    _response_ranges(fixed).to_csv(folder / "efficiency_stochastic.csv", index=False, float_format="%.12g")
    cfg["bmp_efficiency"] = "efficiency_fixed.csv"
    loads = dict(cfg, parcels="parcels_stochastic.gpkg")
    formulations = dict(
        fixed=cfg, loads=loads,
        stochastic=dict(loads, bmp_efficiency="efficiency_stochastic.csv",
                        bmp_fail_reduction=stochastic["bmp_fail_reduction"]),
    )
    write_neighborhoods(folder, units)
    for case, concentration in PATHWAYS.items():
        split = {pol: dict(surface_concentration=concentration,
                           shallow_given_subsurface_concentration=concentration)
                 for pol in ("TN", "TP")}
        source = cfg if case == "paths_uniform" else loads
        formulations[case] = dict(source, pathway_uncertainty=split)
    for case, probability in SHARING.items():
        formulations[case] = dict(loads, parcels=f"parcels_{case}.gpkg", load_group_probability=probability)
    for case, fraction in SUSCEPTIBILITY.items():
        # Reinterpret the nominal 0.25 only in this hypothetical sensitivity.
        # No exposure multiplier belongs on an observed whole-field effect.
        rule = dict(cps=590, pollutant="TP", pathway="shallow subsurface",
                    efficiency_basis="conditional_on_susceptible_mass", fraction=fraction)
        formulations[case] = dict(loads, bmp_exposure=[rule])
    for case, formulation in formulations.items():
        note = "# Crop sources with unit delivery. The evaluation supplies any shared seeds.\n"
        if case in SUSCEPTIBILITY:
            note += "# Illustrative CPS 590 effect conditional on susceptible shallow TP only.\n"
        (folder / f"formulation_{case}.yaml").write_text(
            note + yaml.safe_dump(formulation, sort_keys=False), encoding="utf-8")
