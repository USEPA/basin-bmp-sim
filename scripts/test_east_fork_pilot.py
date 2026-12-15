"""Check whole-unit planning, common draws and a real, small Fivemile study."""

import json

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_pilot import run
from scripts.east_fork_pilot_plans import AREA_HA, Design, candidate_table, plans, prefix
from scripts.east_fork_pilot_summary import SHARES


def test_stop_at_unaffordable_and_skip_only_preexisting():
    """Preserve order, including exact affordability and existing-practice exclusions."""
    order = np.array([[1, 0, 2], [2, 1, 0]])
    cost = np.array([5, 4, 1])
    np.testing.assert_array_equal(prefix(order, cost, 5), [[False, True, False], [False, True, True]])
    allowed = np.array([[False, True, True], [True, False, True]])
    np.testing.assert_array_equal(prefix(order, cost, 5, allowed), [[False, True, True], [False, False, True]])
    assert not prefix(order, cost, 0).any()


def test_admissible_land_and_design():
    """Reject invalid axes, ambiguous area, duplicate units and absent tile support."""
    for kwargs in (dict(blocks=1), dict(parameters=True), dict(seed=-1), dict(replicates=3.5)):
        with pytest.raises(ValueError):
            Design(**kwargs)
    land = pd.DataFrame(dict(pid=[11, 12], crop_ha=[1., 2.], tile_crop_ha=[0., .5]))
    for bad in (land[::-1], land.assign(pid=1), land.assign(crop_ha=np.nan),
                land.assign(tile_crop_ha=0.), land.assign(tile_crop_ha=[2., 0.])):
        with pytest.raises(ValueError):
            candidate_table(bad)
    fields, cap = candidate_table(land)
    assert cap == 8799000
    np.testing.assert_allclose(fields.drainage, [1 / 6, 5 / 6])
    np.testing.assert_allclose(fields[["uniform", "area", "drainage"]].sum(), 1.)


def test_same_plan_cohort_after_extending_scientific_axes():
    """Check random order, costs and eligibility with a binding cap."""
    fields, cap = candidate_table(pd.DataFrame(dict(pid=list(range(10)), crop_ha=[300.] * 10,
                                                    tile_crop_ha=np.arange(10) * 10.)))
    first = plans(Design(inventories=6, parameters=2), 1, fields, cap)
    extended = plans(Design(inventories=7, parameters=5, replicates=6), 1, fields, cap)
    for key, mask in first[0].items():
        np.testing.assert_array_equal(mask, extended[0][key][:6])
        if key[1] == "matched":
            assert np.all(mask.sum(axis=1) == 1)
            np.testing.assert_array_equal(mask, first[0][key[0], key[1], 340])
    detailed = first[1]
    assert detailed.query("limit == 'budget' and cps == 329")["count"].eq(6).all()
    assert detailed.query("limit == 'budget' and cps == 590")["count"].eq(4).all()
    assert not detailed.query("limit == 'prior' and cps == 590").shape[0]
    assert detailed.public_usd.max() <= cap / 100
    assert first[3].included.sum() == detailed["count"].sum()


def test_small_pilot(tmp_path):
    """Reconstruct a grid, the priced inventory summaries and all replay comparisons.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest output parent.
    """
    dest = tmp_path / "small"
    cfg = Design(seed=112, blocks=2, inventories=3, parameters=3, replicates=2)
    run(dest, cfg, keep_grids=True)
    with pytest.raises(FileExistsError):
        run(dest, cfg)
    fields = pd.read_csv(dest / "fields.csv")
    assert len(fields) == 309
    np.testing.assert_allclose(fields[["crop_ha", "tile_crop_ha"]].sum(), [3635.751, 399.44439], atol=.0001)
    saved = pd.read_csv(dest / "plans.csv.gz")
    assert len(saved) == 2 * 3 * 24
    matched = saved[saved.limit == "matched"]
    assert matched.crop_ha.max() <= AREA_HA
    assert matched.groupby(["block", "inventory", "rule"]).ordered_pids.nunique().eq(1).all()
    assert saved.loc[saved.limit != "matched", "public_usd"].max() <= 87990
    np.testing.assert_allclose(saved.gross_usd, saved.producer_usd + saved.public_usd)
    inc = pd.read_csv(dest / "inclusion.csv")
    assert inc.included.sum() == saved["count"].sum()
    np.testing.assert_allclose(inc.frequency, inc.included / 6)

    rows = pd.read_csv(dest / "summary.csv")
    assert len(rows) == 3 * 24 * 5 + 9 and rows.mean_status.eq("few_blocks").all()
    np.testing.assert_allclose(rows[rows.within_grid_variance > 0][SHARES].sum(axis=1), 1.)
    keys = pd.read_csv(dest / "grids/TN.csv")
    matrices = np.fromfile(dest / "grids/TN.bin", dtype="<f8").reshape(2, len(keys), 3, 3, 2)
    query = "case == 'mapped' and rule == 'uniform' and limit == 'budget' and cps == 340"
    results = matrices[:, keys.query(query).index.item()]
    row = rows[rows.pollutant == "TN"].query(query).iloc[0]
    np.testing.assert_allclose([row["mean"], row.p05, row.p50, row.p95],
                               [results.mean(), *np.percentile(results, [5, 50, 95])])
    assert row.integrated == pytest.approx(.8875 * (row.crop_ha * 7.5 * .35 + row.tile_ha * 10 * .45))
    checks = pd.read_csv(dest / "replay.csv")
    assert len(checks) == 92
    for label in ("avoided_kg_yr", "attributed_kg_yr"):
        np.testing.assert_allclose(checks[label], checks.grid_kg_yr, rtol=0, atol=1e-7)
    inventories = json.loads((dest / "replay_inventories.json").read_text(encoding="utf-8"))
    assert len(inventories) == 6 and all(v["seed"] == cfg.seed for v in inventories.values())
