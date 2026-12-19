"""Assess numerical precision using one observation per independent study repeat."""

from math import sqrt
from statistics import mean, stdev

from basin_bmp_sim.common.quality import finding
from basin_bmp_sim.config.replications import validate_precision
from basin_bmp_sim.common.validation import fields, finite, integer, text


def _decision_cells(summary, n):
    """Verify per-replication event counts and derive empirical interval endpoints.

    Parameters
    ----------
    summary : dict
        Streaming summary with whole-experiment decision counts.
    n : int
        Number of evaluations expected for this strategy in one replication.

    Returns
    -------
    tuple
        Budget and a mapping from decision type and optional target name to
        lower and upper fractions. A known outcome has coincident endpoints.
    """
    decisions = summary.get('decisions')
    if (integer(summary.get('n_evaluations'), 'summary count', 1) != n
            or not isinstance(decisions, dict)
            or integer(decisions.get('n_evaluations'), 'decision count', 1) != n):
        raise ValueError('Incomplete replication decision summary')
    targets = decisions.get('targets')
    if not isinstance(targets, dict):
        raise ValueError('Missing target attainment summary')
    cells = {('targets', text(name, 'target')): row for name, row in targets.items()}
    if targets:
        cells['all_targets', None] = decisions.get('all_targets')
    budget = None
    if 'budget_usd' in decisions:
        budget = finite(decisions['budget_usd'], 'budget_usd', nonnegative=True)
        cells['within_budget', None] = decisions.get('within_budget')
        joint = fields(decisions.get('joint_budget_targets'), targets, (), 'joint targets')
        cells.update({('joint_budget_targets', name): row for name, row in joint.items()})
        if targets:
            cells['joint_budget_all_targets', None] = decisions.get('joint_budget_all_targets')
    bounds = {}
    for key, row in cells.items():
        if not isinstance(row, dict) or integer(row.get('n'), 'decision denominator', 1) != n:
            raise ValueError('Incomplete replication decision denominator')
        yes = integer(row.get('attained'), 'attained', 0, n)
        unknown = integer(row.get('unknown'), 'unknown', 0, n - yes)
        if unknown and key[0] in ('targets', 'all_targets'):
            raise ValueError('Environmental target cannot have unknown affordability')
        interval = yes / n, (yes + unknown) / n
        if interval != (finite(row.get('fraction_lower'), 'lower'), finite(row.get('fraction_upper'), 'upper')):
            raise ValueError('Replication decision fractions disagree with counts')
        bounds[key] = interval
    return budget, bounds


def _assess(row, tolerance, count, minimum):
    """Assess an absolute standard error without inferring scientific significance.

    Parameters
    ----------
    row : dict
        Estimate with a whole-study Monte Carlo standard error.
    tolerance : float or None
        Prespecified limit in the estimate's units, if configured.
    count, minimum : int
        Actual and requested minimum number of whole-study replications.

    Returns
    -------
    dict
        QA finding with the estimate's identity and an explicit reason.
    """
    error = row['mcse']
    if count < minimum:
        status, reason = 'WARNING', 'Too few independent replications to assess precision.'
    elif error == 0:
        status, reason = 'WARNING', 'No observed between-replication spread. Check fixed inputs and rare outcomes.'
    elif tolerance is None:
        status, reason = 'INFO', 'No MCSE tolerance was specified.'
    elif error > tolerance:
        status, reason = 'WARNING', 'Estimated MCSE exceeds the specified tolerance.'
    else:
        status, reason = 'PASS', 'Estimated MCSE is within the specified tolerance.'
    row.update(status=status, reason=reason, tolerance=tolerance)
    context = {k: row[k] for k in ('left', 'right', 'metric', 'location', 'quantity', 'decision', 'target', 'bound')}
    context.update(n_replications=count, minimum_replications=minimum, tolerance=tolerance)
    return finding('precision.mcse', status, reason, value=error, unit=row['unit'], context=context)


def precision_report(groups, result, settings=None):
    """Check scalar and decision MCSEs across whole-study replications.

    Parameters
    ----------
    groups : iterable of dict
        One ordered pass over strategy summaries from each replication. Only
        decisions and n_evaluations are needed from each verified summary.
    result : dict
        Output of summarize_replications for the same verified studies.
    settings : dict or None, optional
        Minimum replication count and absolute MCSE limits, if configured.

    Returns
    -------
    dict
        Findings and estimates. Paired differences preserve the covariance of
        responses in each repeat. Unknown affordability yields two separate
        endpoint estimates and sampling errors.
    """
    count = integer(result['n_replications'], 'n_replications', 1)
    design = result['design_per_replication']
    contrast = result['contrast']
    if contrast not in ('left_minus_right', 'right_minus_left'):
        raise ValueError('Unsupported replication contrast')
    limits = validate_precision({} if settings is None else settings, {e['metric'] for e in result['estimates']})
    series = {name: {} for name in design}
    signature = None
    observed = 0
    for observed, group in enumerate(groups, 1):
        fields(group, design, (), 'replication strategies')
        for name, summary in group.items():
            budget, cells = _decision_cells(summary, design[name]['evaluations'])
            current = (budget, set(cells))
            if signature is None:
                signature = current
            elif current != signature:
                raise ValueError('Replication targets or analysis budgets differ')
            for key, interval in cells.items():
                series[name].setdefault(key, []).append(interval)
    if observed != count:
        raise ValueError('Number of decision summaries differs from replication count')

    findings, estimates = [], []
    pairs = {}
    for scalar in result['estimates']:
        pairs[scalar['left'], scalar['right']] = None
        row = {k: scalar[k] for k in ('left', 'right', 'metric', 'location', 'quantity',
                                      'unit', 'mean', 'sample_sd', 'mcse')}
        row.update(decision=None, target=None, bound=None)
        estimates.append(row)
        tolerance = limits.get('metric_mcse', {}).get(row['metric'])
        findings.append(_assess(row, tolerance, count, limits['minimum_replications']))

    if not signature[1] and 'probability_mcse' in limits:
        findings.append(finding('precision.no_decisions', 'WARNING',
                                'Probability tolerance supplied without an environmental target or analysis budget.'))
    for left, right in pairs:
        for key, intervals in series[left].items():
            if right is not None:
                lhs, rhs = intervals, series[right][key]
                if contrast == 'right_minus_left':
                    lhs, rhs = rhs, lhs
                # The worst difference pairs the first lower bound with the second upper bound.
                intervals = [(lo - other_hi, hi - other_lo)
                             for (lo, hi), (other_lo, other_hi) in zip(lhs, rhs, strict=True)]
            uncertain = any(lo != hi for lo, hi in intervals)
            label = dict(left=left, right=right, decision=key[0], target=key[1])
            if uncertain:
                findings.append(finding(
                    'precision.unknown_cost', 'WARNING',
                    'Unknown costs leave a range of possible fractions. Each endpoint has its own MCSE.',
                    value=mean(hi - lo for lo, hi in intervals), unit='fraction', context=label,
                ))
            for index, bound in enumerate(('lower', 'upper') if uncertain else ('point',)):
                samples = [pair[index] for pair in intervals]
                sd = stdev(samples) if count > 1 else None
                row = dict(**label, metric=None, location=None, quantity='probability', bound=bound,
                           unit='fraction', mean=mean(samples), sample_sd=sd,
                           mcse=sd / sqrt(count) if count > 1 else None, replication_means=samples)
                estimates.append(row)
                findings.append(_assess(row, limits.get('probability_mcse'), count, limits['minimum_replications']))
    return dict(n_replications=count, settings=limits, contrast=contrast, findings=findings, estimates=estimates)
