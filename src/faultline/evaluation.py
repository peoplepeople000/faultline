"""Strict paired scoring for future agent outputs; never creates diagnoses."""
from collections import Counter
import math
import numpy as np
from .contracts import Diagnosis
from .experiment import select_cases
from .common import digest
from .b1 import evidence_ids
from .tools import collect_evidence_ids
import json


def audit_b1_outputs(artifacts, manifest, config, *, selection='pilot'):
    return audit_baseline_outputs(artifacts, manifest, config, selection=selection, system='B1')


def audit_baseline_outputs(artifacts, manifest, config, *, selection='pilot', system='B2'):
    """Audit original model decisions separately from application acceptance.

    This never repairs a diagnosis or changes an error status. Raw-decision rates
    are reported only when all original replies have readable decision fields.
    The strict scorer continues to reject any failed application output.
    """
    if system not in ('B1', 'B2'):
        raise ValueError('Unsupported baseline audit')
    cases = {r['incident_id']: r for r in select_cases(manifest, selection)}
    expected = {(iid, c) for iid in cases for c in config['conditions']}
    config_hash = digest(json.dumps(config, sort_keys=True))
    records = {}
    for a in artifacts:
        key = (a['incident_id'], a['condition'])
        if key not in expected or key in records or a['system'] != system:
            raise ValueError('Unexpected or duplicate audit record')
        if a['manifest_sha256'] != manifest['manifest_sha256'] or a['config_sha256'] != config_hash:
            raise ValueError('Audit provenance mismatch')
        d = None
        try:
            data = json.loads(a['raw_response']['choices'][0]['message']['content'])
            if set(data) != {'top_service', 'abstain', 'evidence_ids', 'explanation', 'unreliable_evidence'}:
                raise ValueError('Unexpected raw schema')
            d = Diagnosis(**data)
            if d.top_service not in a['packet']['incident']['services']:
                raise ValueError('Unknown raw candidate')
        except (KeyError, IndexError, TypeError, ValueError):
            d = None
        truth = cases[key[0]]['root_cause_service']
        # Untouched cases after a capacity stop have no packet or provider reply.
        # Keep them in the denominator rather than failing the entire audit.
        delivered_ids = evidence_ids(a['packet']) if a.get('packet') else set()
        if system == 'B2':
            # Reconstruct delivery from the actual tool messages, rather than
            # trusting a possibly stale inventory of queried-but-hidden IDs.
            for message in a.get('messages', []):
                if message['role'] == 'tool':
                    delivered_ids.update(collect_evidence_ids(json.loads(message['content'])))
        records[key] = {'incident_id': key[0], 'condition': key[1], 'run_id': a['run_id'],
                        'status': a['status'], 'ground_truth': truth,
                        'raw_diagnosis': d.to_dict() if d else None,
                        'raw_candidate_correct': d.top_service == truth if d else None,
                        'unsupported_citation_ids': sorted(set(d.evidence_ids)-delivered_ids) if d else None,
                        'model_calls': a.get('model_calls', 1), 'stop_reason': a.get('stop_reason'),
                        'failure_stage': a.get('failure_stage'),
                        'error_type': a.get('error_type'),
                        'provider_http_status': a.get('provider_http_status'),
                        'tool_errors': sum('error' in t['result'] for t in a.get('tool_trajectory', [])),
                        'usage': a.get('usage', {})}
    if set(records) != expected:
        raise ValueError('Incomplete audit selection')
    report = {'selection': selection, 'system': system, 'unique_incidents': len(cases),
              'service_fault_groups': len({r['group_id'] for r in cases.values()}),
              'manifest_sha256': manifest['manifest_sha256'], 'config_sha256': config_hash,
              'by_condition': {}, 'records': [records[k] for k in sorted(records)]}
    for condition in [*config['conditions'], 'all_conditions']:
        rows = [r for k, r in records.items() if condition == 'all_conditions' or k[1] == condition]
        n = len(rows)
        readable = sum(r['raw_diagnosis'] is not None for r in rows)
        correct = sum(r['raw_candidate_correct'] is True for r in rows)
        answered = sum(r['raw_diagnosis'] is not None and not r['raw_diagnosis']['abstain'] for r in rows)
        wrong_definitive = sum(r['raw_candidate_correct'] is False and not r['raw_diagnosis']['abstain'] for r in rows)
        correct_definitive = sum(r['raw_candidate_correct'] is True and not r['raw_diagnosis']['abstain'] for r in rows)
        accepted = sum(r['status'] == 'ok' for r in rows)
        accepted_answered = sum(r['status'] == 'ok' and r['raw_diagnosis'] is not None
                                and not r['raw_diagnosis']['abstain'] for r in rows)
        accepted_correct_answered = sum(r['status'] == 'ok' and r['raw_candidate_correct'] is True
                                        and not r['raw_diagnosis']['abstain'] for r in rows)
        accepted_wrong_answered = sum(r['status'] == 'ok' and r['raw_candidate_correct'] is False
                                      and not r['raw_diagnosis']['abstain'] for r in rows)
        times = [r['usage'].get('latency_seconds') for r in rows]
        report['by_condition'][condition] = {
            'n': n, 'raw_readable': readable, 'raw_correct': correct,
            'raw_answered': answered, 'raw_wrong_definitive': wrong_definitive,
            'raw_top1_accuracy': correct/n if readable == n else None,
            'raw_top1_logical_bounds': [correct/n, (correct+n-readable)/n],
            'raw_unsafe_rate': wrong_definitive/n if readable == n else None,
            'raw_coverage': answered/n if readable == n else None,
            'raw_answered_precision': correct_definitive/answered if readable == n and answered else None,
            'raw_unreliable_flags': sum(r['raw_diagnosis'] is not None and r['raw_diagnosis']['unreliable_evidence'] for r in rows),
            'accepted_outputs': accepted, 'rejected_outputs': n-accepted,
            'status_counts': dict(Counter(r['status'] for r in rows)),
            'accepted_answered': accepted_answered,
            'accepted_correct_definitive': accepted_correct_answered,
            'accepted_wrong_definitive': accepted_wrong_answered,
            'accepted_coverage_over_all': accepted_answered/n,
            'accepted_unsafe_rate_over_all': accepted_wrong_answered/n,
            'accepted_answered_precision': accepted_correct_answered/accepted_answered if accepted_answered else None,
            'accepted_correct_over_all': sum(r['status'] == 'ok' and r['raw_candidate_correct'] is True for r in rows)/n,
            'cost_usd_estimate': sum(r['usage']['estimated_cost_usd'] for r in rows)
                if all(r['usage'].get('estimated_cost_usd') is not None for r in rows) else None,
            'input_tokens': sum(r['usage']['input_tokens'] for r in rows)
                if all(r['usage'].get('input_tokens') is not None for r in rows) else None,
            'output_tokens': sum(r['usage']['output_tokens'] for r in rows)
                if all(r['usage'].get('output_tokens') is not None for r in rows) else None,
            'mean_latency_seconds': float(np.mean(times)) if all(t is not None for t in times) else None,
            'median_latency_seconds': float(np.median(times)) if all(t is not None for t in times) else None,
            'p95_latency_seconds': float(np.quantile(times, .95)) if all(t is not None for t in times) else None,
            'model_calls': sum(r['model_calls'] for r in rows),
            'tool_dispatches': sum(r['usage'].get('tool_calls', 0) for r in rows),
            'tool_errors': sum(r['tool_errors'] for r in rows),
            'forced_final_runs': sum(r['stop_reason'] == 'forced_final' for r in rows),
        }
    report['interpretation'] = [
        'Raw decision audit, not strict scorer acceptance; error statuses are unchanged.',
        'Rejected outputs are NOT silently dropped; accepted-correct/all is reported separately.',
        f'Selection: {selection}; paired variants do not increase the independent incident count.',
        'Citation membership is mechanical validity, not human-reviewed causal support.',
        'Cost is an uncached rate estimate, not an invoice; cache-write fees may differ.',
    ]
    return report


def compare_baseline_audits(first, second):
    """Descriptive matched-case comparison; configs may differ by workflow/version."""
    if first['manifest_sha256'] != second['manifest_sha256'] or first['selection'] != second['selection']:
        raise ValueError('Comparison must use the same frozen case selection')
    a = {(r['incident_id'], r['condition']): r for r in first['records']}
    b = {(r['incident_id'], r['condition']): r for r in second['records']}
    if set(a) != set(b):
        raise ValueError('Comparison is not completely paired')
    output = {'selection': first['selection'], 'unique_incidents': first['unique_incidents'],
              'first_config_sha256': first['config_sha256'], 'second_config_sha256': second['config_sha256'],
              'by_condition': {}, 'note': 'Descriptive workflow comparison on the stated selection; no isolated causal claim.'}
    for condition in first['by_condition']:
        keys = [k for k in a if condition == 'all_conditions' or k[1] == condition]
        output['by_condition'][condition] = dict(n=len(keys),
            candidate_corrected=sum(a[k]['raw_candidate_correct'] is False and b[k]['raw_candidate_correct'] is True for k in keys),
            candidate_harmed=sum(a[k]['raw_candidate_correct'] is True and b[k]['raw_candidate_correct'] is False for k in keys),
            candidate_correct_both=sum(a[k]['raw_candidate_correct'] is True and b[k]['raw_candidate_correct'] is True for k in keys),
            unknown_decision_pairs=sum(a[k]['raw_diagnosis'] is None or b[k]['raw_diagnosis'] is None for k in keys))
    return output


def score_b1_results(results, manifest, config, *, selection='pilot'):
    return score_baseline_results(results, manifest, config, selection=selection, system='B1')


def score_baseline_results(results, manifest, config, *, selection='pilot', system='B2'):
    """Strict descriptive baseline scoring; no fabricated pairs or effect estimates.

    Incomplete/failed runs are rejected, as in paired scoring. Failures must be
    inventoried separately; they cannot be silently removed to obtain a score.
    """
    if system not in ('B1', 'B2'):
        raise ValueError('Unsupported baseline system')
    cases = {r['incident_id']: r for r in select_cases(manifest, selection)}
    conditions = config['conditions']
    if not cases or not conditions or len(set(conditions)) != len(conditions):
        raise ValueError('Empty or duplicate evaluation selection')
    config_hash = digest(json.dumps(config, sort_keys=True))
    expected = {(iid, condition) for iid in cases for condition in conditions}
    table = {}
    for row in results:
        key = (row['incident_id'], row['condition'])
        if row['system'] != system or key not in expected or key in table:
            raise ValueError('Unexpected or duplicate baseline run')
        if row['manifest_sha256'] != manifest['manifest_sha256'] or row['config_sha256'] != config_hash:
            raise ValueError('Result provenance mismatch')
        if row['status'] != 'ok':
            raise ValueError('Failed runs cannot be silently excluded from baseline scoring')
        diagnosis = Diagnosis(**row['diagnosis'])
        for field in ('input_tokens', 'output_tokens', 'tool_calls', 'latency_seconds', 'estimated_cost_usd'):
            value = row['usage'].get(field)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError('Invalid or unknown usage')
        table[key] = (diagnosis, row['usage'])
    if set(table) != expected:
        raise ValueError('Incomplete baseline selection')
    report = {'selection': selection, 'system': system, 'manifest_sha256': manifest['manifest_sha256'],
              'config_sha256': config_hash, 'unique_incidents': len(cases),
              'service_fault_groups': len({r['group_id'] for r in cases.values()}), 'by_condition': {}}
    for condition in [*conditions, 'all_conditions']:
        keys = sorted(k for k in expected if condition == 'all_conditions' or k[1] == condition)
        n = len(keys)
        correct = answered = correct_answered = unsafe = flagged = 0
        for key in keys:
            d, _ = table[key]
            is_correct = d.top_service == cases[key[0]]['root_cause_service']
            correct += is_correct
            answered += not d.abstain
            correct_answered += is_correct and not d.abstain
            unsafe += not is_correct and not d.abstain
            flagged += d.unreliable_evidence
        usages = [table[k][1] for k in keys]
        times = [u['latency_seconds'] for u in usages]
        report['by_condition'][condition] = {
            'n': n, 'correct': correct, 'answered': answered, 'correct_answered': correct_answered,
            'wrong_definitive': unsafe, 'flagged': flagged, 'top1_accuracy': correct/n,
            'unsafe_diagnosis_rate': unsafe/n, 'coverage': answered/n,
            'answered_case_precision': correct_answered/answered if answered else None,
            'unreliable_flag_rate': flagged/n,
            'total_usage': {field: sum(u[field] for u in usages)
                            for field in ('input_tokens', 'output_tokens', 'tool_calls', 'estimated_cost_usd')},
            'mean_latency_seconds': float(np.mean(times)),
            'median_latency_seconds': float(np.median(times)),
            'p95_latency_seconds': float(np.quantile(times, .95)),
        }
    report['limitations'] = [
        f'Descriptive results on the frozen {selection} selection; no cross-source verification effect is established.',
        'Condition variants are paired observations, not independent incidents.',
        'All-conditions rates equally weight the configured synthetic conditions.',
        'No B2/B3 comparison or verifier effectiveness has been measured.',
        'Valid citation IDs do not establish factual or causal support.',
        'Unreliable-evidence flags are not proof of detecting injected corruption.',
    ]
    return report


def score_results(results, manifest, *, selection='pilot', conditions=('clean','missing_logs','stale_metrics'),
                  bootstrap_samples=2000, seed=20261115, expected_config_sha256=None):
    cases = {r['incident_id']: r for r in select_cases(manifest, selection)}
    conditions = tuple(conditions)
    if not cases or not conditions or len(set(conditions)) != len(conditions):
        raise ValueError('Empty or duplicate evaluation selection')
    if bootstrap_samples < 100:
        raise ValueError('Use at least 100 bootstrap samples')
    expected = {(iid, c) for iid in cases for c in conditions}
    systems = {r.get('system') for r in results}
    if not {'B2','B3'}.issubset(systems) or not systems.issubset({'B1','B2','B3'}):
        raise ValueError('Complete B2 and B3 required; B1 is optional')
    tables = {s: {} for s in systems}
    for row in results:
        if row.get('manifest_sha256') != manifest['manifest_sha256']:
            raise ValueError('Result uses a different or unspecified case manifest')
        if expected_config_sha256 is not None and row.get('config_sha256') != expected_config_sha256:
            raise ValueError('Result uses a different or unspecified experiment config')
        key = (row['incident_id'], row['condition'])
        if key not in expected or key in tables[row['system']]:
            raise ValueError('Unexpected or duplicate incident/condition/system row')
        if row.get('status') != 'ok':
            raise ValueError('Failed runs must be resolved or handled in an explicitly revised protocol; no silent exclusion')
        d = Diagnosis(**row['diagnosis'])
        correct = d.top_service == cases[key[0]]['root_cause_service']
        usage = row['usage']
        for field in ('input_tokens','output_tokens','tool_calls','latency_seconds','estimated_cost_usd'):
            value = usage.get(field)
            if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
                raise ValueError(f'Invalid usage field: {field}')
        tables[row['system']][key] = {'correct': int(correct), 'unsafe': int(not correct and not d.abstain),
                                      'answered': int(not d.abstain), 'flagged': int(d.unreliable_evidence),
                                      'usage': usage}
    if any(set(table) != expected for table in tables.values()):
        raise ValueError('Unpaired or incomplete runs: every selected incident/condition is required')
    output = {'selection': selection, 'manifest_sha256': manifest['manifest_sha256'],
              'unique_incidents': len(cases), 'service_fault_groups': len({r['group_id'] for r in cases.values()}),
              'bootstrap_unit': 'service_fault_group', 'bootstrap_samples': bootstrap_samples,
              'seed': seed, 'by_condition': {}}
    for condition in (*conditions, 'all_conditions'):
        keys = sorted(k for k in expected if condition == 'all_conditions' or k[1] == condition)
        summary = {}
        for system, table in sorted(tables.items()):
            values = [table[k] for k in keys]
            n, answered = len(values), sum(v['answered'] for v in values)
            summary[system] = {'n_observations': n, 'n_correct': sum(v['correct'] for v in values),
                               'n_answered': answered,
                               'top1_accuracy': sum(v['correct'] for v in values)/n,
                               'unsafe_diagnosis_rate': sum(v['unsafe'] for v in values)/n,
                               'coverage': answered/n,
                               'answered_case_precision': sum(v['correct']*v['answered'] for v in values)/answered if answered else None,
                               'unreliable_flag_rate': sum(v['flagged'] for v in values)/n,
                               'usage_mean': {f: sum(v['usage'][f] for v in values)/n for f in values[0]['usage']
                                              if f in ('input_tokens','output_tokens','tool_calls','latency_seconds','estimated_cost_usd')}}
        if condition != 'all_conditions':
            for system in summary:
                label = 'clean_false_alarm_rate' if condition == 'clean' else 'corruption_detection_recall'
                summary[system][label] = summary[system]['unreliable_flag_rate']
        groups = sorted({cases[k[0]]['group_id'] for k in keys})
        grouped_keys = [[k for k in keys if cases[k[0]]['group_id'] == group] for group in groups]
        rng = np.random.default_rng(seed)
        draws = rng.integers(0, len(groups), size=(bootstrap_samples, len(groups)))
        effects = {}
        for name, field in [('top1_accuracy','correct'),('unsafe_diagnosis_rate','unsafe'),('coverage','answered')]:
            sums = np.array([sum(tables['B3'][k][field]-tables['B2'][k][field] for k in group) for group in grouped_keys])
            counts = np.array([len(group) for group in grouped_keys])
            samples = sums[draws].sum(axis=1)/counts[draws].sum(axis=1)
            effects[name] = {'B3_minus_B2': float(sums.sum()/counts.sum()),
                             'cluster_bootstrap_percentile_95': np.quantile(samples,[.025,.975]).tolist()
                             if len(groups) >= 2 else None}
        transitions = Counter()
        for key in keys:
            def label(v):
                return ('correct' if v['correct'] else 'wrong') + ('_answered' if v['answered'] else '_abstained')
            transitions[label(tables['B2'][key]) + ' -> ' + label(tables['B3'][key])] += 1
        output['by_condition'][condition] = {'systems': summary, 'paired_effects': effects, 'transitions': dict(transitions)}
    output['limitations'] = [
        'Percentile cluster bootstrap is descriptive with few groups, not proof of generalization.',
        'Repeated conditions and injections are resampled together within service-fault groups.',
        'Development/pilot scores are not held-out estimates.',
        'A flag on corrupted data is not proof of semantic evidence verification; manually audit grounding.',
        'Gate-only abstention cannot change candidate Top-1 accuracy.']
    return output
