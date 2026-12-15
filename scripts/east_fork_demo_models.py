"""Separate pathway, coefficient and source changes on ten whole East Fork hosts."""

from dataclasses import replace
from math import fsum

import numpy as np
import pandas as pd

from scripts.east_fork_matched import CODES, paired_inventories
from scripts.east_fork_source_transfer import STAT, control_rates
from scripts.east_fork_sources import PLET, _close
from scripts.east_fork_transport import _evaluate, _prepare


def _surface_only(statistical, source):
    """Keep the statistical loads intact while allowing only surface treatment.

    Parameters
    ----------
    statistical : PreparedAnnualInputs
        Fixed host geometry and statistical source rates.
    source : PreparedAnnualInputs
        Matching control providing surface coefficients in the same pollutant order.

    Returns
    -------
    PreparedAnnualInputs
        Independent response specification with no subsurface credit.
    """
    if source.pollutants != statistical.pollutants:
        raise ValueError("Expected matching pollutant order")
    effects = dict(statistical.bmp_efficiency_stats)
    for code in CODES:
        effects[code] = tuple({
            path: row["surface"] if path == "surface" else {"value": 0.}
            for path in statistical.pathway_names
        } for row in source.bmp_efficiency_stats[code])
    return replace(statistical, bmp_efficiency_stats=effects)


def _host_results(ledger, pairs, hosts, area):
    """Reconcile the selected whole-host loads with paired changes at unit delivery.

    Parameters
    ----------
    ledger : list of dict
        Annual component masses for the selected hosts only.
    pairs : list of dict
        Paired evaluator results for all modeled parcels.
    hosts : tuple of str
        Common ordered parcel IDs.
    area : float
        Total treated hectares.

    Returns
    -------
    list of dict
        Pathway masses and signed reductions on each treatment alternative.
    """
    rows = []
    for pair in pairs:
        label = {k: pair[k] for k in ("case", "formulation", "pollutant", "cps")}
        parts = [r for r in ledger if all(r[k] == v for k, v in label.items())]
        surface = [r for r in parts if r["pathway"] == "surface"]
        other = [r for r in parts if r["pathway"] != "surface"]
        if {r["pid"] for r in surface} != set(hosts) or {r["pid"] for r in other} != set(hosts):
            raise ValueError("Expected complete surface and subsurface components on the same hosts")
        # PLET/RUSLE surface mass includes both runoff chemistry and sediment-bound export.
        efficiency, = {r["efficiency"] for r in surface}
        exposed = fsum(r["baseline_kg_yr"] for r in surface)
        surface_change = fsum(r["reduction_kg_yr"] for r in surface)
        other_change = fsum(r["reduction_kg_yr"] for r in other)
        _close(exposed * efficiency, surface_change, "uniform surface response")
        _close(surface_change + other_change, pair["reduction_kg_yr"], "matched host reduction")
        if label["case"] != "statistical":
            _close([r["efficiency"] for r in other], 0., "surface-only credit")
        rows.append(dict(**label, host_ids="|".join(hosts), host_ha=area,
                         surface_kg_yr=exposed, subsurface_kg_yr=fsum(r["baseline_kg_yr"] for r in other),
                         surface_efficiency=efficiency, surface_reduction_kg_yr=surface_change,
                         subsurface_reduction_kg_yr=other_change, reduction_kg_yr=pair["reduction_kg_yr"]))
    return rows


def _ranks(reductions):
    """Count alternatives exceeding each reduction by the pilot numerical tolerance.

    Parameters
    ----------
    reductions : pandas.Series
        Annual avoided mass in kg/yr under one case for one pollutant.

    Returns
    -------
    numpy.ndarray
        One plus the number of alternatives ahead by more than 1e-9 kg/yr.
    """
    values = reductions.to_numpy()
    return 1 + np.sum(values[None, :] - values[:, None] > 1e-9, axis=1)


def model_comparison():
    """Replay the first matched draw through both fixed annual models and two controls.

    Return to whole East Fork hosts for this separate calculation. Fivemile
    crop pieces have no independently parameterized PLET/RUSLE inputs.
    Remove statistical subsurface credit, substitute surface coefficients,
    then switch the source model. Successive differences depend on this order.

    Returns
    -------
    pandas.DataFrame
        One row per case, pollutant and CPS. Masses in kg/yr refer to ten
        whole hosts. Positive values of reduction mean less export.
    """
    inventories = paired_inventories(1)
    hosts = tuple(p["pid"] for p in inventories[0]["placements"])
    area = fsum(p["design"]["cost_quantity_ha"] for p in inventories[0]["placements"])
    cfg, statistical = _prepare(STAT)
    plet_cfg, plet = _prepare(PLET)
    if statistical.landscape_sha256 != plet.landscape_sha256:
        raise ValueError("Annual controls use different physical landscapes")
    rates = control_rates().to_dict("index")
    rows = []
    for case, inputs in (("statistical", statistical),
                         ("statistical_surface", _surface_only(statistical, statistical)),
                         ("plet_surface", _surface_only(statistical, plet))):
        ledger, pairs = _evaluate(case, cfg, inputs, inventories, rates=rates)
        rows.extend(_host_results(ledger, pairs, hosts, area))
    ledger, pairs = _evaluate("plet_rusle", plet_cfg, plet, inventories, sdr=dict.fromkeys(plet.parcel_ids, 1.))
    rows.extend(_host_results(ledger, pairs, hosts, area))
    results = pd.DataFrame(rows)
    for _, group in results.groupby(["formulation", "pollutant"]):
        for column in ("surface_kg_yr", "subsurface_kg_yr"):
            _close(group[column], group[column].iloc[0], "unchanged source mass")
    ranked = results.groupby(["case", "pollutant"]).reduction_kg_yr
    results["rank"] = ranked.transform(_ranks)
    results["change_from_previous_kg_yr"] = results.groupby(["pollutant", "cps"]).reduction_kg_yr.diff()
    return results
