"""Describe crossed East Fork responses and precision across independent pilot runs."""

from math import sqrt

import numpy as np

from basin_bmp_sim.analysis.experiment_analysis import crossed_variance
from basin_bmp_sim.common.validation import finite


def _observations(values, dimensions):
    """Require a complete real-valued array, allowing binary indicators.

    Parameters
    ----------
    values : array_like
        Scalar observations arranged by their experimental units.
    dimensions : int
        Expected number of axes.

    Returns
    -------
    numpy.ndarray
        A nonempty array of finite observations in double precision.
    """
    data = np.asarray(values)
    if (data.ndim != dimensions or not data.size or np.ma.is_masked(values)
            or data.dtype.kind not in "biuf" or not np.isfinite(data).all()):
        raise ValueError(f"Expected complete finite observations on {dimensions} axes")
    return data.astype(float, copy=False)


def partition(grid):
    """Separate the four observed sources of variation within one balanced pilot.

    Parameters
    ----------
    grid : array_like
        Inventory by shared parameter set by conditional replicate. Use aligned
        cellwise differences for a paired comparison.

    Returns
    -------
    dict
        Mean, population variance and fractional shares. Constant outcomes have
        undefined shares, represented by NaN for tabular export.
    """
    data = _observations(grid, 3)
    # The framework indexes shared parameter sets first.
    result = crossed_variance(data.swapaxes(0, 1))
    variance = result["population_variance"]
    fractions = result["fractions"]
    if not variance:
        fractions = dict.fromkeys(fractions, np.nan)
    elif not np.isclose(sum(fractions.values()), 1., rtol=0, atol=1e-10):
        raise ValueError("Variance components do not reconcile")
    return dict(mean=float(data.mean()), variance=variance,
                implementation_share=fractions["between_inventories"],
                shared_share=fractions["between_parameter_sets"],
                interaction_share=fractions["parameter_inventory_interaction"],
                conditional_share=fractions["within_combination"])


def precision(estimates, tolerance):
    """Estimate Monte Carlo error from equal-sized independent whole-grid repeats.

    Parameters
    ----------
    estimates : array_like
        One scalar estimate per independently seeded complete experiment.
        For paired strategies supply one contrast per independent experiment.
    tolerance : float
        Positive absolute tolerance on the standard error of the reported mean.

    Returns
    -------
    dict
        Mean estimate, number of blocks, standard error, tolerance and status.
        A single block or identical block estimates leave the error unresolved.
    """
    data = _observations(estimates, 1)
    tolerance = finite(tolerance, "MCSE tolerance")
    if tolerance <= 0:
        raise ValueError("MCSE tolerance must be positive")
    blocks = len(data)
    error = np.nan
    status = "few_blocks" if blocks < 5 else "constant_blocks"
    if data.min() != data.max():
        error = finite(data.std(ddof=1) / sqrt(blocks), "MCSE")
        if blocks >= 5:
            status = "met" if error <= tolerance else "unresolved"
    return dict(estimate=finite(data.mean(), "mean"), blocks=blocks, mcse=error,
                tolerance=tolerance, status=status)
