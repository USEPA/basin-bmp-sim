"""Verify payment inputs against generated Fivemile plans and replication schedules."""

from decimal import Decimal, ROUND_HALF_UP
import json
import shutil

import pytest
import yaml

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from scripts.east_fork_price_inputs import DECISIONS, prepare_prices, price_settings


def test_price_experiment_scope(tmp_path):
    """Keep funding, nutrient-only and expanded comparisons distinct.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Destination for invalid requests.
    """
    assert set(price_settings()) == {"county_standard", "statewide_standard", "county_hu",
                                    "nutrient_369", "coverage_target", "gross_stress"}
    assert set(price_settings(nutrient_prices=True)) == {"county_standard", "price_2800", "price_2864",
                                                         "price_2900", "fivemile_ratio", "nutrient_369"}
    assert set(price_settings(all_programs=True)) == {"county_standard", "price_2864", "nutrient_369"}
    with pytest.raises(ValueError, match="only one"):
        price_settings(all_programs=True, nutrient_prices=True)
    for cases in ((), ("unknown",), ("combined", "combined")):
        with pytest.raises(ValueError, match="distinct"):
            prepare_prices(tmp_path / "invalid", cases=cases)
    assert not (tmp_path / "invalid").exists()
    with pytest.raises(FileExistsError):
        prepare_prices(tmp_path)


@pytest.mark.parametrize("nutrients", [False, True])
def test_uniform_repricing(tmp_path, nutrients):
    """Check the native stop, unrounded prices and science settings after a move.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh directory for the two independent blocks.
    nutrients : bool
        Use the six nutrient prices or the six funding schedules.
    """
    raw = tmp_path / "raw"
    settings = prepare_prices(raw, nutrient_prices=nutrients, reduced=True, cases=("combined",))
    root = tmp_path / "moved"
    shutil.move(raw, root)
    assert json.loads((root / "rates.json").read_bytes()) == settings
    counts, seeds, orders = {}, {}, {}
    for name, values in settings.items():
        folder = root / name / "budget"
        path = folder / "study_combined.yaml"
        assert list(folder.glob("study_*.yaml")) == [path]
        budget = yaml.safe_load(path.read_bytes())["analysis"]["budget_usd"]
        assert budget == (92274 if name == "coverage_target" else 87990)
        _, _, plan, _, _ = prepare_study(path, tmp_path / "check")
        assert len(plan["strategies"]) == 3 and len(plan["independent_replications"]["comparisons"]) == 3
        assert plan["replication_seeds"] == seeds.setdefault("schedule", plan["replication_seeds"])
        matched = root / name / "enrollment/block_2/study_combined_2.yaml"
        _, _, area, _, _ = prepare_study(matched, tmp_path / "check")
        assert {r["name"] for r in area["strategies"]} == {f"uniform_matched_{c}" for c in (329, 340, 590)}
        ev = yaml.safe_load((matched.parent / "evaluation_combined_2.yaml").read_bytes())
        assert ev["experiment"]["inventory_ids"] == [2]
        assert ev["experiment"]["parameter_sets"] == 2 and ev["experiment"]["replicates"] == 1
        assert ev["evaluation_base_seed"] == plan["replication_seeds"][1]["evaluation_base_seed"]
        cfg = resolve_strategy(yaml.safe_load((folder / "uniform_budget_590.yaml").read_bytes()), folder)
        assert cfg["budget_usd"] == budget
        capped = BMPStrategy(cfg)
        seed = capped.worker_seed(1)
        inv = capped.generate(1, seed)
        full = BMPStrategy({k: v for k, v in cfg.items() if k != "budget_usd"}).generate(1, seed)
        order = [r["pid"] for r in full["placements"]]
        assert order == orders.setdefault("uniform", order)
        n = counts[name] = inv["bmp_count"]
        assert inv["placements"] == full["placements"][:n]
        price = Decimal(str(values["pricing"]["rates"]["590"]["public_usd_ac"]))
        if name == "fivemile_ratio":
            assert float(price) == 264227 / 8260.8
        charges = [(Decimal(str(r["design"]["cost_quantity_ha"])) * price / Decimal("0.40468564224"))
                   .quantize(Decimal(".01"), rounding=ROUND_HALF_UP) for r in full["placements"]]
        assert [Decimal(str(r["cost_usd"])) for r in full["placements"]] == charges
        assert sum(charges[:n]) == Decimal(str(inv["total_cost_usd"]))
        assert sum(charges[:n]) <= budget < sum(charges[:n + 1])
    assert counts["county_standard"] > counts["nutrient_369"]
    if not nutrients:
        assert counts["gross_stress"] == counts["county_standard"] < counts["coverage_target"]


def test_all_programs_keep_pairing(tmp_path):
    """Reprice 590 while preserving the matched counts, eligibility and spatial draws.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New root for the full-program comparison.
    """
    root = tmp_path / "inputs"
    prices = prepare_prices(root, all_programs=True, cases=("susceptible",))
    path = DECISIONS / "study_susceptible.yaml"
    schedule = prepare_study(path, tmp_path / "check")[2]["replication_seeds"]
    reference = {}
    for name in prices:
        path = root / name / "budget/study_susceptible.yaml"
        plan = prepare_study(path, tmp_path / "check")[2]
        assert plan["replication_seeds"] == schedule and len(plan["strategies"]) == 9
        for seeds in schedule:
            block = root / name / "enrollment" / f"block_{seeds['index']}"
            for rid in (1, 2):
                path = block / f"study_susceptible_{rid}.yaml"
                _, _, plan, _, _ = prepare_study(path, tmp_path / "check")
                assert len(plan["strategies"]) == 15
                study = yaml.safe_load(path.read_bytes())
                assert "budget_usd" not in study["analysis"]
                cfg = yaml.safe_load((block / study["evaluation"]).read_bytes())
                assert cfg["experiment"]["inventory_ids"] == [rid]
                assert cfg["experiment"]["parameter_draws"]["landscape_seed"]["values"] == (
                    seeds["crossed_values"]["landscape_seed"])
                assert cfg["evaluation_base_seed"] == seeds["evaluation_base_seed"]
                assert set(seeds["strategy_base_seeds"].values()) == {study["strategy_defaults"]["base_seed"]}
                condition = study, cfg, (block / "prior_use.csv").read_bytes()
                assert condition == reference.setdefault((seeds["index"], rid), condition)
                for row in study["strategies"]:
                    _, kind, code = row["name"].split("_")
                    if kind == "prior":
                        assert row["budget_usd"] == 87990
                        assert row["parcel_source"]["eligibility_table"] == f"eligible_{code}_{rid}"
                    else:
                        assert "budget_usd" not in row and row["max_placements"] > 0
