"""Offline analysis of the immutable v2 handoff. No model calls or input edits."""
import argparse
from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np

from faultline import b3_source as policy
from faultline.b3_source_audit import audit_preview


ARMS = ('metrics_only', 'full_source')
CONDITIONS = ('clean', 'missing_logs', 'stale_metrics')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def index_rows(rows):
    indexed = {}
    for row in rows:
        key = (row['incident_id'], row['condition'])
        if key in indexed:
            raise ValueError(f'Duplicate observation {key}')
        indexed[key] = row
    return indexed


def rows_at(path):
    return index_rows(read(p) for p in sorted(Path(path).glob('r_*.json')))


def measures(rows, cases):
    out = Counter(n=len(rows))
    modes = Counter()
    for row in rows:
        original = row['b2_diagnosis']
        correct = original['top_service'] == cases[row['incident_id']]['root_cause_service']
        out['candidate_correct'] += correct
        out['b2_correct_answered'] += correct and not original['abstain']
        out['b2_wrong_answered'] += not correct and not original['abstain']
        if row['status'] != 'ok':
            out['invalid'] += 1
            out['unknown_correct_candidate'] += correct and not original['abstain']
            out['unknown_wrong_candidate'] += not correct and not original['abstain']
            continue
        out['valid'] += 1
        accept = row['decision'] == 'accept'
        if accept and original['abstain']:
            raise ValueError('Verifier upgraded an original abstention')
        out['answered'] += accept
        out['correct_answers'] += accept and correct
        out['wrong_answers'] += accept and not correct
        out['wrong_blocked'] += not accept and not correct and not original['abstain']
        out['correct_withheld'] += not accept and correct and not original['abstain']
        out['retained_b2_abstentions'] += original['abstain']
        if accept:
            modes[row['support_mode']] += 1
    for name in ('invalid', 'unknown_correct_candidate', 'unknown_wrong_candidate'):
        out[name] += 0
    result = dict(out)
    result['answer_precision'] = out['correct_answers'] / out['answered'] if out['answered'] else None
    result['coverage'] = out['answered'] / out['n']
    result['support_modes_of_accepts'] = dict(modes)
    return result


def missing_decision_bounds(rows, cases):
    """Enumerate missing verdicts, never silently turn errors into abstentions."""
    missing = [i for i, row in enumerate(rows) if row['status'] != 'ok']
    possible = []
    for decisions in itertools.product(('accept', 'abstain'), repeat=len(missing)):
        sample = list(rows)
        for i, decision in zip(missing, decisions):
            if sample[i]['b2_diagnosis']['abstain'] and decision == 'accept':
                break
            sample[i] = sample[i] | {'status': 'ok', 'decision': decision, 'support_mode': 'unknown'}
        else:
            possible.append(measures(sample, cases))
    fields = ('answered', 'correct_answers', 'wrong_answers', 'wrong_blocked',
              'correct_withheld', 'coverage', 'answer_precision')
    return {key: [min(r[key] for r in possible if r[key] is not None),
                  max(r[key] for r in possible if r[key] is not None)]
            if any(r[key] is not None for r in possible) else None for key in fields}


def paired_bootstrap(arms, cases, draws=10000, seed=20261202):
    keys = sorted(arms['metrics_only'])
    if set(keys) != set(arms['full_source']):
        raise ValueError('Unpaired cohort')
    groups = sorted({cases[k[0]]['group_id'] for k in keys})
    totals = np.zeros((len(groups), 2, 4))
    for key in keys:
        for a, arm in enumerate(ARMS):
            row = arms[arm][key]
            if row['status'] != 'ok':
                raise ValueError('Bootstrap requires valid paired decisions')
            accept = row['decision'] == 'accept'
            correct = row['b2_diagnosis']['top_service'] == cases[key[0]]['root_cause_service']
            totals[groups.index(cases[key[0]]['group_id']), a] += [1, accept, accept and correct, accept and not correct]
    rng = np.random.default_rng(seed)
    sampled = totals[rng.integers(len(groups), size=(draws, len(groups)))].sum(axis=1)

    def metrics(x):
        n, answered, correct, wrong = np.moveaxis(x, -1, 0)
        precision = np.divide(correct, answered, out=np.full_like(correct, np.nan), where=answered != 0)
        return np.stack((answered/n, correct/n, wrong/n, precision), axis=-1)

    deltas = metrics(sampled)[:, 1] - metrics(sampled)[:, 0]
    observed = metrics(totals.sum(axis=0))
    return {'groups': len(groups), 'observations': len(keys), 'draws': draws, 'seed': seed,
            'direction': 'full_source minus metrics_only',
            'unit': 'service-fault group with all repetitions and conditions retained',
            'differences': {name: {'estimate': float(observed[1, i]-observed[0, i]),
                                  'percentile_95': np.nanpercentile(deltas[:, i], [2.5, 97.5]).tolist()
                                  if np.isfinite(deltas[:, i]).any() else None,
                                  'undefined_replicates': int(np.isnan(deltas[:, i]).sum())}
                            for i, name in enumerate(('coverage', 'correct_answer_rate', 'wrong_answer_rate', 'answer_precision'))}}


def verify_assessment(row, preview, cache):
    common, onset = audit_preview(preview)
    assert row['b2_diagnosis'] == cache['diagnosis']
    assert row['b2_source_artifact_sha256'] == cache['source_artifact_sha256']
    assert row['common_metric_packet_sha256'] == preview['common_metric_packet_sha256']
    assert row['judge_messages'] == preview['messages']
    assert row['judge_response_format'] == preview['response_format']
    choice = row['judge_reply']['choices'][0]
    if row['status'] == 'error':
        assert choice['finish_reason'] == 'length'
        assert row['judge_reply']['usage']['completion_tokens'] == 800
        return common
    assert row['status'] == 'ok' and choice['finish_reason'] == 'stop'
    review = policy.parse_assessment(choice['message']['content'], preview['record_catalog'],
                                     preview['positive_support_eligible_ids'])
    assert review == row['review']
    assert row['raw_review'] == json.loads(choice['message']['content'])
    normalized = {k: {'raw_count': len(row['raw_review'][k]), 'unique_count': len(review[k])}
                  for k in ('supporting_ids', 'checked_ids', 'counter_ids', 'alternative_ids')
                  if row['raw_review'][k] != review[k]}
    assert normalized == row['citation_normalization']
    verdict, checks = policy.gate_assessment(review, preview['record_catalog'], preview['summary_catalog'],
                                           cache['diagnosis']['top_service'], onset)
    accept = verdict == 'supported' and not cache['diagnosis']['abstain']
    assert row['verdict'] == verdict and row['semantic_gate_checks'] == checks
    assert row['decision'] == ('accept' if accept else 'abstain')
    assert row['diagnosis']['top_service'] == cache['diagnosis']['top_service']
    assert row['diagnosis']['abstain'] == (not accept)
    ids = list(dict.fromkeys(review['supporting_ids'] + review['checked_ids'])) if accept else cache['diagnosis']['evidence_ids']
    assert row['diagnosis']['evidence_ids'] == ids
    for provider, field in (('prompt_tokens', 'input_tokens'), ('completion_tokens', 'output_tokens')):
        assert row['incremental_usage'][field] == row['judge_reply']['usage'][provider]
    return common


def analyze(bundle):
    bundle = Path(bundle)
    transfer = read(bundle/'EXPERIMENT_TRANSFER_MANIFEST.json')
    for entry in transfer['files']:
        path = bundle/entry['path']
        assert path.stat().st_size == entry['bytes'] and sha(path) == entry['sha256']
    cases = {c['incident_id']: c for c in read(bundle/'manifests/cases.json')['cases']}
    expected = {(c['incident_id'], cond) for c in cases.values() if c['split'] == 'held_out' for cond in CONDITIONS}
    outputs = bundle/'outputs'
    primary_root = outputs/'b3-source-held-out-v3'
    recovery_root = outputs/'b3-source-completion-recovery-v1'
    frozen = read(primary_root/'inputs/config.json')
    for filename, digest in frozen['implementation_sha256'].items():
        assert sha(Path(__file__).resolve().parents[1]/'src/faultline'/filename) == digest
    primary = {arm: rows_at(primary_root/arm) for arm in ARMS}
    secondary = {arm: rows_at(recovery_root/'secondary'/arm) for arm in ARMS}
    recovery_plan = read(recovery_root/'plan.json')
    selected = {(r['incident_id'], r['condition']) for r in recovery_plan['selected_pairs']}
    errors = {k for arm in ARMS for k, row in primary[arm].items() if row['status'] != 'ok'}
    assert selected == errors and len(selected) == 2
    for path, digest in recovery_plan['source_tree_sha256'].items():
        assert sha(primary_root/path) == digest
    attempts = {(a['source_setting'], a['incident_id'], a['condition']): a for a in recovery_plan['attempts']}
    common = {}
    for arm in ARMS:
        assert set(primary[arm]) == set(secondary[arm]) == expected
        for key, row in primary[arm].items():
            rid = row['run_id']
            path = primary_root/arm/(rid+'.json')
            seals = list((primary_root/arm/'completed'/rid).glob('*.json'))
            assert len(seals) == 1 and seals[0].stem == sha(path) == sha(seals[0])
            cache_path = outputs/'b2-luna-held-out-v1/b2_cache'/(row['b2_run_id']+'.json')
            cache = read(cache_path)
            source = outputs/'b2-luna-held-out-v1'/(row['b2_run_id']+'.json')
            assert sha(source) == cache['source_artifact_sha256']
            preview_path = primary_root/'inputs/inputs'/arm/(row['b2_run_id']+'.json')
            bound = next(r for r in frozen['runs'] if r['b2_run_id'] == row['b2_run_id'])
            assert sha(cache_path) == bound['b2_cache_sha256']
            assert sha(preview_path) == bound['preview_sha256'][arm]
            preview = read(preview_path)
            common[(arm, key)] = verify_assessment(row, preview, cache)
            s = secondary[arm][key]
            assert s['original_primary_artifact_sha256'] == sha(path)
            if key in selected:
                attempt = attempts[(arm, *key)]
                source_path = recovery_root/'attempts'/attempt['file_name']
                raw = read(source_path)
                assert s['origin_stage'] == 'paired_recovery'
                verify_assessment(raw, preview, cache)
                seals = list((recovery_root/'completed'/attempt['file_name']).glob('*.json'))
                assert len(seals) == 1 and seals[0].stem == sha(source_path) == sha(seals[0])
                for field, value in raw['incremental_usage'].items():
                    total = value + row['incremental_usage'][field]
                    assert np.isclose(s['recovery_workflow_incremental_usage'][field], total)
                    assert np.isclose(s['usage'][field], total + cache['usage'][field])
            else:
                source_path, raw = path, row
                assert s['origin_stage'] == 'primary'
            assert sha(source_path) == s['selected_source_artifact_sha256']
            assert s['selected_source_artifact'].endswith(str(source_path.relative_to(bundle)))
            for field in ('review', 'raw_review', 'judge_reply', 'decision', 'verdict', 'diagnosis', 'incremental_usage'):
                assert s[field] == raw[field]
        projection = [json.loads(line) for line in (recovery_root/'secondary'/arm/'paired/results.jsonl').read_text().splitlines()]
        assert len(projection) == 360
        for system in ('B2', 'B3'):
            indexed = index_rows(r for r in projection if r['system'] == system)
            assert set(indexed) == expected
            for key, row in indexed.items():
                source = secondary[arm][key]
                assert row['status'] == 'ok'
                assert row['diagnosis'] == source['b2_diagnosis' if system == 'B2' else 'diagnosis']
    assert all(common[('metrics_only', k)] == common[('full_source', k)] for k in expected)
    result = {'integrity': {'payload_files_verified': len(transfer['files']),
                           'primary_judgments_replayed': sum(len(rows) for rows in primary.values()),
                           'recovery_judgments_replayed': len(attempts), 'pairs': len(expected),
                           'incidents': len({k[0] for k in expected}),
                           'groups': len({cases[k[0]]['group_id'] for k in expected}),
                           'scope': 'Saved judge-visible packets and responses, not a replay of full prepared telemetry'},
              'primary': {}, 'secondary': {}, 'primary_missing_decision_bounds': {}, 'transitions': [],
              'baseline': read(outputs/'held-out-baseline-comparison-v1/comparison.json')['baseline_metrics']}
    for system in ('B1', 'B2'):
        audit = read(outputs/f'held-out-baseline-comparison-v1/{system.lower()}_audit.json')
        assert set(index_rows(audit['records'])) == expected
        for condition, saved in result['baseline'][system].items():
            records = [r for r in audit['records'] if condition == 'all_conditions' or r['condition'] == condition]
            raw_answered = [r for r in records if not r['raw_diagnosis']['abstain']]
            validated = [r for r in raw_answered if r['status'] == 'ok']
            correct = lambda r: r['raw_diagnosis']['top_service'] == cases[r['incident_id']]['root_cause_service']
            assert saved['raw_correct'] == sum(correct(r) for r in records)
            assert saved['raw_answered'] == len(raw_answered)
            assert saved['raw_wrong_definitive'] == sum(not correct(r) for r in raw_answered)
            assert saved['accepted_answered'] == len(validated)
            assert saved['accepted_correct_definitive'] == sum(correct(r) for r in validated)
            assert saved['accepted_wrong_definitive'] == sum(not correct(r) for r in validated)
            assert saved['rejected_outputs'] == sum(r['status'] != 'ok' for r in records)
    for stage, arms in (('primary', primary), ('secondary', secondary)):
        for arm in ARMS:
            rows = list(arms[arm].values())
            result[stage][arm] = {cond: measures([r for r in rows if cond == 'all' or r['condition'] == cond], cases)
                                  for cond in ('all', *CONDITIONS)}
            if stage == 'primary':
                result['primary_missing_decision_bounds'][arm] = missing_decision_bounds(rows, cases)
    for key in sorted(expected):
        m, f = (secondary[a][key] for a in ARMS)
        if m['decision'] != f['decision']:
            result['transitions'].append({'incident_id': key[0], 'condition': key[1],
                'candidate': m['b2_diagnosis']['top_service'], 'root': cases[key[0]]['root_cause_service'],
                'metrics_only': m['decision'], 'full_source': f['decision'], 'origin': f['origin_stage']})
    result['secondary_cluster_bootstrap'] = paired_bootstrap(secondary, cases)
    complete = expected-errors
    complete_arms = {a: {k: primary[a][k] for k in complete} for a in ARMS}
    result['primary_exploratory_complete_pairs'] = {
        'label': 'Exploratory 178 complete pairs, not a complete primary study',
        'arms': {a: measures(list(complete_arms[a].values()), cases) for a in ARMS},
        'bootstrap': paired_bootstrap(complete_arms, cases)}
    result['primary_failures'] = [{k: r.get(k) for k in ('incident_id', 'condition', 'source_setting', 'run_id', 'error_type', 'failure_stage')}
                                  for a in ARMS for r in primary[a].values() if r['status'] != 'ok']
    result['usage'] = {}
    for arm in ARMS:
        result['usage'][arm] = {}
        for label, rows in (('primary', list(primary[arm].values())),
                            ('recovery_extra', [read(recovery_root/'attempts'/a['file_name'])
                                                for a in recovery_plan['attempts'] if a['source_setting'] == arm])):
            result['usage'][arm][label] = {field: sum(r['incremental_usage'][field] for r in rows)
                for field in ('input_tokens', 'output_tokens', 'estimated_cost_usd', 'latency_seconds')}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.bundle)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps({k: result[k] for k in ('integrity', 'secondary_cluster_bootstrap', 'usage')}, indent=2))


if __name__ == '__main__':
    main()
