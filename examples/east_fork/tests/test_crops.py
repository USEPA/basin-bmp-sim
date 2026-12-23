"""Guard the physical plans, scientific inputs and conditional crop expectations."""
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from examples.east_fork.tools.rates import quantile_mean

ROOT = Path(__file__).resolve().parents[1]
CROPS = ROOT / "fivemile"
BUDGET = ROOT / "equal_budget"


def _inputs(path):
    """Resolve identical relative paths from the two formulation directories.

    Parameters
    ----------
    path : pathlib.Path
        Annual formulation YAML for the control or comparison.

    Returns
    -------
    dict
        Formulation with absolute input paths for cross-directory comparisons.
    """
    model = yaml.safe_load(path.read_bytes())
    for name in ("parcels", "outlets", "domain", "bmp_efficiency"):
        model[name] = (path.parent / model[name]).resolve(strict=True)
    return model


def test_deep_bound_pairing(tmp_path):
    """Verify that only deep phosphorus exposure changes between paired studies.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh output paths for native study preflight.
    """
    models = {}
    shared = {}
    for case in ("reference", "bound"):
        source = CROPS / f"study_deep_{case}.yaml"
        _, _, plan, _, _ = prepare_study(source, tmp_path / case)
        for key in ("replication_seeds", "strategies", "independent_replications"):
            assert plan[key] == shared.setdefault(key, plan[key])
        path = Path(plan["evaluation"])
        evaluation = yaml.safe_load(path.read_bytes())
        models[case] = _inputs(path.parent / evaluation.pop("input_files")["model_config"])
        assert evaluation == shared.setdefault("evaluation", evaluation)
    assert len(shared["replication_seeds"]) == 8
    assert shared["independent_replications"]["comparisons"] == [
        {"left": "uniform_budget_329", "right": "uniform_budget_590"}]
    original, bound = models["reference"], models["bound"]
    assert original == _inputs(BUDGET / "formulation.yaml")
    rules = original["bmp_exposure"] + [
        dict(cps=cps, pollutant="TP", pathway="deep subsurface", fraction=0.,
             efficiency_basis="conditional_on_susceptible_mass") for cps in (329, 340, 590)]
    assert bound == dict(original, bmp_exposure=rules)
    # The conditional sign reversal comes from the actual cap-limited areas.
    area = {}
    for entry in shared["strategies"]:
        path = Path(entry["strategy"])
        cfg = resolve_strategy(yaml.safe_load(path.read_bytes()), path.parent)
        blocks = []
        for rep in shared["replication_seeds"]:
            seed = rep["strategy_base_seeds"][entry["name"]]
            strategy = BMPStrategy(dict(cfg, base_seed=seed))
            plans = [strategy.generate(i, strategy.worker_seed(i)) for i in (1, 2)]
            blocks.append(np.mean([sum(p["design"]["cost_quantity_ha"] for p in plan["placements"])
                                   for plan in plans]))
        area[entry["name"]] = np.array(blocks)
    no_till, nutrient = area["uniform_budget_329"], area["uniform_budget_590"]
    ref = 1.3 * .8875 * (.215 * nutrient - .136 * no_till)
    low = 1.3 * .8875 * (.170 * nutrient - .130 * no_till)
    assert (ref > 0).all() and (low < 0).all()
    np.testing.assert_allclose([ref[0], low[0], ref.mean(), low.mean()], [41.27, -17.77, 42.85, -16.57],
                               atol=.005, rtol=0)
    assert 1.3 * .8875 * (.170 * nutrient[0] - .136 * no_till[0]) == pytest.approx(-31.23, abs=.005)
    paired = pd.read_csv(CROPS / "deep_blocks.csv")
    assert paired.block.tolist() == list(range(1, 9))
    gaps = paired[["reference", "no_deep"]]
    shift = gaps.no_deep - gaps.reference
    assert (shift < 0).all()
    threshold = pd.read_csv(CROPS / "attainment/precision.csv").set_index("metric").at["TP_gap", "mcse_goal"]
    assert [np.ceil((x.std() / threshold)**2) for x in (gaps.reference, gaps.no_deep, shift)] == [3693, 3087, 80]
    np.testing.assert_allclose(gaps.mean(), [27.68, -31.94], rtol=0, atol=.005)
    np.testing.assert_allclose(gaps.sem(), [53.71, 49.11], rtol=0, atol=.005)
    np.testing.assert_allclose([shift.mean(), shift.sem()], [-59.62, 7.86], rtol=0, atol=.005)


def test_factorial_expected_tp():
    """Each factorial switch preserves the expected effect per treated hectare."""
    contrasts = pd.read_csv(CROPS / "factorial/contrasts.csv")
    expected = []
    for case in contrasts.case:
        model = _inputs(CROPS / f"factorial/formulation_{case}.yaml")
        with closing(sqlite3.connect(model["parcels"].as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            rates = list(db.execute("SELECT * FROM input_pollutant_load_rate WHERE pollutant='TP'"))
        assert len(rates) == (309 if case.startswith("L1") else 1)
        for row in rates:
            assert (row["value"] if row["value"] is not None else quantile_mean(dict(row))) == pytest.approx(1.3)
        effect = pd.read_csv(model["bmp_efficiency"]).query("pollutant == 'TP'").copy()
        effect["mean"] = (effect["min"] + effect["max"]) / 2
        fraction = model["bmp_exposure"][0]["fraction"]
        if isinstance(fraction, dict):
            fraction = (1 - fraction["zero_probability"]) * fraction["mean_when_positive"]
        assert fraction == .5
        effect.loc[(effect.cps == 590) & (effect.pathway == "shallow subsurface"), "mean"] *= fraction
        shares = model["pollutant_load_rate_pathway_fractions"]["TP"]
        effect["weighted"] = effect["mean"] * effect.pathway.map(shares)
        expected.append(effect.groupby("cps").weighted.sum().to_numpy())
    np.testing.assert_allclose(expected, np.tile([.136, .175, .215], (8, 1)))
    np.testing.assert_allclose(contrasts.iloc[:, 4:].to_numpy().T @ expected, 0., atol=1e-12)
    assert 1.3 * .8875 * (expected[0][2] - expected[0][1]) == pytest.approx(.04615)


def test_drainage_association_on_actual_plans():
    """Check the targeting sensitivity at fixed mean susceptibility on the original crop map."""
    with closing(sqlite3.connect((BUDGET / "parcels.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        land = pd.read_sql_query("SELECT pid, crop_ha, tile_crop_ha FROM weight_drainage", db).set_index("pid")
    assert len(land) == 309 and land.index.is_unique
    assert (land.crop_ha < 1).sum() == 17
    assert land.crop_ha.min() * 10000 == pytest.approx(14.3093, abs=.0001)
    score = land.tile_crop_ha / land.crop_ha
    centered = score - np.average(score, weights=land.crop_ha)
    for slope in (-.5, 0., .5):
        susceptible = .5 + slope * centered
        assert susceptible.between(0, 1).all()
        assert np.average(susceptible, weights=land.crop_ha) == pytest.approx(.5)
    summaries = []
    for rule in ("uniform", "area", "drainage"):
        path = ROOT / f"science/strategies/{rule}_budget_590.yaml"
        strategy = BMPStrategy(resolve_strategy(yaml.safe_load(path.read_bytes()), path.parent))
        effects = []
        for index in (1, 2):
            plan = strategy.generate(index, strategy.worker_seed(index))
            ids = [int(p["pid"]) for p in plan["placements"]]
            selected = land.loc[ids]
            assert selected.index.is_unique and plan["total_cost_usd"] <= 87990
            # Weight each field by its own treated hectares before aggregating.
            effects.append([1.3 * .8875 * sum(selected.crop_ha * (.215 + .1 * b * centered.loc[ids]))
                            for b in (-.5, 0., .5)])
        summaries.append(np.mean(effects, axis=0))
    np.testing.assert_allclose(summaries, [[347.32, 346.42, 345.51], [345.61, 346.42, 347.24],
                                          [345.04, 347.62, 350.21]], rtol=0, atol=.005)


def test_mix_assignment_sensitivity(tmp_path):
    """Rotate the assigned practice before native enrollment at a constant public cap.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh preflight destination for the mixed targeting design.
    """
    source = CROPS / "study_targeting.yaml"
    _, _, plan, _, _ = prepare_study(source, tmp_path / "targeting")
    effects = {329: .136, 340: .175, 590: .215}
    codes = list(effects)
    rows = {}
    for entry in plan["strategies"]:
        cfg = resolve_strategy(yaml.safe_load(entry["inline_strategy"]), source.parent)
        results = []
        for rotation in range(3):
            lookup = {code: codes[(i + rotation) % 3] for i, code in enumerate(codes)}
            parcels = [dict(p, eligible_cps=[lookup[p["eligible_cps"][0]]]) for p in cfg["parcels"]]
            offers = {p["pid"]: p["eligible_cps"][0] for p in parcels}
            assert all(list(offers.values()).count(cps) == 103 for cps in codes)
            strategy = BMPStrategy(dict(cfg, parcels=parcels))
            reductions = []
            for index in (1, 2):
                inventory = strategy.generate(index, strategy.worker_seed(index))
                assert inventory["total_cost_usd"] <= 87990
                assert all(offers[p["pid"]] == p["cps"] for p in inventory["placements"])
                reductions.append(sum(p["design"]["cost_quantity_ha"] * effects[p["cps"]] * 1.3 * .8875
                                      for p in inventory["placements"]))
            results.append(np.mean(reductions))
        rows[entry["name"]] = results
    assert rows["uniform_budget_mix"] == pytest.approx([217.83, 167.99, 205.39], abs=.005)
    assert rows["area_budget_mix"] == pytest.approx([196.40, 175.79, 221.20], abs=.005)
    assert rows["drainage_budget_mix"] == pytest.approx([210.57, 159.37, 212.31], abs=.005)


def test_uniform_590_offer_screens():
    """Keep the full background while testing fragments and prior-use saturation."""
    from hashlib import sha256

    source = ROOT / "science/strategies/uniform_budget_590.yaml"
    cfg = resolve_strategy(yaml.safe_load(source.read_bytes()), source.parent)
    output = []
    for minimum_ha, prior in ((0, 0), (1, 0), (1, .5), (1, .75)):
        fields = []
        for p in cfg["parcels"]:
            token = f'fivemile-v1/590/{p["pid"]}'.encode("utf-8")
            draw = int.from_bytes(sha256(token).digest()[:8], "big") / 2**64
            offer = p["area_ha"] >= minimum_ha and draw >= prior
            fields.append(dict(p, eligible_cps=[590] if offer else []))
        assert len(fields) == 309
        eligible = {p["pid"] for p in fields if p["eligible_cps"]}
        strategy = BMPStrategy(dict(cfg, parcels=fields))
        averages = []
        for rid in (1, 2):
            plan = strategy.generate(rid, strategy.worker_seed(rid))
            selected = {p["pid"] for p in plan["placements"]}
            assert selected <= eligible
            assert plan["stop_reason"] == ("eligibility_exhausted" if prior == .75 else "budget_limit")
            assert (selected == eligible) == (prior == .75)
            paid = plan["total_cost_usd"]
            assert paid <= 87990
            area = sum(p["design"]["cost_quantity_ha"] for p in plan["placements"])
            averages.append([len(eligible), area, paid])
        output.append(np.mean(averages, axis=0))
    np.testing.assert_allclose(output, [[309, 1396.52, 87031.11], [292, 1406.54, 87655.51],
                                        [156, 1406.02, 87623.02], [78, 868.16, 54103.45]],
                               rtol=0, atol=.005)
