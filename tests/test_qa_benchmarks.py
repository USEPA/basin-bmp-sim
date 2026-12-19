"""Independent one-hectare numerical checks and annual plausibility warnings."""
import logging

import numpy as np
import pandas as pd
import pytest

from annual_input_fixtures import fixed_inventory, science_inputs
from basin_bmp_sim.common.quality import capture
from basin_bmp_sim.config.annual.settings import normalize_config, validate_config
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.accounting.plausibility import HydrologyScreen


def _hectare(mode, efficiency=.5, delivery=1., infiltration=0.):
    """Supply a fixed 5.08 kg N/yr source through either annual formulation.

    Parameters
    ----------
    mode : str
        Statistical load or PLET runoff calculation.
    efficiency : float
        Signed effect of each practice on the surface pathway.
    delivery : float
        Field-to-stream nutrient fraction.
    infiltration : float
        PLET infiltration fraction with zero groundwater concentration.

    Returns
    -------
    dict
        One-hectare prepared-input fixture. Two inches of runoff at
        10 mg/L carry 508,000 L times 10 mg/L, or 5.08 kg.
    """
    payload = dict(
        parcel_ids=["A"], pid_to_index={"A": 0}, pollutants=["TN"],
        parcel_area_ha=[1.], parcel_perim_m=[400.], parcel_up_idxs=[[]],
        parcel_out_oids=[["out"]], outlet_oids=["out"], outlet_target_map={}, outlet_mean_map={},
        delivery_coeffs={("A", "out"): dict(ndr_f_to_s=delivery, ndr_s_to_o=1., sdr_f_to_s=1., sdr_s_to_o=1.)},
        bmp_cps=[340, 590, 656], pathway_names=["surface", "subsurface"], load_generation_mode=mode,
        bmp_efficiency_stats={cps: [{"surface": {"value": efficiency}, "subsurface": {"value": 0.}}]
                              for cps in (340, 590, 656)},
        pollutant_load_rate_is_aggregate=False, pollutant_load_rate_pathway_fractions={},
        pollutant_load_rate_stats=None, load_generation={"mode": mode},
    )
    if mode == "statistical":
        payload["pollutant_load_rate_stats"] = [[{"surface": {"value": 5.08}, "subsurface": {"value": 0.}}]]
    else:
        forcing = dict(avg_rain_in=1., rain_days=4., runoff_day_fraction=.5, land_cover="cropland", hsg="B")
        payload.update(
            groundwater_loads=True,
            plet_inputs=pd.DataFrame([dict(pid=None, parameter=k, value=v) for k, v in forcing.items()]),
            pollutant_concentrations=pd.DataFrame([dict(pid=None, pollutant="TN", value=10.)]),
            groundwater_concentrations=pd.DataFrame([dict(pid=None, pollutant="TN", value=0.)]),
        )
        payload["load_generation"]["_hydrology_lookup_table"] = pd.DataFrame([
            dict(land_cover="cropland", hsg="B", parameter=k, value=v)
            for k, v in (("cn", 100.), ("infiltration_fraction", infiltration))
        ])
    return payload


def _evaluate(payload, inventory, seed, **options):
    """Run the fixed inventory with detailed diagnostics disabled.

    Parameters
    ----------
    payload : dict
        Prepared-input fixture for one of the annual formulations.
    inventory : dict
        Physical placements to evaluate in order.
    seed : int
        Seed for the scientific random generator.
    **options : dict
        Optional annual configuration entries.

    Returns
    -------
    tuple
        Pairs of outlet loads and the captured QA measurements.
    """
    cfg = normalize_config(dict(options, load_generation={"mode": payload["load_generation_mode"]}))
    with capture() as checks:
        values = evaluate_annual_inventory(cfg, science_inputs(payload), inventory,
                                           np.random.default_rng(seed), logging.getLogger(__name__))
    return values["TN_export"], checks


@pytest.mark.parametrize("codes,efficiency,delivery,options,expected", [
    ([], .5, 1., {}, 5.08),
    ([340], 0., 1., {}, 5.08),
    ([656], 1., 1., {"bmp_exposure": [dict(cps=656, pollutant="TN", pathway="surface",
                                           efficiency_basis="conditional_on_contact", fraction=0.)]}, 5.08),
    ([340], 1., 1., {}, 0.),
    ([340, 590], .5, 1., {}, 1.27),
    ([340], .5, 0., {}, 0.),
    ([340], -.25, 1., {}, 6.35),
    ([340], .5, 1., {"bmp_fail_rate": 1., "bmp_fail_reduction": 0.}, 5.08),
])
def test_fixed_mass_experiments(codes, efficiency, delivery, options, expected):
    """Check both formulations against physical masses and deterministic replay.

    Parameters
    ----------
    codes : list
        Ordered practice codes, possibly empty.
    efficiency, delivery : float
        Fixed surface efficiency and nutrient delivery fraction.
    options : dict
        Controlled exposure or failure condition.
    expected : float
        Hand-calculated final outlet mass in kg/yr.
    """
    results = []
    for mode in ("statistical", "plet_rusle"):
        payload = _hectare(mode, efficiency, delivery)
        inventory = fixed_inventory(payload, codes=codes)
        first, _ = _evaluate(payload, inventory, 1, **options)
        second, _ = _evaluate(payload, inventory, 98, **options)
        assert first == second
        assert first["out"] == pytest.approx({"baseline": 5.08 * delivery, "scenario": expected}, abs=1e-12)
        results.append(first["out"])
    assert results[0] == pytest.approx(results[1], abs=1e-12)


@pytest.mark.parametrize("mode", ["statistical", "plet_rusle"])
def test_nested_wetland_and_shared_map(mode):
    """Check upstream immunity, downstream removal and a shared uncertain map.

    Parameters
    ----------
    mode : str
        Annual load formulation.
    """
    payload = _hectare(mode)
    unit = payload["delivery_coeffs"]["A", "out"]
    payload.update(
        parcel_ids=["A", "B"], pid_to_index={"A": 0, "B": 1}, parcel_area_ha=[1., 1.],
        parcel_perim_m=[400., 400.], parcel_up_idxs=[[1], []],
        parcel_out_oids=[["out"], ["up", "out"]], outlet_oids=["up", "out"],
        delivery_coeffs={("A", "out"): unit, ("B", "out"): unit, ("B", "up"): unit},
    )
    if mode == "statistical":
        payload["pollutant_load_rate_stats"] *= 2
    wetland = fixed_inventory(payload, codes=[656])
    wetland["placements"][0]["design"].update(
        cost_quantity_ha=.5,
        metadata=dict(wetland_area_ha=.5, catchment_to_wetland_ratio=3., impacted_pids="A,B"),
        treated=[dict(pid=pid, fraction=1.) for pid in ("A", "B")],
    )
    values, _ = _evaluate(payload, wetland, 3)
    assert values["up"] == pytest.approx({"baseline": 5.08, "scenario": 5.08})
    assert values["out"] == pytest.approx({"baseline": 10.16, "scenario": 5.08})
    if mode == "statistical":
        payload["pollutant_load_rate_stats"][0][0]["surface"] = {"min": 4., "max": 7.}
    else:
        payload["pollutant_concentrations"] = pd.DataFrame([dict(pid=None, pollutant="TN", min=5., max=12.)])
    empty = fixed_inventory(payload, codes=[])
    empty["realization_id"] = 2
    treated, _ = _evaluate(payload, wetland, 1, landscape_seed=81)
    bare, _ = _evaluate(payload, empty, 99, landscape_seed=81)
    changed, _ = _evaluate(payload, empty, 99, landscape_seed=82)
    for outlet in ("up", "out"):
        assert treated[outlet]["baseline"] == bare[outlet]["scenario"]
        assert changed[outlet]["baseline"] != bare[outlet]["baseline"]


@pytest.mark.parametrize("mode", ["statistical", "plet_rusle"])
def test_load_warnings_preserve_raw_loads(mode):
    """Check that empirical bounds flag the baseline and leave the science intact.

    Parameters
    ----------
    mode : str
        Annual load formulation.
    """
    payload = _hectare(mode)
    inventory = fixed_inventory(payload, codes=[340])
    raw, qa = _evaluate(payload, inventory, 5)
    assert qa["annual.load_bounds.unchecked"]["status"] == "INFO"
    for limits, status in (([4., 6.], "PASS"), ([0., 4.], "WARNING"), ([6., 8.], "WARNING")):
        values, qa = _evaluate(payload, inventory, 5, load_bounds_kg_ha_yr={"nitrogen": limits})
        assert values == raw
        row = qa["annual.load_bounds.TN"]
        assert row["status"] == status
        assert row["sum"] == int(status == "WARNING")
        if status == "WARNING":
            assert row["context"]["pid"] == "A"
            assert row["context"]["load_kg_ha_yr"] == pytest.approx(5.08)
    assert ("annual.hydrology" in qa) == (mode == "plet_rusle")


def test_plet_excess_warns_and_reports_corrected_water_depth():
    """Two runoff inches plus one infiltration inch exceed two corrected inches."""
    for infiltration, expected in ((0., "PASS"), (.5, "WARNING")):
        payload = _hectare("plet_rusle", infiltration=infiltration)
        values, qa = _evaluate(payload, fixed_inventory(payload, codes=[]), 1)
        assert values["out"]["baseline"] == pytest.approx(5.08)
        assert qa["annual.hydrology"]["status"] == expected
        assert qa["annual.hydrology.max_excess"]["maximum"] == pytest.approx(infiltration * 2)
        if infiltration:
            detail = qa["annual.hydrology"]["context"]
            assert detail["rain_in"] == 2. and detail["pid"] == "A"


def test_water_screen_tolerance_and_annual_forcing():
    """Ignore roundoff and dry parcels while retaining the largest real excess."""
    screen = HydrologyScreen()
    rain = dict(annual_precip_in=10., rain_correction_fraction=.5)
    screen.observe(dict(rain, annual_precip_in=0.), 0., 0.)
    screen.observe(rain, 4., 1. + 1e-12)
    screen.observe(rain, 4., 2.)
    screen.observe(rain, 8., 0.)
    assert screen.count == 4 and screen.exceedances == 2
    assert screen.excess == 3. and screen.worst["index"] == 3
    with pytest.raises(ValueError, match="water depth"):
        screen.observe(rain, np.nan, 0.)


@pytest.mark.parametrize("bounds", [
    None, {}, [], {"TN": [True, 3.]}, {"TP": [0., 1.]}, {"TN": [0., np.inf]},
    {"TN": [4., 1.]}, {"TN": [1.]}, {"TN": [-1., 1.]}, {"TN": [0., 1.], "nitrogen": [0., 2.]},
])
def test_invalid_empirical_bounds_rejected_by_both_entry_points(bounds):
    """Reject malformed or inactive empirical ranges through YAML and Python.

    Parameters
    ----------
    bounds : object
        Invalid empirical range declaration.
    """
    cfg = dict(pollutants=["TN"], load_bounds_kg_ha_yr=bounds)
    with pytest.raises(ValueError, match="load_bounds_kg_ha_yr"):
        validate_config(normalize_config(cfg))
    payload = _hectare("statistical")
    with pytest.raises(ValueError, match="load_bounds_kg_ha_yr"):
        _evaluate(payload, fixed_inventory(payload), 5, load_bounds_kg_ha_yr=bounds)


def test_empirical_bounds_validate_without_coercion():
    """Accept a scalar pollutant and a closed interval reduced to one point."""
    cfg = dict(pollutants="nitrogen", load_bounds_kg_ha_yr={"TN": [5.08, 5.08]})
    validate_config(normalize_config(cfg))
    payload = _hectare("statistical")
    _, qa = _evaluate(payload, fixed_inventory(payload), 5, load_bounds_kg_ha_yr=cfg["load_bounds_kg_ha_yr"])
    assert qa["annual.load_bounds.TN"]["status"] == "PASS"
