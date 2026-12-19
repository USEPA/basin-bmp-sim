"""Runtime conservation checks across the annual formulations and output modes."""
import logging
from types import SimpleNamespace

import numpy as np
import pytest

from annual_case_fixtures import _case
from annual_input_fixtures import fixed_inventory, science_inputs
from basin_bmp_sim.common.quality import capture
from basin_bmp_sim.science.accounting.balance import check_annual_balances
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.science.annual.realization import AnnualModelRealization


def _evaluate(case, *, diagnostics=False, codes=None, increase=False):
    """Run one synthetic inventory through the annual adapter and collect QA.

    Parameters
    ----------
    case : str
        Scientific fixture identifier.
    diagnostics : bool, optional
        Also return the full scientific tables.
    codes : list or None, optional
        Ordered practice codes for the first parcel.
    increase : bool, optional
        Force a signed increase in surface TN.

    Returns
    -------
    tuple
        Paired metrics, mass checks and next random number after evaluation.
    """
    payload, cfg, seed = _case(case)
    if increase:
        payload["bmp_efficiency_stats"][340][0]["surface"]["value"] = -.5
    inventory = fixed_inventory(payload, codes=codes)
    rng = np.random.default_rng(seed)
    with capture() as checks:
        values = evaluate_annual_inventory(
            cfg, science_inputs(payload), inventory, rng, logging.getLogger(__name__),
            diagnostics=diagnostics, feedlot_practice_codes=list(payload.get("feedlot_bmp_cps", ())),
        )
    balances = {code: row for code, row in checks.items()
                if code.startswith(("annual.mass_balance.", "annual.outlet_balance.", "annual.afo_balance."))}
    return values[0] if diagnostics else values, balances, rng.random()


@pytest.mark.parametrize("case,codes", [
    ("mixed_plet", [340, 412]), ("statistical_multi", [340, 412]),
    ("afo_recovery", [340]), ("afo_recovery", []),
])
def test_qa_balance_independent_of_retention(case, codes):
    """Verify the same values, residuals and RNG state with diagnostics disabled.

    Parameters
    ----------
    case : str
        Annual fixture with or without feedlot recovery.
    codes : list
        Applied practices, possibly empty.
    """
    result = _evaluate(case, codes=codes)
    assert result == _evaluate(case, diagnostics=True, codes=codes)
    _, checks, _ = result
    for pol in ("TN", "TP", "TSS"):
        for boundary in ("mass", "outlet"):
            row = checks[f"annual.{boundary}_balance.{pol}"]
            assert row["status"] == "PASS" and row["count"] == 1
            assert row["maximum"] < 1e-8
    if case == "afo_recovery":
        for pol in ("TN", "TP"):
            row = checks[f"annual.afo_balance.{pol}"]
            assert row["count"] == 1 + len(codes)
            assert row["maximum"] < 1e-8
    else:
        assert "annual.afo_balance.TN" not in checks


def test_qa_balance_preserves_signed_increases():
    """An increased load remains a valid negative removal at both boundaries."""
    values, checks, _ = _evaluate("statistical_multi", increase=True)
    assert values["TN_export"]["O1"] == pytest.approx({"baseline": 12.5, "scenario": 16.25})
    assert checks["annual.mass_balance.TN"]["maximum"] == pytest.approx(0.)
    assert checks["annual.outlet_balance.TN"]["maximum"] == pytest.approx(0.)


def test_qa_balance_cannot_cancel_opposite_outlet_errors():
    """Weight parcels by area and reconcile nested outlet changes individually."""
    inputs = SimpleNamespace(parcel_area_ha=(.5, 2.), pollutants=("TP",), outlet_oids=("upper", "lower"))
    model = SimpleNamespace(
        ctx=SimpleNamespace(inputs=inputs), baseline_load_rates=np.array([[20.], [5.]]),
        load_rates=np.array([[10.], [6.]]), delivered_reductions={"TP": {"upper": 5., "lower": 3.}},
    )
    # The upper parcel loses 5 kg and a receiver below the upper gauge gains 2 kg.
    args = (model, {"TP": 3.}, {"TP": {"upper": 10., "lower": 20.}},
            {"TP": {"upper": 5., "lower": 17.}}, 1)
    with capture() as checks:
        check_annual_balances(*args)
    assert checks["annual.mass_balance.TP"]["maximum"] == 0.
    assert checks["annual.outlet_balance.TP"]["count"] == 2
    model.delivered_reductions["TP"].update(upper=4., lower=4.)
    with pytest.raises(ValueError, match="Outlet mass balance.*upper"):
        check_annual_balances(*args)


@pytest.mark.parametrize("fault,reason", [
    ("parcel", "Domain mass balance"), ("record", "Domain mass balance"),
    ("delivery", "Outlet mass balance"), ("allocation", "allocation"),
    ("feedlot", "Direct runoff mismatch"), ("receiver", "Manure export mismatch"),
])
def test_qa_catches_post_placement_corruption_without_diagnostics(monkeypatch, fault, reason):
    """Inject one inconsistency after the existing local BMP validation has passed.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Replace a scientific method for this test only.
    fault : str
        Accounting quantity corrupted at the end of a placement.
    reason : str
        Specific mismatch expected from the final reconciliation.
    """
    original = AnnualModelRealization.apply_placement

    def corrupt(model, plan, sid):
        """Return the actual placement record after corrupting one independent ledger.

        Parameters
        ----------
        model : AnnualModelRealization
            Active scientific realization.
        plan : BMPResponseInputs
            Realized design and response.
        sid : int
            Physical inventory ID.

        Returns
        -------
        dict
            The calculated BMP mass record.
        """
        row = original(model, plan, sid)
        afo = model.response_state.afo
        if fault == "parcel":
            model.load_rates[0, 0] += 1.
        elif fault == "record":
            row["removed_mass_TN_kg"] += 1.
        elif fault == "delivery":
            model.delivered_reductions["TN"]["O1"] += 1.
        elif fault == "allocation":
            afo.operations["demo"]["sources"][0]["applied_kg"] += 1.
        elif fault == "feedlot":
            afo.feedlot_pathway_rates[0, 0, 0] += 1.
        else:
            afo.manure_pathway_rates[0, 0, 0] += 1.
        return row

    monkeypatch.setattr(AnnualModelRealization, "apply_placement", corrupt)
    with pytest.raises(ValueError, match=reason):
        _evaluate("afo_recovery")
