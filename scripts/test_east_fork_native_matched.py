"""Check the matched controls against the native generator, costs and archived draw."""

from contextlib import closing
from pathlib import Path
import sqlite3

import pytest

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.study import prepare_study
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source
from scripts.east_fork_matched import (
    CODES, MATCHED, VARIANTS, _index, _inputs, paired_inventories, quantile_mean,
)


def test_matched_definitions(tmp_path):
    """Check all six independent study configurations and mean loading inputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Independent study preflight destinations.
    """
    for model, cases in VARIANTS.items():
        for case in cases:
            name = f"{model}_{case}"
            source = MATCHED / f"study_{name}.yaml"
            _, _, plan, _, factory = prepare_study(source, tmp_path / name)
            assert factory == "basin_bmp_sim.science.annual.evaluator:create_evaluator"
            assert plan["execution"]["retention"] == "detailed"
            assert [Path(s["strategy"]) for s in plan["strategies"]] == [
                MATCHED / f"strategy_{code}.yaml" for code in CODES]
            evaluation = read_config(MATCHED / read_config(source)["evaluation"])
            assert evaluation["parameters"] == {"bmp_fail_rate": 0., "feedlot_practice_codes": [313]}
            assert evaluation["diagnostics"] and evaluation["evaluation_base_seed"] == 901

    stochastic = MATCHED.parents[1] / "statistical/stochastic/parcels.gpkg"
    with closing(sqlite3.connect(stochastic.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        expected = {row["pollutant"]: quantile_mean(dict(row))
                    for row in db.execute("SELECT * FROM input_pollutant_load_rate")}
    with closing(sqlite3.connect((MATCHED / "parcels_mean.gpkg").as_uri() + "?mode=ro", uri=True)) as db:
        assert dict(db.execute("SELECT pollutant, value FROM input_pollutant_load_rate")) == expected


def test_matched_generator_and_replay(tmp_path):
    """Reproduce the ten original sites and ensure replay preserves physical records.

    Parameters
    ----------
    tmp_path : pathlib.Path
        New input and saved-inventory locations.
    """
    plans = paired_inventories(1)
    expected = "1822 1470 2509 2541 1519 609 2351 305 2506 2563".split()
    for inv, code in zip(plans, CODES, strict=True):
        assert [p["pid"] for p in inv["placements"]] == expected
        assert {p["cps"] for p in inv["placements"]} == {code}
    assert plans[0]["total_cost_usd"] == 11453.75
    with pytest.raises(ValueError, match="Incomplete"):
        _index(plans[:-1])

    folder = tmp_path / "inputs"
    _inputs(folder, 1, False, _index(plans))
    for inv, code in zip(plans, CODES, strict=True):
        source = load_inventory_source(folder / f"cps_{code}")
        assert source.read_inventory(1)[0] == inv


def test_archived_component_means(tmp_path):
    """Confirm a resized study uses the correct archived rates for all practices.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary definitions using the archived component costs.
    """
    folder = tmp_path / "legacy"
    _inputs(folder, 2, True, None)
    for code in CODES:
        strategy = read_config(folder / f"strategy_{code}.yaml")
        assert strategy["n_realizations"] == 2 and "cost_table" not in strategy
        active, = (p for p in strategy["practices"] if p["weight"] > 0)
        assert active["cps"] == code
        assert active["cost_components"][0]["statistics"]["value"] == pytest.approx(
            {329: 64.275, 340: 163.300, 590: 86.525}[code])
