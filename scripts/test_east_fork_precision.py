"""Exercise paired sensitivity estimates under shared response and event draws."""

import json
import sys

import numpy as np
import pandas as pd
import pytest

from scripts.east_fork_decision_inputs import SEED_POLICY, block_design, saved_block_design
from scripts.east_fork_decisions import CASES, REQUIRED, main, reanalyze, verify
from scripts.east_fork_pilot_plans import Design
from scripts.east_fork_precision import TABLES, precision, write_precision
from scripts.east_fork_review import _files, check_inputs
from scripts.east_fork_stability import stability
from scripts.test_east_fork_stability import _trials


def test_archived_roots():
    """Preserve the second saved statewide block while using framework roots for new studies."""
    design = Design(seed=12701)
    assert saved_block_design(design, 2, {}).seed == 1689339530215031171
    assert saved_block_design(design, 2, {"seed_policy": SEED_POLICY}) == block_design(design, 2)
    with pytest.raises(ValueError, match="seed policy"):
        saved_block_design(design, 2, {"seed_policy": "unknown"})


def test_adjacent_changes():
    """Calculate changes before computing uncertainty and align any row order."""
    data = _trials()
    summary, blocks, profiles = precision(data.sample(frac=1, random_state=50))
    selected = "pollutant == 'TP' and limit == 'matched' and left_cps == 329 and right_cps == 340"
    s = summary.query(selected).set_index("case")
    # Original differences [4, 4, 0, -1] become [-4, 0, -2, 2].
    # The two paired changes in block means are therefore -6 and +0.5.
    assert pd.isna(s.at["stochastic", "step_kg_yr"])
    assert pd.isna(s.at["stochastic", "step_reversal_rate"])
    assert s.at["combined", "step_kg_yr"] == pytest.approx(-2.75)
    assert s.at["combined", "step_mcse_kg_yr"] == pytest.approx(3.25)
    assert s.at["combined", "mcse_kg_yr"] == pytest.approx(1.)
    assert s.at["combined", "step_reversal_rate"] == .5
    for case in ("clustered", "susceptible"):
        assert s.at[case, "step_reversals"] == 0 and s.at[case, "step_mcse_kg_yr"] == 0.
    b = blocks.query(selected + " and case == 'combined'").sort_values("block")
    np.testing.assert_allclose(b["mean"], [-2., 0.])
    np.testing.assert_allclose(b.without_kg_yr, [0., -2.])
    assert s.at["combined", "loo_min_kg_yr"] == -2.
    assert s.at["combined", "loo_max_kg_yr"] == 0.
    assert set(profiles.response_seed) == {str(2**63 + 1), str(2**63 + 2)}


def test_response_influence():
    """Only whole blocks estimate error even when response profiles differ."""
    data = _trials().query("block == 1")
    extra = data.assign(response_id=2, response_seed="52", parameter_set_id=2,
                        evaluation_seed=data.evaluation_seed - 42)
    extra["avoided_kg_yr"] += 10 * (extra.cps == 329)
    extra["scenario_kg_yr"] = extra.baseline_kg_yr - extra.avoided_kg_yr
    summary, blocks, profiles = precision(pd.concat([data, extra], ignore_index=True))
    assert summary.response_profiles.eq(2).all() and summary.n.eq(4).all()
    assert summary[["mcse_kg_yr", "step_mcse_kg_yr", "loo_min_kg_yr", "loo_max_kg_yr"]].isna().all().all()
    assert blocks.without_kg_yr.isna().all()
    p = profiles.query("case == 'stochastic' and pollutant == 'TP' and limit == 'matched' "
                       "and left_cps == 329 and right_cps == 340").sort_values("response_id")
    np.testing.assert_allclose(p["mean"], [4., 14.])
    np.testing.assert_allclose(p.without_kg_yr, [14., 4.])


def test_reconcile(tmp_path):
    """Reject missing pairings and differences inconsistent with the parent report.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Output directory that should remain empty.
    """
    data = _trials()
    with pytest.raises(ValueError, match="balanced"):
        precision(data.iloc[1:])
    _, pairs = stability(data)
    pairs.at[0, "mcse_kg_yr"] += 1.
    with pytest.raises(ValueError, match="disagree"):
        write_precision(tmp_path, data, pairs)
    assert not list(tmp_path.iterdir())


def test_saved_design(tmp_path):
    """Check earlier review manifests and detect changed sample sizes before rendering.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Root of a small review with an intentionally inconsistent manifest.
    """
    source = tmp_path / "source"
    source.mkdir()
    for name in (*REQUIRED, "block_1/design.json", "block_1/plans.csv.gz", "block_1/fields.csv",
                 "block_1/orders.csv.gz", *(f"block_1/inputs/study_{c}.yaml" for c in CASES),
                 *(f"block_1/{c}/study_manifest.json" for c in CASES)):
        path = source / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("test\n", encoding="utf-8")
    _trials().to_csv(source / "evaluations.csv", index=False)
    saved = dict(inputs=check_inputs(), blocks=1, reference_from_pilot=False, all_strategies=False,
                 design=dict(inventories=2, parameters=1, landscapes=1, replicates=1), results=_files(source))
    manifest = source / "manifest.json"
    manifest.write_text(json.dumps(saved), encoding="utf-8")
    verify(source)
    with pytest.raises(ValueError, match="outside"):
        reanalyze(source, source / "copy")
    with pytest.raises(ValueError, match="design"):
        reanalyze(source, tmp_path / "new")
    assert not (tmp_path / "new").exists()
    _trials().query("block == 1").to_csv(source / "evaluations.csv", index=False)
    saved["results"] = _files(source)
    manifest.write_text(json.dumps(saved), encoding="utf-8")
    with pytest.raises(ValueError, match="root seed"):
        reanalyze(source, tmp_path / "invalid_seed")
    manifest.write_text(json.dumps(dict(saved, decision_format=2)), encoding="utf-8")
    with pytest.raises(ValueError, match=TABLES[0]):
        verify(source)


def test_reanalysis_cannot_change_design(monkeypatch):
    """Reject simulation flags on an existing study.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Temporary command arguments.
    """
    monkeypatch.setattr(sys, "argv", ["program", "copy", "--from-review", "prior", "--seed", "43"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
