"""Verify independent-block summaries against the package and original annual results."""

from collections import defaultdict
import json
from math import sqrt
from statistics import mean, pvariance, stdev

import pytest

from basin_bmp_sim.execution.study import report_study, run_study
from scripts.east_fork_decision_metrics import run
from scripts.east_fork_price_inputs import prepare_prices
from scripts.east_fork_practice_costs import DEFAULT_SCHEDULE


def test_native_decision_metrics(tmp_path):
    """Verify signs, variance, eligibility of costs and the true MCSE denominator.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Generated studies and derived summaries for a small paired run.
    """
    case = "susceptible"
    source = tmp_path / "inputs"
    prepare_prices(source, cases=(case,), reduced=True)
    inputs = source / DEFAULT_SCHEDULE
    budget, extra = tmp_path / "budget", tmp_path / "extra"
    run_study(inputs / f"budget/study_{case}.yaml", budget / case)
    report_study(budget / case)
    for block in ("block_1", "block_2"):
        for rid in (1, 2):
            study = inputs / "enrollment" / block / f"study_{case}_{rid}.yaml"
            run_study(study, extra / block / f"{case}_{rid}")

    changes = defaultdict(list)
    calls = []

    def observe(label, number, strategy, folder, data):
        """Capture the native TP changes before merging inventories.

        Parameters
        ----------
        label, strategy : str
            Scientific case and program name.
        number : int
            Independent block.
        folder : pathlib.Path
            Verified strategy run.
        data : RetainedStreamResults
            The strategy's complete retained records.
        """
        assert label == case and strategy == folder.name
        calls.append(folder)
        for row in data.records:
            changes[number, strategy].append(-row["values"]["TP_export"]["1"]["change"])

    out = tmp_path / "report"
    metrics, estimates = run(out, budget, extra, cases=(case,), on_run=observe)
    assert len(calls) == len(set(calls)) == 18
    assert len(metrics) == 2 * 6 * 3 and len(estimates) == (6 + 6) * 3
    assert metrics.n_inventories.eq(2).all() and metrics.n_evaluations.eq(4).all()
    assert metrics.target_fraction.between(0., 1.).all()
    assert metrics.loc[metrics.strategy.str.contains("_matched_"), "affordable_fraction"].isna().all()
    capped = metrics.loc[metrics.strategy.str.contains("_budget_")]
    assert capped.affordable_fraction.eq(1.).all() and capped.target_fraction.equals(capped.joint_fraction)
    for row in metrics.loc[metrics.pollutant == "TP"].itertuples():
        values = changes[row.block, row.strategy]
        assert row.target_fraction == sum(v >= row.target_kg_yr for v in values) / len(values)
        assert row.population_variance == pytest.approx(pvariance(values))
        assert row.mean_avoided_kg_yr == pytest.approx(mean(values))

    pair = estimates.query("pollutant == 'TP' and left == 'uniform_matched_329' and right == 'uniform_matched_590'")
    values = [mean(changes[b, "uniform_matched_329"]) - mean(changes[b, "uniform_matched_590"]) for b in (1, 2)]
    assert pair.mean_avoided_kg_yr.item() == pytest.approx(mean(values))
    assert pair.mcse_kg_yr.item() == pytest.approx(stdev(values) / sqrt(2))
    native = json.loads((budget / case / "report/replication_summary.json").read_bytes())
    reported = json.loads((out / f"{case}.json").read_bytes())
    assert [r for r in reported["estimates"] if "_budget_" in r["left"]] == native["estimates"]
    with pytest.raises(FileExistsError):
        run(out, budget, extra, cases=(case,))
    (extra / "block_1" / f"{case}_2").rename(extra / "hidden")
    with pytest.raises(FileNotFoundError):
        run(tmp_path / "missing", budget, extra, cases=(case,))
    assert not (tmp_path / "missing").exists()
