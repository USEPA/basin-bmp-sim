"""Check pilot variance shares and precision without relying on the spatial inputs."""

import numpy as np
import pytest

from scripts.east_fork_pilot_precision import partition, precision


def test_balanced_contrast_components():
    """Recover the four orthogonal terms after canceling a common background."""
    sites = np.array([-1, 1])[:, None, None]
    science = np.array([-1, 0, 1])[None, :, None]
    local = np.array([-1, 1])[None, None, :]
    change = -10 + 2 * sites + 3 * science + 6 * sites * science + local
    background = 100 + 5 * sites
    # The shared factor has variance 2/3. The other two each have variance 1.
    result = partition((background + change) - background)
    assert result == pytest.approx(dict(mean=-10, variance=35, implementation_share=4/35,
                                       shared_share=6/35, interaction_share=24/35, conditional_share=1/35))
    assert partition(np.repeat(change, 3, axis=2)) == pytest.approx(result)


def test_fixed_and_shared_axes():
    """Reusing shared draws across many plans cannot create implementation variance."""
    grid = np.broadcast_to(np.array([True, False, True])[None, :, None], (100, 3, 1))
    assert partition(grid)["shared_share"] == pytest.approx(1.)
    assert partition(grid)["conditional_share"] == 0
    constant = partition(np.full((21, 3, 2), .3))
    assert constant["variance"] == 0
    assert all(np.isnan(v) for k, v in constant.items() if k.endswith("_share"))


def test_independent_blocks_and_paired_differences():
    """Measure precision of a paired difference on five independent whole grids."""
    common = np.arange(5) * 100.
    offsets = np.array([-2., -1., 0., 1., 2.])
    differences = (common + offsets) - common
    check = precision(differences, 1.)
    assert check["estimate"] == 0 and check["blocks"] == 5
    assert check["mcse"] == pytest.approx(np.sqrt(.5))
    assert check["status"] == "met"
    assert precision(differences, .5)["status"] == "unresolved"
    assert precision(differences, check["mcse"])["status"] == "met"
    assert precision(differences[:4], 10.)["status"] == "few_blocks"
    assert np.isnan(precision([0.], 1.)["mcse"])
    tie = precision(np.ones(8), .02)
    assert tie["status"] == "constant_blocks" and np.isnan(tie["mcse"])


def test_incomplete_or_misindexed_experiments():
    """Fail before computing statistics from invalid grids or collapsed evaluations."""
    for data in [[], [1, np.inf], [np.nan], ["2"], np.ma.array([3.], mask=True)]:
        with pytest.raises(ValueError):
            precision(data, .1)
        with pytest.raises(ValueError):
            partition(np.asanyarray(data).reshape(1, 1, -1))
    with pytest.raises(ValueError):
        precision(np.ones((2, 3, 4)), .1)
    with pytest.raises(ValueError):
        partition(np.ones((2, 3)))
    for invalid in (0, -1, np.inf, np.nan, True):
        with pytest.raises(ValueError):
            precision([1., 2.], invalid)
