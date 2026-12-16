"""Test portable crop inputs and stochastic draws using the packaged evaluator."""

from contextlib import closing
import sqlite3

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.annual.assets import discover_evaluation_assets
from basin_bmp_sim.science.annual.evaluator import create_evaluator
from scripts.east_fork_framework_inputs import build_inputs
from scripts.east_fork_matched import quantile_mean


@pytest.fixture
def inputs(tmp_path):
    """Write two one-hectare crop polygons inside the East Fork control domain.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty test directory.

    Returns
    -------
    pathlib.Path
        Shared geometry, rate tables and two portable model configurations.
    """
    units = gpd.GeoDataFrame({"pid": [10, 11]}, crs=32617, geometry=[
        box(x, 4335522, x + 100, 4335622) for x in (232085, 232205)])
    folder = tmp_path / "inputs"
    build_inputs(folder, units)
    return folder


def test_inputs_preserve_means_and_signed_uniform_ranges(inputs):
    """Check complete rate curves and signed response parameters before any draw.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated model inputs.
    """
    with closing(sqlite3.connect(inputs / "parcels_stochastic.gpkg")) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute("SELECT * FROM input_pollutant_load_rate")]
    assert len(rows) == 3 and all(r["pid"] is None and r["value"] is None for r in rows)
    assert {r["pollutant"]: quantile_mean(r) for r in rows} == pytest.approx(
        {"TN": 25., "TP": 1.3, "TSS": 250.})
    keys = ["cps", "pollutant", "pathway"]
    nominal = pd.read_csv(inputs / "efficiency_fixed.csv").set_index(keys).sort_index()
    effects = pd.read_csv(inputs / "efficiency_stochastic.csv").set_index(keys).sort_index()
    assert "mean" not in effects and effects.index.equals(nominal.index)
    assert len(effects) == 27
    assert effects.loc[(329, "TP", "shallow subsurface"), "min"] == pytest.approx(-.25)
    constants = effects.value.notna()
    assert constants.any() and effects.loc[constants, ["min", "max"]].isna().all().all()
    np.testing.assert_allclose(effects.value.fillna((effects["min"] + effects["max"]) / 2), nominal.value)


def test_native_draws_and_failure_retention(inputs):
    """Exercise independent parcel rates, shared response and native failure events.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated model inputs.
    """
    strategy = BMPStrategy(dict(
        schema_version=1, base_seed=42, n_realizations=1, max_placements=2,
        practices=[dict(cps=340, weight=1)],
        parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[340]) for i in (10, 11)]))
    inventory = strategy.generate(1, strategy.worker_seed(1))
    fixed = discover_evaluation_assets({"model_config": inputs / "formulation_fixed.yaml"})
    values = create_evaluator({}, fixed)(inventory, np.random.default_rng(43))
    assert values["TN_export"]["1"] == pytest.approx({"baseline": 50., "scenario": 32.})

    stochastic = discover_evaluation_assets({"model_config": inputs / "formulation_stochastic.yaml"})
    evaluator = create_evaluator({"response_seed": 11}, stochastic)
    values, _, diagnostics = evaluator.evaluate_with_diagnostics(inventory, np.random.default_rng(43))
    assert values == evaluator(inventory, np.random.default_rng(43))
    assert values != evaluator(inventory, np.random.default_rng(44))
    parcels = pd.DataFrame(diagnostics["tables"]["parcels"])
    rates = parcels.baseline_load_rate_TN_kg_ha_yr
    assert rates.nunique() == 2
    ratios = parcels.final_load_rate_TN_kg_ha_yr / rates
    assert ratios.iloc[0] == pytest.approx(ratios.iloc[1])

    failed = create_evaluator({"response_seed": 11, "bmp_fail_rate": 1.}, stochastic)
    residual = failed(inventory, np.random.default_rng(43))
    for metric, result in values.items():
        pair = result["1"]
        assert residual[metric]["1"]["baseline"] == pair["baseline"]
        avoided = pair["baseline"] - pair["scenario"]
        assert pair["baseline"] - residual[metric]["1"]["scenario"] == pytest.approx(.25 * avoided)


def test_same_field_rates_with_different_practices_and_responses(inputs):
    """Changing a response, physical plan or event seed must preserve the landscape.

    Parameters
    ----------
    inputs : pathlib.Path
        Generated study assets for two units.
    """
    maps = {}
    for case, cps, count, seed in (("loads", 329, 2, 1), ("susceptible", 590, 1, 2),
                                   ("stochastic", 340, 2, 3), ("stochastic", 590, 1, 4)):
        strategy = BMPStrategy(dict(
            schema_version=1, base_seed=42, n_realizations=1, max_placements=count,
            practices=[dict(cps=cps, weight=1)],
            parcels=[dict(pid=i, area_ha=1., perim_m=400., weight=1, eligible_cps=[cps]) for i in (10, 11)]))
        inventory = strategy.generate(1, strategy.worker_seed(1))
        assets = discover_evaluation_assets({"model_config": inputs / f"formulation_{case}.yaml"})
        for level in (0, 2**64 - 1):
            params = {"landscape_seed": level}
            if case == "stochastic":
                params.update(response_seed=seed, bmp_fail_rate=.2)
            run = create_evaluator(params, assets)
            _, _, diagnostics = run.evaluate_with_diagnostics(inventory, np.random.default_rng(seed))
            # The two efficiency CSVs enumerate pathways in different orders.
            rates = sorted(diagnostics["tables"]["background_pathways"],
                           key=lambda row: (row["pid"], row["pollutant"], row["pathway"]))
            assert len(rates) == 18 and all(r["landscape_seed"] == level for r in rates)
            assert maps.setdefault(level, rates) == rates
    assert [r["mass_kg_yr"] for r in maps[0]] != [r["mass_kg_yr"] for r in maps[2**64 - 1]]
