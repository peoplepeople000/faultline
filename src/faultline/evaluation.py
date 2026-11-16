"""Strict paired scoring for future agent outputs; never creates diagnoses."""
from collections import Counter
import math
import numpy as np
from .contracts import Diagnosis
from .experiment import select_cases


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
