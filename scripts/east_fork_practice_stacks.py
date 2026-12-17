"""Check one-hectare East Fork practice sequences under conditional performance events."""

from itertools import product

import numpy as np
import pandas as pd
import yaml

from scripts.east_fork_source_transfer import STAT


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


def _weights(codes, probability, retained, shared):
    """Assign probabilities to fixed study outcomes without simulating treatment.

    Parameters
    ----------
    codes : list of str
        Practices on the one common cropped host.
    probability, retained : float
        Conditional probability of performance stress and retained fraction.
    shared : bool
        Use one event for both practices on the host.

    Returns
    -------
    dict
        Fixed performance states and their conditional weights.
    """
    result = {}
    for failures in product((False, True), repeat=1 if shared else len(codes)):
        weight = np.prod([probability if f else 1 - probability for f in failures])
        if weight == 0:
            continue
        mask = failures * len(codes) if shared else failures
        failed = sorted(code for code, event in zip(codes, mask, strict=True) if event)
        key = ("+".join(failed), retained) if failed else ("none", 1.)
        result[key] = weight
    return result


def stacks(states):
    """Compute conditional means and spatial spreads from retained annual states.

    Parameters
    ----------
    states : pandas.DataFrame
        First-host annual outcomes for each fixed performance event.

    Returns
    -------
    pandas.DataFrame
        Probability-weighted means and conditional standard deviations per unique hectare.
    """
    rows = []
    columns = [name for name in states if name.endswith("_kg_ha_yr")]
    for (order, pol), group in states.groupby(["cps_order", "pollutant"], sort=False):
        codes = order.split(">")
        observed = group.set_index(["reduced_cps", "retained_fraction"])[columns]
        if not observed.index.is_unique:
            raise ValueError("Duplicate first-host performance state")
        for p, retained in _failure_cases():
            for shared in ([False, True] if len(codes) > 1 and p > 0 else [False]):
                weights = _weights(codes, p, retained, shared)
                values = observed.loc[list(weights)]
                w = np.array(list(weights.values()))
                if not np.isfinite(values).all().all() or not np.isclose(w.sum(), 1.):
                    raise ValueError("Incomplete first-host performance states")
                means = values.T @ w
                variance = w @ (values.avoided_kg_ha_yr - means.avoided_kg_ha_yr) ** 2
                rows.append(dict(cps_order=order, pollutant=pol, unique_ha=1, practice_ha=len(codes),
                                 failure_probability=p, retained_fraction=retained,
                                 within_field="shared" if shared else "independent", **means.to_dict(),
                                 sd_two_independent_fields_kg_ha_yr=np.sqrt(variance / 2),
                                 sd_two_shared_fields_kg_ha_yr=np.sqrt(variance)))
    return pd.DataFrame(rows)
