"""Exercise the paired sensitivity figures with synthetic results."""

from itertools import product

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_framework_report import _plate
from scripts.east_fork_sensitivity_figures import sensitivity_plates


@pytest.fixture
def pilot(tmp_path):
    """Write synthetic plan, exposure and targeting rows in a temporary directory.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated directory.

    Returns
    -------
    pathlib.Path
        Table root with nonmatching records and exact 64-bit seed strings.
    """
    seeds = [2**64 - 1, 2**64 - 2]
    paths = ["loads", "paths_uniform", "paths_wide", "paths_narrow"]
    threshold = [dict(case=case, rule=rule, inventory=1, landscape_seed=seed,
                      deep_fraction=.3 if case == "loads" else .4, difference_kg_yr=10 if case == "loads" else -20)
                 for case, rule, seed in product(paths, ("area", "uniform", "drainage"), seeds)]
    pd.DataFrame(threshold).to_csv(tmp_path / "tn_threshold.csv", index=False)
    paired = [dict(case=case, pollutant=pol, left="drainage/budget/340", right="area/budget/340",
                   mean=i, p05=i - 1, p95=i + 1) for i, (case, pol) in enumerate(
                       product(("regional", "neighborhood", "loads"), ("TP", "TN")))]
    pd.DataFrame(paired).to_csv(tmp_path / "paired.csv", index=False)
    (tmp_path / "load_contact").mkdir()
    rows = [dict(case=case, landscape_seed=seed, removed_kg_yr=i)
            for i, (case, seed) in enumerate(product(("high_bypass", "independent", "low_bypass"), seeds))]
    pd.DataFrame(rows).to_csv(tmp_path / "load_contact/load_contact.csv", index=False)
    return tmp_path


def test_sensitivity_figures(pilot):
    """Plot only requested plan pairs and order the waterway contact scenarios.

    Parameters
    ----------
    pilot : pathlib.Path
        Synthetic results.
    """
    plots = dict(sensitivity_plates(pilot, _plate))
    ax = plots["pathways"].axes[0]
    assert any(np.allclose(line.get_xdata(), 1 / 3) for line in ax.lines)
    assert sum(len(c.get_offsets()) for c in ax.collections if c.get_clip_on()) == 24
    left, right = plots["dependence"].axes
    np.testing.assert_allclose(left.collections[-1].get_offsets()[:, 0], [5, 3, 1])
    np.testing.assert_allclose(right.collections[-1].get_offsets()[:, 0], [.5, 2.5, 4.5])


def test_empty_and_incomplete_sensitivities(pilot):
    """Keep zero-load plans out of win fractions and reject missing map pairs.

    Parameters
    ----------
    pilot : pathlib.Path
        Synthetic results.
    """
    path = pilot / "tn_threshold.csv"
    rows = pd.read_csv(path).assign(deep_fraction=np.nan, difference_kg_yr=0.)
    rows.to_csv(path, index=False)
    ax = dict(sensitivity_plates(pilot, _plate))["pathways"].axes[0]
    assert any(t.get_text() == "No enrolled nitrogen" for t in ax.texts)
    rows.iloc[:-1].to_csv(path, index=False)
    with pytest.raises(ValueError, match="threshold"):
        sensitivity_plates(pilot, _plate)
    rows.to_csv(path, index=False)
    contact = pilot / "load_contact/load_contact.csv"
    pd.read_csv(contact).iloc[:-1].to_csv(contact, index=False)
    with pytest.raises(ValueError, match="dependence"):
        sensitivity_plates(pilot, _plate)
