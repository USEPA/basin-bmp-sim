"""Reconcile the complete annual domain and each receiving outlet separately."""
from __future__ import annotations

import math

import numpy as np

from basin_bmp_sim.common.quality import check
from basin_bmp_sim.science.annual.parameters import CURRENT_TIMESTEP_YEARS


def _reconcile(code, label, before, after, removal, context):
    """Compare a signed sum of removals with two independently evaluated endpoints.

    Parameters
    ----------
    code, label : str
        Stable QA identifier and human-readable accounting boundary.
    before, after, removal : float
        Baseline, final mass and accumulated signed net removal in kg/yr.
    context : dict
        Inventory, pollutant and optional outlet identifying the calculation.
    """
    change = before - after
    residual = abs(change - removal)
    # Allow cancellation in large, nearly equal endpoint totals, and relative
    # roundoff in a large net change. An increase is a negative removal.
    tolerance = max(1e-8 + 1e-12 * max(abs(before), abs(after)),
                    1e-9 * max(abs(change), abs(removal)))
    if not math.isfinite(residual) or residual > tolerance:
        check(code, "ERROR",
              f"{label} mismatch at {context}: baseline={before}, final={after}, "
              f"net removal={removal}, absolute residual={residual}, tolerance={tolerance} kg/yr",
              context=context)
    check(code, "PASS", f"{label} absolute residual", value=residual, unit="kg/yr", context=context)


def check_annual_balances(model, net_removed, baseline, scenario, realization_id):
    """Compare full-domain totals and each gauge with the placement ledgers.

    Parameters
    ----------
    model : AnnualModelRealization
        Completed realization with original and final rates on every parcel.
    net_removed : dict
        Signed placement removals in kg per timestep, including induced export.
    baseline, scenario : dict
        Outlet masses recomputed from all parcels, with the scenario honoring
        source-specific upstream links that bypass downstream wetlands.
    realization_id : int
        Physical inventory identifier.
    """
    inputs = model.ctx.inputs
    area = np.asarray(inputs.parcel_area_ha, dtype=float)
    before = area @ model.baseline_load_rates
    after = area @ model.load_rates
    for index, pol in enumerate(inputs.pollutants):
        context = dict(realization_id=realization_id, pollutant=pol)
        _reconcile(f"annual.mass_balance.{pol}", "Domain mass balance",
                   float(before[index]), float(after[index]),
                   float(net_removed[pol]) / CURRENT_TIMESTEP_YEARS, context)
        for oid in inputs.outlet_oids:
            _reconcile(f"annual.outlet_balance.{pol}", "Outlet mass balance",
                       float(baseline[pol][oid]), float(scenario[pol][oid]),
                       float(model.delivered_reductions[pol][oid]), dict(context, outlet=str(oid)))
