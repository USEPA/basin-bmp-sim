"""Verify waterway and wetland quantities, payment tiers and site provenance."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from scripts import east_fork_structural_costs as study
from scripts.east_fork_landscape import ACRE_HA
from scripts.east_fork_structure_prices import check_price, extend_price, prices, waterway_area


def test_seven_scopes():
    """Reconcile one acre against S45 and both S46 county payment tiers."""
    acre = waterway_area(43560 / 35 * .3048, 35 * .3048)
    assert acre == pytest.approx(ACRE_HA)
    for code, case, gross, standard, hu in (
        (412, 2, 3944.73, 3219.14, 3769.76), (412, 5, 6629.48, 5330.77, 6303.71),
        (412, 9, 4833.56, 4151.26, 4701.88), (412, 10, 7518.31, 6262.89, 7235.83),
        (656, 12, 6630.35, 5273.19, 6281.22), (656, 2, 11715.99, 9273.18, 11081.20),
        (656, 1, 15054.05, 11898.64, 14231.77),
    ):
        result = extend_price(prices(code, case), acre)
        assert (result["gross_usd"], result["county_standard_usd"], result["county_hu_usd"]) == (
            gross, standard, hu)
    for code, case in ((313, None), (313, 2), (412, 1), (656, True), (656, 5)):
        with pytest.raises(ValueError):
            prices(code, case)
    for area in (0, -1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            extend_price(prices(656, 2), area)


def test_billable_area():
    """Exclude drainage and treated fractions from the billable waterway area."""
    area = waterway_area(100., 35 * .3048)
    assert area == pytest.approx(.10668)
    assert waterway_area(100., 10.668) == pytest.approx(area)
    assert waterway_area(100., 55 * .3048) == pytest.approx(.16764)
    for length, width in ((0, 12), (100, 10), (100, 17), (float("inf"), 12)):
        with pytest.raises(ValueError):
            waterway_area(length, width)
    meta = dict(linear_length_m=100., width_m=35 * .3048, buffer_area_ha=area,
                portion_treated=.25, contributing_area_ha=1.)
    design = dict(family="grassed", cost_quantity_ha=area, metadata=meta)
    placement = dict(cps=412, design=design, cost_usd=1039.88)
    assert check_price(placement, 2)["quantity_ha"] == area
    with pytest.raises(ValueError, match="Booked cost"):
        check_price(placement, 5)
    design["cost_quantity_ha"] = 1.
    with pytest.raises(ValueError, match="quantity"):
        check_price(placement, 2)


def test_paired_sites(tmp_path):
    """Use only an explicit pool area within its published system.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private copy of the published pairs.
    """
    sites = study.candidates()
    assert sites.system_ha.sum() == pytest.approx(10.64)
    assert sites.catchment_ha.sum() == 666
    assert sites.catchment_per_system.max() == 220.
    rates = study._rates()[656]
    baseline = study.candidate_prices(sites, rates)
    assert len(baseline) == 36 and baseline.gross_usd.isna().all()
    fraction = study.candidates(pool_fraction=.5)
    assert (fraction.catchment_per_pool == 2 * sites.catchment_per_system).all()
    assert set(fraction.pool_basis) == {"assumed_fraction"}
    path = tmp_path / "sites.csv"
    data = pd.read_csv(study.CANDIDATES)
    data.loc[0, "pool_ha"] = ACRE_HA
    data.catchment_ha = data.catchment_ha.astype(float)
    data.iloc[::-1].to_csv(path, index=False)
    mapped = study.candidates(path)
    costs = study.candidate_prices(mapped, rates)
    assert mapped.pool_basis.tolist() == ["site_input"] + ["unknown"] * 11
    assert costs.gross_usd.dropna().tolist() == [6630.35, 11715.99, 15054.05]
    for invalid in (0, -1, 1.01, True, float("nan")):
        with pytest.raises(ValueError):
            study.candidates(pool_fraction=invalid)
    with pytest.raises(ValueError, match="either"):
        study.candidates(path, .5)
    for invalid in (-1., 0., 1.1, float("inf")):
        data.loc[0, "pool_ha"] = invalid
        data.to_csv(path, index=False)
        with pytest.raises(ValueError, match="pool"):
            study.candidates(path)
    data.loc[0, "pool_ha"] = .5
    data["catchment_ha"] = data.catchment_ha[::-1].to_numpy()
    data.to_csv(path, index=False)
    with pytest.raises(ValueError, match="pairs"):
        study.candidates(path)


def test_replay_structural_review(tmp_path, monkeypatch):
    """Exercise alternative prices in all four native runs and verify the saved record.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary study and site inputs.
    monkeypatch : pytest.MonkeyPatch
        Supply one square hectare for the waterways. Keep the full wetland network.
    """
    land = gpd.GeoDataFrame({"pid": [10]}, crs=32617, geometry=[box(232085, 4335522, 232185, 4335622)])
    monkeypatch.setattr(study, "pilot_land", lambda: land)
    path = tmp_path / "pools.csv"
    data = pd.read_csv(study.CANDIDATES)
    data.loc[0, "pool_ha"] = .25
    data.to_csv(path, index=False)
    output = tmp_path / "review"
    study.run(output, design=study.Design(landscapes=1), waterway=5, wetland=12, mapping=path)
    path.unlink()
    study.verify(output)
    cases = pd.read_csv(output / "design_costs.csv")
    assert cases.booked_scenario.tolist() == [5] * 4 + [12] * 3
    selected = cases[cases.scenario == cases.booked_scenario]
    assert len(selected) == 2 and selected.gross_usd.equals(selected.booked_usd)
    assert cases.installation_usd.isna().all() and cases.equivalent_annual_usd.isna().all()
    assert pd.read_csv(output / "candidate_costs.csv").gross_usd.notna().sum() == 3
    with pytest.raises(FileExistsError):
        study.run(output)
    (output / "wetland/routes.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        study.verify(output)
