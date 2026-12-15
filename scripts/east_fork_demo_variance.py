"""Integrate the pilot's scientific uncertainty over the actual enrolled plans."""

from itertools import combinations

import numpy as np
import pandas as pd

from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_plans import LIMITS
from scripts.east_fork_pilot_science import CASES, PATHS, POLLUTANTS, assumptions
from scripts.east_fork_pilot_summary import SHARES


def _masks(plans, fields):
    """Read the observed plan distribution and check the identity of matched units.

    Parameters
    ----------
    plans, fields : pandas.DataFrame
        Ordered plans and unique candidate units.

    Returns
    -------
    dict
        Membership arrays in the same block, inventory and field order for every alternative.
    """
    locations = pd.Index(fields.pid)
    masks = {}
    labels = None
    for limit in LIMITS:
        for code in CODES:
            data = plans[(plans.rule == "uniform") & (plans.limit == limit) & (plans.cps == code)]
            data = data.set_index(["block", "inventory"]).sort_index()
            if labels is None:
                labels = data.index
            if data.empty or not data.index.is_unique or not labels.equals(data.index):
                raise ValueError("Unpaired physical plans")
            mask = np.zeros((len(data), len(fields)), dtype=bool)
            for row, ids in enumerate(data.ordered_pids):
                pos = locations.get_indexer([int(pid) for pid in str(ids).split()])
                if (pos < 0).any():
                    raise ValueError("Unknown field in plan")
                mask[row, pos] = True
            if (not np.array_equal(mask.sum(axis=1), data["count"])
                    or not np.allclose(mask @ fields.crop_ha.to_numpy(), data.crop_ha, rtol=0, atol=1e-8)
                    or not np.allclose(mask @ fields.tile_crop_ha.to_numpy(), data.tile_ha, rtol=0, atol=1e-8)):
                raise ValueError("Enrolled areas or counts disagree")
            if limit == "matched" and not np.array_equal(mask, masks.get((limit, CODES[0]), mask)):
                raise ValueError("Mismatched enrolled fields")
            masks[limit, code] = mask
    return masks


def moments(center, widths, performance, performance_var, local_var):
    """Resolve plan, shared, interaction and field variance with no response draws.

    Parameters
    ----------
    center : numpy.ndarray
        Plan by field response under mean coefficients, before common performance.
    widths : iterable
        Signed plan by field half-width for each independent uniform factor.
        Combine terms sharing a random rank before passing the arrays.
    performance, performance_var : float
        First moment and variance of the common multiplier, including any regional load.
    local_var : float
        Variance of each independent field multiplier with unit expectation.

    Returns
    -------
    dict
        Annual mean, variance in squared kg/yr, and four fractions for the sampled plans.
    """
    total = center.sum(axis=1)
    second = performance**2 + performance_var
    implementation = performance**2 * total.var()
    shared = performance_var * total.mean()**2
    interaction = performance_var * total.var()
    local = np.square(center).sum(axis=1).mean()
    for width in widths:
        aggregate = width.sum(axis=1)
        shared += second * aggregate.mean()**2 / 3
        interaction += second * aggregate.var() / 3
        local += np.square(width).sum(axis=1).mean() / 3
    parts = np.array([implementation, shared, interaction, local * local_var * second])
    variance = parts.sum()
    shares = parts / variance if variance else np.full(4, np.nan)
    return dict(expected_kg_yr=performance * total.mean(), variance=variance, **dict(zip(SHARES, shares)))


def _effects(fields, settings, case, pol, code):
    """Compute per-unit centers and signed coefficients of the shared random ranks.

    Parameters
    ----------
    fields : pandas.DataFrame
        Total and tile hectares for each candidate.
    settings : tuple
        Pilot science assumptions.
    case, pol : str
        Response case and pollutant.
    code : int
        Practice code.

    Returns
    -------
    tuple
        Mean mass by field and a dictionary of nonzero uniform terms.
    """
    rates, _, effects, _, _ = settings
    area = fields.crop_ha.to_numpy()
    center, terms = np.zeros(len(area)), {}
    for j, path in enumerate(PATHS):
        row = effects.loc[(code, pol, path)]
        mass = area * rates.at[pol, path]
        if case == "plet_surface":
            center += mass * row.plet_surface
            continue
        if case == "mapped" and j:
            mass = fields.tile_crop_ha.to_numpy() * rates.at[pol, path] if j == 1 else 0.
        center += mass * row.value
        if row.radius and np.any(mass):
            terms[(0 if case == "linked_response" else code, path)] = mass * row.radius
    return center, terms


def variance_table(plans, fields):
    """Integrate the science separately for every uniform program and practice contrast.

    Parameters
    ----------
    plans, fields : pandas.DataFrame
        Physical records and candidate units from the same pilot.

    Returns
    -------
    pandas.DataFrame
        Conditional moments across the empirical distribution of plans.
    """
    masks = _masks(plans, fields)
    settings = assumptions()
    _, curves, _, (low, high, retained), _ = settings
    perf = 1 - (low + high) * (1 - retained) / 2
    pvar = ((high - low) * (1 - retained))**2 / 12
    rows = []
    for pol in POLLUTANTS:
        curve = curves.loc[curves.pollutant == pol]
        x = curve.multiplier.to_numpy()
        lvar = np.diff(curve.probability) @ (x[:-1]**2 + x[:-1] * x[1:] + x[1:]**2) / 3 - 1
        for case in CASES:
            regional = case == "shared_load"
            common_var = pvar + (pvar + perf**2) * lvar if regional else pvar
            effects = {code: _effects(fields, settings, case, pol, code) for code in CODES}
            for limit in LIMITS:
                for codes in ([(c,) for c in CODES] + list(combinations(CODES, 2))):
                    base, widths = 0., {}
                    for sign, code in zip((1, -1), codes):
                        coefficient, terms = effects[code]
                        selected = masks[limit, code]
                        base = base + sign * selected * coefficient
                        for key, effect in terms.items():
                            widths[key] = widths.get(key, 0.) + sign * selected * effect
                    result = moments(base, widths.values(), perf, common_var, 0. if regional else lvar)
                    # Different question: hold one spatial load realization fixed
                    # across all plans. Average plan variances over possible maps.
                    area_var = base.sum(axis=1).var()
                    field_var = area_var if regional else base.var(axis=0).sum()
                    result["mean_load_plan_sd"] = perf * np.sqrt(area_var)
                    result["fixed_map_plan_rms_sd"] = perf * np.sqrt(area_var + lvar * field_var)
                    rows.append(dict(pollutant=pol, case=case, rule="uniform", limit=limit,
                                     left_cps=codes[0], right_cps=codes[1] if len(codes) == 2 else None, **result))
    return pd.DataFrame(rows).astype({"right_cps": "Int64"})
