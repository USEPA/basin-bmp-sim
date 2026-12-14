"""Independent arithmetic checks on the East Fork water and mass budget."""

import pytest

from scripts.east_fork_source_water import _event_mm, _reconstruct, _urban_fluxes


def test_rain_and_mass_components():
    """Close a two-hectare hand calculation with half the erosion delivered."""
    # One inch of retention and one inch of rainfall give half an inch of
    # runoff. Forty effective events yield 508 mm and 254 mm infiltration.
    p = dict(annual_precip_in=50, rain_correction_fraction=.8, rain_days=80,
             runoff_day_fraction=.5, avg_rain_in=1, event_rainfall_in=1,
             cn=1000 / 11, ia_ratio=0, event_runoff_in=.5, annual_storm_runoff_in=20,
             annual_runoff_in=20, runoff_multiplier=1, infiltration_fraction=.25,
             groundwater_multiplier=1, annual_infiltration_in=10, land_cover="cropland",
             concentration_tn_mg_l=2, concentration_tp_mg_l=.3,
             groundwater_concentration_tn_mg_l=1.5, groundwater_concentration_tp_mg_l=.1,
             # Exactly one short ton of gross erosion per hectare.
             r=10, k=.2, ls=1, c=.40468564224, p=.5, sediment_multiplier=1,
             sdr=.5, sediment_delivery_multiplier=1, sediment_load_rate_kg_ha_yr=453.59237,
             sediment_n_pct=1, sediment_p_pct=.5, enrichment_ratio=2,
             load_multiplier_tn=1, load_multiplier_tp=1, load_multiplier_tss=1,
             surface_tn_load_rate_kg_ha_yr=19.2318474, subsurface_tn_load_rate_kg_ha_yr=3.81,
             surface_tp_load_rate_kg_ha_yr=6.0599237, subsurface_tp_load_rate_kg_ha_yr=.254,
             surface_tss_load_rate_kg_ha_yr=453.59237, subsurface_tss_load_rate_kg_ha_yr=0)
    row = _reconstruct("1", p, 2, [])
    assert row["residual_mm"] == pytest.approx(508)
    assert row["gross_erosion_kg_yr"] == pytest.approx(1814.36948)
    assert row["tss_bound_kg_yr"] == pytest.approx(907.18474)
    assert row["tn_runoff_kg_yr"] == pytest.approx(20.32)
    assert row["tp_bound_kg_yr"] == pytest.approx(9.0718474)
    assert row["tn_groundwater_kg_yr"] == pytest.approx(7.62)
    with pytest.raises(ValueError, match="rainfall identity"):
        _reconstruct("1", dict(p, runoff_day_fraction=.7), 2, [])
    with pytest.raises(ValueError, match="tp surface"):
        _reconstruct("1", dict(p, sediment_p_pct=0), 2, [])


def test_category_water_weighting():
    """Contrast two equally sized urban categories with unequal flow volumes."""
    # Depths of one inch and half an inch give the first category 2/3
    # of runoff. Its 1 mg/L and the other's 4 mg/L yield 2 mg/L overall.
    categories = [
        dict(category=i, area_fraction=.5 if i < 2 else 0, impervious_fraction=i == 0,
             cn_b=100 if i == 0 else 1000 / 11, tn_mg_l=1 if i == 0 else 4,
             tp_mg_l=.1, tss_mg_l=80) for i in range(9)
    ]
    p = dict(urban_pervious_fraction=.5, urban_pervious_infiltration_fraction=.3,
             infiltration_fraction=.15, hsg="B", ia_ratio=0, concentration_tn_mg_l=2,
             concentration_tp_mg_l=.1, concentration_tss_mg_l=80)
    event, fraction, fluxes = _urban_fluxes("2", p, categories, 25.4)
    assert event == pytest.approx(19.05)
    assert fraction == pytest.approx(.15)
    assert fluxes["tn"] == pytest.approx(38.1)
    with pytest.raises(ValueError, match="tn urban flux"):
        _urban_fluxes("2", dict(p, concentration_tn_mg_l=2.5), categories, 25.4)


def test_initial_abstraction():
    """No water runs off before initial abstraction is met."""
    assert _event_mm(25.4, 50, .2) == 0
    assert _event_mm(0, 100, 0) == 0
