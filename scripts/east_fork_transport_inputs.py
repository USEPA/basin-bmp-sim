"""Prepare East Fork whole-host sensitivity inputs for the packaged annual evaluator."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import yaml

from scripts.east_fork_balance import ROOT, huc_delivery, sensitivity_copy
from scripts.east_fork_matched import CODES, MATCHED
from scripts.east_fork_source_transfer import STAT
from scripts.east_fork_sources import PLET


STUDIES = ROOT / "science" / "transport"


def _selected_rates(source, destination, control, variant, hosts):
    """Expand default rates and override only selected field and pathway pairs.

    Parameters
    ----------
    source, destination : pathlib.Path
        Original deterministic statistical parcel package and fresh copy.
    control, variant : pandas.DataFrame
        All default rates and one nutrient's alternate split.
    hosts : tuple of str
        Treated whole parcel IDs from the retained reference study.
    """
    shutil.copyfile(source, destination)
    defaults = [(None, r.pollutant, r.pathway, r.rate_kg_ha_yr) for r in control.itertuples()]
    overrides = [(int(pid), r.pollutant, r.pathway, r.rate_kg_ha_yr)
                 for pid in hosts for r in variant.itertuples()]
    with closing(sqlite3.connect(destination)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DROP TABLE input_pollutant_load_rate")
        db.execute("""CREATE TABLE input_pollutant_load_rate (
            id INTEGER PRIMARY KEY, pid INTEGER REFERENCES parcels(pid), pollutant TEXT NOT NULL,
            pathway TEXT NOT NULL, value REAL NOT NULL CHECK(value >= 0),
            units TEXT NOT NULL DEFAULT 'kg/ha/year', UNIQUE(pid, pollutant, pathway))""")
        db.executemany("INSERT INTO input_pollutant_load_rate (pid, pollutant, pathway, value) "
                       "VALUES (?, ?, ?, ?)", defaults + overrides)


def _write(path, data):
    """Write study inputs with relative file references.

    Parameters
    ----------
    path : pathlib.Path
        Destination YAML.
    data : dict
        Native configuration mapping.
    """
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def prepare_variants(folder, paths, hosts):
    """Write portable split and HUC erosion studies without altering either control.

    Parameters
    ----------
    folder : pathlib.Path
        New folder for the shared physical assets and each scientific variant.
    paths : pandas.DataFrame
        Annual per-hectare inputs by case, pollutant and pathway.
    hosts : tuple of str
        Ten ordered whole hosts from the first native uniform comparison.
    """
    if len(hosts) != 10 or len(set(hosts)) != 10:
        raise ValueError("Expected ten distinct treated parcels")
    folder.mkdir(parents=True)
    assets = {}
    for code in CODES:
        strategy = yaml.safe_load((MATCHED / f"strategy_{code}.yaml").read_bytes())
        parcel = strategy["parcel_source"]
        for mapping, key in ((parcel, "path"), (parcel, "domain_path"), (strategy, "cost_table")):
            source = (MATCHED / mapping[key]).resolve()
            mapping[key] = "physical_" + source.name
            if mapping[key] in assets and assets[mapping[key]] != source:
                raise ValueError("Strategies disagree on the shared physical inputs")
            if mapping[key] not in assets:
                shutil.copyfile(source, folder / mapping[key])
                assets[mapping[key]] = source
        _write(folder / f"strategy_{code}.yaml", strategy)
    control = paths[paths.case == "control"]
    for case in [name for name in paths.case.unique() if name != "control"] + ["huc_erosion"]:
        mode = "plet_rusle" if case == "huc_erosion" else "statistical"
        study = yaml.safe_load((STUDIES / f"study_{mode}.yaml").read_bytes())
        evaluation = yaml.safe_load((STUDIES / study["evaluation"]).read_bytes())
        model = yaml.safe_load((STUDIES / evaluation["input_files"]["model_config"]).read_bytes())
        for entry in study["strategies"]:
            entry["strategy"] = Path(entry["strategy"]).name
        for key in ("domain", "outlets", "huc_parameters", "bmp_efficiency"):
            if key in model:
                source = (STUDIES / model[key]).resolve()
                model[key] = mode + "_" + source.name
                if not (folder / model[key]).exists():
                    shutil.copyfile(source, folder / model[key])
        model["parcels"] = f"parcels_{case}.gpkg"
        destination = folder / model["parcels"]
        if case == "huc_erosion":
            sensitivity_copy(PLET / "parcels.gpkg", destination, huc_delivery())
        else:
            del model["pollutant_load_rate_pathway_fractions"]
            _selected_rates(STAT / "parcels.gpkg", destination, control, paths[paths.case == case], hosts)
        evaluation["input_files"]["model_config"] = f"formulation_{case}.yaml"
        study["evaluation"] = f"evaluation_{case}.yaml"
        for kind, cfg in (("formulation", model), ("evaluation", evaluation), ("study", study)):
            _write(folder / f"{kind}_{case}.yaml", cfg)
