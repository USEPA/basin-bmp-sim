"""Verify the full-host controls isolating treatment response from load generation."""

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_demo_models import _ranks, model_comparison
from scripts.east_fork_practice_study import responses
from scripts.east_fork_transport_inputs import STUDIES


def test_rank_tolerance():
    """Avoid splitting numerical ties or merging genuine differences."""
    assert _ranks(pd.Series([1., 1. + 1e-11, 1. - 2e-9])).tolist() == [1, 1, 3]
    assert _ranks(pd.Series([-0.1, 0., 0.2])).tolist() == [3, 2, 1]


@pytest.fixture(scope="module")
def models():
    """Rebuild both native controls and two intermediate cases once.

    Returns
    -------
    pandas.DataFrame
        Deterministic whole-parcel comparisons.
    """
    return model_comparison()


def test_equal_hosts_and_source_masses(models):
    """Check the shared land, annual mass and distinct PLET/RUSLE source reconstruction.

    Parameters
    ----------
    models : pandas.DataFrame
        Matched control results.
    """
    assert len(models) == 36 and not models.duplicated(["case", "pollutant", "cps"]).any()
    assert models.host_ids.nunique() == 1 and len(set(models.host_ids.iloc[0].split("|"))) == 10
    np.testing.assert_allclose(models.host_ha, 200.917470, rtol=0, atol=.00001)
    np.testing.assert_allclose(models.surface_kg_yr * models.surface_efficiency, models.surface_reduction_kg_yr)
    np.testing.assert_allclose(models.surface_reduction_kg_yr + models.subsurface_reduction_kg_yr,
                               models.reduction_kg_yr)
    assert models.loc[models.case != "statistical", "subsurface_reduction_kg_yr"].eq(0).all()
    n = models[(models.formulation == "statistical") & (models.pollutant == "TN")]
    np.testing.assert_allclose(n.surface_kg_yr, 7.5 * n.host_ha)
    np.testing.assert_allclose(n.subsurface_kg_yr, 17.5 * n.host_ha)
    plet = models[models.formulation == "plet_rusle"]
    assert plet.case.eq("plet_rusle").all() and len(plet) == 9
    for pol, expected in (("TN", 3058.05551), ("TP", 1018.08018), ("TSS", 1472965.94687)):
        np.testing.assert_allclose(plet.loc[plet.pollutant == pol, "surface_kg_yr"], expected, rtol=1e-7)
    assert plet.loc[plet.pollutant == "TN", "subsurface_kg_yr"].min() > 900


def test_one_change_at_a_time(models):
    """Check where rankings change and preserve tied phosphorus responses.

    Parameters
    ----------
    models : pandas.DataFrame
        Matched control results.
    """
    native, surface, swapped, plet = (group.set_index(["pollutant", "cps"]).sort_index()
                                     for _, group in models.groupby("case", sort=False))
    assert native.change_from_previous_kg_yr.isna().all()
    np.testing.assert_allclose(surface.surface_efficiency, native.surface_efficiency)
    np.testing.assert_allclose(surface.change_from_previous_kg_yr, -native.subsurface_reduction_kg_yr)
    np.testing.assert_allclose(swapped.change_from_previous_kg_yr,
                               native.surface_kg_yr * (swapped.surface_efficiency - surface.surface_efficiency))
    np.testing.assert_allclose(plet.surface_efficiency, swapped.surface_efficiency)
    np.testing.assert_allclose(plet.change_from_previous_kg_yr,
                               (plet.surface_kg_yr - swapped.surface_kg_yr) * plet.surface_efficiency)
    for frame, leaders in ((native, [340, 590, 329]), (surface, [340, 329, 329]),
                           (swapped, [590, 329, 329]), (plet, [590, 329, 329])):
        assert [frame.xs(pol).query("rank == 1").index.item() for pol in ("TN", "TP", "TSS")] == leaders
    assert surface.xs("TP")["rank"].to_dict() == {329: 1, 340: 2, 590: 2}
    assert native.at[("TP", 329), "subsurface_reduction_kg_yr"] < 0
    assert plet.at[("TSS", 590), "reduction_kg_yr"] == 0.

def test_surface_input_tables():
    """Verify the intermediate controls change only the named response coefficients."""
    expected = responses()
    for name, key in (("statistical_surface", "surface_only"), ("plet_surface", "plet_surface")):
        actual = pd.read_csv(STUDIES / f"efficiency_{name}.csv")
        pd.testing.assert_frame_equal(actual, expected[key].reset_index(drop=True))


def test_retained_outlet_values(models):
    """Require the reported avoided mass and rank to follow the signed outlet changes.

    Parameters
    ----------
    models : pandas.DataFrame
        Whole-host comparison with provenance from each retained record.
    """
    assert models.groupby("cps").inventory_sha256.nunique().eq(1).all()
    assert models.strategy.eq("cps_" + models.cps.astype(str)).all()
    assert models.evaluation_seed.nunique() == 1
    avoided = models.baseline_kg_yr - models.scenario_kg_yr
    np.testing.assert_allclose(models.reduction_kg_yr, avoided, atol=1e-7)
    expected = avoided.groupby([models.case, models.pollutant]).transform(_ranks)
    np.testing.assert_array_equal(models["rank"], expected)
