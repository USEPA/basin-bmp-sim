"""Verify Fivemile spatial sampling with the packaged statistical evaluator."""

from contextlib import closing
import sqlite3

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely import box
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.annual.assets import discover_evaluation_assets
from basin_bmp_sim.science.annual.evaluator import create_evaluator
from scripts.east_fork_framework_inputs import build_inputs
from scripts.east_fork_neighborhoods import write_neighborhoods


@pytest.fixture
def land():
    """Place the third centroid on the eastern edge of the first grid cell.

    Returns
    -------
    geopandas.GeoDataFrame
        Three one-hectare crop units.
    """
    return gpd.GeoDataFrame({"pid": [10, 11, 12]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205, 232950)])


def test_grid_scope_and_preserved_inputs(tmp_path, land):
    """Check the grid assignment, population and every original quantile.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    land : geopandas.GeoDataFrame
        Projected crop units.
    """
    folder = tmp_path / "inputs"
    build_inputs(folder, land)
    source = folder / "parcels_stochastic.gpkg"
    saved = source.read_bytes()
    with pytest.raises(ValueError, match="projected"):
        write_neighborhoods(folder, land.to_crs(4326))
    with pytest.raises(ValueError, match="pilot parcel IDs"):
        write_neighborhoods(folder, land.iloc[:2])
    cells = write_neighborhoods(folder, land.iloc[::-1])
    pd.testing.assert_frame_equal(cells, pd.read_csv(folder / "neighborhoods.csv"))
    assert cells.pid.tolist() == [10, 11, 12]
    assert cells["group"].tolist() == ["grid_232_4335", "grid_232_4335", "grid_233_4335"]
    assert source.read_bytes() == saved
    with closing(sqlite3.connect(source)) as db:
        original = pd.read_sql_query("SELECT * FROM input_pollutant_load_rate ORDER BY id", db)
    curves = original.drop(columns=["pid", "id"])
    for case, labels in (("neighborhood", cells["group"]), ("regional", "region")):
        expected = cells[["pid"]].assign(sample_group=labels).merge(curves, how="cross")
        with closing(sqlite3.connect(folder / f"parcels_{case}.gpkg")) as db:
            actual = pd.read_sql_query("SELECT * FROM input_pollutant_load_rate ORDER BY id", db)
        pd.testing.assert_frame_equal(actual[expected.columns], expected)


def test_grouped_scientific_draws(tmp_path, land):
    """Exercise partial sharing and both endpoints using the real rate tables.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.
    land : geopandas.GeoDataFrame
        Projected crop units.
    """
    folder = tmp_path / "inputs"
    build_inputs(folder, land)
    write_neighborhoods(folder, land)
    strategy = BMPStrategy(dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=1,
        practices=[dict(cps=340, weight=1)],
        parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[340]) for i in land.pid]))
    inventory = strategy.generate(1, strategy.worker_seed(1))
    cfg = yaml.safe_load((folder / "formulation_loads.yaml").read_text(encoding="utf-8"))
    draws = {}
    for case, probability in (("stochastic", 1.), ("neighborhood", 0.), ("neighborhood", 1.),
                              ("neighborhood", .7), ("regional", 1.)):
        spec = dict(cfg, parcels=f"parcels_{case}.gpkg", load_group_probability=probability)
        path = folder / f"{case}_{probability}.yaml"
        path.write_text(yaml.safe_dump(spec), encoding="utf-8")
        assets = discover_evaluation_assets({"model_config": path})
        evaluate = create_evaluator({"landscape_seed": 901}, assets)
        _, _, diagnostics = evaluate.evaluate_with_diagnostics(inventory, np.random.default_rng(43))
        records = pd.DataFrame(diagnostics["tables"]["background_pathways"])
        draws[case, probability] = records.pivot_table(
            index="pid", columns="pollutant", values="load_rate_kg_ha_yr", aggfunc="sum")
    independent = draws["stochastic", 1.]
    local = draws["neighborhood", 1.]
    partial = draws["neighborhood", .7]
    pd.testing.assert_frame_equal(independent, draws["neighborhood", 0.])
    assert (independent.nunique() == 3).all()
    assert (local.iloc[0] == local.iloc[1]).all() and (local.nunique() == 2).all()
    assert (draws["regional", 1.].nunique() == 1).all()
    assert ((partial == independent) | (partial == local)).all().all()
    assert (partial == independent).any().any() and (partial == local).any().any()
