"""Check structures in the East Fork example."""

from __future__ import annotations

import json
import shutil

import pandas as pd
import pytest

from basin_bmp_sim.execution.study import run_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tools import structures as study
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.records import ROOT
from examples.east_fork.tools.structures import (
    account,
    check_price,
    extend_price,
    load_capital,
    prices,
    waterway_area,
    write_prices,
)
from examples.east_fork.tools.verify import _digest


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
    for code, case in ((313, None), (313, 2), (412, None), (412, 1), (656, None), (656, True), (656, 5)):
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


def test_unsupported_review_format(tmp_path):
    """Reject missing and unsupported versions before reading structural results.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated review directory.
    """
    for settings in ({}, {"format": 1}, {"format": 3}):
        (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        with pytest.raises(ValueError, match="Unsupported structural review format"):
            study.verify(tmp_path)


def test_replay_structural_review(tmp_path):
    """Verify four alternative bookings and price the two single-site installations.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Standalone copies of the published examples with alternate schedules.
    """
    inputs = tmp_path / "inputs"
    shared = inputs / "equal_budget"
    shared.mkdir(parents=True)
    for name in ("domain.gpkg", "outlets.gpkg"):
        shutil.copyfile(ROOT / "equal_budget" / name, shared / name)
    sources = {}
    for folder, case, name, code, scenario, count in (
        ("waterway", "full", "waterway", 412, 5, 1),
        ("load_contact", "independent", "waterway", 412, 5, 12),
        ("wetland/benchmark", "full", "wetland", 656, 12, 1),
        ("wetland/fivemile", "full", "wetland", 656, 12, 1),
    ):
        source = inputs / "science" / folder
        shutil.copytree(ROOT / "science" / folder, source)
        if folder != "load_contact":  # This study shares the waterway schedule.
            write_prices(source, code, scenario)
        result = tmp_path / "runs" / folder
        run_study(source / f"study_{case}.yaml", result)
        records = load_retained_stream_results(result / "runs" / name)
        placements = records.inventories[1]["placements"]
        assert len(placements) == count
        for placement in placements:
            assert check_price(placement, scenario)["gross_usd"] == placement["cost_usd"]
        if folder in ("waterway", "wetland/fivemile"):
            sources[name] = result

    path = tmp_path / "pools.csv"
    data = pd.read_csv(study.CANDIDATES)
    data.loc[0, "pool_ha"] = .25
    data.to_csv(path, index=False)
    output = tmp_path / "review"
    study.run(output, **sources, mapping=path)
    path.unlink()
    study.verify(output)
    cases = pd.read_csv(output / "design_costs.csv")
    assert cases.booked_scenario.tolist() == [5] * 4 + [12] * 3
    selected = cases[cases.scenario == cases.booked_scenario]
    assert len(selected) == 2 and selected.gross_usd.equals(selected.booked_usd)
    assert selected.host_pid.tolist() == [1553, 1365]
    assert selected.quantity_ha.tolist() == pytest.approx([.3711275751666788, 2.3990151186593263])
    assert cases.installation_usd.isna().all() and cases.equivalent_annual_usd.isna().all()
    assert pd.read_csv(output / "candidate_costs.csv").gross_usd.notna().sum() == 3
    snapshots = json.loads((output / "installations.json").read_bytes())
    for name, folder in sources.items():
        assert snapshots[name]["study_manifest_sha256"] == _digest(folder / "study_manifest.json")
    with pytest.raises(FileExistsError):
        study.run(output, **sources)
    with pytest.raises(ValueError, match="waterway"):
        study.run(tmp_path / "swapped", waterway=sources["wetland"], wetland=sources["waterway"])
    (sources["waterway"] / "study.yaml").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="study"):
        study.run(tmp_path / "stale", **sources)
    study.verify(output)  # The copied installations remain independently verifiable.
    (output / "installations.json").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        study.verify(output)


def test_missing_capital_inputs():
    """Do not infer absent expenses or a time horizon from a local planning total."""
    config = load_capital()
    for cps in (412, 656):
        partial = account(config, cps, 1000.)
        assert partial["known_installation_usd"] == 1000.
        assert "engineering_usd" in partial["unpriced"]
        assert "land_usd_yr" in partial["unpriced"]
        assert partial["installation_usd"] is partial["design_annual_usd"] is None
        assert partial["present_cost_usd"] is partial["equivalent_annual_usd"] is None
    config.update(horizon_years=10, real_discount_rate=0)
    config["656"]["dikes_usd"] = 300
    scope = account(config, 656, 1000.)
    assert scope["known_installation_usd"] == 1300.
    assert scope["design_annual_usd"] == 100.
    assert scope["installation_usd"] is scope["equivalent_annual_usd"] is None
    config["412"] = dict.fromkeys(config["412"], 0)
    config["412"].update(repairs_usd_by_year={}, salvage_usd=None)
    missing = account(config, 412, 1000.)
    assert missing["installation_usd"] == 1000.
    assert missing["unpriced"] == "salvage_usd"
    assert missing["equivalent_annual_usd"] is None


@pytest.mark.parametrize("rate", [0., .03, 1.e-12])
def test_project_cash_flows(tmp_path, rate):
    """Reconstruct dated expenses without the annuity formula under test.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary project profile.
    rate : float
        Illustrative annual real discount rate.
    """
    config = load_capital()
    config.update(horizon_years=4, real_discount_rate=rate)
    for code, extra in (("412", "outlets_usd"), ("656", "sediment_basins_usd")):
        row = config[code] = dict.fromkeys(config[code], 0)
        row.update(mobilization_usd=55, engineering_usd=125, maintenance_usd_yr=20, land_usd_yr=15,
                   repairs_usd_by_year={"2": 80, "4": 20}, salvage_usd=300)
        row[extra] = 20
    path = tmp_path / "capital.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assumptions = load_capital(path)
    discounts = [(1 + rate)**-t for t in range(1, 5)]
    annual_costs = [35, 115, 35, 35 + 20 - 300]
    present = 1200. + sum(amount * discount for amount, discount in zip(annual_costs, discounts))
    for cps in (412, 656):
        row = account(assumptions, cps, 1000.)
        assert row["unpriced"] == ""
        assert row["known_installation_usd"] == row["installation_usd"] == 1200.
        assert row["design_annual_usd"] == pytest.approx(1000. / sum(discounts), rel=1.e-13)
        assert row["present_cost_usd"] == pytest.approx(present, rel=1.e-13)
        assert row["equivalent_annual_usd"] == pytest.approx(present / sum(discounts), rel=1.e-13)


def test_invalid_capital_scope(tmp_path):
    """Reject mixed years, duplicate funding, unknown practices and invalid timing.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Budget files with invalid project assumptions.
    """
    config = load_capital()
    config.update(horizon_years=3, real_discount_rate=.03)
    for code, gross in ((313, 100), (412, None), (656, -1), (656, float("nan"))):
        with pytest.raises(ValueError):
            account(config, code, gross)
    path = tmp_path / "invalid.json"
    for key, value in (("price_year", 2024), ("horizon_years", 0), ("horizon_years", 3.5),
                       ("real_discount_rate", True), ("real_discount_rate", float("inf")),
                       ("real_discount_rate", -.01), ("maintenance_usd_yr", -5), ("payment_usd", 1000),
                       ("repairs_usd_by_year", []), ("repairs_usd_by_year", {"4": 1}),
                       ("repairs_usd_by_year", {"0": 2}), ("repairs_usd_by_year", {"1": -3})):
        bad = dict(config)
        if key in config:
            bad[key] = value
        else:
            bad["656"] = dict(config["656"], **{key: value})
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError):
            load_capital(path)
