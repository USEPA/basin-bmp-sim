"""Check the independent, analytical Fivemile ranking diagnostic."""

from fractions import Fraction

import numpy as np
import pytest

from scripts.east_fork_demo_ranks import _sign, ranks


def test_sign_handles_bounded_continuous_and_constant_contrasts():
    """Cover points, exact ties, symmetry and one triangular tail."""
    one = Fraction(1)
    assert _sign(0, []) == (0, 1, 0)
    assert _sign(-one, []) == (0, 0, 1)
    assert _sign(one, [one]) == (1, 0, 0)
    assert _sign(-one, [one]) == (0, 0, 1)
    assert _sign(0, [one, 2 * one]) == (one / 2, 0, one / 2)
    # Sum of two uniforms on [-1, 1] exceeds 1 on a triangle of area 1/2 in a square of area 4.
    assert _sign(-one, [one, one]) == (one / 8, 0, 7 * one / 8)


def test_ranking_probabilities_from_pilot_tables():
    """Verify physical contrasts and rank dependence using the shipped bounds."""
    data = ranks().set_index(["pollutant", "case", "left_cps", "right_cps"])
    probs = data[["exact_win", "exact_tie", "exact_loss"]]
    assert data.index.is_unique and len(data) == 18 and ((probs >= 0) & (probs <= 1)).all().all()
    np.testing.assert_allclose(probs.sum(axis=1), 1.)
    independent = data.loc[("TN", "statistical", 340, 590)]
    linked = data.loc[("TN", "linked_response", 340, 590)]
    assert independent.center_kg_ha_yr == linked.center_kg_ha_yr == .125
    assert independent.uniform_terms == 6 and linked.uniform_terms == 2
    assert independent.exact_win == pytest.approx(.5205169961467383, abs=1e-12)
    assert linked.exact_win == .625
    assert 0 < data.at[("TN", "statistical", 329, 340), "exact_win"] < 1e-8
    assert data.at[("TSS", "linked_response", 329, 340), "uniform_terms"] == 0
    assert data.at[("TSS", "linked_response", 329, 340), "exact_win"] == 1
