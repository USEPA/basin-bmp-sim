"""Check scoped random draws, signed mass and paired Fivemile decision summaries."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_pilot_plans import Design, candidate_table, plans
from scripts.east_fork_pilot_science import PATHS, assumptions, draws, grids, integrated_rates, local_loads
from scripts.east_fork_pilot_summary import KEY, TARGETS, describe, integrate, summarize


def test_response_means_and_source_normalization():
    """Integrate the normalized quantiles and check the signed symmetric envelopes."""
    settings = assumptions()
    _, curves, effects, _, _ = settings
    for pol, mean in (("TN", 34.5), ("TP", 2.8325), ("TSS", 508.75)):
        points = curves[curves.pollutant == pol]
        q, x = points.probability.to_numpy(), points.multiplier.to_numpy()
        assert q[0] == 0. and q[-1] == 1.
        assert np.all(np.diff(q) > 0) and np.all(np.diff(x) >= 0)
        np.testing.assert_allclose(points.original, mean * x)
        assert np.diff(q) @ ((x[1:] + x[:-1]) / 2) == pytest.approx(1.)
    samples = draws(Design(parameters=64), 1, settings)
    np.testing.assert_allclose(samples.performance, 1 - samples.failure_probability * .75)
    for (code, pol, path), row in effects.iterrows():
        lower, upper = row.value - row.radius, row.value + row.radius
        assert lower >= row["min"] - 1e-12 and upper <= row["max"] + 1e-12
        assert .5 * (lower + upper) == pytest.approx(row["mean"])
        assert samples[f"e_{code}_{pol}_{PATHS.index(path)}"].between(lower, upper).all()
    np.testing.assert_allclose(samples.e_340_TN_0, samples.linked_340_TN_0)
    np.testing.assert_allclose((samples.linked_340_TN_0 - .35) / .2, (samples.linked_590_TN_0 - .30) / .15)
    assert not samples.e_590_TN_0.equals(samples.linked_590_TN_0)
    assert samples.e_329_TP_1.min() < 0 < samples.e_329_TP_1.max()


def test_draw_axes_remain_paired_when_extending_grid():
    """Hold all earlier draws fixed when adding blocks, rows, columns or replicates."""
    settings = assumptions()
    small = Design(inventories=2, parameters=3, replicates=2, blocks=2)
    larger = replace(small, inventories=4, parameters=5, replicates=3, blocks=6)
    fields = pd.DataFrame({"pid": [1, 2]})
    first = draws(small, 1, settings)
    pd.testing.assert_frame_equal(first, draws(larger, 1, settings).head(3))
    assert not first.failure_probability.equals(draws(small, 2, settings).failure_probability)
    local = local_loads(small, 1, fields, settings[1], "TP")
    expanded = local_loads(larger, 1, fields, settings[1], "TP")
    np.testing.assert_array_equal(local, expanded[:2, :3, :2])
    assert np.unique(local).size == local.size


def test_distinct_mass_exposures_and_common_draws():
    """Reconstruct every TP contrast from two fields and fixed pathway fractions."""
    settings = assumptions()
    design = Design(inventories=2, parameters=3, replicates=2)
    fields = pd.DataFrame(dict(pid=[1, 2], crop_ha=[2., 3.], tile_crop_ha=[0., 1.]))
    mask = np.array([[True, False], [True, True]])
    masks = {("uniform", "matched", cps): mask for cps in (340, 590)}
    params = draws(design, 1, settings)
    params[["e_340_TP_0", "e_340_TP_1", "e_340_TP_2"]] = [.4, .1, .05]
    params[["e_590_TP_0", "e_590_TP_1", "e_590_TP_2"]] = [.4, .25, .15]
    result, sample = grids(design, 1, fields, masks, settings, params, "TP")
    local = local_loads(design, 1, fields, settings[1], "TP")
    np.testing.assert_array_equal(sample, local[0, 0, 0])
    crop = 2 * local[..., 0]
    crop[1] += 3 * local[1, ..., 1]
    tile = np.zeros_like(crop)
    tile[1] = local[1, ..., 1]
    scale = (1 - .75 * params.failure_probability.to_numpy())[None, :, None]
    shared = params.shared_TP.to_numpy()[None, :, None] * np.array([2., 5.])[:, None, None]
    expected = dict(statistical=.2275 * crop, mapped=.39 * .4 * crop + .52 * .1 * tile,
                    plet_surface=.39 * .07 * crop, adverse=.39 * .4 * crop - .52 * .2 * tile,
                    shared_load=np.broadcast_to(.2275 * shared, crop.shape))
    for case, kg in expected.items():
        np.testing.assert_allclose(result[case, "uniform", "matched", 340], scale * kg)
    np.testing.assert_allclose(result["statistical", "uniform", "matched", 590], scale * .3445 * crop)
    # Both fields enrolled. All five hectares carry surface load,
    # while just one hectare carries a mapped shallow response.
    nominal = dict(statistical=.2275 * 5, mapped=.39 * .4 * 5 + .52 * .1,
                   plet_surface=.39 * .07 * 5, adverse=.39 * .4 * 5 - .52 * .2,
                   shared_load=.2275 * 5)
    for case, kg in nominal.items():
        base, extra = integrated_rates(settings, "TP", case, 340)
        assert 5 * base + extra == pytest.approx((1 - .15 * .75) * kg)


def test_paired_decisions_and_pooled_components():
    """Use the same signed pairs in block comparisons and count each physical plan once."""
    fields, cap = candidate_table(pd.DataFrame(dict(pid=[1, 2], crop_ha=[2., 3.], tile_crop_ha=[0., 1.])))
    design = Design(inventories=2, parameters=2, replicates=2, blocks=2)
    threshold = TARGETS["TN"]
    settings = assumptions()
    baseline = np.full((2, 2, 2), threshold)
    change = np.array([-2., 0., 1., 1.]).reshape(2, 2, 1)
    blocks, differences, details = [], [], []
    for block in (1, 2):
        masks, plans_table, _, _ = plans(design, block, fields, cap)
        details.append(plans_table)
        samples = draws(design, block, settings)
        values, _ = grids(design, block, fields, masks, settings, samples, "TN")
        values["statistical", "uniform", "matched", 340] = baseline + (block - 1) * change
        values["statistical", "uniform", "matched", 590] = baseline
        levels, pairs = describe(block, "TN", values)
        integrate(block, "TN", levels, pairs, plans_table, settings)
        blocks.extend(levels)
        differences.extend(pairs)
    rows = pd.DataFrame(blocks)
    q = rows[KEY].drop_duplicates().assign(p05=0., p50=0., p95=0.)
    summary, pairs, prices = summarize(rows, pd.DataFrame(differences), q, pd.concat(details))
    pair = pairs.query("case == 'statistical' and left == 'uniform/matched/340' and right == 'uniform/matched/590'")
    assert len(pair) == 1
    assert pair.win.item() == .25 and pair.tie.item() == .625
    assert pair.attainment_gap.item() == -.125
    assert pair.attainment_gap_mcse.item() == pytest.approx(.125)
    scale = 1 - .15 * .75
    assert pair.integrated.item() == pytest.approx((9. - 8.875) * 5 * scale)
    covered = summary.query("case == 'statistical' and rule == 'uniform' and limit == 'matched' and cps == 340")
    assert covered.attainment.item() == .875
    assert covered.within_grid_variance.item() == pytest.approx(.75)
    assert covered.implementation_share.item() == pytest.approx(2/3)
    assert covered.shared_share.item() == pytest.approx(1/6)
    assert covered.interaction_share.item() == pytest.approx(1/6)
    assert covered.conditional_share.item() == 0
    assert covered.public_usd.item() == pytest.approx(fields.public_340_cents.sum() / 100)
    assert covered.public_per_kg.item() == pytest.approx(covered.public_usd.item() / (9 * 5 * scale))
    assert len(prices) == len(masks)
    with pytest.raises(ValueError, match="Missing percentile"):
        summarize(rows, pd.DataFrame(differences), q.iloc[1:], pd.concat(details))
