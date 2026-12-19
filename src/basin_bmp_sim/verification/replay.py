"""Probe same-seed reproducibility through the ordinary evaluator boundary."""
from math import isclose

from basin_bmp_sim.common.provenance import snapshot_assets
from basin_bmp_sim.common.quality import capture, finding
from basin_bmp_sim.common.validation import finite, integer
from basin_bmp_sim.contracts.evaluation import metric_specs
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.execution.evaluation import evaluate_inventory, open_evaluator


def _compare(code, reference, result, context):
    """Compare every validated response coordinate, retaining the first failure.

    Parameters
    ----------
    code : str
        Replay check identifier.
    reference, result : dict
        Ordinary evaluation and the evaluation being checked.
    context : dict
        Inventory identity, scientific seed and numeric tolerances.

    Returns
    -------
    dict
        Successful check with the number of scalar comparisons.
    """
    count = 0
    for metric, locations in reference['values'].items():
        for location, quantities in locations.items():
            for quantity, expected in quantities.items():
                actual = result['values'][metric][location][quantity]
                if not isclose(expected, actual, rel_tol=context['rel_tol'], abs_tol=context['abs_tol']):
                    finding(code, 'ERROR', 'Same-seed response changed.',
                            context=dict(context, metric=metric, location=location, quantity=quantity,
                                         expected=expected, actual=actual))
                count += 1
    return finding(code, 'PASS', 'Same-seed responses agree.', value=count, unit='scalars', context=context)


def audit_replay(inventory, factory, parameters, input_files, metrics, evaluation_base_seed, *,
                 other_inventory=None, seed_override=None, rel_tol=0.0, abs_tol=0.0):
    """Replay one scientific response using the same and newly prepared evaluators.

    Parameters
    ----------
    inventory : dict
        Physical inventory, typically read from a verified saved source.
    factory : callable
        Trusted evaluator factory accepting parameters and resolved input paths.
    parameters : dict
        Fixed scientific parameters, including any resolved outer draws.
    input_files : dict of str to pathlib.Path
        Resolved assets. Their contents are checked before and after replay.
    metrics : sequence of MetricSpec or dict
        Requested scalar responses including locations, units and pairing.
    evaluation_base_seed : int
        Unsigned 64-bit scientific base seed.
    other_inventory : dict, optional
        A different compatible inventory to evaluate between two calls.
    seed_override : int, optional
        Exact scientific seed for the audited inventory, e.g. an experiment cell.
    rel_tol, abs_tol : float, optional
        Nonnegative relative and absolute tolerances for scalar comparisons.
        Both default to zero. The relative tolerance must be below one.

    Returns
    -------
    list of dict
        PASS findings for completed comparisons and INFO for untested cases.

    Raises
    ------
    ValueError
        A contract fails, a response changes or a declared asset drifts.
        Evaluator and file access exceptions propagate to the caller.
    """
    validate_inventory(inventory)
    if other_inventory is not None:
        validate_inventory(other_inventory)
        if other_inventory == inventory:
            raise ValueError('Replay requires a distinct other_inventory')
    metrics = metric_specs(metrics)
    integer(evaluation_base_seed, 'evaluation_base_seed', high=2**64-1)
    if seed_override is not None:
        integer(seed_override, 'evaluation seed', high=2**64-1)
    rel_tol = finite(rel_tol, 'rel_tol', nonnegative=True)
    abs_tol = finite(abs_tol, 'abs_tol', nonnegative=True)
    if rel_tol >= 1:
        raise ValueError('rel_tol must be below one')
    assets = snapshot_assets(input_files)
    findings = []
    # Replays are probes. Keep their observations out of any enclosing study.
    with capture(), open_evaluator(factory, parameters, input_files, metrics) as evaluator:
        args = inventory, evaluator, metrics, evaluation_base_seed
        reference = evaluate_inventory(*args, seed_override=seed_override)
        seed = reference['evaluation_seed']
        context = dict(realization_id=inventory['realization_id'], evaluation_seed=seed,
                       rel_tol=rel_tol, abs_tol=abs_tol)
        repeat = evaluate_inventory(*args, seed_override=seed)
        findings.append(_compare('replay.repeat', reference, repeat, context))
        if other_inventory is None:
            findings.append(finding('replay.interleaved', 'INFO', 'No second inventory supplied.'))
        else:
            evaluate_inventory(other_inventory, evaluator, metrics, evaluation_base_seed)
            repeat = evaluate_inventory(*args, seed_override=seed)
            findings.append(_compare('replay.interleaved', reference, repeat,
                                     dict(context, other_id=other_inventory['realization_id'])))

    with capture(), open_evaluator(factory, parameters, input_files, metrics) as evaluator:
        args = inventory, evaluator, metrics, evaluation_base_seed
        fresh = evaluate_inventory(*args, seed_override=seed)
        findings.append(_compare('replay.fresh', reference, fresh, context))
        if any(m.paired_baseline for m in metrics) and callable(getattr(evaluator, 'evaluate_with_impacts', None)):
            impacts = evaluate_inventory(*args, seed_override=seed, attributed_impacts=True)
            if 'bmp_impacts' not in impacts:
                finding('replay.impacts', 'ERROR', 'Requested impacts were missing.', context=context)
            findings.append(_compare('replay.impacts', reference, impacts, context))
        else:
            findings.append(finding('replay.impacts', 'INFO', 'Paired impact evaluation unavailable.'))
        if callable(getattr(evaluator, 'evaluate_with_diagnostics', None)):
            details = evaluate_inventory(*args, seed_override=seed, diagnostics=True)
            findings.append(_compare('replay.diagnostics', reference, details, context))
        else:
            findings.append(finding('replay.diagnostics', 'INFO', 'Diagnostic evaluation unavailable.'))
    if assets != snapshot_assets(input_files):
        finding('replay.assets', 'ERROR', 'Declared scientific inputs changed during replay.', context=context)
    if assets:
        findings.append(finding('replay.assets', 'PASS', 'Declared input files remained unchanged.'))
    return findings
