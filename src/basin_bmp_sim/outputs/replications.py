"""Read verified study replications and publish their Monte Carlo precision."""
from __future__ import annotations

import csv
from io import StringIO

from basin_bmp_sim.analysis.precision import precision_report
from basin_bmp_sim.analysis.replications import summarize_replications
from basin_bmp_sim.common.json_io import publish_bytes, publish_json
from basin_bmp_sim.common.paths import confined_child
from basin_bmp_sim.common.provenance import _file_content_sha256
from basin_bmp_sim.outputs.quality import publish_qa, study_checks
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from basin_bmp_sim.outputs.studies import load_completed_study


def _verified_summaries(root, plan, manifest):
    """Read each complete set of strategy means in replication order.

    Parameters
    ----------
    root : pathlib.Path
        Completed parent study directory.
    plan : dict
        Verified study plan with ordered seed records.
    manifest : dict
        Parent manifest binding each completed child study.

    Yields
    ------
    dict
        One verified summary per named strategy in a single repeat.
    """
    for index in range(1, plan['independent_replications']['count'] + 1):
        directory = f'replications/{index}'
        child = confined_child(root, directory)
        _, completed = load_completed_study(child)
        if _file_content_sha256(child / 'study_manifest.json') != manifest['runs'][f'{directory}/study_manifest.json']:
            raise ValueError('Replication changed during reporting')
        summaries = {}
        for row in plan['strategies']:
            _, summary, digest = load_streaming_summary(confined_child(child, row['directory']))
            if digest != completed['runs'][row['directory'] + '/run_manifest.json']:
                raise ValueError('Strategy results changed during reporting')
            summaries[row['name']] = summary
        yield summaries


def publish_replication_report(root, out, plan, manifest):
    """Write estimates and seed provenance without reopening scientific inputs.

    Parameters
    ----------
    root : pathlib.Path
        Completed parent study directory.
    out : pathlib.Path
        New report directory.
    plan : dict
        Verified study plan with replication settings.
    manifest : dict
        Verified study manifest.

    Returns
    -------
    pathlib.Path
        Completion record for the JSON summary and CSV estimates.
    """
    settings = plan['independent_replications']
    groups, decisions = [], []

    def verified():
        """Capture QA from the exact summaries consumed for the estimates.

        Yields
        ------
        dict
            Verified strategy summaries for one independent repeat.
        """
        for index, summaries in enumerate(_verified_summaries(root, plan, manifest), 1):
            groups.append(study_checks(summaries, index))
            decisions.append({name: {'decisions': row['decisions'], 'n_evaluations': row['n_evaluations']}
                              for name, row in summaries.items()})
            yield summaries

    result = summarize_replications(verified(), settings['comparisons'])
    precision = precision_report(decisions, result, settings.get('precision'))
    report = dict(schema_version=1, kind='bmp_replication_summary', **result,
                  replication_seeds=plan['replication_seeds'],
                  redraw_crossed_seed=settings['redraw_crossed_seed'],
                  fixed_inventory_sources=[row['name'] for row in plan['strategies'] if 'inventory_source' in row])
    buffer = StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=['left', 'right', 'contrast', 'metric', 'location', 'quantity',
                                                'unit', 'n_replications', 'mean', 'sample_sd', 'mcse'],
                            extrasaction='ignore')
    writer.writeheader()
    for row in result['estimates']:
        writer.writerow(dict(row, n_replications=result['n_replications'],
                             contrast=result['contrast'] if row['right'] is not None else ''))
    if load_completed_study(root) != (plan, manifest):
        raise ValueError('Study changed during reporting')
    out.mkdir(parents=True, exist_ok=False)
    qa_digests = publish_qa(out, groups, precision)
    publish_json(out / 'replication_summary.json', report)
    publish_bytes(out / 'replication_estimates.csv', buffer.getvalue().encode('utf-8'))
    destination = out / 'report_manifest.json'
    publish_json(destination, {
        'schema_version': 1, 'kind': 'bmp_replication_report', 'status': 'complete',
        'study_manifest_sha256': _file_content_sha256(root / 'study_manifest.json'),
        'replication_summary_sha256': _file_content_sha256(out / 'replication_summary.json'),
        **qa_digests,
        'replication_estimates_sha256': _file_content_sha256(out / 'replication_estimates.csv'),
    })
    return destination
