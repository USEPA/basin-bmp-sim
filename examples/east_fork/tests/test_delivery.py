"""Check delivery in the East Fork example."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely import box

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from examples.east_fork.tools.delivery import (
    CASES,
    STAT,
    STUDIES,
    _outlets,
    _ranks,
    collect_transport,
    crop_partition,
    ef4_area,
    factors,
    pathway_cases,
    practice_responses,
    prepare_crop_delivery,
    prepare_transport,
    read_model_comparison,
)
from examples.east_fork.tools.enrollment import (
    MATCHED,
    VARIANTS,
    _index,
    _inputs,
    paired_inventories,
    prepare_matched,
)
from examples.east_fork.tools.land import ACRE_HA, CRS, HA
from examples.east_fork.tools.rates import quantile_mean
from examples.east_fork.tools.records import CODES, PLET, huc_delivery


def test_matched_definitions(tmp_path):
    """Check all six independent study configurations and mean loading inputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Independent study preflight destinations.
    """
    for model, cases in VARIANTS.items():
        for case in cases:
            name = f"{model}_{case}"
            source = MATCHED / f"study_{name}.yaml"
            _, _, plan, _, factory = prepare_study(source, tmp_path / name)
            assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
            assert plan["execution"]["retention"] == "detailed"
            assert [Path(s["strategy"]) for s in plan["strategies"]] == [
                MATCHED / f"strategy_{code}.yaml" for code in CODES]
            evaluation = read_config(MATCHED / read_config(source)["evaluation"])
            assert evaluation["parameters"] == {"bmp_fail_rate": 0., "feedlot_practice_codes": []}
            assert evaluation["diagnostics"] and evaluation["evaluation_base_seed"] == 901

    stochastic = MATCHED.parents[1] / "statistical/stochastic/parcels.gpkg"
    with closing(sqlite3.connect(stochastic.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        expected = {row["pollutant"]: quantile_mean(dict(row))
                    for row in db.execute("SELECT * FROM input_pollutant_load_rate")}
    with closing(sqlite3.connect((MATCHED / "parcels_mean.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        assert dict(db.execute("SELECT pollutant, value FROM input_pollutant_load_rate")) == expected


def test_matched_generator_and_replay(tmp_path):
    """Reproduce the ten original sites and ensure replay preserves physical records.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New input and saved-inventory locations.
    """
    plans = paired_inventories(1)
    expected = "1822 1470 2509 2541 1519 609 2351 305 2506 2563".split()
    for inv, code in zip(plans, CODES, strict=True):
        assert [p["pid"] for p in inv["placements"]] == expected
        assert {p["cps"] for p in inv["placements"]} == {code}
    assert plans[0]["total_cost_usd"] == 11453.75
    with pytest.raises(ValueError, match="Incomplete"):
        _index(plans[:-1])

    # A saved booking can differ from today's schedule, even on the same fields.
    plans[0]["placements"][0]["cost_usd"] += 1.
    plans[0]["total_cost_usd"] += 1.
    saved = tmp_path / "inventories.json"
    saved.write_text(json.dumps(plans), encoding="utf-8")
    prepare_matched(tmp_path / "replay", replay=saved)
    folder = tmp_path / "replay" / "inputs"
    for inv, code in zip(plans, CODES, strict=True):
        source = load_inventory_source(folder / f"cps_{code}")
        assert source.read_inventory(1)[0] == inv


def test_resized_matched_prices(tmp_path):
    """Check the gross FY 2025 rates on both draws of each native strategy.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary definitions and generated inventories.
    """
    folder = tmp_path / "resized"
    _inputs(folder, 2, None)
    for code in CODES:
        strategy = read_config(folder / f"strategy_{code}.yaml")
        assert strategy["n_realizations"] == 2
        assert Path(strategy["cost_table"]) == MATCHED.parents[1] / "statistical/stochastic/bmp_cost.csv"
        active, = (p for p in strategy["practices"] if p["weight"] > 0)
        assert active["cps"] == code
        source = load_inventory_source(folder / f"cps_{code}")
        gross = {329: 23.07, 340: 83.80, 590: 32.07}[code]
        for draw in (1, 2):
            inventory, _ = source.read_inventory(draw)
            for p in inventory["placements"]:
                charge = gross * p["design"]["cost_quantity_ha"] / ACRE_HA
                assert p["cost_usd"] == pytest.approx(round(charge, 2))


def test_shared_matched_grid(tmp_path):
    """Keep 24 draw identities per practice and share them across all six studies.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh directory for standalone ensembles.
    """
    output = tmp_path / "paired"
    pairs = prepare_matched(output)
    assert len(pairs) == 6
    for study, destination in pairs:
        _, _, plan, _, _ = prepare_study(study, destination)
        assert [s["name"] for s in plan["strategies"]] == [f"cps_{code}" for code in CODES]
        for row in plan["strategies"]:
            assert row["inventory_ids"] == list(range(1, 25))
            assert Path(row["inventory_source"]) == output / "inputs" / row["name"]
    with pytest.raises(ValueError, match="positive"):
        prepare_matched(output, 0)


def test_disjoint_tile_partition():
    """Keep the untiled remainder and never credit the flagged hectares twice."""
    fields = pd.DataFrame(dict(pid=["101", "103"], huc12=["a", "b"], harsha_screen=["mixed", "upstream"],
                               candidate_ha=[1., 1.], tile_crop_ha=[.3, 0.]))
    mask = gpd.GeoDataFrame(dict(row_id=[0, 1]), crs=32617,
                            geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)])
    tiled = gpd.GeoDataFrame(dict(row_id=[0]), crs=32617, geometry=[box(50, 0, 80, 100)])
    units = crop_partition(fields, mask, tiled)
    assert len(units) == 3
    assert units.area.sum() == 20000
    assert units.loc[units.tiled].area.sum() == 3000
    assert units.loc[units.tiled, "host_pid"].item() == "101"


def test_native_mixed_delivery(tmp_path):
    """Recover all reported passage values from one standard, single-constituent study.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    """
    units = gpd.read_file(STAT / "parcels.gpkg", layer="parcels")[["geometry"]].iloc[:3].copy()
    units["pid"] = [1, 2, 3]
    units["harsha_screen"] = ["upstream", "mixed", "bypass"]
    units["tiled"] = [False, True, False]
    cases = pathway_cases()
    chosen = cases[(cases.pollutant == "TP") & cases.case.isin(["control", "tile_high"])]
    inputs = tmp_path / "inputs"
    coefficients = factors()
    studies = prepare_crop_delivery(inputs, units, chosen, coefficients)
    assert set(studies) == {"TP_control", "TP_control_no_deep", "TP_tile_high",
                            "TP_tile_high_no_deep", "TP_tile_high_mapped"}
    table = pd.read_csv(inputs / "efficiency_TP_no_deep.csv")
    assert table.loc[table.pathway == "deep subsurface", "value"].eq(0).all()
    assert table.loc[table.pathway == "shallow subsurface", "value"].lt(0).any()
    with closing(sqlite3.connect(inputs / "parcels_TP_tile_high_mapped.gpkg")) as db:
        shallow = db.execute("SELECT value FROM input_pollutant_load_rate "
                             "WHERE pathway='shallow subsurface' ORDER BY pid").fetchall()
        assert [row[0] for row in shallow] == pytest.approx([.52, 1.3 * .96, .52])

    output = tmp_path / "study"
    run_study(inputs / "study_TP_control.yaml", output)
    data = load_retained_stream_results(output / "runs/cps_340")
    record, = data.records
    ids = data.inventories[1]["placements"]
    field = {p["pid"]: -effect["changes"]["TP_export"]["field"]
             for p, effect in zip(ids, record["bmp_impacts"], strict=True)}
    assert set(field) == {"1", "2", "3"}
    changes = {oid: -state["change"] for oid, state in record["values"]["TP_export"].items()}
    assert changes["field"] == pytest.approx(sum(field.values()))
    assert changes["regional"] == pytest.approx(changes["field"] * coefficients.at["TP", "ceap_ratio"])
    assert changes["reach"] == pytest.approx(changes["field"] * coefficients.at["TP", "one_day_passage"])
    for via in (0, 1):
        inlet = field["1"] + via * field["2"]
        bypass = field["3"] + (1 - via) * field["2"]
        assert changes[f"inlet_{via}"] == pytest.approx(inlet)
        assert changes[f"bypass_{via}"] == pytest.approx(bypass)
        dam = inlet * coefficients.at["TP", "central"]
        assert changes[f"dam_central_{via}"] == pytest.approx(dam)
        assert changes[f"downstream_central_{via}"] == pytest.approx(dam + bypass)


def test_distinct_nutrient_denominators():
    """Check waterborne N and the two monitored P paths with and without a deep reserve."""
    cases = pathway_cases()
    totals = cases.groupby(["pollutant", "case"]).rate_kg_ha_yr.sum()
    for pol, rate in (("TN", 25.), ("TP", 1.3), ("TSS", 250.)):
        np.testing.assert_allclose(totals.loc[pol], rate)
    splits = cases.pivot(index=["pollutant", "case"], columns="pathway", values="fraction")
    np.testing.assert_allclose(splits.sum(axis=1), 1.)
    assert (splits >= 0).all().all()
    assert splits.at[("TN", "ceap_split"), "surface"] == pytest.approx(13.9 / 29.4)
    assert splits.at[("TN", "ceap_deep"), "shallow subsurface"] == 0
    assert splits.at[("TP", "tile_high"), "shallow subsurface"] == pytest.approx(.96)
    assert splits.at[("TP", "tile_reserve"), "shallow subsurface"] == pytest.approx(.69 * .7)
    assert splits.at[("TSS", "control"), "surface"] == 1.


def test_separate_boundaries():
    """Apply the field-to-HUC comparison to reduction columns and check hydraulic units."""
    table = factors()
    np.testing.assert_allclose(table.loc[["TN", "TP", "TSS"], "ceap_ratio"],
                               [3129 / 5000, 594 / 1520, 449 / 1170])
    np.testing.assert_allclose(table.hydraulic_m_yr, 37.3182444)
    np.testing.assert_allclose(table.loc[["TN", "TP", "TSS"], "central"],
                               [.917468, .913963, .543062], atol=1e-6)
    assert table.at["TN", "one_day_passage"] == pytest.approx(np.exp(-.375))
    assert (table.low_v > table.high_v).all()


def test_mixed_drainage_and_signed_changes():
    """Keep bypass sources intact and allow an increased upstream load."""
    values = factors().loc["TP"].copy()
    for passage, mixed, upstream, expected in [(0., 0, 10., 12.), (0., 1, 10., 8.),
                                              (1., 1, 10., 22.), (.5, 0, -10., 7.)]:
        values["central"] = passage
        key = f"downstream_central_{mixed}"
        weighted = sum(_outlets(screen, values, True)[key] * mass
                       for screen, mass in (("upstream", upstream), ("mixed", 4.), ("bypass", 8.)))
        assert weighted == expected
    for invalid in (-.01, 1.01, np.nan):
        values["central"] = invalid
        with pytest.raises(ValueError, match="passage"):
            _outlets("upstream", values, True)


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    """Rebuild the experiment once using the distributed data.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Temporary output factory.

    Returns
    -------
    pathlib.Path
        Verified fresh directory.
    """
    out = tmp_path_factory.mktemp("delivery") / "transport"
    files = prepare_transport(out)
    assert len(files) == 34
    for source, destination in files:
        run_study(source, destination)
    collect_transport(out)
    with pytest.raises(FileExistsError):
        prepare_transport(out)
    return out


def test_field_geometry_and_stations(report):
    """Screen partial hosts and keep the Fivemile station ambiguity visible.

    Parameters
    ----------
    report : pathlib.Path
        Rebuilt transport results.
    """
    assert len(pd.read_csv(report / "ef4_area.csv")) == 36
    inventory = json.loads((report / "inventories.json").read_text(encoding="utf-8"))
    assert len(inventory) == 3
    hosts = {tuple(p["pid"] for p in inv["placements"]) for inv in inventory}
    assert len(hosts) == 1
    fields = pd.read_csv(report / "selected_fields.csv", dtype={"pid": str})
    assert set(fields.pid) == set(hosts.pop()) and len(fields) == 12 and fields.pid.nunique() == 10
    np.testing.assert_allclose([fields.source_ha.sum(), fields.candidate_ha.sum(), fields.tile_crop_ha.sum()],
                               [200.91747, 162.00319, 25.41963], atol=.002)
    assert (fields.tile_crop_ha <= fields.candidate_ha + 1e-8).all()
    hucs = pd.read_csv(report / "huc_screen.csv", dtype={"huc12": str}).set_index("huc12")
    assert hucs.harsha_screen.value_counts().to_dict() == {"upstream": 11, "mixed": 1, "bypass": 6}
    assert hucs.at["050902021203", "harsha_screen"] == "mixed"
    upstream = hucs.loc[hucs.harsha_screen == "upstream", "huc_in_domain_ha"].sum()
    assert upstream < 342 * 640 * .40468564224 < upstream + hucs.at["050902021203", "huc_in_domain_ha"]
    assert hucs.at["050902021102", "tile_crop_ha"] == pytest.approx(437.50, abs=.01)
    assert hucs.at["050902021102", "ohio_epa_table8"] == "EFI"
    assert "ELI" in hucs.at["050902021102", "scope"]
    np.testing.assert_allclose([hucs.predicted_tile_ha.sum(), hucs.tile_crop_ha.sum()],
                               [11650.59651, 9182.57932], atol=.01)


def test_monitoring_evidence_and_groups():
    """Keep observed chemistry separate from the provisional crop memberships."""
    root = STAT.parents[1]
    folder = root / "data/monitoring"
    sites = pd.read_csv(folder / "stations.csv", dtype=str).set_index("key")
    assert pd.isna(sites.at["headwater", "ohio_id"])
    assert sites.at["blue_sky_upper", "ohio_id"] == "301895"
    assert sites.at["blue_sky_lower", "ohio_id"] == "M04S49"
    assert sites.at["blue_sky_lower", "ord_id"] == "FVC"
    assert sites.at["blue_sky_lower", "datum"] == "NAD27"
    samples = pd.read_csv(folder / "chemistry_2012.csv")
    tp = samples.pivot(index="date", columns="ohio_id", values="tp_mg_l")
    assert tp.shape == (6, 2) and (tp["301895"] < tp["M04S49"]).all()
    assert tp.median().to_dict() == pytest.approx({"301895": .3705, "M04S49": .437})
    assert samples.nox_qualifier.eq("<").sum() == 1
    assert samples.tss_qualifier.eq("<").sum() == 7

    package = folder / "reporting.gpkg"
    with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS source", ((STAT / "parcels.gpkg").as_uri() + "?mode=ro",))
        db.execute("ATTACH DATABASE ? AS crop", ((root / "equal_budget/parcels.gpkg").as_uri() + "?mode=ro",))
        for table in ("parcels", "input_pollutant_load_rate"):
            assert db.execute(f"SELECT * FROM main.{table} ORDER BY pid").fetchall() == db.execute(
                f"SELECT * FROM crop.{table} ORDER BY pid"
            ).fetchall()
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='outlet_stats'").fetchall()
        groups = {}
        for pid, oid in db.execute("SELECT pid, oid FROM parcel_outlets"):
            groups.setdefault(oid, set()).add(pid)
        for label, node in (("upper", 2331), ("middle", 2361), ("lower", 1500)):
            # Follow all parent links before restricting membership to the crop footprint.
            rows = db.execute("""
                WITH RECURSIVE upstream(pid) AS (
                    SELECT ? UNION SELECT d.pid FROM source.parcel_down d
                    JOIN upstream u ON d.pid_down = u.pid
                )
                SELECT pid FROM upstream JOIN crop.parcels USING(pid)
            """, (node,))
            assert groups[label] == {pid for pid, in rows}
        assert groups["upper"] < groups["middle"] < groups["lower"] < groups["all_crops"]
        assert groups["added_middle"] == groups["middle"] - groups["upper"]
        assert groups["added_lower"] == groups["lower"] - groups["middle"]
        assert groups["other_crops"] == groups["all_crops"] - groups["lower"]
        assert groups["all_crops"] == {pid for pid, in db.execute("SELECT pid FROM main.parcels")}
        assert groups["lower"] == {pid for pid, in db.execute("SELECT pid FROM lower_340 WHERE cps=340")}
    assert [len(groups[k]) for k in ("upper", "middle", "lower", "all_crops")] == [35, 61, 75, 309]


def test_monitoring_source_accounting(tmp_path):
    """Check overlapping boundaries, shared draws and the restricted cover crop program.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh comparison output directory.
    """
    out = tmp_path / "monitoring"
    root = STAT.parents[1]
    run_study(root / "monitoring/study.yaml", out)
    # The short three-program configuration stays as a reporting regression.
    reference = tmp_path / "single_outlet"
    run_study(root / "fivemile/study.yaml", reference)
    pair = read_config(root / "monitoring/evaluation.yaml")["targets"]
    triple = read_config(root / "equal_budget/evaluation.yaml")["targets"]
    assert pair == [dict(t, location="all_crops") for t in triple[:2]]
    assert [(t["metric"], t["operator"], t["threshold"]) for t in triple] == [
        ("TN_export", "<=", -2000), ("TP_export", "<=", -100), ("TSS_export", "<=", -40000)]
    successes = {}
    package = root / "data/monitoring/reporting.gpkg"
    with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as db:
        eligible = {str(pid) for pid, in db.execute("SELECT pid FROM lower_340")}
    paired = {}
    for name in ("uniform_budget_329", "uniform_budget_340", "uniform_budget_590", "lower_only_340"):
        result = load_retained_stream_results(out / "runs" / name)
        assert len(result.records) == 16
        if name != "lower_only_340":
            original = load_retained_stream_results(reference / "runs" / name)
            for x, y in zip(result.records, original.records, strict=True):
                for key in ("realization_id", "parameter_set_id", "replicate_id", "evaluation_seed",
                            "inventory_sha256", "inventory_seed", "total_cost_usd"):
                    assert x[key] == y[key]
                for metric, values in x["values"].items():
                    assert values["all_crops"] == pytest.approx(y["values"][metric]["1"], abs=1e-7)
        # Compare targets on each row, then on means within each plan and parameter set.
        grid = np.array([[r["values"][t["metric"]]["all_crops"]["change"]
                          for t in triple] for r in result.records])
        limits = np.array([t["threshold"] for t in triple])
        grouped = grid.reshape(8, 2, 3).mean(axis=1)
        successes[name] = tuple((g[:, :k] <= limits[:k]).all(axis=1).sum()
                                for g in (grid, grouped) for k in (2, 3))
        for plan in result.inventories.values():
            assert plan["stop_reason"] == "budget_limit" and plan["total_cost_usd"] <= 87990
            if name == "lower_only_340":
                assert {p["pid"] for p in plan["placements"]} <= eligible
        for record in result.records:
            for metric, values in record["values"].items():
                for loc, value in values.items():
                    key = (record["evaluation_seed"], metric, loc)
                    assert value["baseline"] == paired.setdefault(key, value["baseline"])
                for q in ("baseline", "scenario", "change"):
                    for a, b, total in (("upper", "added_middle", "middle"),
                                        ("middle", "added_lower", "lower"),
                                        ("lower", "other_crops", "all_crops")):
                        assert values[a][q] + values[b][q] == pytest.approx(values[total][q], abs=1e-7)
                if name == "lower_only_340":
                    assert abs(values["other_crops"]["change"]) < 1e-9
    assert len(paired) == 16 * 3 * 7
    assert successes == {
        "uniform_budget_329": (16, 16, 8, 8),
        "uniform_budget_340": (11, 11, 5, 5),
        "uniform_budget_590": (16, 0, 8, 0),
        "lower_only_340": (7, 7, 3, 3),
    }


def test_pathway_and_delivery_experiments(report):
    """Verify the signed response, contrasted areas and separate reporting boundaries.

    Parameters
    ----------
    report : pathlib.Path
        Rebuilt transport results.
    """
    table = pd.read_csv(report / "evaluator.csv")
    assert len(table) == 48
    np.testing.assert_allclose(table.baseline_kg_yr - table.scenario_kg_yr, table.reduction_kg_yr, atol=1e-6)
    frame = pd.read_csv(report / "tile_comparison.csv").set_index(["case", "cps"])
    high = frame.loc[("tile_high", 329)]
    mapped = 25.41963 * 1.3 * (.04 * .50 - .96 * .05) + (162.00319 - 25.41963) * .1768
    assert high.mapped_kg_yr == pytest.approx(mapped, abs=.001)
    assert high.all_crop_as_tiled_kg_yr < 0 < high.mapped_kg_yr
    transfer = pd.read_csv(report / "transfers.csv").set_index(["case", "cps", "pollutant"])
    cover = transfer.loc[("control", 340, "TP")]
    assert cover.crop_kg_yr == pytest.approx(162.00319 * .2275, abs=.001)
    assert cover.ceap_huc8_kg_yr == pytest.approx(cover.crop_kg_yr * 594 / 1520)
    assert cover.no_deep_kg_yr == pytest.approx(162.00319 * 1.3 * .16, abs=.001)
    assert set(transfer.formulation) == {"statistical"}
    for case, leader in [("ceap_shallow", 340), ("ceap_deep", 590)]:
        assert transfer.loc[case].xs("TN", level="pollutant").crop_kg_yr.idxmax() == leader
    lake = pd.read_csv(report / "harsha.csv")
    central = lake[(lake.cps == 340) & (lake.pollutant == "TP") & (lake.coefficient == "central")]
    np.testing.assert_allclose(central.inlet_kg_yr + central.bypass_kg_yr, cover.crop_kg_yr)
    np.testing.assert_allclose(central.downstream_kg_yr, central.inlet_kg_yr * .913963 + central.bypass_kg_yr,
                               atol=.0001)


def test_only_sediment_and_attached_nutrients_receive_sdr(report):
    """Ensure the PLET sediment factor appears once and leaves other pathways alone.

    Parameters
    ----------
    report : pathlib.Path
        Rebuilt transport results.
    """
    frame = pd.read_csv(report / "components.csv")
    plet = frame[frame.formulation == "plet_rusle"].set_index(["case", "pid", "cps", "pollutant", "component"])
    unit = plet.loc["unit_erosion"].sort_index()
    huc = plet.loc["huc_erosion"].sort_index()
    bound = huc.index.get_level_values("component") == "bound"
    assert unit.index.equals(huc.index) and len(unit) == 270
    assert huc.internal_factor[bound].between(.12, .17).all()
    assert huc.internal_factor[~bound].eq(1.).all()
    assert huc.loc[huc.pathway == "subsurface", "reduction_kg_yr"].eq(0.).all()
    for col in ("baseline_kg_yr", "reduction_kg_yr", "scenario_kg_yr"):
        np.testing.assert_allclose(huc[col], unit[col] * huc.internal_factor, atol=1e-7)


def test_retained_transport_footprints(report):
    """Trace treatment totals and keep each crop study separate from the whole hosts.

    Parameters
    ----------
    report : pathlib.Path
        Full transport output including native run manifests.
    """
    assert len(list((report / "whole").glob("*/study_manifest.json"))) == 10
    assert len(list((report / "crop_studies/runs").glob("*/study_manifest.json"))) == 24
    pairs = pd.read_csv(report / "evaluator.csv")
    hosts = pd.read_csv(report / "host_impacts.csv")
    assert len(hosts) == 480 and hosts.pid.nunique() == 10
    assert pairs.groupby("cps").inventory_sha256.nunique().eq(1).all()
    assert pairs.strategy.eq("cps_" + pairs.cps.astype(str)).all()
    keys = ["case", "cps", "pollutant"]
    assert not hosts.duplicated([*keys, "pid"]).any()
    totals = hosts.groupby(keys).reduction_kg_yr.sum()
    np.testing.assert_allclose(totals, pairs.set_index(keys).sort_index().reduction_kg_yr, atol=1e-7)


def test_untreated_contribution_cancels_in_paired_mass_only():
    """Separate the effects of an extra tributary and downstream attenuation."""
    inventory = BMPStrategy({
        "schema_version": 1, "base_seed": 33, "n_realizations": 1, "max_placements": 1,
        "deterministic_design": True, "practices": [{"cps": 340, "weight": 1}],
        "parcels": [
            dict(pid="A", area_ha=100., perim_m=4000., weight=1, eligible_cps=[340]),
            dict(pid="B", area_ha=200., perim_m=6000., weight=0, eligible_cps=[]),
        ],
    }).generate(1, 33)
    # A receives a cover crop. B is an independent tributary with a new load
    # draw per realization. Compare their separate gauges with the confluence.
    a = dict(ndr_f_to_s=.8, ndr_s_to_o=.5, sdr_f_to_s=.4, sdr_s_to_o=.3)
    b = dict(ndr_f_to_s=.5, ndr_s_to_o=.6, sdr_f_to_s=.2, sdr_s_to_o=.4)
    inputs = PreparedAnnualInputs(
        parcel_ids=("A", "B"), pid_to_index={"A": 0, "B": 1}, pollutants=("TN", "TP", "TSS"),
        parcel_area_ha=(100., 200.), parcel_perim_m=(4000., 6000.), parcel_up_idxs=((), ()),
        outlet_oids=("A_only", "B_only", "both", "below"),
        parcel_out_oids=(("A_only", "both", "below"), ("B_only", "both", "below")),
        outlet_target_map={}, outlet_mean_map={},
        delivery_coeffs={
            ("A", "A_only"): a, ("A", "both"): a, ("B", "B_only"): b, ("B", "both"): b,
            ("A", "below"): dict(a, ndr_s_to_o=.25, sdr_s_to_o=.15),
            ("B", "below"): dict(b, ndr_s_to_o=.3, sdr_s_to_o=.2),
        },
        load_generation_mode="statistical", bmp_cps=(340,), pathway_names=("surface",),
        pollutant_load_rate_is_aggregate=True, pollutant_load_rate_pathway_fractions={"surface": 1.},
        pollutant_load_rate_stats=(
            ({"value": 25.}, {"value": 1.3}, {"value": 250.}),
            ({"min": 5., "max": 30.}, {"min": .5, "max": 2.}, {"min": 100., "max": 500.}),
        ),
        bmp_efficiency_stats={340: tuple({"surface": {"value": e}} for e in (.35, .40, .60))},
    )
    extra = []
    for seed in (42, 1234):
        values, impacts = evaluate_annual_inventory(
            {"bmp_fail_rate": 0.}, inputs, inventory, np.random.default_rng(seed),
            logging.getLogger(__name__), attributed_impacts=True,
        )
        extra.append(values["TN_export"]["B_only"]["baseline"])
        # Multiply rates by hectares and both delivery factors to get A's
        # baseline and the bounds on B's contribution in kg/yr.
        for metric, baseline, fraction, lower, upper in (
            ("TN_export", 1000., .35, 300., 1800.),
            ("TP_export", 52., .40, 30., 120.),
            ("TSS_export", 3000., .60, 1600., 8000.),
        ):
            gauges = values[metric]
            outside = gauges["B_only"]["baseline"]
            assert lower <= outside <= upper
            assert gauges["B_only"]["scenario"] == pytest.approx(outside)
            assert gauges["A_only"]["baseline"] == pytest.approx(baseline)
            for stage in ("baseline", "scenario"):
                assert gauges["both"][stage] == pytest.approx(gauges["A_only"][stage] + outside)
                assert gauges["below"][stage] == pytest.approx(gauges["both"][stage] / 2)
            reduction = gauges["both"]["baseline"] - gauges["both"]["scenario"]
            assert reduction == pytest.approx(baseline * fraction)
            assert reduction / gauges["both"]["baseline"] < fraction
            # Additional retention on the treated route changes the benefit.
            assert gauges["below"]["baseline"] - gauges["below"]["scenario"] == pytest.approx(reduction / 2)
            assert impacts[0]["changes"][metric] == pytest.approx({
                "A_only": -reduction, "B_only": 0., "both": -reduction, "below": -reduction / 2,
            })
    assert extra[0] != extra[1]


def test_rank_tolerance():
    """Avoid splitting numerical ties or merging genuine differences."""
    assert _ranks(pd.Series([1., 1. + 1e-11, 1. - 2e-9])).tolist() == [1, 1, 3]
    assert _ranks(pd.Series([-0.1, 0., 0.2])).tolist() == [3, 2, 1]


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    """Rebuild both native controls and two intermediate cases once.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Scratch directory for the detailed runs.

    Returns
    -------
    pandas.DataFrame
        Deterministic whole-parcel comparisons.
    """
    output = tmp_path_factory.mktemp("models")
    for case in CASES:
        run_study(STUDIES / f"study_{case}.yaml", output / case)
    return read_model_comparison(output)


def test_equal_hosts_and_source_masses(models):
    """Check the shared land, annual mass and distinct PLET/RUSLE source reconstruction.

    Parameters
    ----------
    models : pandas.DataFrame
        Matched control results.
    """
    assert len(models) == 36 and not models.duplicated(["case", "pollutant", "cps"]).any()
    assert models.host_ids.nunique() == 1 and len(set(models.host_ids.iloc[0].split("|"))) == 10
    np.testing.assert_allclose(models.host_ha, 200.917470, rtol=0, atol=.00001)
    np.testing.assert_allclose(models.surface_kg_yr * models.surface_efficiency, models.surface_reduction_kg_yr)
    np.testing.assert_allclose(models.surface_reduction_kg_yr + models.subsurface_reduction_kg_yr,
                               models.reduction_kg_yr)
    assert models.loc[models.case != "statistical", "subsurface_reduction_kg_yr"].eq(0).all()
    n = models[(models.formulation == "statistical") & (models.pollutant == "TN")]
    np.testing.assert_allclose(n.surface_kg_yr, 7.5 * n.host_ha)
    np.testing.assert_allclose(n.subsurface_kg_yr, 17.5 * n.host_ha)
    plet = models[models.formulation == "plet_rusle"]
    assert plet.case.eq("plet_rusle").all() and len(plet) == 9
    for pol, expected in (("TN", 3058.05551), ("TP", 1018.08018), ("TSS", 1472965.94687)):
        np.testing.assert_allclose(plet.loc[plet.pollutant == pol, "surface_kg_yr"], expected, rtol=1e-7)
    assert plet.loc[plet.pollutant == "TN", "subsurface_kg_yr"].min() > 900


def test_one_change_at_a_time(models):
    """Check where rankings change and preserve tied phosphorus responses.

    Parameters
    ----------
    models : pandas.DataFrame
        Matched control results.
    """
    native, surface, swapped, plet = (group.set_index(["pollutant", "cps"]).sort_index()
                                     for _, group in models.groupby("case", sort=False))
    assert native.change_from_previous_kg_yr.isna().all()
    np.testing.assert_allclose(surface.surface_efficiency, native.surface_efficiency)
    np.testing.assert_allclose(surface.change_from_previous_kg_yr, -native.subsurface_reduction_kg_yr)
    np.testing.assert_allclose(swapped.change_from_previous_kg_yr,
                               native.surface_kg_yr * (swapped.surface_efficiency - surface.surface_efficiency))
    np.testing.assert_allclose(plet.surface_efficiency, swapped.surface_efficiency)
    np.testing.assert_allclose(plet.change_from_previous_kg_yr,
                               (plet.surface_kg_yr - swapped.surface_kg_yr) * plet.surface_efficiency)
    for frame, leaders in ((native, [340, 590, 329]), (surface, [340, 329, 329]),
                           (swapped, [590, 329, 329]), (plet, [590, 329, 329])):
        assert [frame.xs(pol).query("rank == 1").index.item() for pol in ("TN", "TP", "TSS")] == leaders
    assert surface.xs("TP")["rank"].to_dict() == {329: 1, 340: 2, 590: 2}
    assert native.at[("TP", 329), "subsurface_reduction_kg_yr"] < 0
    assert plet.at[("TSS", 590), "reduction_kg_yr"] == 0.


def test_surface_input_tables():
    """Verify the intermediate controls change only the named response coefficients."""
    expected = practice_responses()
    for name, key in (("statistical_surface", "surface_only"), ("plet_surface", "plet_surface")):
        actual = pd.read_csv(STUDIES / f"efficiency_{name}.csv")
        pd.testing.assert_frame_equal(actual, expected[key].reset_index(drop=True))


def test_retained_outlet_values(models):
    """Require the reported avoided mass and rank to follow the signed outlet changes.

    Parameters
    ----------
    models : pandas.DataFrame
        Whole-host comparison with provenance from each retained record.
    """
    assert models.groupby("cps").inventory_sha256.nunique().eq(1).all()
    assert models.strategy.eq("cps_" + models.cps.astype(str)).all()
    assert models.evaluation_seed.nunique() == 1
    avoided = models.baseline_kg_yr - models.scenario_kg_yr
    np.testing.assert_allclose(models.reduction_kg_yr, avoided, atol=1e-7)
    expected = avoided.groupby([models.case, models.pollutant]).transform(_ranks)
    np.testing.assert_array_equal(models["rank"], expected)


def test_ef4_area_and_tillage_bounds():
    """Check the EF-4 cover plan directly from both area sources."""
    hucs = gpd.read_file(PLET / "huc_parameters.gpkg", layer="hucs").to_crs(CRS)
    domain = gpd.read_file(PLET / "domain.gpkg", layer="domain").to_crs(CRS)
    book = huc_delivery()
    areas = pd.DataFrame(dict(huc12=hucs.huc_id,
                              huc_in_domain_ha=hucs.intersection(domain.geometry.union_all()).area / HA,
                              workbook_total_acres=hucs.huc_id.map(lambda key: book[key]["workbook_acres"])))
    with pytest.raises(ValueError, match="crosswalk"):
        ef4_area(areas.iloc[:-1])
    with pytest.raises(ValueError, match="200 acres"):
        ef4_area(areas.assign(huc_in_domain_ha=1.))
    data = ef4_area(areas)
    assert len(data) == 36 and not data.duplicated(["huc12", "area_source"]).any()
    book, mapped = [data[data.area_source == basis].set_index("huc12").sort_index()
                    for basis in ("workbook", "mapped")]
    assert book.index.equals(mapped.index) and len(book) == 18
    assert ((book.acres / mapped.acres - 1).abs() > .05).sum() == 10
    np.testing.assert_allclose(data.sdr, .417662 * (data.acres / 640.) ** (-.134958) - .127097)
    np.testing.assert_allclose(book.sheet_rill_kg_yr / book.sdr, mapped.sheet_rill_kg_yr / mapped.sdr)
    np.testing.assert_allclose(data.TN_unverified_kg_yr, data.TN_high_till_kg_yr)
    assert data[["TP_unverified_kg_yr", "TSS_unverified_kg_yr"]].eq(0).all().all()
    for frame, expected in ((book, (50.6471, 401.54, 32.19, 39305.19)),
                            (mapped, (50.0880, 399.78, 31.95, 38757.87))):
        np.testing.assert_allclose([frame.sheet_rill_kg_yr.sum() / 1e6, frame.TN_high_till_kg_yr.sum(),
                                    frame.TP_high_till_kg_yr.sum(), frame.TSS_high_till_kg_yr.sum()],
                                   expected, atol=.01)
    # Only the eroded fraction changes. Groundwater and runoff chemistry cancel.
    delta = book.TSS_high_till_kg_yr - mapped.TSS_high_till_kg_yr
    np.testing.assert_allclose(book.TP_high_till_kg_yr - mapped.TP_high_till_kg_yr,
                               delta / .10 * .000616 * .07, atol=1e-9)
