"""Exercise evaluator replay with seeded, stateful and incomplete backends."""
from copy import deepcopy

import pytest

from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.common.quality import capture, check
from basin_bmp_sim.common.random_streams import evaluation_seed
from basin_bmp_sim.verification.replay import audit_replay
from diagnostic_evaluator_fixture import create_evaluator
from reference_backend.inventory_demo import create_evaluator as recharge


def _case():
    """Build two physical inventories and a stochastic recharge configuration.

    Returns
    -------
    tuple
        Audited inventory, interleaving inventory, parameters and metrics.
    """
    strategy = BMPStrategy(dict(
        schema_version=1, base_seed=45, n_realizations=2, max_placements=1,
        practices=[dict(cps=340, weight=1)],
        parcels=[dict(pid=pid, area_ha=2, perim_m=500, weight=1, eligible_cps=[340]) for pid in ('a', 'b')],
    ))
    parameters = dict(parcel_area_ha={'a': 2, 'b': 2}, baseline_recharge_mm=100,
                      increment_mm=10, increment_sd_mm=2)
    return strategy.generate(1, 7), strategy.generate(2, 8), parameters, recharge(parameters, {}).metric_specs


def test_stochastic_replay_covers_supported_modes_and_exact_cell_seed():
    """Check scalar coverage for paired and unpaired responses under both seed policies."""
    first, second, parameters, metrics = _case()
    original = deepcopy((first, second, parameters))
    result = audit_replay(first, create_evaluator, parameters, {}, metrics, 34,
                          other_inventory=second, seed_override=0)
    assert {row['code'] for row in result} == {
        'replay.repeat', 'replay.fresh', 'replay.interleaved', 'replay.diagnostics', 'replay.impacts'}
    assert all(row['status'] == 'PASS' and row['value'] == 5 for row in result)
    assert all(row['context']['evaluation_seed'] == 0 for row in result)
    assert (first, second, parameters) == original
    result = audit_replay(first, recharge, parameters, {}, metrics, 34)
    assert result[0]['context']['evaluation_seed'] == evaluation_seed(34, 1)
    assert {r['code'] for r in result if r['status'] == 'INFO'} == {'replay.interleaved', 'replay.diagnostics'}


@pytest.mark.parametrize('fault', ['repeat', 'interleaved', 'fresh', 'impacts', 'diagnostics'])
def test_replay_identifies_state_and_mode_changes(fault):
    """Detect valid but inconsistent responses even in an unpaired metric.

    Parameters
    ----------
    fault : str
        One replay comparison to perturb.
    """
    first, second, parameters, metrics = _case()
    closed = []

    def factory(params, inputs):
        """Inject a controlled leak or reporting-dependent change.

        Parameters
        ----------
        params, inputs : dict
            Scientific parameters and paths from the evaluation gateway.

        Returns
        -------
        callable
            Evaluator exposing the faulty response mode.
        """
        base = create_evaluator(params, inputs)
        calls = []

        def evaluate(inventory, rng, mode='plain'):
            """Alter one valid response on the designated call.

            Parameters
            ----------
            inventory : dict
                Physical record passed to the model.
            rng : numpy.random.Generator
                Seeded scientific stream.
            mode : str, optional
                Ordinary, impact or diagnostic evaluation.

            Returns
            -------
            dict or tuple
                Responses and optional supplemental evidence.
            """
            changed = (fault == mode or (fault == 'repeat' and calls)
                       or (fault == 'fresh' and closed) or (fault == 'interleaved' and 2 in calls))
            calls.append(inventory['realization_id'])
            if mode == 'impacts':
                values, impacts = base.evaluate_with_impacts(inventory, rng)
                values['treated_area_proxy']['a']['scenario'] += 1
                return values, impacts
            values = base(inventory, rng)
            if changed:
                values['treated_area_proxy']['a']['scenario'] += 1
            if mode == 'diagnostics':
                return values, None, dict(schema_version=1, model='fixture', tables={})
            return values

        evaluate.metric_specs = metrics
        evaluate.close = lambda: closed.append(True)
        if fault == 'impacts':
            evaluate.evaluate_with_impacts = lambda inv, rng: evaluate(inv, rng, 'impacts')
        if fault == 'diagnostics':
            evaluate.evaluate_with_diagnostics = lambda inv, rng: evaluate(inv, rng, 'diagnostics')
        return evaluate

    with pytest.raises(ValueError, match=rf'replay\.{fault}.*treated_area_proxy.*scenario'):
        audit_replay(first, factory, parameters, {}, metrics, 12, other_inventory=second)
    assert len(closed) == (1 if fault in ('repeat', 'interleaved') else 2)


def test_tolerance_and_input_isolation(tmp_path):
    """Check explicit tolerances, independent QA collection and source fingerprints.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private directory for a simulated scientific input.
    """
    first, _, parameters, metrics = _case()
    asset = tmp_path / 'input.txt'
    asset.write_text('original')
    assets = {'test': asset}
    old = deepcopy((first, parameters, assets))

    def factory(params, inputs):
        """Mutate local copies and perturb a response on subsequent calls.

        Parameters
        ----------
        params, inputs : dict
            Model-owned copies of parameters and asset mapping.

        Returns
        -------
        callable
            Slightly non-repeatable fixture.
        """
        base = recharge(params, {})
        params['parcel_area_ha'].clear()
        inputs.clear()
        changes = iter([0, 1e-7])

        def evaluate(inventory, rng):
            """Supply one measurement while changing the local inventory copy.

            Parameters
            ----------
            inventory : dict
                Physical implementation.
            rng : numpy.random.Generator
                Scientific stream.

            Returns
            -------
            dict
                Metric values.
            """
            check('fixture', 'PASS', 'Local probe.')
            values = base(inventory, rng)
            inventory['placements'].clear()
            values['treated_area_proxy']['a']['scenario'] += next(changes)
            return values

        evaluate.metric_specs = metrics
        return evaluate

    args = first, factory, parameters, assets, metrics, 34
    with pytest.raises(ValueError, match='replay.repeat'):
        audit_replay(*args)
    with capture() as outer:
        rows = audit_replay(*args, abs_tol=1e-6)
    assert not outer
    assert rows[-1]['code'] == 'replay.assets' and rows[-1]['status'] == 'PASS'
    assert (first, parameters, assets) == old
    assert asset.read_text() == 'original'
    for invalid in [dict(rel_tol=1), dict(rel_tol=-1), dict(abs_tol=float('inf')), dict(abs_tol=True)]:
        with pytest.raises(ValueError, match='tol'):
            audit_replay(*args, **invalid)
    with pytest.raises(ValueError, match='distinct'):
        audit_replay(*args, other_inventory=deepcopy(first))


def test_replay_detects_changed_input_on_close(tmp_path):
    """Check asset contents after the evaluator releases its resources.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private fixture directory containing a disposable test file.
    """
    first, _, parameters, metrics = _case()
    asset = tmp_path / 'fixture.txt'
    asset.write_text('before')

    def factory(params, inputs):
        """Simulate a third-party model closing with a side effect.

        Parameters
        ----------
        params, inputs : dict
            Model parameters and synthetic input paths.

        Returns
        -------
        callable
            Evaluator with an unsafe cleanup hook.
        """
        model = recharge(params, {})
        model.close = lambda: inputs['fixture'].write_text('after')
        return model

    with pytest.raises(ValueError, match='replay.assets'):
        audit_replay(first, factory, parameters, {'fixture': asset}, metrics, 34)
