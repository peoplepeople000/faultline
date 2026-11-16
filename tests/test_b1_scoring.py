import copy
import json
import pytest
from faultline.common import digest
from faultline.evaluation import score_b1_results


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
