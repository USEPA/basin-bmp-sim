"""Check prices in the East Fork example."""

from __future__ import annotations

import csv
import json
import shutil
from decimal import ROUND_HALF_UP, Decimal
from itertools import product

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from examples.east_fork.tests.fixtures import (
    build_decision_fixture,
    compare_saved,
    evaluate_fixture,
    prepare_cases,
    rebuild_fixture,
)
from examples.east_fork.tests.fixtures import fields as fields
from examples.east_fork.tools import rates as pricing
from examples.east_fork.tools.archive import verify_costs
from examples.east_fork.tools.cases import _prepare
from examples.east_fork.tools.cost_metrics import _direction, tp_contrasts
from examples.east_fork.tools.enrollment import (
    DECISIONS,
    Design,
    candidate_table,
    paired_inventories,
)
from examples.east_fork.tools.land import ACRE_HA
from examples.east_fork.tools.prices import prepare_prices
from examples.east_fork.tools.rates import nutrient_cases, price_settings
from examples.east_fork.tools.records import CASES, ROOT, RULES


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
    with (root / "studies.tsv").open(encoding="utf-8") as stream:
        jobs = list(csv.reader(stream, delimiter="\t"))
    assert len(jobs) == len({target for _, target, _ in jobs}) == 5 * len(settings)
    for source, target, report in jobs:
        assert (root / source).is_file()
        assert source == target.replace("/combined", "/study_combined") + ".yaml"
        assert report == ("1" if "/budget/" in target else "0")
    assert not list(root.rglob("study_manifest.json"))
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


def test_legacy_payers_and_quantile_expectations():
    """A fixed component total differs from the mean and neither identifies the payer."""
    rates = pricing.costs()
    assert rates.net_farm_usd_ha.isna().all()
    assert len(rates) == 15 and not rates.duplicated(["cps", "case"]).any()
    control = rates.loc[rates.case.str.startswith("legacy_")]
    assert control[["public_usd_ha", "benchmark_residual_usd_ha"]].isna().all().all()
    prices = control.pivot(index="cps", columns="case", values="resource_usd_ha")
    np.testing.assert_allclose(prices.legacy_fixed, [33., 95., 38.])
    np.testing.assert_allclose(prices.legacy_mean, [64.275, 163.30, 86.525])


def test_statewide_prices_and_payer_split():
    """Check all six source rates, transfer accounting and the common price shock."""
    rates = pricing.costs().set_index(["case", "cps"]).sort_index()
    paid = rates.loc["fy25_eqip"]
    assert list(paid.index) == ["329", "340", "590"]
    np.testing.assert_allclose(paid.resource_usd_ha * .40468564224, [23.07, 83.80, 32.07])
    np.testing.assert_allclose(paid.public_usd_ha * .40468564224, [17.31, 62.85, 24.05])
    own = rates.loc["fy25_unassisted"]
    np.testing.assert_allclose(own.resource_usd_ha, paid.resource_usd_ha)
    np.testing.assert_allclose(own.public_usd_ha, 0.)
    high = rates.loc["fy25_cost_up"]
    np.testing.assert_allclose(high.resource_usd_ha, 1.1 * paid.resource_usd_ha)
    np.testing.assert_allclose(high.public_usd_ha, paid.public_usd_ha)
    for case in (paid, own, high):
        np.testing.assert_allclose(case.benchmark_residual_usd_ha + case.public_usd_ha, case.resource_usd_ha)


def test_matched_reference_and_legacy_costs():
    """The same ten fields receive the gross benchmark or the original expected price."""
    plans = paired_inventories(1)
    original = paired_inventories(1, legacy_costs=True)
    rates = pricing.costs().set_index(["case", "cps"]).resource_usd_ha
    assert len(plans) == len(original) == 3
    for new, old in zip(plans, original):
        assert [p["pid"] for p in new["placements"]] == [p["pid"] for p in old["placements"]]
        for plan, case in ((new, "fy25_eqip"), (old, "legacy_mean")):
            for p in plan["placements"]:
                price = rates.at[case, str(p["cps"])]
                assert p["cost_usd"] == pytest.approx(price * p["design"]["cost_quantity_ha"], abs=.005)


def test_wrong_units_and_duplicate_cost_scenario(tmp_path, monkeypatch):
    """Reject a mistaken per-hectare input or duplicate practice.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary directory for a malformed pricing table.
    monkeypatch : pytest.MonkeyPatch
        Substitute the malformed pricing table only within this test.
    """
    path = "practices/cost_inputs.csv"
    source = pd.read_csv(ROOT / path, dtype={"cps": str, "s46_page": str})
    (tmp_path / "practices").mkdir()
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    for table in (source.assign(resource_usd_ac=source.resource_usd_ac / .40468564224),
                  pd.concat((source, source.head(1)))):
        table.to_csv(tmp_path / path, index=False)
        with pytest.raises(ValueError, match="Ohio scenarios"):
            pricing.costs()


@pytest.mark.parametrize("schedule,scenario,expected", [
    ("statewide_standard", 370, (1731, 6285, 2405)),
    ("county_standard", 370, (1815, 6591, 2522)),
    ("county_hu", 370, (2178, 7909, 3027)),
    ("county_standard", 369, (1815, 6591, 3314)),
    ("county_hu", 369, (2178, 7909, 3976)),
])
def test_one_acre_payments_and_independent_budget(schedule, scenario, expected):
    """A change of design or tier must not also change the spending limit.

    Parameters
    ----------
    schedule : str
        FY2025 EQIP list.
    scenario : int
        Selected nutrient design.
    expected : tuple
        Public cents in 329, 340, 590 order.
    """
    selection = pricing.resolve_pricing(schedule, scenario)
    assert set(selection["rates"]) == {"329", "340", "590"}
    assert selection["rates"]["590"]["scenario"] == scenario
    assert selection["nutrient_price_only"] == (scenario == 369)
    assert selection["year"] == 2025 and len(selection["sha256"]) == 64
    land = pd.DataFrame(dict(pid=[1], crop_ha=[.40468564224], tile_crop_ha=[.1]))
    fields, budget = candidate_table(land, selection)
    assert budget == 8799000
    for code, payment, gross in zip((329, 340, 590), expected, (2307, 8380, 3207 if scenario == 370 else 4213)):
        assert fields.at[0, f"public_{code}_cents"] == payment
        assert fields.at[0, f"gross_{code}_cents"] == gross
    assert set(selection["rates"]["340"]["s46_pages"]) == (
        {"statewide"} if schedule == "statewide_standard" else {"Brown", "Clermont"})


def test_missing_schedule_never_falls_back(tmp_path, monkeypatch):
    """Reject a missing selection even if a different design has the same CPS.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated example directory.
    monkeypatch : pytest.MonkeyPatch
        Redirect only the practice rate source.
    """
    name = "practices/cost_inputs.csv"
    source = pd.read_csv(ROOT / name, dtype=str)
    (tmp_path / "practices").mkdir()
    monkeypatch.setattr(pricing, "ROOT", tmp_path)
    for frame in (source[source.scenario != "370"], source.assign(quantity="ha"),
                  source.assign(county_standard=np.nan), source.assign(county_hu=-1),
                  source.assign(year=2026), source.drop(columns="brown_page")):
        frame.to_csv(tmp_path / name, index=False)
        with pytest.raises(ValueError):
            pricing.resolve_pricing()


def test_nutrient_rates():
    """Hold the other practices, budget and 590 gross benchmark fixed even at the highest price."""
    cases = nutrient_cases(1234.56)
    rates = [item["pricing"]["rates"] for item in cases.values()]
    assert [r["590"]["public_usd_ac"] for r in rates] == [25.22, 28., 28.64, 29., 264227 / 8260.8, 33.14]
    assert all(item["budget_usd"] == 1234.56 and item["gross_factor"] == 1. for item in cases.values())
    assert rates[4]["590"]["public_usd_ac"] != round(264227 / 8260.8, 2)
    for r in rates:
        assert r["329"] == rates[0]["329"] and r["340"] == rates[0]["340"]
        assert r["590"]["scenario"] == 370 and r["590"]["resource_usd_ac"] == 32.07
        assert r["590"]["public_usd_ha"] == r["590"]["public_usd_ac"] / ACRE_HA
    assert rates[-1]["590"]["payment_override"]["s46_pages"] == {"Brown": "640", "Clermont": "1115"}


def test_paired_block_errors():
    """Shared variation cancels in the price effect even with repeated inventories and reused plans."""
    design = Design(inventories=2, landscapes=1, parameters=1, replicates=1)
    county, other = "county_standard", "price_2800"
    cases = {name: nutrient_cases(87990)[name] for name in (county, other)}
    accounts, records = [], []
    for block, inventory, code in product((1, 2), (1, 2), (329, 590)):
        fields = dict(block=block, inventory=inventory, rule="uniform", limit="budget", cps=code)
        for price in cases:
            if code == 329 and price == other:
                accounts.append(dict(**fields, price_case=price, experiment="reenroll", physical_sha256=county))
                continue
            plan = dict(**fields, physical_sha256=price)
            accounts.append(dict(**plan, price_case=price, experiment="reenroll"))
            if price == county:
                accounts.append(dict(**plan, price_case=price, experiment="same_treatment"))
            gap = {county: [10., 20.], other: [8., 16.]}[price][block - 1]
            for case in CASES:
                records.append(dict(**plan, case=case, landscape_id=1, response_id=1, replicate_id=1,
                                    pollutant="TP", avoided_kg_yr=inventory + (gap if code == 590 else 0.)))
    ledger = pd.DataFrame(accounts)
    data = pd.DataFrame(records).sample(frac=1, random_state=48)
    table, blocks = tp_contrasts(ledger, data, cases, design)
    row = table.query("case == 'susceptible' and price_case == 'price_2800'").iloc[0]
    assert row.blocks == 2 and row.draws == 4 and row.gap_kg_yr == 12.
    assert row.mcse_kg_yr == pytest.approx(4.) and row.change_kg_yr == -3.
    assert row.change_mcse_kg_yr == pytest.approx(1.)
    assert row.direction == "favors_590"
    assert list(blocks.query("case == 'clustered' and price_case == 'price_2800'").change_kg_yr) == [-2., -4.]
    with pytest.raises(ValueError, match="Incomplete"):
        tp_contrasts(ledger, data.iloc[:-1], cases, design)
    assert _direction(30.77, 39.57, pd.Series([30., 31.54])) == "unresolved"
    assert _direction(-20., np.nan, pd.Series([-20.])) == "unresolved"
    assert _direction(-20., 1., pd.Series([-19., -21.])) == "favors_329"


def test_nutrient_workflow(tmp_path, fields):
    """Run the packaged annual evaluator only when new whole-field prefixes require it.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New study and comparison directories.
    fields : fixture
        Three one-hectare fields with known price cutoffs.
    """
    spec = Design(public_budget_usd=130., area_limit_acres=3., inventories=1, landscapes=1, parameters=1, replicates=1)
    source, out = tmp_path / "review", tmp_path / "prices"
    build_decision_fixture(source, spec, blocks=1)
    compare_saved(out, source=source, nutrient_prices=True)
    verify_costs(out)
    assert not (out / "county_standard").exists()
    # At $25.22/ac two hectares fit. All five higher prices buy just one.
    assert len(list(out.rglob("study_manifest.json"))) == 4
    accounts = pd.read_csv(out / "accounting.csv")
    assert len(accounts) == 72
    rebuilt = accounts.query("experiment == 'reenroll' and limit == 'budget' and cps == 590")
    assert rebuilt["count"].tolist() == [2, 1, 1, 1, 1, 1]
    assert rebuilt.evaluation_source.tolist() == ["source"] + ["price_2800"] * 5
    assert rebuilt.overrun_usd.eq(0).all()
    table = pd.read_csv(out / "tp_contrasts.csv")
    assert len(table) == 7 * 4 and set(table.case) == set(CASES)
    assert table.mcse_kg_yr.isna().all() and table.direction.eq("unresolved").all()
    assert table.query("price_case == 'county_standard'").change_kg_yr.eq(0).all()
    assert table.query("price_case == 'nutrient_369'").change_kg_yr.ne(0).any()
    assert len(pd.read_csv(out / "price_screen.csv.gz")) == 793 * 3
    meta = json.loads((out / "manifest.json").read_text())
    assert meta["experiment"] == "nutrient_prices" and meta["cost_format"] == 2
    (out / "tp_block_contrasts.csv").write_text("changed")
    with pytest.raises(ValueError, match="tp_block_contrasts"):
        verify_costs(out)


def test_common_590_field_draws(tmp_path, monkeypatch):
    """Compare overlapping fields by parcel ID across payments and offer rules.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated pilot, scientific inputs and price cases.
    monkeypatch : pytest.MonkeyPatch
        Supply three fields with distinct area and drainage weights.
    """
    # Each rule proposes a different order. The county payment buys all
    # three fields and the higher payment buys only the first two.
    areas = [1.25, 1., .75]
    parcels = gpd.GeoDataFrame(dict(pid=[10, 11, 12], crop_ha=areas, tile_crop_ha=[1., 0., .25]),
                               crs=32617, geometry=[box(x, 4335522, x + 100 * area, 4335622)
                                                    for x, area in zip((232085, 232225, 232355), areas)])
    monkeypatch.setattr("examples.east_fork.tools.cases.pilot_land", lambda: parcels)
    spec = Design(seed=6, public_budget_usd=200., inventories=1, landscapes=2, parameters=2, replicates=2)
    _, _, land = _prepare(tmp_path, spec)
    offers = pd.read_csv(tmp_path / "orders.csv.gz", keep_default_na=False,
                         dtype={"ordered_pids": str, "available_329_pids": str, "available_340_pids": str})
    queues = {f"{rule}_budget_590": offers.set_index("rule").at[rule, "ordered_pids"].split() for rule in RULES}
    assert len({tuple(ids) for ids in queues.values()}) == 3
    source = tmp_path / "source"
    source.mkdir()
    prepare_cases(tmp_path / "inputs", source / "inputs", all_strategies=True)
    for case in CASES:
        path = source / "inputs" / f"evaluation_{case}.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        path.write_text(yaml.safe_dump(dict(config, diagnostics=True)), encoding="utf-8")

    prices = nutrient_cases(spec.public_budget_usd)
    folders = []
    for label in ("county_standard", "nutrient_369"):
        folder = tmp_path / label
        _, entries, plans = rebuild_fixture(folder, source, spec, 1, land, offers, list(queues), prices[label])
        evaluate_fixture(folder, source, 1, entries, plans, set(queues))
        folders.append(folder)

    failures, fractions, effects = set(), set(), set()
    for case in CASES:
        by_field, background, exposure = {}, {}, {}
        for name, queue in queues.items():
            runs = [load_retained_stream_results(root / case / "runs" / name) for root in folders]
            assert len(runs[0].records) == spec.landscapes * spec.parameters * spec.replicates
            for full, short in zip(runs[0].records, runs[1].records, strict=True):
                assert (full["bmp_count"], short["bmp_count"]) == (3, 2)
                draw = full["parameter_set_id"], full["replicate_id"]
                assert draw == (short["parameter_set_id"], short["replicate_id"])
                a, b = [row["diagnostics"]["tables"] for row in (full, short)]
                assert len(a["background_pathways"]) == 3 * 3 * 3  # fields, pollutants, pathways
                assert a["background_pathways"] == b["background_pathways"]
                assert a["background_pathways"] == background.setdefault(draw, a["background_pathways"])
                assert [row["pid"] for row in a["bmps"]] == queue
                assert [row["pid"] for row in b["bmps"]] == queue[:2]
                # Placement rank can differ between rules. Keep the same
                # failure, response and exposure draws on each parcel.
                for original in a["bmps"]:
                    key = (*draw, original["pid"])
                    row = dict(original, placement_id=None)
                    assert row == by_field.setdefault(key, row)
                for original, retained in zip(a["bmps"][:2], b["bmps"], strict=True):
                    assert original["cost_usd"] < retained["cost_usd"]
                    assert dict(original, cost_usd=retained["cost_usd"]) == retained
                    failures.add(retained["failed"])
                if case == "susceptible":
                    assert a["bmp_exposure"][:2] == b["bmp_exposure"]
                    for original in a["bmp_exposure"]:
                        key = (*draw, original["source_pid"])
                        row = dict(original, placement_id=None)
                        assert row == exposure.setdefault(key, row)
                    for row in b["bmp_exposure"]:
                        fractions.add(row["fraction"])
                        effects.add(row["efficiency_after_failure"])
    assert failures == {False, True}
    assert 0. in fractions and max(fractions) > 0. and len(effects) > 1
