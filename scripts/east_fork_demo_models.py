"""Separate pathway, coefficient and source changes on ten whole East Fork hosts."""

from pathlib import Path
from tempfile import TemporaryDirectory
from math import fsum

import numpy as np
import pandas as pd

from basin_bmp_sim.execution.study import run_study
from scripts.east_fork_sources import _close
from scripts.east_fork_transport import read_case
from scripts.east_fork_transport_inputs import STUDIES


CASES = ("statistical", "statistical_surface", "plet_surface", "plet_rusle")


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
        rows.append(dict(**pair, host_ids="|".join(hosts), host_ha=area,
                         surface_kg_yr=exposed, subsurface_kg_yr=fsum(r["baseline_kg_yr"] for r in other),
                         surface_efficiency=efficiency, surface_reduction_kg_yr=surface_change,
                         subsurface_reduction_kg_yr=other_change))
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


def model_comparison(output=None):
    """Run the fixed controls and two intermediate whole-host studies.

    Parameters
    ----------
    output : pathlib.Path, optional
        Destination for all four study trees. Omit for a temporary test run.

    Returns
    -------
    pandas.DataFrame
        Ranked whole-host changes and the retained study identifiers.
    """
    if output is None:
        with TemporaryDirectory() as temp:
            return model_comparison(Path(temp))
    for case in CASES:
        run_study(STUDIES / f"study_{case}.yaml", output / case)
    return read_model_comparison(output)


def read_model_comparison(output):
    """Compare retained controls in pathway, coefficient and source order.

    Parameters
    ----------
    output : pathlib.Path
        Parent directory of the four completed native studies.

    Returns
    -------
    pandas.DataFrame
        Signed reductions and successive differences in kg/yr, ranked by case.
    """
    inventories, rows = {}, []
    for case in CASES:
        mode = "plet_rusle" if case == "plet_rusle" else "statistical"
        ledger, pairs, _ = read_case(output / case, case, mode, inventories)
        plans = inventories[329]["placements"]
        hosts = tuple(p["pid"] for p in plans)
        area = fsum(p["design"]["cost_quantity_ha"] for p in plans)
        rows.extend(_host_results(ledger, pairs, hosts, area))
    results = pd.DataFrame(rows)
    for _, group in results.groupby(["formulation", "pollutant"]):
        for column in ("surface_kg_yr", "subsurface_kg_yr"):
            _close(group[column], group[column].iloc[0], "unchanged source mass")
    ranked = results.groupby(["case", "pollutant"]).reduction_kg_yr
    results["rank"] = ranked.transform(_ranks)
    results["change_from_previous_kg_yr"] = results.groupby(["pollutant", "cps"]).reduction_kg_yr.diff()
    return results
