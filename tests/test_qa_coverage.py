"""Independent exposure totals, input provenance and nested-link QA cases."""
import logging
from types import SimpleNamespace

import numpy as np
import pytest

from annual_case_fixtures import _case
from annual_input_fixtures import evaluate_payload, fixed_inventory, science_inputs
from basin_bmp_sim.common.quality import capture
from basin_bmp_sim.config.annual.settings import normalize_config, validate_config
from basin_bmp_sim.science.accounting.coverage import _nested_links, track_exposure
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.bmp_response import source_response


@pytest.mark.parametrize("bad", [None, [], {"typo": "unknown"}, {"background_manure": True},
                                 {"efficiency_exposure": "total"}])
def test_preflight_provenance_errors(bad):
    """Reject ambiguous declarations before preparing model assets.

    Parameters
    ----------
    bad : object
        Invalid provenance block or component.
    """
    with pytest.raises(ValueError, match="source_provenance"):
        validate_config(normalize_config({"source_provenance": bad}))


def test_overlap_applies_only_to_active_sources_and_never_changes_loads():
    """Distinguish a declaration, an unknown basis and a potential overlap."""
    payload, cfg, _ = _case("afo_recovery")
    payload["delivery_coeffs"]["P1", "O1"]["ndr_s_to_o"] = .7
    original = evaluate_payload(payload, cfg)[0]
    cfg["source_provenance"] = dict(background_manure="included", background_feedlot="excluded",
                                    delivery_losses="unknown", efficiency_exposure="included")
    validate_config(normalize_config(cfg))
    with capture() as qa:
        assert evaluate_payload(payload, cfg)[0] == original
    assert qa["source_overlap.background_manure"]["status"] == "WARNING"
    assert qa["source_overlap.background_feedlot"]["status"] == "PASS"
    assert qa["source_overlap.delivery_losses"]["context"]["input_basis"] == "unknown"
    assert "source_overlap.efficiency_exposure" not in qa
    assert qa["exposure.applicability"]["status"] == "INFO"  # direct feedlot only


def test_rusle_component_requires_erosion_and_nutrient_content():
    """Report potential sediment duplication only for applicable PLET nutrients."""
    payload, cfg, _ = _case("mixed_plet")
    with capture() as qa:
        evaluate_payload(payload, cfg)
    assert qa["source_overlap.runoff_sediment_nutrients"]["status"] == "WARNING"
    nutrients = payload["rusle_inputs"]["parameter"].isin(["sediment_n_pct", "sediment_p_pct"])
    payload["rusle_inputs"].loc[nutrients, "value"] = 0.
    with capture() as qa:
        evaluate_payload(payload, cfg)
    assert "source_overlap.runoff_sediment_nutrients" not in qa


@pytest.mark.parametrize("diagnostics", [False, True])
def test_bypass_and_unmatched_mass_without_dependence_on_retention(diagnostics):
    """Verify signed, design and exposure masses against hand calculations.

    Parameters
    ----------
    diagnostics : bool
        Whether to retain per-source detail.
    """
    payload, cfg, _ = _case("statistical_multi")
    cfg.update(bmp_exposure=[dict(cps=412, pollutant="TN", pathway="surface",
                                 efficiency_basis="conditional_on_contact", fraction=.4)],
               source_provenance=dict(efficiency_exposure="excluded"))
    inventory = fixed_inventory(payload, codes=[412])
    with capture() as qa:
        evaluate_annual_inventory(cfg, science_inputs(payload), inventory, np.random.default_rng(3),
                                  logging.getLogger(__name__), diagnostics=diagnostics)
    # TN surface = 12.5 x 0.6, one-quarter covered, 40% contact, 50% efficiency.
    explicit = "exposure.412.TN.surface."
    for name, mass in dict(eligible=7.5, design=1.875, explicit_design=1.875, implicit_design=0.,
                           outside_design=5.625, exposed=.75, bypassed=1.125, unaffected=0.,
                           removed=.375, residual=7.125, exposed_fraction=.4).items():
        assert qa[explicit + name]["sum"] == pytest.approx(mass)
    implicit = "exposure.412.TN.subsurface."
    assert qa[implicit + "implicit_design"]["sum"] == pytest.approx(1.25)
    assert qa[implicit + "explicit_fraction"]["status"] == "WARNING"
    assert implicit + "exposed_fraction" not in qa
    assert qa["source_overlap.efficiency_exposure"]["status"] == "PASS"
    assert qa["exposure.balance"]["maximum"] < 1e-10
    assert qa["exposure_all_paths.412.TN.explicit_fraction"]["sum"] == pytest.approx(.6)
    assert qa["exposure_all_paths.412.TN.exposed_fraction"]["sum"] == pytest.approx(.4)


def test_signed_stacking_and_susceptibility():
    """Count residual incoming mass at the second placement after mobilization."""
    payload, cfg, _ = _case("statistical_multi")
    cfg["bmp_exposure"] = [dict(cps=340, pollutant="TN", pathway="surface",
                                 efficiency_basis="conditional_on_susceptible_mass", fraction=.5)]
    payload["bmp_efficiency_stats"][340][0]["surface"]["value"] = -.2
    inventory = fixed_inventory(payload, codes=[340, 412])
    with capture() as qa:
        evaluate_payload(payload, cfg, inventory=inventory)
    assert qa["exposure.340.TN.surface.removed"]["sum"] == pytest.approx(-.75)
    assert qa["exposure.340.TN.surface.unaffected"]["sum"] == pytest.approx(3.75)
    assert qa["exposure.412.TN.surface.eligible"]["sum"] == pytest.approx(8.25)


def test_corrupted_route_cannot_be_hidden_by_other_sources():
    """Reject an incorrect remaining pathway mass with diagnostics disabled."""
    ctx = SimpleNamespace(coverage_totals={}, coverage_max_error=0.)
    with pytest.raises(ValueError, match="exposure.balance"):
        track_exposure(ctx, dict(cps=412, pid="1"), "TN", {"surface": 100.}, {"surface": .4},
                       {"surface": ("contact", .25)}, 1., .6, {"surface": 93.})


def test_nested_outlet_check_rejects_missing_or_extra_split():
    """Check links using the physical design independently of nested routing."""
    inputs = SimpleNamespace(parcel_ids=("source", "host"), parcel_out_oids=(("A", "B"), ("B",)))
    plans = [(SimpleNamespace(parcel_index=1), SimpleNamespace(family="wetland", treated=((1, 1.), (0, .6))))]
    state = SimpleNamespace(upstream=SimpleNamespace(links={0: {"A": object()}}))
    with capture() as qa:
        _nested_links(inputs, state, plans)
    assert qa["spatial.nested_links"]["sum"] == 1
    for invalid in ({}, {0: {"A": object(), "B": object()}}):
        state.upstream.links = invalid
        with pytest.raises(ValueError, match="spatial.nested_links"):
            _nested_links(inputs, state, plans)


def test_upstream_multiplier_corruption_stops_the_evaluation(monkeypatch):
    """Introduce a downstream treatment at a protected upstream gauge.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Restrict the deliberate routing fault to this test.
    """
    from basin_bmp_sim.science.annual.state import AnnualResponseState

    state = AnnualResponseState(np.array([[[10.]]]))
    inputs = SimpleNamespace(parcel_ids=("P1",), parcel_area_ha=(1.,), pollutants=("TP",),
                             pathway_names=("surface",))
    state.upstream.links[0] = {"A": SimpleNamespace(remaining=np.array([[1.]]))}
    ctx = SimpleNamespace(inputs=inputs, coverage_totals={}, coverage_max_error=0.)
    apply = source_response._apply_pathway_reduction

    def faulty(*args, **kwargs):
        """Ignore the physical location of the host when applying the treatment.

        Parameters
        ----------
        *args : tuple
            Existing treatment arguments.
        **kwargs : dict
            Treatment state and receiving outlets.

        Returns
        -------
        float
            Actual parcel reduction after deliberately misrouting this BMP.
        """
        kwargs["receiving_outlets"] = None
        return apply(*args, **kwargs)

    monkeypatch.setattr(source_response, "_apply_pathway_reduction", faulty)
    outputs = {source_response.OUTPUT_TREATED: np.zeros(1), source_response.OUTPUT_REMOVED: np.zeros(1)}
    with pytest.raises(ValueError, match="spatial.upstream_treatment"):
        source_response._apply_source_response(
            ctx, 0, .5, [{"surface": .4}], np.array([[10.]]), dict(pid="P2", cps=656), outputs,
            response_state=state, receiving_outlets={"B"},
        )


def test_disconnected_area_and_unused_outlets_are_flagged():
    """Report an intentional unrouted source separately from a missing data row."""
    payload, cfg, _ = _case("statistical_multi")
    payload.update(parcel_out_oids=[[]], delivery_coeffs={})
    with capture() as qa:
        evaluate_payload(payload, cfg)
    for code in ("spatial.unrouted_parcels", "spatial.unused_outlets"):
        assert qa[code]["status"] == "WARNING"
        assert qa[code]["maximum"] == 1
    payload["parcel_out_oids"] = []
    with pytest.raises(ValueError, match="parcel_out_oids"):
        evaluate_payload(payload, cfg)
