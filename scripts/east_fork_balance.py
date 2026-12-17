"""Reconcile a matched East Fork inventory and a HUC-scale delivery sensitivity.

After installing the project, run from the repository root with
`python -m scripts.east_fork_balance OUTPUT_DIRECTORY`. Use --prepare-only
to stop after writing the matched inventory source and six study inputs.
"""
import argparse
from collections import defaultdict
from contextlib import closing
import csv
import logging
from math import fsum, isclose, prod
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

import pandas as pd
import yaml
from shapely import union_all

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.delivery import _load_delivery_ratios
from basin_bmp_sim.config.annual.geopackage_schema import GPKG_DELIVERY_RATIO_TABLES
from basin_bmp_sim.config.annual.spatial import _load_domain, _load_parcels
from basin_bmp_sim.config.annual.settings import resolve_config_paths
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results

ROOT = Path(__file__).resolve().parents[1] / "examples/east_fork"
BALANCE = ROOT / "science/balance"
LOGGER = logging.getLogger(__name__)
SEED = 1234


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
    if destination.exists():
        raise FileExistsError(destination)
    shutil.copyfile(source, destination)
    with closing(sqlite3.connect(destination)) as db, db:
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
        values = {str(pid): ratios[huc]["delivery_ratio"] for pid, huc, cover in rows
                  if cover != "urban"}
        db.executemany("INSERT INTO input_sediment_delivery_ratio (pid,value,units) "
                       "VALUES (?,?,'fraction')", values.items())
    return values


def cover_inventory():
    """Generate the first eligible inventory once for every matched evaluation.

    Returns
    -------
    dict
        Twenty cover crops with deterministic dimensions and prices.
    """
    path = _strategy_path()
    strategy = BMPStrategy(resolve_strategy(read_config(path), path.parent))
    return strategy.generate(1, strategy.worker_seed(1))


def _check(actual, expected, label):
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
        _check(row.get("initial_sdr", 1.), expected_sdr.get(pid, 1.), f"internal delivery on {pid}")
        if row.get("initial_r") is None:
            _check(row["initial_sediment_load_rate_kg_ha_yr"], 0., "non-RUSLE sediment")
            continue
        # The recorded rate already includes delivery. Undo only that step
        # for the gross diagnostic, leaving the sampled erosion multiplier intact.
        delivered = row["initial_sediment_load_rate_kg_ha_yr"]
        _check(row["initial_sediment_delivery_multiplier"], 1., f"delivery multiplier on {pid}")
        delivery = row["initial_sdr"] * row["initial_sediment_delivery_multiplier"]
        if delivery <= 0.:
            raise ValueError(f"Gross erosion cannot be recovered for {pid}")
        gross = delivered / delivery
        # Independent dimensional check only. No reconstructed rate feeds
        # either the delivered masses or the outlet response.
        factors = prod(row["initial_" + k] for k in ("r", "k", "ls", "c", "p"))
        _check(gross, factors * 907.18474 / .40468564224 * row["initial_sediment_multiplier"],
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


def summarize(values, tables, areas, operations, fractions, expected_sdr):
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
        _check(outlet["baseline"], baseline, pol + " baseline")
        _check(outlet["scenario"], final, pol + " final")
        _check(baseline - final, removed, pol + " treatment")
        _check(-outlet["change"], removed, pol + " reported change")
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
                _check(urban + bound, surface, "urban plus eroded sediment")
        else:
            # Aggregate statistical background excludes separate surface AFO sources.
            split = fractions.get(pol, fractions)
            surface = background * split["surface"]
            subsurface = background * fsum(v for k, v in split.items() if k != "surface")
            gross = bound = urban = None
        _check(surface + subsurface, background, pol + " background")
        rows.append(dict(pollutant=pol, background_surface_kg_yr=surface,
                         background_subsurface_kg_yr=subsurface, background_kg_yr=background,
                         direct_feedlot_kg_yr=direct, manure_field_kg_yr=manure,
                         gross_erosion_component_kg_yr=gross, delivered_erosion_component_kg_yr=bound,
                         urban_surface_kg_yr=urban, baseline_export_kg_yr=outlet["baseline"],
                         treatment_kg_yr=-outlet["change"], scenario_export_kg_yr=outlet["scenario"]))
    return rows


def _strategy_path():
    """Use the same physical definition as the standalone statistical control.

    Returns
    -------
    pathlib.Path
        Source strategy YAML for all six cases.
    """
    return (BALANCE / read_config(BALANCE / "study.yaml")["strategies"][0]["strategy"]).resolve(strict=True)


def _generate(inputs):
    """Generate the framework source once and select its first inventory.

    Parameters
    ----------
    inputs : pathlib.Path
        New directory for this comparison's shared inputs.

    Returns
    -------
    dict
        First physical inventory verified against its manifest.
    """
    inputs.mkdir()
    source = inputs / "cover"
    generate_inventories(_strategy_path(), source)
    _, hashes, _ = inventory_source(source)
    inventory, _ = read_inventory(source, 1, hashes)
    if inventory["bmp_count"] != 20 or any(p["cps"] != 340 for p in inventory["placements"]):
        raise ValueError("Expected 20 cover crop placements")
    return inventory


def _prepare(inputs, folder, ratios):
    """Copy the scientific assets into a portable study and set its delivery input.

    Parameters
    ----------
    inputs : pathlib.Path
        Parent of the shared cover inventory directory.
    folder : pathlib.Path
        Distributed scientific formulation and assets.
    ratios : dict or None
        Optional HUC delivery adjustment for PLET/RUSLE.

    Returns
    -------
    tuple
        Study input directory, delivery label and expected internal ratios by PID.
    """
    delivery = "huc_area" if ratios is not None else "unit_control"
    name = f"{folder.parent.name}_{folder.name}_{delivery}"
    case = inputs / name
    case.mkdir()
    model = read_config(folder / "formulation.yaml")
    if ratios is not None and model["load_generation"]["mode"] != "plet_rusle":
        raise ValueError("The erosion sensitivity requires PLET/RUSLE")
    expected = {}
    files = [model[key] for key in ("domain", "outlets", "parcels", "bmp_efficiency",
                                    "animal_operations", "huc_parameters") if key in model]
    files.append(model["manure_loading"]["excretion_factors"])
    for filename in files:
        if Path(filename).name != filename:
            raise ValueError("Balance studies require the distributed local scientific assets")
        if ratios is not None and filename == model["parcels"]:
            expected = sensitivity_copy(folder / filename, case / filename, ratios)
        else:
            shutil.copyfile(folder / filename, case / filename)
    shutil.copyfile(folder / "formulation.yaml", case / "formulation.yaml")
    study = read_config(BALANCE / "study.yaml")
    study["strategies"] = [dict(name="cover_20", inventory_source="../cover")]
    evaluation = read_config(BALANCE / "evaluation.yaml")
    evaluation["input_files"]["model_config"] = "formulation.yaml"
    for path, config in (("study.yaml", study), ("evaluation.yaml", evaluation)):
        (case / path).write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return case, delivery, expected


def _read_case(case, delivery, expected, inventory, folder):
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
    rows = summarize(record["values"], record["diagnostics"]["tables"], areas, operations,
                     cfg.get("pollutant_load_rate_pathway_fractions"), expected)
    return [dict(formulation=folder.parent.name, parameterization=folder.name, delivery=delivery,
                 science_seed=result.configuration["evaluation_base_seed"], evaluation_seed=record["evaluation_seed"],
                 inventory_seed=inventory["seed"], inventory_sha256=record["inventory_sha256"],
                 parcel_count=len(areas), source_ha=union_ha, domain_ha=domain_ha,
                 domain_coverage_pct=100 * union_ha / domain_ha,
                 placements=inventory["bmp_count"], cost_usd=inventory["total_cost_usd"], **row)
            for row in rows]


def evaluate_case(folder, inventory, ratios=None):
    """Run a standalone balance check against the first distributed cover inventory.

    Parameters
    ----------
    folder : pathlib.Path
        Original formulation directory.
    inventory : dict
        First inventory of the shared cover crop strategy.
    ratios : dict or None, optional
        HUC delivery adjustment for PLET/RUSLE.

    Returns
    -------
    list of dict
        Mass balance per pollutant from the temporary study.
    """
    with TemporaryDirectory() as work:
        inputs = Path(work) / "inputs"
        if _generate(inputs) != inventory:
            raise ValueError("Expected the first distributed cover crop inventory")
        case, delivery, expected = _prepare(inputs, folder, ratios)
        run_study(case / "study.yaml", inputs.parent / case.name)
        return _read_case(case, delivery, expected, inventory, folder)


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


def run(out, *, prepare_only=False):
    """Prepare six replayable studies and optionally retain their runs and source balances.

    Parameters
    ----------
    out : pathlib.Path
        New destination for inputs and completed framework studies.
    prepare_only : bool, optional
        Stop after preparing the inputs, including the shared physical inventory.
    """
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    inputs = out / "inputs"
    inventory = _generate(inputs)
    ratios = huc_delivery()
    _write_csv(out / "huc_delivery.csv", list(ratios.values()))
    rows = []
    for mode in ("deterministic", "stochastic"):
        for model in ("statistical", "plet_rusle"):
            folder = ROOT / model / mode
            for sensitivity in ((None, ratios) if model == "plet_rusle" else (None,)):
                case, delivery, expected = _prepare(inputs, folder, sensitivity)
                if not prepare_only:
                    run_study(case / "study.yaml", out / case.name)
                    rows.extend(_read_case(case, delivery, expected, inventory, folder))
    if not prepare_only:
        _write_csv(out / "source_balance.csv", rows)


def main():
    """Write matched study inputs and, by default, run the six annual cases."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    run(args.output_directory, prepare_only=args.prepare_only)


if __name__ == "__main__":
    main()
