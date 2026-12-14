"""Check one-hectare East Fork practice sequences under conditional performance events."""

from itertools import product

import numpy as np
import pandas as pd
import yaml

from scripts.east_fork_source_transfer import STAT, control_rates


def _failure_cases():
    """Read the two teaching conventions and construct matched sensitivity cases.

    Returns
    -------
    list of tuple
        Failure probability and fraction of signed efficiency retained on failure.
    """
    draws, retained = [], [0.]
    for model in ("statistical", "plet_rusle"):
        folder = STAT.parents[1] / model / "stochastic"
        evaluation = yaml.safe_load((folder / "evaluation.yaml").read_text(encoding="utf-8"))
        draws.append(evaluation["experiment"]["parameter_draws"]["bmp_fail_rate"])
        cfg = yaml.safe_load((folder / "formulation.yaml").read_text(encoding="utf-8"))
        retained.append(cfg["bmp_fail_reduction"])
    low, high = draws[0]["low"], draws[0]["high"]
    if (draws[0] != draws[1] or draws[0]["distribution"] != "uniform" or not 0 < low < high <= 1
            or not all(0 < r < 1 for r in retained[1:])):
        raise ValueError("Expected a common failure range and partial response fractions")
    return [(0., 0.), *product((low, (low + high) / 2, high), sorted(set(retained)))]


def _events(count, p, retained, shared):
    """Enumerate conditional performance outcomes for one field.

    Parameters
    ----------
    count : int
        Number of practices on the same hectare.
    p : float
        Failure probability held fixed across all events.
    retained : float
        Fraction of signed effect retained on failure.
    shared : bool
        Apply the same event to each practice on this field.

    Returns
    -------
    tuple
        Event probabilities and signed-efficiency multipliers by event and practice.
    """
    failed = np.array(list(product((False, True), repeat=1 if shared else count)))
    weights = np.where(failed, p, 1 - p).prod(axis=1)
    if shared:
        failed = failed.repeat(count, axis=1)
    return weights, np.where(failed, retained, 1.)


def stacks():
    """Compare the three controls and an illustrative two-practice sequence.

    Returns
    -------
    pandas.DataFrame
        Conditional mean avoided mass and annual spread on a common hectare.
    """
    loads = control_rates()
    table = pd.read_csv(STAT / "bmp_efficiency.csv", dtype={"cps": str})
    selected = table[table.cps.isin(["329", "340", "590"])]
    effects = selected.pivot(index=["pollutant", "cps"], columns="pathway", values="value")
    if (not selected.units.eq("fraction").all() or not np.isfinite(effects).all().all()
            or (effects > 1).any().any() or set(effects.columns) != set(loads.columns)):
        raise ValueError("Expected complete signed control efficiencies by pathway")

    # No 329/340 transfer of the high-tillage cover crop coefficients.
    shallow = loads.columns.get_loc("shallow subsurface")
    orders = [("329",), ("340",), ("590",), ("340", "590"), ("590", "340")]
    rows = []
    for (p, retained), order, pol in product(_failure_cases(), orders, loads.index):
        mass = loads.loc[pol].to_numpy()
        fractions = effects.loc[pol].loc[list(order), loads.columns].to_numpy()
        for shared in ([False, True] if len(order) > 1 and p > 0 else [False]):
            weights, scales = _events(len(order), p, retained, shared)
            remaining = np.tile(mass, (len(weights), 1))
            gains = []
            for index, effect in enumerate(fractions):
                delta = remaining * effect * scales[:, [index]]
                gains.append(weights @ delta.sum(axis=1))
                remaining -= delta
            avoided = mass - remaining
            annual = avoided.sum(axis=1)
            mean = weights @ annual
            sd = np.sqrt(weights @ (annual - mean) ** 2)
            rows.append(dict(cps_order=">".join(order), pollutant=pol, unique_ha=1, practice_ha=len(order),
                             failure_probability=p, retained_fraction=retained,
                             within_field="shared" if shared else "independent",
                             baseline_kg_ha_yr=mass.sum(), first_kg_ha_yr=gains[0],
                             second_kg_ha_yr=gains[1] if len(order) > 1 else 0.,
                             avoided_kg_ha_yr=mean, residual_kg_ha_yr=weights @ remaining.sum(axis=1),
                             shallow_avoided_kg_ha_yr=weights @ avoided[:, shallow],
                             sd_two_independent_fields_kg_ha_yr=sd / np.sqrt(2),
                             sd_two_shared_fields_kg_ha_yr=sd))
    return pd.DataFrame(rows)
