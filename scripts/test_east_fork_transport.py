"""Offline checks for East Fork incremental changes, source pathways and transfer limits."""

import json
from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_delivery_inputs import _outlets
from scripts.east_fork_transport import pathway_cases, run
from scripts.east_fork_transport_routes import factors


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
    run(out)
    with pytest.raises(FileExistsError):
        run(out)
    return out


def test_field_geometry_and_stations(report):
    """Screen partial hosts and keep the Fivemile station ambiguity visible.

    Parameters
    ----------
    report : pathlib.Path
        Rebuilt transport results.
    """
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
    assert "No-till" in "".join(ElementTree.parse(report / "transport.svg").getroot().itertext())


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
