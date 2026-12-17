"""Check actual annual field draws as prices shorten a nutrient-management queue."""

import yaml

from basin_bmp_sim.outputs.retained_evaluations import load_retained_stream_results
from scripts.east_fork_cost_comparison import _evaluate, _rebuild
from scripts.east_fork_decision_inputs import CASES, prepare_cases
from scripts.east_fork_nutrient_prices import nutrient_cases
from scripts.east_fork_pilot import _prepare
from scripts.east_fork_pilot_plans import Design, candidate_table, draw_offers
from scripts.test_east_fork_decisions import fields


def test_common_590_field_draws(tmp_path, fields):
    """Compare diagnostics on the two fields enrolled under both public payments.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated pilot, scientific inputs and price cases.
    fields : fixture
        Three one-hectare fields in a shared offer queue.
    """
    # This fixture includes successful and failed placements and a zero-exposure field.
    spec = Design(seed=12701, public_budget_usd=200., inventories=1, landscapes=2, parameters=2, replicates=2)
    _, _, land = _prepare(tmp_path, spec)
    offers = draw_offers(spec, 1, candidate_table(land)[0])
    source = tmp_path / "source"
    source.mkdir()
    prepare_cases(tmp_path / "inputs", source / "inputs", all_strategies=False)
    for case in CASES:
        path = source / "inputs" / f"evaluation_{case}.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        path.write_text(yaml.safe_dump(dict(config, diagnostics=True)), encoding="utf-8")

    prices = nutrient_cases(spec.public_budget_usd)
    name = "uniform_budget_590"
    folders = []
    for label in ("county_standard", "nutrient_369"):
        folder = tmp_path / label
        _, entries, plans = _rebuild(folder, source, spec, 1, land, offers, [name], prices[label])
        _evaluate(folder, source, 1, entries, plans, {name}, 1)
        folders.append(folder)

    failures, fractions, effects = set(), set(), set()
    for case in CASES:
        runs = [load_retained_stream_results(root / case / "runs" / name) for root in folders]
        assert len(runs[0].records) == spec.landscapes * spec.parameters * spec.replicates
        for full, short in zip(runs[0].records, runs[1].records, strict=True):
            assert (full["bmp_count"], short["bmp_count"]) == (3, 2)
            a, b = [row["diagnostics"]["tables"] for row in (full, short)]
            assert len(a["background_pathways"]) == 3 * 3 * 3  # fields, pollutants, pathways
            assert a["background_pathways"] == b["background_pathways"]
            # Compare ordered field identities, failure flags and realized effects.
            for original, retained in zip(a["bmps"][:2], b["bmps"], strict=True):
                assert original["cost_usd"] < retained["cost_usd"]
                assert dict(original, cost_usd=retained["cost_usd"]) == retained
                failures.add(retained["failed"])
            if case == "susceptible":
                assert a["bmp_exposure"][:2] == b["bmp_exposure"]
                for row in b["bmp_exposure"]:
                    fractions.add(row["fraction"])
                    effects.add(row["efficiency_after_failure"])
    assert failures == {False, True}
    assert 0. in fractions and max(fractions) > 0. and len(effects) > 1
