"""Integrate paired practice rankings on common land under the pilot's response assumptions."""

from fractions import Fraction
from itertools import combinations
from math import factorial, prod

import pandas as pd

from scripts.east_fork_matched import CODES
from scripts.east_fork_pilot_science import PATHS, assumptions


def _sign(center, radii):
    """Integrate a constant plus independent symmetric uniform terms by inclusion and exclusion.

    Parameters
    ----------
    center : Fraction
        Difference of the two nominal rates.
    radii : list of Fraction
        Absolute half-widths of the nonconstant terms.

    Returns
    -------
    tuple
        Probabilities of a strictly positive, zero and strictly negative contrast.
    """
    if not radii:
        return int(center > 0), int(center == 0), int(center < 0)
    # By symmetry the win probability equals the volume fraction below
    # center + sum(radii) in a box with side lengths twice the radii.
    limit = center + sum(radii)
    widths = [2 * h for h in radii]
    n = len(widths)
    volume = sum((-1) ** k * max(Fraction(0), limit - sum(subset)) ** n
                 for k in range(n + 1) for subset in combinations(widths, k))
    win = volume / (factorial(n) * prod(widths))
    return win, 0, 1 - win


def ranks():
    """Check which practice has the larger benefit for each positive, matched plan.

    Shared performance and common load-weighted area cancel from the sign.
    Pathway-specific exposure or different sets of fields break this shortcut.

    Returns
    -------
    pandas.DataFrame
        Analytical sign probabilities by pollutant, response dependence and
        ordered practice pair. Positive favors the left practice.
    """
    rates, curves, table, (_, high, retained), _ = assumptions()
    if (high * (1 - retained) >= 1 or (curves.multiplier < 0).any()
            or (curves.loc[curves.probability > 0, "multiplier"] <= 0).any()):
        raise ValueError("The common loading and performance factors must be positive almost surely")
    rows = []
    for pol in rates.index:
        centers, widths = {}, {}
        for code in CODES:
            centers[code], widths[code] = Fraction(0), []
            for path in PATHS:
                # Use exact decimal inputs so equal half-widths cancel exactly.
                values = table.loc[(code, pol, path)]
                mean, low, high_bound = (Fraction(str(values[k])) for k in ("value", "min", "max"))
                rate = Fraction(str(rates.at[pol, path]))
                centers[code] += rate * mean
                widths[code].append(rate * min(mean - low, high_bound - mean))
        for left, right in combinations(CODES, 2):
            difference = centers[left] - centers[right]
            a, b = widths[left], widths[right]
            linked = [abs(x - y) for x, y in zip(a, b, strict=True)]
            for case, terms in (("statistical", a + b), ("linked_response", linked)):
                radii = [h for h in terms if h]
                win, tie, loss = _sign(difference, radii)
                rows.append(dict(pollutant=pol, case=case, left_cps=left, right_cps=right,
                                 exact_win=float(win), exact_tie=float(tie), exact_loss=float(loss),
                                 center_kg_ha_yr=float(difference), uniform_terms=len(radii)))
    return pd.DataFrame(rows)
