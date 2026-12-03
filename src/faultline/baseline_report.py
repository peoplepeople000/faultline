"""Reproducible baseline comparison; no model calls or synthetic B3 results."""
import csv
import json
from pathlib import Path

from .b1 import serialize, evidence_ids, parse_diagnosis
from .common import digest, sha256_file, write_json
from .evaluation import audit_baseline_outputs, compare_baseline_audits, score_baseline_results
from .experiment import run_plan
from .tools import collect_evidence_ids


def read_baseline(directory, manifest, system, selection):
    directory = Path(directory)
    read = lambda name: json.loads((directory / name).read_text())
    config, plan = read('config.json'), read('plan.json')
    if config['systems'] != [system] or config['inference']['mode'] != 'execute':
        raise ValueError('Expected an executed single-system baseline')
    if plan != run_plan(manifest, config, selection):
        raise ValueError('Saved run plan does not match frozen selection/configuration')
    artifacts = [read(r['run_id'] + '.json') for r in plan['runs']]
    compact = [json.loads(x) for x in (directory / 'results.jsonl').read_text().splitlines() if x.strip()]
    if len(compact) != len(artifacts):
        raise ValueError('Incomplete compact result inventory')
    by_id = {r['run_id']: r for r in compact}
    if len(by_id) != len(compact):
        raise ValueError('Duplicate compact result')
    for row, run in zip(artifacts, plan['runs']):
        if any(row[k] != run[k] for k in ('run_id', 'incident_id', 'condition', 'system')):
            raise ValueError('Case artifact differs from frozen run plan')
        if row.get('packet') and digest(serialize(row['packet'])) != row.get('summary_sha256'):
            raise ValueError('Initial packet hash mismatch')
        if row['run_id'] not in by_id:
            raise ValueError('Missing compact result')
        for k, value in by_id[row['run_id']].items():
            if row.get(k) != value:
                raise ValueError('Compact result differs from original artifact')
        if row['status'] == 'ok':
            visible = evidence_ids(row['packet'])
            for message in row.get('messages', []):
                if message['role'] == 'tool':
                    visible.update(collect_evidence_ids(json.loads(message['content'])))
            raw = row['raw_response']['choices'][0]['message']['content']
            if parse_diagnosis(raw, row['packet'], allowed_evidence=visible).to_dict() != row['diagnosis']:
                raise ValueError('Accepted diagnosis differs from original final reply')
    audit = audit_baseline_outputs(artifacts, manifest, config, selection=selection, system=system)
    try:
        scores = score_baseline_results(artifacts, manifest, config, selection=selection, system=system)
    except ValueError:
        scores = None
    hashes = {name: sha256_file(directory / name) for name in
              ['config.json', 'plan.json', 'results.jsonl', *[r['run_id'] + '.json' for r in plan['runs']]]}
    models = sorted({reply['model'] for row in artifacts for reply in
                     (row.get('model_responses', []) if system == 'B2' else [row.get('raw_response')])
                     if isinstance(reply, dict) and isinstance(reply.get('model'), str)})
    return dict(config=config, artifacts=artifacts, audit=audit, scores=scores,
                original_file_sha256=hashes, provider_model_fields=models)


def generate_report(*, first, second, manifest, output, selection='held_out'):
    """Retain all expected observations, including errors/not-run and unknown usage."""
    output = Path(output)
    if output.exists():
        raise FileExistsError('Use a fresh report directory')
    a, b = [read_baseline(path, manifest, system, selection)
            for path, system in ((first, 'B1'), (second, 'B2'))]
    comparison = compare_baseline_audits(a['audit'], b['audit'])
    left = {(r['incident_id'], r['condition']): r for r in a['artifacts']}
    matches = missing = 0
    for row in b['artifacts']:
        original = left[(row['incident_id'], row['condition'])]
        if row.get('summary_sha256') and original.get('summary_sha256'):
            if row['summary_sha256'] != original['summary_sha256']:
                raise ValueError('B1/B2 initial summaries differ')
            matches += 1
        else:
            missing += 1
    output.mkdir(parents=True)
    for system, data in (('B1', a), ('B2', b)):
        write_json(output / (system.lower() + '_audit.json'), data['audit'])
        if data['scores'] is not None:
            write_json(output / (system.lower() + '_scores.json'), data['scores'])
    report = comparison | dict(
        kind='baseline_workflow_comparison_not_verifier_effect',
        source_file_sha256={s: d['original_file_sha256'] for s, d in (('B1', a), ('B2', b))},
        input_equivalence=dict(matched=matches, unavailable=missing),
        baseline_metrics={s: d['audit']['by_condition'] for s, d in (('B1', a), ('B2', b))},
        strict_scoring={s: 'complete' if d['scores'] else 'blocked_without_exclusions'
                        for s, d in (('B1', a), ('B2', b))},
        provider_model_fields={s: d['provider_model_fields'] for s, d in (('B1', a), ('B2', b))},
        inference_configs={s: d['config']['inference'] for s, d in (('B1', a), ('B2', b))},
        pending=['B3 metrics-only', 'B3 full-source'],
        b2_failures=[{k: r.get(k) for k in ('run_id', 'incident_id', 'condition', 'status',
                                           'error_type', 'failure_stage', 'provider_http_status')}
                     for r in b['artifacts'] if r['status'] != 'ok'])
    write_json(output / 'comparison.json', report)
    fields = ['run_id', 'incident_id', 'condition', 'status', 'candidate', 'abstain',
              'evidence_ids_json', 'source_artifact', 'reviewer', 'support_verdict', 'review_reason']
    with (output / 'b2_grounding_review.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for row in b['artifacts']:
            d = row.get('diagnosis') or {}
            writer.writerow({k: row[k] for k in fields[:4]} | dict(
                candidate=d.get('top_service', ''), abstain=d.get('abstain', ''),
                evidence_ids_json=json.dumps(d.get('evidence_ids', [])), source_artifact=row['run_id'] + '.json'))
    lines = [f'# B1/B2 {selection} comparison', '',
             f"Frozen selection: {comparison['unique_incidents']} incidents; condition variants are paired observations.",
             'B1 is contextual. No B3 result or verification-stage source effect is inferred here.', '',
             '| System | Condition | N | Raw readable | Raw correct candidate | Valid outputs | Valid answers | Wrong valid answers | Answer precision |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for system in ('B1', 'B2'):
        for condition, metrics in report['baseline_metrics'][system].items():
            precision = metrics['accepted_answered_precision']
            cells = [system, condition, str(metrics['n']), str(metrics['raw_readable']),
                     str(metrics['raw_correct']), str(metrics['accepted_outputs']),
                     str(metrics['accepted_answered']), str(metrics['accepted_wrong_definitive']),
                     f'{precision:.1%}' if precision is not None else '—']
            lines.append('| ' + ' | '.join(cells) + ' |')
    for system in report['pending']:
        lines.append(f'| {system} | all_conditions | pending | pending | pending | pending | pending | pending | pending |')
    lines += ['', 'Raw correct candidates include abstained candidates. If replies are unreadable, this is a known count, not complete accuracy.',
              'Valid answers are outputs passing application checks with abstain=false. Wrong valid answers use the benchmark root-service label.',
              'Precision = correct valid answers / valid answers. Coverage and wrong-answer rates use all expected observations as denominator.',
              'Citation validity does not establish causal grounding. Blank review fields require Siva’s review.', '',
              f'Initial summaries: {matches} matched; {missing} unavailable. No mismatch is accepted.',
              f"Strict scoring: B1 {report['strict_scoring']['B1']}; B2 {report['strict_scoring']['B2']}.",
              'An error/not-run row stays in the cohort and is not counted as an abstention. No failed output is repaired or retried.',
              'Provider model fields and original file hashes are saved in comparison.json; a shared alias is not proof of an identical backend snapshot.',
              'B1 uses direct JSON output; B2 can use strict service/citation decoding and multiple tool turns. This compares workflows and does not isolate a tool-only effect.',
              'Costs are the project’s configured token-rate estimates, not invoices; full usage is in the audit JSONs.', '',
              'B3 source settings and controls must be frozen by Siva before the two-arm comparison. Both arms must reuse these same B2 candidates.', '']
    (output / 'comparison.md').write_text('\n'.join(lines))
    return report
