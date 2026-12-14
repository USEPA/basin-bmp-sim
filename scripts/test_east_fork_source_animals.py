"""Check the East Fork livestock audit against hand-calculable accounts."""

import pandas as pd
import pytest

from scripts import east_fork_source_animals as animals


def test_feedlot_runoff_in_millimetres():
    """At event rainfall equal to storage, half the event becomes runoff."""
    storage_mm = 25400 / 91 - 254
    annual_mm = storage_mm * 60 / .9
    assert animals._feedlot_runoff({"paved_pct": 0}, {}, annual_mm) == pytest.approx(30 * storage_mm)


def test_application_and_export_are_nested(monkeypatch):
    """Keep uncollected mass separate and count only field release as a source.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Replace fixed control inputs with one synthetic cohort.
    """
    # One 1000 kg animal excretes 1 kg N and 0.2 kg P per day.
    cohort = pd.DataFrame([dict(species="test", count=1., factor_tn=1., factor_tp=1.)], index=["a"])
    management = pd.DataFrame([dict(collection_fraction=.8, export_fraction=.5,
                                    n_retention_fraction=.5, p_retention_fraction=1.,
                                    tn_surface_export_fraction=.1, tp_surface_export_fraction=.1)],
                              index=["a"])
    factors = pd.DataFrame([dict(representative_mass_kg=1000., tn_kg_1000kg_day=1.,
                                 tp_kg_1000kg_day=.2)], index=["test"])
    monkeypatch.setattr(animals, "_reference", lambda _: (cohort, management, factors, 0.))
    op = dict(afo_id="a", pid="4", feedlot_area_ha=.1, paved_pct=10)
    field = dict(afo_id="a", host_pid="4", receiving_pid="4", eligible_area_ha=.9,
                 runoff_adjusted_export=False, tn_applied_kg=73., tp_applied_kg=29.2,
                 tn_exported_kg=7.3, tp_exported_kg=2.92)
    budget = dict(afo_id="a", receiver_count=1, tn_produced_kg=365., tp_produced_kg=73.,
                  tn_collected_kg=292., tp_collected_kg=58.4, tn_offsite_kg=146., tp_offsite_kg=29.2,
                  tn_handling_loss_kg=73., tp_handling_loss_kg=0., tn_applied_kg=73., tp_applied_kg=29.2,
                  tn_exported_kg=7.3, tp_exported_kg=2.92, tn_direct_demand_kg=0., tp_direct_demand_kg=0.,
                  tn_direct_runoff_kg=0., tp_direct_runoff_kg=0., tn_uncollected_residual_kg=73.,
                  tp_uncollected_residual_kg=14.6)
    components = [dict(pid="4", pollutant=pol, baseline_direct_feedlot_surface_kg_yr=0.,
                       baseline_manure_field_surface_kg_yr=mass) for pol, mass in (("TN", 7.3), ("TP", 2.92))]
    tables = dict(afo_load_components=components, afo_mass_ledger=[field], afo_operation_budgets=[budget])
    result = animals.animal_budget(tables, [op], {"4": 1.})
    assert result.source_kg_yr.tolist() == pytest.approx([7.3, 2.92])
    assert result.closure_error_kg_yr.abs().max() < 1e-8
    assert not result.direct_limited.any()
    with pytest.raises(ValueError, match="area mismatch"):
        animals.animal_budget(tables, [op], {"4": .9})
    components[0]["baseline_manure_field_surface_kg_yr"] *= 2
    with pytest.raises(ValueError, match="manure_field mismatch"):
        animals.animal_budget(tables, [op])
