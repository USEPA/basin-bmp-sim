"""Managed surface-load sensitivity and independent regional water comparisons."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import numpy as np
import pandas as pd
import yaml

from scripts.east_fork_landscape import FIVEMILE, HA, ROOT, crop_history, landscape


SOURCES = ROOT / "sources"
STAT = ROOT / "statistical/deterministic"


def ohio_water():
    """Sum complete Ohio field outlet years from USDA ECB-WQ daily depths.

    Returns
    -------
    pandas.DataFrame
        Separate annual precipitation and discharge depths per outlet.
    """
    daily = pd.read_csv(SOURCES / "ecb_wq_daily.csv", index_col="date", parse_dates=["date"])
    if not daily.index.equals(pd.date_range("2015-01-01", "2022-12-31")):
        raise ValueError("Incomplete or duplicated ECB-WQ calendar")
    rows = []
    for site, start in (("B", 2015), ("C", 2021)):
        # B1/B3 and C1/C3 are surface flumes. Even-numbered outlets measure tile flow.
        fields = [site + str(i) for i in range(1, 5)]
        for year, days in daily.loc[str(start):, [site, *fields]].groupby(lambda date: date.year):
            if not np.isfinite(days).all().all() or (days < 0).any().any():
                raise ValueError(f"Incomplete or invalid ECB-WQ depths for {site} {year}")
            sums = days.sum()
            for outlet in fields:
                rows.append(dict(outlet=outlet, year=year, days=len(days),
                                 water_path="surface" if outlet[-1] in "13" else "tile",
                                 precipitation_mm=sums[site], discharge_mm=sums[outlet]))
    return pd.DataFrame(rows)


def footprints():
    """Measure the crop history inside positive parcel and HUC intersections.

    Returns
    -------
    tuple
        HUC coverage and positive host pieces, with only the in-scope crop area marked.
    """
    hucs, pieces, _, mask = landscape()
    history = crop_history(mask, hucs.loc[hucs.huc12 == FIVEMILE].geometry.item())
    repeated = history[history.all_three_years]
    area = repeated.area.groupby(repeated.pid).sum() / HA
    pieces = pieces.drop(columns="geometry").copy()
    pieces["transfer_ha"] = pieces.pid.map(area).fillna(0).where(pieces.huc12 == FIVEMILE, 0.)
    if (pieces.transfer_ha > pieces.candidate_ha + 1e-8).any() or not np.isclose(
            pieces.transfer_ha.sum(), area.sum(), rtol=0, atol=1e-8):
        raise ValueError("The managed crop screen must be nested within Fivemile candidate areas")
    pieces["pid"] = pieces.pid.astype(str)
    return hucs.drop(columns="geometry"), pieces


def references():
    """Give each sampled watershed one balanced two-crop rotation.

    Returns
    -------
    pandas.DataFrame
        Four field means and the equally weighted sensitivity case.
    """
    records = pd.read_csv(SOURCES / "coshocton_surface.csv", dtype={"watershed": str})
    columns = ["runoff_mm", "tn_kg_ha_yr", "tp_kg_ha_yr", "soil_loss_kg_ha_yr"]
    if (len(records) != 8 or set(records.record_id) != set(range(391, 399))
            or not records.years.eq(8).all() or not records.cover_after_soybean.eq("cereal rye").all()
            or not np.isfinite(records[columns]).all().all() or (records[columns] < 0).any().any()
            or set(records.watershed) != {"109", "113", "118", "123"}
            or not records.groupby("watershed").crop.agg(set).map(lambda s: s == {"corn", "soybean"}).all()):
        raise ValueError("Expected two managed crop phases per Coshocton watershed")
    means = records.groupby("watershed")[columns].mean()
    means.loc["pooled"] = means.mean()
    return means


def control_rates():
    """Expand the three uniform rates using the control pathway fractions.

    Returns
    -------
    pandas.DataFrame
        Surface, shallow and deep background rates in kg/ha/yr by pollutant.
    """
    cfg = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    fractions = pd.DataFrame.from_dict(cfg["pollutant_load_rate_pathway_fractions"], orient="index")
    with closing(sqlite3.connect((STAT / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        rates = pd.read_sql_query("SELECT pid, pollutant, value, units FROM input_pollutant_load_rate", db)
    if (not rates.pid.isna().all() or not rates.units.eq("kg/ha/year").all() or len(rates) != 3
            or set(rates.pollutant) != {"TN", "TP", "TSS"} or set(rates.pollutant) != set(fractions.index)
            or not np.isfinite(fractions).all().all() or (fractions < 0).any().any()
            or not np.allclose(fractions.sum(axis=1), 1, rtol=0, atol=1e-12)):
        raise ValueError("Expected the three uniform statistical background rates and complete splits")
    return fractions.mul(rates.set_index("pollutant").value, axis=0)


def prepare_transfer(folder, pieces, rates, pooled):
    """Build a separate statistical formulation with explicit pathway rates.

    Parameters
    ----------
    folder : pathlib.Path
        Fresh directory in the report.
    pieces : pandas.DataFrame
        Source areas and nested managed hectares by parcel and HUC.
    rates : pandas.DataFrame
        Uniform reference rates by pathway.
    pooled : pandas.Series
        Surface-only nutrient means for the managed rotation.
    """
    hosts = pieces.groupby("pid")[["source_ha", "transfer_ha"]].sum()
    if (not np.isfinite(hosts).all().all() or (hosts.source_ha <= 0).any()
            or (hosts.transfer_ha < 0).any() or (hosts.transfer_ha > hosts.source_ha + 1e-8).any()):
        raise ValueError("Invalid transfer area")
    folder.mkdir()
    for asset in ("domain.gpkg", "outlets.gpkg", "parcels.gpkg", "bmp_efficiency.csv"):
        shutil.copyfile(STAT / asset, folder / asset)
    config = yaml.safe_load((STAT / "formulation.yaml").read_text(encoding="utf-8"))
    for name in ("animal_operations", "manure_loading", "feedlot_bmp_cps", "pollutant_load_rate_pathway_fractions"):
        del config[name]
    (folder / "formulation.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    rows = [(None, pol, path, float(value), "D11 control rate")
            for pol, values in rates.iterrows() for path, value in values.items()]
    for pid, host in hosts[hosts.transfer_ha > 0].iterrows():
        share = host.transfer_ha / host.source_ha
        for pol in ("TN", "TP"):
            blended = (1 - share) * rates.loc[pol, "surface"] + share * pooled[pol.lower() + "_kg_ha_yr"]
            rows.append((int(pid), pol, "surface", float(blended), "D10 managed rotation sensitivity"))
    # Replace the aggregate table in the new file only. Its original unique
    # key (pid, pollutant) cannot represent multiple explicit pathways.
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DROP TABLE input_pollutant_load_rate")
        db.execute("""CREATE TABLE input_pollutant_load_rate (
            id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), pollutant TEXT NOT NULL,
            pathway TEXT NOT NULL, value REAL NOT NULL CHECK(value >= 0),
            units TEXT NOT NULL DEFAULT 'kg/ha/year', notes TEXT,
            UNIQUE(pid, pollutant, pathway))""")
        db.execute("""CREATE UNIQUE INDEX ux_load_default ON input_pollutant_load_rate
                      (pollutant, pathway) WHERE pid IS NULL""")
        db.executemany("""INSERT INTO input_pollutant_load_rate (pid, pollutant, pathway, value, notes)
                          VALUES (?, ?, ?, ?, ?)""", rows)
        db.execute("""UPDATE gpkg_contents SET last_change=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                      WHERE table_name='input_pollutant_load_rate'""")
