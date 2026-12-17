"""Verify a complete annual contact experiment on a one-hectare crop unit."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
import yaml

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_contact import _inputs, run_contact


def test_waterway_mass_balance_and_persistent_contact(tmp_path):
    """Compare hydraulic contact assumptions on one fixed, priced installation.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh location for a small crossed study and a single-map replay.
    """
    land = gpd.GeoDataFrame({"pid": [10, 1553, 2000]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232325)])
    out = tmp_path / "contact"
    seeds = [0, 1, 2**64 - 1]
    rows = run_contact(out, land.iloc[::-1], seeds)
    assert len(rows) == 5 * len(seeds)
    assert set(pd.read_csv(out / "contact.csv").landscape_seed) == set(seeds)
    assert rows.source_pid.eq("1553").all() and rows.inventory_sha256.nunique() == 1
    np.testing.assert_allclose(rows.buffer_area_ha, .10668)
    np.testing.assert_allclose(rows.cost_usd, 1039.88)
    booked = pd.read_csv(out / "installation.csv")
    assert len(booked) == 1 and booked.scenario.item() == 2
    assert booked.gross_usd.item() == 1039.88 and booked.county_standard_usd.item() == 848.60
    np.testing.assert_allclose(booked.linear_length_m * booked.width_m / 10000, booked.quantity_ha)
    np.testing.assert_allclose(booked.portion_treated, .25)
    legacy = run_contact(tmp_path / "legacy", land, seeds, scenario=None)
    assert legacy.cost_usd.eq(746.76).all()
    assert not legacy.inventory_sha256.equals(rows.inventory_sha256)
    keep = rows.columns.difference(["cost_usd", "inventory_sha256"])
    pd.testing.assert_frame_equal(rows[keep], legacy[keep], check_exact=True)
    np.testing.assert_allclose(rows.contributing_area_ha, .25)
    np.testing.assert_allclose(rows.outside_design_kg_yr, 187.5)
    np.testing.assert_allclose(rows.bypassed_kg_yr + rows.exposed_kg_yr, 62.5)
    np.testing.assert_allclose(rows.removed_kg_yr + rows.residual_kg_yr, 250.)
    net = rows.pivot(index="landscape_seed", columns="case", values="removed_kg_yr")
    np.testing.assert_allclose(net["none"], 0.)
    np.testing.assert_allclose(net["full"], 25.)
    np.testing.assert_allclose(net["half"], 12.5)
    assert net.beta.between(0., 25., inclusive="neither").all()
    assert net.mixture.min() == 0. < net.mixture.max() < 25.
    for case in ("beta", "mixture"):
        cfg = yaml.safe_load((out / "inputs" / f"formulation_{case}.yaml").read_text(encoding="utf-8"))
        fraction = cfg["bmp_exposure"][0]["fraction"]
        assert (1. - fraction["zero_probability"]) * fraction["mean_when_positive"] == .5

    # Changing the position in the experiment grid must leave contact unchanged.
    inputs = tmp_path / "standalone"
    inputs.mkdir()
    _inputs(inputs, land, [seeds[-1]])
    moved = inputs.rename(tmp_path / "moved")
    run_study(moved / "study_mixture.yaml", tmp_path / "replay")
    record, = load_retained_stream_results(tmp_path / "replay/runs/waterway").records
    assert record["values"]["TSS_export"]["1"]["change"] == pytest.approx(-net.mixture.iloc[-1])


@pytest.mark.parametrize("seeds", [[], [1, 1]])
def test_distinct_maps(tmp_path, seeds):
    """Reject missing or repeated landscape seeds before writing inputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty workspace.
    seeds : list of int
        Invalid landscape levels.
    """
    with pytest.raises(ValueError, match="distinct landscape"):
        run_contact(tmp_path / "contact", None, seeds)
    assert not (tmp_path / "contact").exists()
