"""Numerical checks of independent-repeat error, paired probabilities and unknown costs."""

from copy import deepcopy
import json

import pytest
import yaml

from basin_bmp_sim.analysis.decision_support import decision_report
from basin_bmp_sim.analysis.precision import precision_report
from basin_bmp_sim.config.replications import validate_precision
from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.execution.study import report_study, run_study
from test_streaming_ensemble import _write


def _summary(value, hits, joint, unknown, copies=1):
    """Build one whole-study summary with repeated observations per inventory.

    Parameters
    ----------
    value : float
        Replication mean of export.
    hits, joint, unknown : int
        Target hits, affordable hits and hits with unknown costs per ten inventories.
    copies : int, optional
        Duplicate conditional evaluations of each inventory.

    Returns
    -------
    dict
        Native streaming summary with one parameter set.
    """
    n = 10 * copies
    state = dict(n=n, targets={'goal': hits * copies}, all_targets=hits * copies,
                 budget_yes=joint * copies, budget_unknown=unknown * copies,
                 joint={'goal': [joint * copies, unknown * copies]},
                 joint_all_yes=joint * copies, joint_all_unknown=unknown * copies)
    decisions = decision_report(state, [{'name': 'goal'}], 100., None)
    cell = dict(n=n, mean=value)
    return dict(n_evaluations=n, n_inventories=10, decisions=decisions, decisions_by_parameter_set={'1': decisions},
                metrics_schema=[dict(name='export', unit='kg/yr', spatial_support='outlet',
                                     location_ids=['out'], temporal_support='annual')],
                metrics={'export': {'out': {'scenario': {'pooled': cell, 'by_parameter_set': {'1': cell}}}}})


def _groups(copies=1):
    """Create two paired replications of unequal outcomes.

    Parameters
    ----------
    copies : int, optional
        Number of inner evaluations of each fixed inventory.

    Returns
    -------
    list of dict
        Repeats with strategy means and known decision counts.
    """
    return [dict(A=_summary(10, 3, 2, 1, copies), B=_summary(8, 2, 1, 1, copies)),
            dict(A=_summary(100, 7, 4, 2, copies), B=_summary(96, 4, 2, 1, copies))]


@pytest.mark.parametrize('copies', [1, 50])
def test_precision_pairs_decisions_and_preserves_unknown_bounds(copies):
    """Repetition of inner observations leaves independent precision unchanged.

    Parameters
    ----------
    copies : int
        Conditional observations per inventory.
    """
    groups = _groups(copies)
    result = summarize_replications(groups, [{'left': 'A', 'right': 'B'}])
    report = precision_report(iter(groups), result, {'metric_mcse': {'export': 1.1}, 'probability_mcse': .12})
    json.dumps(report, allow_nan=False)
    paired = {(row['decision'], row['bound']): row for row in report['estimates'] if row['right'] == 'B'}
    scalar = paired[None, None]
    assert scalar['mean'] == 3 and scalar['mcse'] == pytest.approx(1)
    assert scalar['status'] == 'PASS'
    assert report['estimates'][0]['status'] == 'WARNING'
    target = paired['targets', 'point']
    assert target['replication_means'] == pytest.approx([.1, .3])
    assert target['mean'] == pytest.approx(.2)
    assert target['mcse'] == pytest.approx(.1) and target['status'] == 'PASS'
    assert paired['all_targets', 'point']['mcse'] == pytest.approx(.1)
    for event in ('joint_budget_targets', 'joint_budget_all_targets', 'within_budget'):
        lower, upper = paired[event, 'lower'], paired[event, 'upper']
        assert lower['replication_means'] == pytest.approx([0., .1])
        assert upper['replication_means'] == pytest.approx([.2, .4])
        assert lower['mcse'] == pytest.approx(.05)
        assert upper['mcse'] == pytest.approx(.1)
    assert any(row['code'] == 'precision.unknown_cost' for row in report['findings'])


def test_precision_reports_unresolved_or_unassessed_error():
    """Withhold passing assessments for sparse, degenerate or unconstrained cases."""
    groups = _groups()
    for repeats, limits, expected in [
        (groups[:1], {}, 'WARNING'), (groups, {'minimum_replications': 3}, 'WARNING'),
        ([groups[0], groups[0]], {'probability_mcse': .1}, 'WARNING'), (groups, {}, 'INFO'),
    ]:
        result = summarize_replications(repeats, [])
        report = precision_report(iter(repeats), result, limits)
        assert all(row['status'] == expected for row in report['estimates'])
        if len(repeats) == 1:
            assert all(row['mcse'] is None for row in report['estimates'])


def test_no_decisions_never_certifies_a_probability_tolerance():
    """Warn when no target or analysis budget defines an event."""
    groups = _groups()
    for group in groups:
        for strategy in group.values():
            strategy['decisions'] = {'n_evaluations': 10, 'targets': {}}
    report = precision_report(groups, summarize_replications(groups, []), {'probability_mcse': .05})
    assert len(report['estimates']) == 2
    assert any(row['code'] == 'precision.no_decisions' for row in report['findings'])


@pytest.mark.parametrize('invalid', [
    False, None, {'minimum_replications': 1}, {'minimum_replications': True},
    {'metric_mcse': {}}, {'metric_mcse': {'export': -.2}}, {'metric_mcse': {'other': 2}},
    {'metric_mcse': {'export': float('inf')}}, {'probability_mcse': True},
    {'probability_mcse': float('nan')}, {'probability_mcse': 0}, {'probability_mcse': 5}, {'bonus': .01},
])
def test_precision_rejects_malformed_limits(invalid):
    """Reject unrecognized metrics, nonfinite values and invalid units of probability.

    Parameters
    ----------
    invalid : object
        Malformed precision declaration.
    """
    with pytest.raises(ValueError):
        validate_precision(invalid, ['export'])


def test_precision_requires_complete_coherent_decision_summaries():
    """Avoid comparing fractions drawn from different decisions or populations."""
    groups = _groups()
    result = summarize_replications(groups, [])
    with pytest.raises(ValueError):
        precision_report(groups[:1], result)
    for path, value in [(('budget_usd',), 101), (('n_evaluations',), 2), (('all_targets', 'n'), 5),
                        (('within_budget', 'unknown'), 20), (('within_budget', 'fraction_lower'), .7),
                        (('joint_budget_targets',), {})]:
        broken = deepcopy(groups)
        change = broken[1]['A']['decisions']
        for key in path[:-1]:
            change = change[key]
        change[path[-1]] = value
        with pytest.raises(ValueError):
            precision_report(broken, result)


def test_precision_from_completed_study_without_original_inputs(tmp_path):
    """Recover paired joint probabilities from summary retention alone.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary study inputs and outputs.
    """
    physical, evaluation, _ = _write(tmp_path, nested=True)
    settings = dict(minimum_replications=3, metric_mcse={'recharge_volume': 10.}, probability_mcse=.1)
    spec = dict(schema_version=1, evaluation=evaluation.name, execution=dict(retention='summary'),
                strategy_defaults=yaml.safe_load(physical.read_bytes()), analysis=dict(budget_usd=100),
                strategies=[dict(name='single'), dict(name='double', max_placements=2)],
                independent_replications=dict(count=2, comparisons=[dict(left='single', right='double')],
                                              precision=settings))
    source = tmp_path / 'study.yaml'
    source.write_text(yaml.safe_dump(spec), encoding='utf-8')
    root = tmp_path / 'result'
    run_study(source, root)
    for path in (physical, evaluation, source):
        path.unlink()
    manifest = report_study(root)
    report = json.loads((manifest.parent / 'qa_report.json').read_bytes())['precision']
    assert report['settings'] == settings and report['n_replications'] == 2
    assert all(row['status'] == 'WARNING' for row in report['estimates'])
    joint, = [row for row in report['estimates']
              if row['right'] == 'double' and row['decision'] == 'joint_budget_targets']
    expected = []
    for index in (1, 2):
        child = root / f'replications/{index}/runs/single/summary.json'
        decisions = json.loads(child.read_bytes())['decisions']
        # The first strategy costs $100 per inventory. The second always exceeds the budget.
        expected.append(decisions['targets']['benefit']['attained'] / 48)
    assert joint['target'] == 'benefit' and joint['bound'] == 'point'
    assert joint['tolerance'] == .1
    assert joint['replication_means'] == pytest.approx(expected)
    assert joint['mcse'] == pytest.approx(abs(expected[0] - expected[1]) / 2)


def test_precision_metric_error_precedes_study_execution(tmp_path):
    """Reject a misspelled metric before generating any strategies.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary study inputs and expected nonexistent output directory.
    """
    physical, evaluation, _ = _write(tmp_path)
    spec = dict(schema_version=1, evaluation=evaluation.name,
                strategies=[dict(name='single', strategy=physical.name)],
                independent_replications=dict(count=2, precision=dict(metric_mcse={'typo': 1})))
    source = tmp_path / 'study.yaml'
    source.write_text(yaml.safe_dump(spec), encoding='utf-8')
    root = tmp_path / 'result'
    with pytest.raises(ValueError, match='metric_mcse'):
        run_study(source, root)
    assert not root.exists()
