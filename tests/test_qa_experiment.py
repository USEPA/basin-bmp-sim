"""Independent checks for experiment QA, sparse selections and spending."""
from copy import deepcopy
import json

import pytest

from basin_bmp_sim.analysis.experiment_qa import compare, summarize, update, _sampling


def _case(cost=60., baseline=10.):
    """Build a capped one-inventory experiment with two scientific responses.

    Parameters
    ----------
    cost, baseline : float
        Booked dollars and paired starting point.

    Returns
    -------
    tuple
        Checkpoint state, stream identity, physical strategy and summary.
    """
    resolved = dict(max_placements=1, budget_usd=100, practices=[dict(cps=1, weight=1)],
                    parcels=[dict(pid='A', weight=1, eligible_cps=[1])])
    inventory = dict(realization_id=2, seed=99, stop_reason='placement_limit', placements=[dict(pid='A', cps=1, cost_usd=cost)])
    rows = [dict(realization_id=2, inventory_seed=99, evaluation_seed=i, inventory_sha256='same',
                 parameter_set_id=1, replicate_id=i, values={'m': {'out': dict(baseline=baseline)}})
            for i in (1, 2)]
    identity = dict(requested_inventories=1, requested_evaluations=2, metrics=[], inventory_ids=[2],
                    budget_usd=45, experiment=dict(parameter_sets=1, replicates=2), sampled_parameters={'1': {}})
    summary = dict(n_inventories=1, n_evaluations=2, stop_reasons={'placement_limit': 1},
                   total_cost_usd=dict(unknown=int(cost is None), known_cost_statistics={'mean': cost}))
    state = {}
    update(state, inventory, rows, resolved)
    return json.loads(json.dumps(state)), identity, resolved, summary


def test_draws_use_one_crossed_block_and_full_integer_precision():
    """Check all supported variable types and preserve shared draws across levels."""
    spec = dict(parameter_sets=4, parameter_draws={
        'map': dict(distribution='crossed', values=[2, 3]),
        'weather': dict(distribution='seed'),
        'rate': dict(distribution='uniform', low=0, high=1),
        'cost': dict(distribution='discrete', values=[10, 20]),
        'coefficient': dict(distribution='normal', mean=0, sd=1),
    })
    table = {str(i + 1): dict(map=2 + i // 2, weather=2**64 - 1 - i % 2, rate=.25 + .5 * (i % 2),
                              cost=10 + 10 * (i % 2), coefficient=i % 2 - .5) for i in range(4)}
    report = _sampling(spec, table)
    assert all(row['status'] != 'WARNING' for row in report)
    seed, = [x for x in report if x['code'] == 'sampling.seed']
    assert seed['context']['draws'] == seed['context']['distinct'] == 2
    for key, invalid in [('cost', 5), ('rate', 2), ('weather', 2**64), ('map', 4)]:
        bad = deepcopy(table)
        bad['1'][key] = bad['3'][key] = invalid
        with pytest.raises(ValueError):
            _sampling(spec, bad)
    table['4']['rate'] = .25
    with pytest.raises(ValueError, match='share'):
        _sampling(spec, table)


def test_distribution_and_correlation_screens():
    """Detect clipped, constant and spuriously correlated independent draws."""
    spec = dict(parameter_sets=50, parameter_draws={
        key: dict(distribution='uniform', low=0., high=1.) for key in ['x', 'y', 'z', 'w']})
    table = {str(i + 1): dict(x=i / 50, y=1 - i / 50, z=.5, w=i / 500) for i in range(50)}
    rows = _sampling(spec, table)
    assert {r['context']['parameter'] for r in rows if r['code'] == 'sampling.marginal'
            and r['status'] == 'WARNING'} == {'z', 'w'}
    corr, = [r for r in rows if r['code'] == 'sampling.correlation']
    assert corr['status'] == 'WARNING' and corr['value'] == pytest.approx(1.)


def test_cap_and_report_budget_are_distinct_and_unknown_costs_stay_unknown():
    """Count inventory spending once, with legacy sources and unequal budgets."""
    a = summarize(*_case())
    assert a['budget']['generation_cap_usd'] == 100 and a['budget']['affordability_usd'] == 45
    assert a['budget']['mean_unspent_usd'] == 40
    assert a['budget']['utilization'] == .6
    b = summarize(*_case(cost=85))
    design, spend = compare({'A': a, 'B': b})
    assert design['status'] == 'PASS' and spend['status'] == 'WARNING' and spend['value'] == 25
    missing = summarize(*_case(cost=None))
    assert missing['budget']['mean_spend_usd'] is None
    assert 'value' not in compare({'A': a, 'B': missing})[-1]
    bad = _case(cost=100.01)
    with pytest.raises(ValueError, match='exceeds'):
        summarize(*bad)
    bad[1]['inventory_source'] = {}
    assert summarize(*bad)['findings'][-1]['status'] == 'WARNING'


def test_design_tracks_realized_baselines_separately_from_seeds():
    """Catch same-seed changes, absent evidence and incorrect selections."""
    a, b = summarize(*_case()), summarize(*_case(baseline=9.))
    mismatch = compare({'a': a, 'b': b})[0]
    assert mismatch['status'] == 'WARNING' and mismatch['context']['different'] == ['baselines']
    assert compare({'a': a, 'b': {}})[0]['status'] == 'INFO'
    premature = _case()
    premature[2]['max_placements'] = 4
    with pytest.raises(ValueError, match='stop reason'):
        summarize(*premature)
    bad = _case()
    bad[1]['inventory_ids'] = [1]
    with pytest.raises(ValueError, match='dimensions'):
        summarize(*bad)
    duplicate = dict(realization_id=1, inventory_seed=1, evaluation_seed=2, inventory_sha256='a',
                     parameter_set_id=1, replicate_id=2, values={})
    with pytest.raises(ValueError, match='coordinates'):
        update({}, dict(realization_id=1, seed=1), [duplicate, duplicate], {})


def test_site_first_probabilities_separate_host_and_feature():
    """Recognize biased placement even when raw practice weights seem plausible."""
    state, identity, resolved, summary = _case()
    del resolved['budget_usd']
    resolved.update(max_placements=1, features=[dict(feature_id='A', pid='A', weight=1, eligible_cps=[2])])
    resolved['practices'].append(dict(cps=2, weight=1000))
    for rid in range(3, 102):
        inventory = dict(realization_id=rid, seed=99, stop_reason='placement_limit', placements=[dict(pid='A', cps=1, cost_usd=60.)])
        rows = [dict(realization_id=rid, inventory_seed=99, evaluation_seed=i, inventory_sha256='same',
                     parameter_set_id=1, replicate_id=i, values={}) for i in (1, 2)]
        update(state, inventory, rows, resolved)
    identity.update(inventory_ids=list(range(2, 102)), requested_inventories=100, requested_evaluations=200)
    summary.update(n_inventories=100, n_evaluations=200)
    report = summarize(state, identity, resolved, summary)
    checks = {r['code']: r for r in report['findings']}
    assert checks['selection.coverage']['context']['unused_sites_sample'] == ['feature/A']
    for check in ['selection.first_site', 'selection.first_practice']:
        assert checks[check]['status'] == 'WARNING'
        assert checks[check]['context']['expected'] == 50
    resolved['parcels'][0]['weight'] = 0
    with pytest.raises(ValueError, match='zero-weight'):
        summarize(state, identity, resolved, summary)
