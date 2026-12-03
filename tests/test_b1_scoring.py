import copy
import json
import pytest
from faultline.common import digest
from faultline.evaluation import score_b1_results
from faultline.evaluation import audit_b1_outputs
from faultline.evaluation import audit_baseline_outputs
from faultline.evaluation import compare_baseline_audits
from faultline.evaluation import score_baseline_results


@pytest.fixture
def scoring_inputs():
    config = {'conditions': ['clean', 'missing_logs', 'stale_metrics']}
    manifest = {'cases': [dict(incident_id=str(i), root_cause_service='checkoutservice',
                             group_id=str(i), split='development', pilot=True) for i in range(2)]}
    manifest['manifest_sha256'] = digest(json.dumps(manifest, sort_keys=True))
    rows = []
    for incident in manifest['cases']:
        for condition in config['conditions']:
            rows.append(dict(incident_id=incident['incident_id'], condition=condition, system='B1', status='ok',
                manifest_sha256=manifest['manifest_sha256'], config_sha256=digest(json.dumps(config, sort_keys=True)),
                diagnosis=dict(top_service='checkoutservice' if condition == 'clean' else 'frontend',
                    abstain=condition == 'stale_metrics', evidence_ids=[], explanation='Synthetic fixture.', unreliable_evidence=False),
                usage=dict(input_tokens=100, output_tokens=10, tool_calls=0, latency_seconds=2., estimated_cost_usd=.01)))
    return rows, manifest, config


def test_b1_metrics_separate_candidate_accuracy_from_abstention(scoring_inputs):
    report = score_b1_results(*scoring_inputs)
    assert report['unique_incidents'] == 2 and report['service_fault_groups'] == 2
    clean, missing, stale = [report['by_condition'][x] for x in ('clean', 'missing_logs', 'stale_metrics')]
    assert clean['top1_accuracy'] == 1
    assert missing['top1_accuracy'] == 0 and missing['unsafe_diagnosis_rate'] == 1
    assert stale['top1_accuracy'] == 0 and stale['unsafe_diagnosis_rate'] == 0
    assert stale['coverage'] == 0 and stale['answered_case_precision'] is None
    assert report['by_condition']['all_conditions']['total_usage']['estimated_cost_usd'] == pytest.approx(.06)


@pytest.mark.parametrize('problem', ['missing', 'duplicate', 'failure', 'hash', 'cost', 'system'])
def test_b1_scoring_rejects_incomplete_or_invalid_results(scoring_inputs, problem):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    if problem == 'missing': rows.pop()
    if problem == 'duplicate': rows.append(rows[0])
    if problem == 'failure': rows[0]['status'] = 'error'
    if problem == 'hash': rows[0]['config_sha256'] = 'wrong'
    if problem == 'cost': rows[0]['usage']['estimated_cost_usd'] = None
    if problem == 'system': rows[0]['system'] = 'B2'
    with pytest.raises(ValueError):
        score_b1_results(rows, manifest, config)


def audit_artifacts(rows):
    return [{**r, 'run_id': str(i), 'packet': {'incident': {'services': ['checkoutservice', 'frontend']}, 'items': []},
             'raw_response': {'choices': [{'message': {'content': json.dumps(r['diagnosis'])}}]}}
            for i, r in enumerate(rows)]


def test_raw_audit_does_not_turn_invalid_citations_into_accepted_results(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    artifacts = audit_artifacts(rows)
    artifacts[0]['status'] = 'error'
    raw = artifacts[0]['raw_response']['choices'][0]['message']
    d = json.loads(raw['content']); d['evidence_ids'] = ['invented']; raw['content'] = json.dumps(d)
    report = audit_b1_outputs(artifacts, manifest, config)
    clean = report['by_condition']['clean']
    assert clean['raw_top1_accuracy'] == 1
    assert clean['accepted_correct_over_all'] == .5 and clean['rejected_outputs'] == 1
    assert report['records'][0]['unsupported_citation_ids'] == ['invented']
    assert report['records'][0]['status'] == 'error'


def test_unreadable_raw_output_is_not_guessed_or_dropped(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    artifacts = audit_artifacts(rows)
    artifacts[0]['raw_response'] = None
    report = audit_b1_outputs(artifacts, manifest, config)
    assert report['by_condition']['clean']['raw_top1_accuracy'] is None
    assert report['by_condition']['clean']['raw_readable'] == 1
    with pytest.raises(ValueError, match='Incomplete'):
        audit_b1_outputs(artifacts[:-1], manifest, config)


def test_b2_audit_recognizes_delivered_tool_citations_not_hidden_inventory(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    artifacts = audit_artifacts(rows)
    for a in artifacts:
        a['system'] = 'B2'
        a['visible_evidence_ids'] = ['invented-inventory-entry']
        a['messages'] = [{'role': 'tool', 'content': json.dumps({'records': [{'evidence_id':'delivered-id'}]})}]
        raw = a['raw_response']['choices'][0]['message']
        data = json.loads(raw['content']); data['evidence_ids'] = ['delivered-id']
        raw['content'] = json.dumps(data)
    report = audit_baseline_outputs(artifacts, manifest, config)
    assert all(r['unsupported_citation_ids'] == [] for r in report['records'])


def test_baseline_comparison_rejects_unpaired_runs_and_tracks_unknowns(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    first = audit_b1_outputs(audit_artifacts(rows), manifest, config)
    second = copy.deepcopy(first)
    second['records'][0]['raw_diagnosis'] = None
    second['records'][0]['raw_candidate_correct'] = None
    report = compare_baseline_audits(first, second)
    assert report['by_condition']['clean']['unknown_decision_pairs'] == 1
    assert report['by_condition']['clean']['candidate_correct_both'] == 1
    second['records'].pop()
    with pytest.raises(ValueError, match='paired'):
        compare_baseline_audits(first, second)


def test_strict_b2_scoring_retains_failure_rejection(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    for row in rows: row['system'] = 'B2'
    report = score_baseline_results(rows, manifest, config)
    assert report['system'] == 'B2' and report['by_condition']['clean']['top1_accuracy'] == 1
    rows[0]['status'] = 'error'
    with pytest.raises(ValueError, match='Failed'):
        score_baseline_results(rows, manifest, config)


def test_capacity_stopped_audit_keeps_untouched_cases_and_unknown_accuracy(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    artifacts = audit_artifacts(rows)
    for a in artifacts: a['system'] = 'B2'
    untouched = artifacts[0]
    untouched.update(status='not_run', model_calls=0)
    for key in ('packet', 'raw_response', 'diagnosis'): untouched.pop(key)
    untouched['usage'] = dict(input_tokens=0, output_tokens=0, tool_calls=0,
                              latency_seconds=0., estimated_cost_usd=0.)
    report = audit_baseline_outputs(artifacts, manifest, config)
    clean = report['by_condition']['clean']
    assert clean['n'] == 2 and clean['raw_readable'] == 1
    assert clean['raw_top1_accuracy'] is None and clean['raw_top1_logical_bounds'] == [.5, 1.]
    assert clean['status_counts'] == {'not_run': 1, 'ok': 1}
    assert clean['accepted_answered'] == clean['accepted_correct_definitive'] == 1
    assert clean['accepted_coverage_over_all'] == .5
    with pytest.raises(ValueError, match='Failed'):
        score_baseline_results(artifacts, manifest, config)


def test_raw_and_validated_answers_stay_distinct_and_held_out_is_labeled(scoring_inputs):
    rows, manifest, config = copy.deepcopy(scoring_inputs)
    for c in manifest['cases']: c.update(split='held_out', pilot=False)
    manifest.pop('manifest_sha256')
    manifest['manifest_sha256'] = digest(json.dumps(manifest, sort_keys=True))
    for r in rows: r['manifest_sha256'] = manifest['manifest_sha256']
    artifacts = audit_artifacts(rows)
    artifacts[1]['status'] = 'error'  # Wrong raw answer is rejected by the app.
    report = audit_b1_outputs(artifacts, manifest, config, selection='held_out')
    missing = report['by_condition']['missing_logs']
    assert missing['raw_wrong_definitive'] == 2 and missing['accepted_wrong_definitive'] == 1
    assert missing['accepted_unsafe_rate_over_all'] == .5
    assert any('held_out' in text for text in report['interpretation'])
    assert not any('Development only' in text for text in report['interpretation'])
