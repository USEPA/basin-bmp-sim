"""Check the frozen East Fork archive comparison without bundling historical study databases."""

import pandas as pd
import pytest

from scripts.east_fork_archive_check import ARCHIVES, KEY, _compare, _estimates, run


def test_signed_block_estimates():
    """Retain adverse draws and use independent paired blocks for the standard error."""
    rows = []
    for block, masses in ((1, {329: [1., 3.], 590: [-2., 10.]}), (2, {329: [2., 2.], 590: [8., 8.]})):
        for code, pair in masses.items():
            for kg in pair:
                rows.append(("county", "susceptible", "TP", "uniform", "budget", code, block, 1, 60., kg))
    gaps, ratios = _estimates(pd.DataFrame(rows, columns=[*KEY, "block", "inventory", "usd", "kg"]))
    # Differences of 2 and 6 across two independent blocks.
    assert gaps.loc[("county", "uniform"), "mean_kg_yr"] == 4.
    assert gaps.loc[("county", "uniform"), "mcse_kg_yr"] == pytest.approx(2.)
    assert ratios.xs(590, level="cps").public_usd_kg.item() == 10.
    reference = gaps.reset_index()
    assert _compare(gaps, reference, 1).difference_mean_kg_yr.eq(0).all()
    with pytest.raises(ValueError, match="grid"):
        _compare(gaps, reference, 9)
    with pytest.raises(ValueError, match="endpoint"):
        _compare(gaps, reference.assign(mean_kg_yr=-4.), 1)
    with pytest.raises(ValueError, match="endpoint"):
        _compare(gaps, reference.assign(mcse_kg_yr=float("nan")), 1)


def test_reject_altered_archive(tmp_path):
    """Protect the existing comparison and reject archive changes before extraction.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Test location for an invalid archive and a pre-existing directory.
    """
    output = tmp_path / "check"
    (tmp_path / next(iter(ARCHIVES))).write_bytes(b"changed")
    with pytest.raises(ValueError, match="archive"):
        run(tmp_path, output)
    assert not output.exists()
    output.mkdir()
    with pytest.raises(FileExistsError):
        run(tmp_path, output)
