"""Check actual annual field draws as prices shorten nutrient-management queues."""

import geopandas as gpd
import pandas as pd
from shapely.geometry import box
import yaml

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_cost_comparison import _evaluate, _rebuild
from scripts.east_fork_decision_inputs import CASES, prepare_cases
from scripts.east_fork_nutrient_prices import nutrient_cases
from scripts.east_fork_pilot import _prepare
from scripts.east_fork_pilot_plans import RULES, Design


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
    monkeypatch.setattr("scripts.east_fork_pilot.pilot_land", lambda: parcels)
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
        _, entries, plans = _rebuild(folder, source, spec, 1, land, offers, list(queues), prices[label])
        _evaluate(folder, source, 1, entries, plans, set(queues), 1)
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
