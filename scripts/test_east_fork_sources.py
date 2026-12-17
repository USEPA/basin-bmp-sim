"""Offline checks of the source experiment and published field comparisons."""

from contextlib import closing
from hashlib import sha256
import sqlite3

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from basin_bmp_sim.outputs.studies import load_completed_study
from scripts.east_fork_source_transfer import SOURCES, control_rates, ohio_water, prepare_transfer, references
from scripts.east_fork_sources import STUDIES, _close, run


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    """Run the five deterministic source studies and independent checks.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Temporary output factory.

    Returns
    -------
    pathlib.Path
        Completed source report.
    """
    output = tmp_path_factory.mktemp("annual") / "sources"
    run(output)
    return output


def test_retained_source_studies(report):
    """Trace each published annual total to one detailed zero-placement record.

    Parameters
    ----------
    report : pathlib.Path
        Output containing the studies and reconstructed source ledger.
    """
    cases = {
        "stat": ("statistical", "background"),
        "stat_animals": ("statistical", "illustrative_animals"),
        "managed": ("statistical", "managed_surface"),
        "plet": ("plet_rusle", "background"),
        "plet_animals": ("plet_rusle", "illustrative_animals"),
    }
    ledger = pd.read_csv(report / "source_balance.csv").set_index(["formulation", "case", "pollutant"])
    assert {p.name for p in (report / "studies").iterdir()} == set(cases)
    for case, labels in cases.items():
        folder = report / "studies" / case
        plan, _ = load_completed_study(folder)
        assert plan["execution"]["retention"] == "detailed"
        assert (folder / "study.yaml").read_bytes() == (STUDIES / f"study_{case}.yaml").read_bytes()
        assert yaml.safe_load((folder / "analysis.yaml").read_text(encoding="utf-8"))["analysis_mode"] == "records"
        result = load_retained_stream_results(folder / "runs/untreated")
        assert result.configuration["factory"] == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
        assert result.configuration["diagnostics"] is True
        assert result.strategy["max_placements"] == 0 and result.inventories[1]["placements"] == []
        record, = result.records
        assert record["total_cost_usd"] == 0
        tables = record["diagnostics"]["tables"]
        assert not tables["bmps"] and len(tables["parcels"]) == 2563
        assert bool(tables.get("afo_operation_budgets")) == case.endswith("_animals")
        assert bool(tables.get("load_parameters")) == case.startswith("plet")
        for pol in ("TN", "TP", "TSS"):
            point = record["values"][pol + "_export"]["1"]
            assert point["baseline"] == point["scenario"] and point["change"] == 0
            assert ledger.at[(*labels, pol), "model_kg_yr"] == pytest.approx(point["baseline"], rel=1e-12)


def test_annual_export_and_animal_displacement(report):
    """Compare absolute scales and both signs of animal displacement.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    rows = pd.read_csv(report / "source_balance.csv")
    assert len(rows) == 15 and rows.residual_kg_yr.abs().max() < 1e-5
    totals = rows.pivot(index=["formulation", "case"], columns="pollutant", values="model_kg_yr")
    for key, expected in {
        ("statistical", "background"): [1230758.98, 63999.47, 12307589.83],
        ("statistical", "managed_surface"): [1244756.62, 65581.02, 12307589.83],
        ("statistical", "illustrative_animals"): [1231040.44, 64071.66, 12307564.83],
        ("plet_rusle", "background"): [960372.15, 259125.05, 362312313.16],
        ("plet_rusle", "illustrative_animals"): [960654.22, 259196.86, 362311580.04],
    }.items():
        np.testing.assert_allclose(totals.loc[key, ["TN", "TP", "TSS"]], expected, rtol=0, atol=.05)
    animals = pd.read_csv(report / "animal_balance.csv")
    assert len(animals) == 8 and animals.direct_limited.all()
    assert animals.closure_error_kg_yr.abs().max() < 1e-8
    np.testing.assert_allclose(animals.produced_kg_yr, animals.offsite_kg_yr + animals.handling_loss_kg_yr
                               + animals.applied_kg_yr + animals.uncollected_residual_kg_yr
                               + animals.direct_runoff_kg_yr)
    lots = rows[rows.case == "illustrative_animals"]
    np.testing.assert_allclose(lots.background_kg_yr - lots.displaced_kg_yr
                               + lots.feedlot_kg_yr + lots.manure_field_kg_yr, lots.model_kg_yr)
    assert lots.loc[lots.pollutant == "TSS", "displaced_kg_yr"].min() == pytest.approx(25.)


def test_class_and_subwatershed_mass(report):
    """Require complete classes, physical splits and geographically limited changes.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    groups = pd.read_csv(report / "land_classes.csv")
    basins = pd.read_csv(report / "huc_sources.csv", dtype={"huc12": str})
    assert len(groups) == 21 and len(basins) == 54
    assert not groups.duplicated(["land_cover", "hsg", "pollutant"]).any()
    np.testing.assert_allclose(groups.groupby("pollutant").hosts.sum(), 2563)
    np.testing.assert_allclose(groups.groupby("pollutant").area_ha.sum(), 49230.35933)
    np.testing.assert_allclose(groups.plet_kg_yr, groups.plet_runoff_kg_yr + groups.plet_sediment_kg_yr
                               + groups.plet_groundwater_kg_yr)
    np.testing.assert_allclose(groups.managed_kg_yr, groups.managed_surface_kg_yr + groups.stat_shallow_kg_yr
                               + groups.stat_deep_kg_yr)
    for name in ("stat_kg_yr", "managed_kg_yr", "plet_kg_yr"):
        np.testing.assert_allclose(basins.groupby("pollutant")[name].sum(), groups.groupby("pollutant")[name].sum())
    same = basins[(basins.huc12 != "050902021102") | (basins.pollutant == "TSS")]
    np.testing.assert_allclose(same.stat_kg_yr, same.managed_kg_yr)
    focus = basins[basins.huc12 == "050902021102"].set_index("pollutant")
    np.testing.assert_allclose(focus.transfer_ha, 3635.751, rtol=0, atol=.05)
    assert focus.loc["TP", "managed_kg_yr"] == pytest.approx(8233.8324, abs=.05)
    phosphorus = groups[groups.pollutant == "TP"]
    assert phosphorus.plet_sediment_kg_yr.sum() / phosphorus.plet_kg_yr.sum() == pytest.approx(.861095, abs=1e-5)


def test_annual_water_and_forcing(report):
    """Reconcile all water depths with the selected climate cases.

    Parameters
    ----------
    report : pathlib.Path
        Checked experiment outputs.
    """
    water = pd.read_csv(report / "parcel_water_and_mass.csv")
    pairs = pd.read_csv(report / "rainfall_pairs.csv", dtype={"huc12": str})
    assert len(water) == water.pid.nunique() == 2563
    assert len(pairs) == 78 and pairs.selected.sum() == 18
    assert pairs.identity_residual_mm.abs().max() < 1e-8
    assert (water.residual_mm >= 0).all()
    np.testing.assert_allclose(water.precipitation_mm, water.runoff_mm + water.recharge_mm + water.residual_mm)
    for col, expected in [("runoff", 89480922.11), ("recharge", 145451694.72)]:
        assert (water[col + "_mm"] * water.area_ha).sum() * 10 == pytest.approx(expected, abs=.1)
        assert pairs.loc[pairs.selected, col + "_m3_yr"].sum() == pytest.approx(expected, abs=.1)
    for huc, low, high in [("050902021005", 167.33, 179.28), ("050902021101", 174.10, 186.54)]:
        runoff = pairs[pairs.huc12 == huc].runoff_mm
        assert len(runoff) == 31
        np.testing.assert_allclose([runoff.min(), runoff.max()], [low, high], atol=.01)


def test_managed_rates_and_partial_field(tmp_path):
    """Replace only the surface nutrient fraction within a partial host.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New formulation directory parent.
    """
    means = references()
    assert means.loc["109", "tn_kg_ha_yr"] == pytest.approx((5.9 + .5) / 2)
    assert means.loc["pooled", "tp_kg_ha_yr"] == pytest.approx(.825)
    assert means.loc["pooled", "tn_kg_ha_yr"] == pytest.approx(11.35)
    pieces = pd.DataFrame({"pid": ["1", "1", "2"], "source_ha": [3., 7., 1.], "transfer_ha": [2., 0., 0.]})
    folder = tmp_path / "case"
    rates = control_rates()
    prepare_transfer(folder, pieces, rates, means.loc["pooled"])
    with closing(sqlite3.connect(folder / "parcels.gpkg")) as db:
        overrides = db.execute("""SELECT pid, pollutant, pathway, value FROM input_pollutant_load_rate
                                   WHERE pid IS NOT NULL ORDER BY pollutant""").fetchall()
        assert db.execute("SELECT count(*) FROM input_pollutant_load_rate WHERE pid IS NULL").fetchone() == (9,)
    assert [row[:3] for row in overrides] == [(1, "TN", "surface"), (1, "TP", "surface")]
    np.testing.assert_allclose([r[3] for r in overrides], [7.5 * .8 + 11.35 * .2, .39 * .8 + .825 * .2])
    config = yaml.safe_load((folder / "formulation.yaml").read_text(encoding="utf-8"))
    assert "animal_operations" not in config and "pollutant_load_rate_pathway_fractions" not in config
    pieces.loc[0, "transfer_ha"] = 11.
    with pytest.raises(ValueError, match="transfer area"):
        prepare_transfer(tmp_path / "invalid", pieces, rates, means.loc["pooled"])


def test_independent_ohio_records():
    """Preserve complete years, field outlets, leap days and analytical boundaries."""
    data = (SOURCES / "ecb_wq_daily.csv").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == "f418194fdc83eac54f4698d99888b44cf9738040a0158de07a68c8ebda11d7e1"
    annual = ohio_water()
    assert annual.groupby("water_path").size().to_dict() == {"surface": 20, "tile": 20}
    assert annual.loc[annual.year == 2020, "days"].eq(366).all()
    assert annual.loc[annual.outlet == "C1", "year"].tolist() == [2021, 2022]
    assert annual.loc[annual.water_path == "surface", "discharge_mm"].mean() == pytest.approx(40.20871)


def test_missing_mass_and_overwrite_fail_closed(tmp_path):
    """Fail on a lost parcel contribution or a reused destination.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory which already exists.
    """
    for bad in (np.nan, np.inf, 9.):
        with pytest.raises(ValueError, match="budget mismatch"):
            _close([bad], [10.], "test")
    with pytest.raises(FileExistsError):
        run(tmp_path)


def test_source_inventory_and_reference_records():
    """Keep explicit omissions and traceability for the external sensitivity."""
    scope = pd.read_csv(SOURCES / "source_scope.csv")
    assert scope.term.is_unique and not scope.isna().any().any()
    sources = pd.read_csv(SOURCES.parent / "evidence/source_guide.csv")
    assert {key for ids in scope.evidence for key in ids.split()} <= set(sources.id)
    unknown = set(scope.loc[scope.status == "unknown", "term"])
    assert {"Actual livestock and manure", "Permitted discharges", "Septic systems",
            "Streambanks and gullies", "Channels and lakes", "Open water"} <= unknown
    data = (SOURCES / "coshocton_surface.csv").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(data).hexdigest() == "1aaba2be6f3a7a666f83864356884f55fc67891c403aab6fd62a7775150f60a4"
