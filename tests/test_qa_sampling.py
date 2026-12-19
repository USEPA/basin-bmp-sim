"""Observe actual shared annual maps and truncated draws without changing RNG use."""
import logging
from types import SimpleNamespace

import numpy as np
import pytest

from basin_bmp_sim.common.quality import capture, merge_checks
from basin_bmp_sim.common.sampling import _trunc_normal
from basin_bmp_sim.outputs.quality import study_checks
from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from annual_input_fixtures import science_inputs, fixed_inventory
from annual_case_fixtures import _case


def test_truncation_qa_without_resampling():
    """Removing half a normal distribution should trigger the screen."""
    a, b = (SimpleNamespace(rng=np.random.default_rng(45)) for _ in range(2))
    with capture() as checks:
        observed = _trunc_normal(a, 0., 1., low=0., size=9)
    np.testing.assert_array_equal(observed, _trunc_normal(b, 0., 1., low=0., size=9))
    assert a.rng.random() == b.rng.random()
    assert checks["sampling.truncation"]["maximum"] == .5
    assert checks["sampling.truncation"]["status"] == "WARNING"


@pytest.mark.parametrize("case", ["statistical_multi", "mixed_plet", "afo_recovery"])
def test_pre_manure_map_survives_worker_and_checkpoint_boundaries(case):
    """Match each named landscape before additions of animal sources.

    Parameters
    ----------
    case : str
        Synthetic annual formulation case.
    """
    payload, cfg, _ = _case(case)
    prepared = science_inputs(payload)
    groups = []
    for seed in (19, 23):
        with capture() as rows:
            evaluate_annual_inventory(dict(cfg, landscape_seed=0), prepared, fixed_inventory(payload, codes=[]),
                                      np.random.default_rng(seed), logging.getLogger(__name__),
                                      feedlot_practice_codes=list(prepared.feedlot_bmp_cps))
        groups.append(rows)
    code = "annual.background.0"
    merge_checks(groups[0], groups[1])
    assert groups[0][code]["count"] == 2
    groups[1][code]["identity"] = "unexpected"
    with pytest.raises(ValueError, match="expected identical"):
        merge_checks(groups[0], groups[1])
    summaries = {str(i): {"qa": {"checks": group, "findings": []}} for i, group in enumerate(groups)}
    assert any(r["code"] == "comparison.shared_state" and r["status"] == "WARNING"
               for r in study_checks(summaries)["comparisons"])
