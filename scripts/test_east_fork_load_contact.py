"""Check the annual waterway experiment for dependence between supply and bypass."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from scripts.east_fork_load_contact import CASES, _assign, run_load_contact


def test_two_route_ordering():
    """Recover the 90 kg and 10 kg source example, including the endpoints."""
    pids = ["10", "20"]
    mass = {"10": 90., "20": 10.}
    assert _assign("high_bypass", 0, pids, mass) == {"10": 0., "20": 1.}
    assert _assign("low_bypass", 0, pids, mass) == {"10": 1., "20": 0.}
    # The permutation does not inspect the ranked input.
    assert _assign("independent", 42, pids, mass) == _assign("independent", 42, pids, {})
    assert all(_assign(case, 0, ["10"], mass) == {"10": .5} for case in CASES)


def test_paired_waterway_loads(tmp_path):
    """Reconcile design, contact, export and booked dollars for three local installations.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary destination for the standard studies and their source ledgers.
    """
    land = gpd.GeoDataFrame({"pid": [10, 1553, 2000]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232325)])
    out = tmp_path / "joint"
    seeds = [0, 2**64 - 1]
    summary = run_load_contact(out, land.iloc[::-1], seeds)
    assert len(summary) == len(CASES) * len(seeds)
    assert set(pd.read_csv(out / "load_contact.csv").landscape_seed) == set(seeds)
    assert summary.inventory_sha256.nunique() == 1
    np.testing.assert_allclose(summary.cost_usd, 3 * 1039.88)
    prices = pd.read_csv(out / "installation.csv")
    assert len(prices) == 3 and prices.host_pid.is_unique
    np.testing.assert_allclose(prices.gross_usd.sum(), summary.cost_usd)
    alternate = run_load_contact(tmp_path / "checks", land, seeds, scenario=10)
    np.testing.assert_allclose(alternate.cost_usd, 3 * 1981.92)
    changed = pd.read_csv(tmp_path / "checks/load_contact_routes.csv")
    original = pd.read_csv(out / "load_contact_routes.csv")
    keep = original.columns.difference(["cost_usd", "inventory_sha256"])
    pd.testing.assert_frame_equal(changed[keep], original[keep], check_exact=True)
    np.testing.assert_allclose(summary.mean_contact, .5)
    np.testing.assert_allclose(summary.design_kg_yr, .25 * summary.eligible_kg_yr)
    np.testing.assert_allclose(summary.design_kg_yr, summary.exposed_kg_yr + summary.bypassed_kg_yr)
    np.testing.assert_allclose(summary.fraction, summary.exposed_kg_yr / summary.design_kg_yr)
    np.testing.assert_allclose(summary.removed_kg_yr, .4 * summary.exposed_kg_yr)
    np.testing.assert_allclose(summary.eligible_kg_yr, summary.removed_kg_yr + summary.residual_kg_yr)
    routes = pd.read_csv(out / "load_contact_routes.csv")
    assert len(routes) == 3 * len(summary)
    assert routes.groupby(["source_pid", "landscape_seed"]).design_kg_yr.nunique().eq(1).all()
    assert routes.groupby("source_pid").design_kg_yr.nunique().eq(2).all()
    for (_, case), group in routes.groupby(["landscape_seed", "case"]):
        fractions = group.sort_values("design_kg_yr").fraction.tolist()
        assert sorted(fractions) == [0., .5, 1.]
        if case == "high_bypass":
            assert fractions == [1., .5, 0.]
        elif case == "low_bypass":
            assert fractions == [0., .5, 1.]
    paired = summary.pivot(index="landscape_seed", columns="case", values="fraction")
    assert paired.independent.between(paired.high_bypass, paired.low_bypass).all()
    assert (paired.high_bypass < .5).all() and (paired.low_bypass > .5).all()
    np.testing.assert_allclose(paired.high_bypass + paired.low_bypass, 1.)


@pytest.mark.parametrize("seeds", [[], [2, 2]])
def test_require_distinct_maps(tmp_path, seeds):
    """Reject unidentifiable load maps before preparing any sites.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty workspace.
    seeds : list of int
        Invalid map keys.
    """
    with pytest.raises(ValueError, match="distinct landscape"):
        run_load_contact(tmp_path / "joint", None, seeds)
