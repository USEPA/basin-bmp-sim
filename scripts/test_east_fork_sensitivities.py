"""Verify the matched-land break-even using the actual nominal annual model."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.annual.assets import discover_evaluation_assets
from basin_bmp_sim.science.annual.evaluator import create_evaluator
from scripts.east_fork_framework_inputs import build_inputs
from scripts.east_fork_sensitivities import _threshold


def test_nominal_switch(tmp_path):
    """Vary only deep TN mass on identical land and recover the exact tie.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary directory for the annual inputs.
    """
    folder = tmp_path / "inputs"
    land = gpd.GeoDataFrame({"pid": [10]}, crs=32617, geometry=[box(232085, 4335522, 232185, 4335622)])
    build_inputs(folder, land)
    inventories = {}
    for cps in (340, 590):
        strategy = BMPStrategy(dict(
            schema_version=1, base_seed=42, n_realizations=1, max_placements=1,
            practices=[dict(cps=cps, weight=1)],
            parcels=[dict(pid=10, area_ha=1., perim_m=400., weight=1, eligible_cps=[cps])]))
        inventories[cps] = strategy.generate(1, strategy.worker_seed(1))
    path = folder / "test_split.yaml"
    cfg = yaml.safe_load((folder / "formulation_fixed.yaml").read_text())
    reference = create_evaluator({}, discover_evaluation_assets({"model_config": folder / "formulation_fixed.yaml"}))
    for deep, expected in ((.30, .125), (1/3, 0.), (.40, -.25)):
        cfg["pathway_uncertainty"] = {"TN": {"by_pid": {
            "10": {"surface": .3, "shallow_given_subsurface": 1 - deep / .7}}}}
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        model = create_evaluator({}, discover_evaluation_assets({"model_config": path}))
        avoided = {}
        for code, inventory in inventories.items():
            result = model(inventory, np.random.default_rng(0))
            control = reference(inventory, np.random.default_rng(0))
            pair = result["TN_export"]["1"]
            assert pair["baseline"] == pytest.approx(25.)
            for name in ("TP_export", "TSS_export"):
                assert result[name] == control[name]
            if deep == .3:
                assert pair == pytest.approx(control["TN_export"]["1"])
            avoided[code] = pair["baseline"] - pair["scenario"]
        assert avoided[340] - avoided[590] == pytest.approx(expected)


def test_empty_plan_and_failed_balance():
    """Leave a zero-mass ratio undefined and detect a changed response."""
    key = dict(case="paths_wide", rule="uniform", inventory=1, landscape_id=1, landscape_seed="0",
               limit="matched", pollutant="TN")
    data = pd.DataFrame([dict(key, cps=c, avoided_kg_yr=0.) for c in (340, 590)])
    enrolled = pd.DataFrame([dict(key, cps=340, enrolled_kg_yr=0., deep_kg_yr=0.)])
    row = _threshold(data, enrolled).iloc[0]
    assert pd.isna(row.deep_fraction) and row.winner == "no_mass"
    data.loc[0, "avoided_kg_yr"] = 1.
    with pytest.raises(ValueError, match="matched TN contrast"):
        _threshold(data, enrolled)


def test_signed_reversals():
    """Count opposite winners separately from ties and preserve exact map keys."""
    from scripts.east_fork_framework_results import _paired
    from scripts.east_fork_pilot_plans import RULES

    rows = []
    for case in ("fixed", "loads", "paths_uniform", "paths_wide"):
        for j, seed in enumerate(("",) if case == "fixed" else ("1", str(2**64 - 1)), 1):
            for rule in RULES:
                for limit in ("matched", "budget", "prior"):
                    for cps in ((329, 340) if limit == "prior" else (329, 340, 590)):
                        value = 1. if cps == 340 else 0.
                        if case.startswith("paths") and cps == 590:
                            value = 2. if j == 1 else 1.
                        rows.append(dict(case=case, inventory=1, parameter_set_id=j, replicate_id=1,
                                         landscape_id=j if seed else 0, landscape_seed=seed,
                                         rule=rule, limit=limit, cps=cps, pollutant="TN", evaluation_seed=j,
                                         baseline_kg_yr=3., avoided_kg_yr=value))
    data = pd.DataFrame(rows[::-1])
    results = pd.DataFrame(_paired(data))
    contrast = results[(results.left == "uniform/matched/340") & (results.right == "uniform/matched/590")]
    for case, ref in (("paths_uniform", "fixed"), ("paths_wide", "loads")):
        row = contrast[contrast.case == case].iloc[0]
        assert row.reference == ref and row.n == 2 and row.strict_reversals == 1
        assert row.tie == .5 and row.mean_shift_kg_yr == -1.5
    data.loc[data.case == "paths_wide", "landscape_seed"] = "bad"
    with pytest.raises(ValueError, match="Unpaired sensitivity reference"):
        list(_paired(data))
