"""Audit physical draws, matched scientific streams and actual inventory spending."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from math import erf, fsum, sqrt

import numpy as np

from basin_bmp_sim.analysis.crossed_factor import factor_design
from basin_bmp_sim.common.json_io import canonical_json
from basin_bmp_sim.common.money import inventory_cost_usd, rounded_usd, usd_cents
from basin_bmp_sim.common.quality import finding
from basin_bmp_sim.common.validation import finite, integer


def _digest(data):
    """Fingerprint a sequence or mapping without depending on dictionary order.

    Parameters
    ----------
    data : object
        JSON-compatible values in their original numerical precision.

    Returns
    -------
    str
        Hex digest of compact canonical JSON.
    """
    return sha256(canonical_json(data).encode()).hexdigest()


def _site(row):
    """Identify a physical selection site without merging features with their hosts.

    Parameters
    ----------
    row : dict
        Site definition or placement.

    Returns
    -------
    str
        Type-qualified identifier suitable for a JSON key.
    """
    return 'feature/' + str(row['feature_id']) if 'feature_id' in row else 'parcel/' + str(row['pid'])


def update(state, inventory, rows, resolved):
    """Check one ordered response grid and accumulate bounded placement statistics.

    Parameters
    ----------
    state : dict
        Dedicated mutable checkpoint, initially empty.
    inventory : dict
        One physical inventory, counted once across all scientific evaluations.
    rows : list
        Complete results in parameter-set and replicate order.
    resolved : dict
        Self-contained generation strategy or historical strategy snapshot.
    """
    rid = inventory['realization_id']
    if not rows or rid <= state.get('last_id', 0):
        raise ValueError(f'QA requires ascending inventory IDs and a complete grid at inventory {rid}')
    sets = rows[-1].get('parameter_set_id', 1)
    reps = rows[-1].get('replicate_id', 1)
    if len(rows) != sets * reps or state.setdefault('grid', [sets, reps]) != [sets, reps]:
        raise ValueError(f'Inconsistent experiment dimensions at inventory {rid}')
    seeds, baselines = [], []
    for i, row in enumerate(rows):
        if (row['realization_id'] != rid or row['inventory_seed'] != inventory['seed']
                or row['inventory_sha256'] != rows[0]['inventory_sha256']
                or row.get('parameter_set_id', 1) != i // reps + 1
                or row.get('replicate_id', 1) != i % reps + 1):
            raise ValueError(f'Inconsistent experiment coordinates at inventory {rid}, row {i + 1}')
        seeds.append(row['evaluation_seed'])
        baselines.extend((i, name, loc, entry['baseline'])
                         for name, locations in sorted(row['values'].items())
                         for loc, entry in sorted(locations.items()) if 'baseline' in entry)
    for label, data in (('evaluation_seeds', seeds), ('physical_seeds', inventory['seed']),
                        ('inventory_contents', rows[0]['inventory_sha256']), ('baselines', baselines)):
        if label != 'baselines' or data:
            state[label] = _digest([state.get(label), rid, data])
    state['inventory_ids'] = _digest([state.get('inventory_ids'), rid])
    state['last_id'] = rid
    state['inventories'] = state.get('inventories', 0) + 1
    if len(seeds) != len(set(seeds)):
        state['repeated_seed'] = rid

    placed = len(inventory['placements'])
    stops = state.setdefault('stop_counts', {}).setdefault(inventory['stop_reason'], [placed, placed])
    stops[0], stops[1] = min(stops[0], placed), max(stops[1], placed)
    if not placed:
        state['empty'] = state.get('empty', 0) + 1
    for i, placement in enumerate(inventory['placements']):
        host, cps = _site(placement), str(placement['cps'])
        state.setdefault('seen', {}).setdefault(host, {})[cps] = True
        if i == 0:
            for key, item in (('first_site', host), ('first_practice', cps)):
                counts = state.setdefault(key, {})
                counts[item] = counts.get(item, 0) + 1
    if resolved.get('budget_usd') is not None:
        cost = inventory_cost_usd(inventory)
        if cost is not None and usd_cents(cost) > usd_cents(resolved['budget_usd']):
            state['over_cap'] = rid


def _selection(state, resolved, saved):
    """Screen first choices under the actual site-first conditional design.

    Parameters
    ----------
    state : dict
        Complete physical counts and observed site/practice combinations.
    resolved : dict
        Selection weights and eligibility from the physical strategy.
    saved : bool
        Previously retained inventories may have been selected nonrandomly.

    Returns
    -------
    list
        Coverage, stopping-rule and first-choice frequency findings.
    """
    sites = resolved['parcels'] + resolved.get('features', [])
    if any(not isinstance(row.get('weight'), (int, float)) for row in sites + resolved['practices']):
        return [finding('selection.coverage', 'INFO', 'Selection weights unavailable in source snapshot.')]
    practices = {str(row['cps']): row['weight'] for row in resolved['practices']}
    active = {}
    for row in sites:
        codes = {str(cps): practices[str(cps)] for cps in row['eligible_cps'] if practices[str(cps)] > 0}
        if row['weight'] > 0 and codes:
            active[_site(row)] = (row['weight'], codes)
    seen = state.get('seen', {})
    unused = [key for key in active if key not in seen]
    unseen = sum(len(codes.keys() - seen.get(k, {}).keys()) for k, (_, codes) in active.items())
    report = [finding('selection.coverage', 'INFO', 'Positive-weight sites and eligible pairs never installed.',
                      value=len(unused), unit='sites', context=dict(selectable_sites=len(active),
                      unused_pairs=unseen, unused_sites_sample=unused[:5]))]
    if saved:
        return report
    for host, selected in seen.items():
        if host not in active or selected.keys() - active[host][1].keys():
            raise ValueError(f'Generated inventory selected a zero-weight or ineligible pair at {host}')
    capacity = sum(len(codes) for _, codes in active.values())
    limit = resolved['max_placements']
    for reason, (lo, hi) in state['stop_counts'].items():
        if ((reason == 'placement_limit' and (lo != limit or hi != limit or limit > capacity))
                or (reason == 'eligibility_exhausted' and (lo != capacity or hi != capacity or capacity >= limit))
                or (reason == 'budget_limit' and ('budget_usd' not in resolved or hi >= min(capacity, limit)))):
            raise ValueError(f'Generation stop reason {reason} conflicts with placement counts or eligibility')
    if 'budget_usd' in resolved or not active or not limit:
        return report
    total = fsum(weight for weight, _ in active.values())
    probabilities = {'first_site': {}, 'first_practice': defaultdict(float)}
    for site, (weight, codes) in active.items():
        p = probabilities['first_site'][site] = weight / total
        denominator = fsum(codes.values())
        for code, w in codes.items():
            probabilities['first_practice'][code] += p * (w / denominator)
    n = state['inventories']
    for kind, expected in probabilities.items():
        scores = []
        for item, p in expected.items():
            if min(n * p, n * (1 - p)) >= 5:
                count = state[kind].get(item, 0)
                z = abs(count - n * p) / sqrt(n * p * (1 - p))
                scores.append((z, item, count, n * p))
        if scores:
            z, item, count, mean = max(scores)
            report.append(finding('selection.' + kind, 'WARNING' if z > 5 else 'PASS',
                                  'Largest absolute first-placement deviation from the weighted design.',
                                  value=z, unit='SD', context=dict(item=item, observed=count, expected=mean)))
    return report


def _cdf_gap(spec, values):
    """Measure maximum deviation of empirical and specified cumulative frequencies.

    Parameters
    ----------
    spec : dict
        Uniform, normal or equiprobable discrete definition.
    values : list
        Observations from one block of distinct random draws.

    Returns
    -------
    float
        Largest absolute cumulative probability discrepancy.
    """
    n = len(values)
    if spec['distribution'] == 'discrete':
        counts = Counter(values)
        total, gap = 0, 0.
        for j, level in enumerate(sorted(spec['values']), 1):
            total += counts[level]
            gap = max(gap, abs(total / n - j / len(spec['values'])))
        return gap
    gap = 0.
    for i, value in enumerate(sorted(values)):
        if spec['distribution'] == 'uniform':
            p = (value - spec['low']) / (spec['high'] - spec['low'])
        else:
            p = .5 * (1 + erf((value - spec['mean']) / spec['sd'] / sqrt(2)))
        gap = max(gap, p - i / n, (i + 1) / n - p)
    return gap


def _sampling(experiment, sampled):
    """Check support, factor balance, marginal draws and pairwise correlations.

    Parameters
    ----------
    experiment : dict
        Canonical experiment declaration, empty for an ordinary run.
    sampled : dict
        Realized values by one-based parameter set ID as stored in the manifest.

    Returns
    -------
    list
        Descriptive screening findings, counting reused crossed draws once.
    """
    specs = experiment.get('parameter_draws', {})
    if not experiment:
        return [finding('sampling.draws', 'INFO', 'No outer experiment declared.')]
    count = experiment['parameter_sets']
    if (set(sampled) != {str(k) for k in range(1, count + 1)}
            or any(row.keys() != specs.keys() for row in sampled.values())):
        raise ValueError('Parameter draws do not cover the declared experiment')
    factor = factor_design(specs)
    n = count // factor[1] if factor else count
    report, vectors = [], {}
    for name, spec in sorted(specs.items()):
        values = [sampled[str(i)][name] for i in range(1, count + 1)]
        kind = spec['distribution']
        if kind == 'crossed':
            if any(type(x) is not int or x != spec['values'][i // n] for i, x in enumerate(values)):
                raise ValueError(f'Crossed levels inconsistent with design for {name}')
            continue
        if any(x != values[i % n] for i, x in enumerate(values)):
            raise ValueError(f'Crossed levels do not share the declared draws of {name}')
        values = values[:n]
        distinct = len(set(values))
        context = dict(parameter=name, distribution=kind, draws=n, distinct=distinct)
        if kind == 'seed':
            for x in values:
                integer(x, name, high=2**64-1)
            report.append(finding('sampling.seed', 'WARNING' if distinct != n else 'PASS',
                                  'Distinct random seeds within a single crossed block.', context=context))
            continue
        for x in values:
            finite(x, name)
        if ((kind == 'uniform' and (min(values) < spec['low'] or max(values) > spec['high']))
                or (kind == 'discrete' and set(values) - set(spec['values']))):
            raise ValueError(f'Parameter draw outside declared support for {name}')
        gap = _cdf_gap(spec, values)
        limit = 2 / sqrt(n)
        warning = gap > limit or (distinct == 1 and n > 1 and (kind != 'discrete' or n >= 12))
        context.update(minimum=min(values), maximum=max(values), warning_threshold=limit)
        report.append(finding('sampling.marginal', 'WARNING' if warning else ('INFO' if n < 20 else 'PASS'),
                              'Check marginal distribution and distinct values against the declared draws.',
                              value=gap, unit='CDF gap', context=context))
        if distinct > 1 and n >= 20:
            v = np.asarray(values, dtype=float)
            v /= np.abs(v).max()
            v -= v.mean()
            norm = np.linalg.norm(v)
            if norm:
                vectors[name] = v / norm
    if len(vectors) > 1:
        r, a, b = max((abs(float(vectors[a] @ vectors[b])), a, b) for a, b in combinations(vectors, 2))
        report.append(finding('sampling.correlation', 'WARNING' if r > 4 / sqrt(n) else 'PASS',
                              'Largest absolute Pearson correlation among independent numeric parameters.',
                              value=min(1., r), context=dict(parameters=[a, b], draws=n, warning_threshold=4 / sqrt(n))))
    report.append(finding('sampling.design', 'PASS', 'Recorded draws follow the declared supports and crossing.',
                          context=dict(parameter_sets=count, sets_per_level=n)))
    return report


def summarize(state, identity, resolved, summary):
    """Check an experiment's realized dimensions and report its physical spending.

    Parameters
    ----------
    state : dict
        Dedicated audit checkpoint accumulated across all inventories.
    identity : dict
        Run identity, including experiment declaration and actual parameter table.
    resolved : dict
        Physical generation strategy snapshot.
    summary : dict
        Completed streaming statistics before adding the QA section.

    Returns
    -------
    dict
        Findings, bounded design fingerprints and budget information for comparison.
    """
    spec = identity.get('experiment') or {}
    table = identity.get('sampled_parameters', {})
    saved = 'inventory_source' in identity
    n = state['inventories']
    expected_ids = None
    for rid in identity['inventory_ids']:
        expected_ids = _digest([expected_ids, rid])
    if (state['inventory_ids'] != expected_ids
            or state['grid'] != [spec.get('parameter_sets', 1), spec.get('replicates', 1)]
            or n != summary['n_inventories'] or n != identity['requested_inventories']
            or summary['n_evaluations'] != identity['requested_evaluations']
            or summary['n_evaluations'] != n * state['grid'][0] * state['grid'][1]):
        raise ValueError('Experiment dimensions do not reconcile with the run identity')
    design = {k: state.get(k) for k in ('physical_seeds', 'inventory_contents', 'evaluation_seeds', 'baselines')}
    design.update(inventory_ids=expected_ids, grid=state['grid'],
                  distributions=_digest(spec.get('parameter_draws', {})), draws=_digest(table),
                  landscape=identity.get('landscape_sha256'), metrics=_digest(identity['metrics']))
    findings = _sampling(spec, table) + _selection(state, resolved, saved)
    if 'repeated_seed' in state:
        findings.append(finding('sampling.repeated_seed', 'WARNING', 'Repeated scientific seed in one grid.',
                                context=dict(inventory=state['repeated_seed'])))
    if 'over_cap' in state and not saved:
        raise ValueError(f"Inventory {state['over_cap']} exceeds its generation budget")
    totals = summary['total_cost_usd']
    cap = rounded_usd(resolved['budget_usd']) if resolved.get('budget_usd') is not None else None
    average = None if totals['unknown'] else totals['known_cost_statistics']['mean']
    budget = dict(generation_cap_usd=cap, affordability_usd=identity.get('budget_usd'), mean_spend_usd=average,
                  unknown_costs=totals['unknown'], inventories=n, empty_inventories=state.get('empty', 0),
                  stop_reasons=summary['stop_reasons'])
    if average is not None and cap is not None:
        budget['mean_unspent_usd'] = cap - average
        budget['utilization'] = average / cap if cap else None
    if 'over_cap' in state:
        budget['over_cap_example'] = state['over_cap']
    status = 'WARNING' if ('over_cap' in state or (cap is not None and totals['unknown'])) else 'INFO'
    findings.append(finding('budget.realized', status, 'Physical spending and stopping counts per inventory.',
                            context=budget))
    return dict(design=design, budget=budget, findings=findings)


def compare(strategies):
    """Screen strategies for differences in experimental support and actual expenditure.

    Parameters
    ----------
    strategies : dict
        Named experiment QA summaries for one study or one independent replication.

    Returns
    -------
    list
        Design and spending comparisons without assuming identical physical inventories.
    """
    if len(strategies) < 2:
        return []
    if any(not record or 'design' not in record for record in strategies.values()):
        return [finding('comparison.design', 'INFO', 'Experiment fingerprints unavailable for some strategies.')]
    items = sorted(strategies.items())
    first, reference = items[0]
    report = []
    for name, row in items[1:]:
        a, b = reference['design'], row['design']
        differences = [key for key in sorted(a) if a[key] != b[key]]
        mismatches = set(differences) - {'physical_seeds', 'inventory_contents'}
        report.append(finding('comparison.design', 'WARNING' if mismatches else 'PASS',
                              'Review differing scientific inputs, evaluation streams or paired baselines.'
                              if mismatches else 'Available scientific fingerprints match.',
                              context=dict(reference=first, strategy=name, different=differences,
                                           paired_baselines_available=bool(a['baselines'] and b['baselines']))))
    budgets = [row['budget'] for _, row in items]
    caps = {b['generation_cap_usd'] for b in budgets}
    amounts = [b['mean_spend_usd'] for b in budgets]
    if None in amounts:
        report.append(finding('comparison.spend', 'WARNING' if caps != {None} else 'INFO',
                              'Unknown inventory costs prevent a complete spending comparison.'))
    else:
        gap = max(amounts) - min(amounts)
        cap = budgets[0]['generation_cap_usd'] if len(caps) == 1 else None
        unequal = cap is not None and gap > .05 * cap
        report.append(finding('comparison.spend', 'WARNING' if unequal else 'INFO',
                              'Range of strategy mean spending across physical inventories.',
                              value=gap, unit='USD', context=dict(common_cap_usd=cap,
                              lowest=items[amounts.index(min(amounts))][0], highest=items[amounts.index(max(amounts))][0],
                              differing_caps=len(caps) > 1)))
    return report
