import json
import pytest
from faultline.b1 import build_summary, evidence_ids, serialize
from faultline.perturb import perturb
from faultline.telemetry import TelemetryView
from faultline.b1 import infer_b1, parse_diagnosis


def test_summary_is_deterministic_bounded_and_model_safe(case):
    view = TelemetryView(case)
    packet = build_summary(view, max_bytes=6000)
    assert packet == build_summary(view, max_bytes=6000)
    assert len(serialize(packet).encode()) <= 6000
    for forbidden in ('root_cause_service', 'source_case', 're2ob_', 'condition', 'group_id'):
        assert forbidden not in serialize(packet)
    assert {x['kind'] for x in packet['items']} == {'metric_summary', 'observation'}
    for eid in evidence_ids(packet):
        assert view.lookup_evidence(eid) is not None


def test_summary_uses_corrupted_values_and_deleted_logs(case):
    stale, _ = perturb(case, 'stale_metrics', seed=7, target_service='checkoutservice')
    packet = build_summary(TelemetryView(stale))
    cpu = next(x for x in packet['items'] if x['kind'] == 'metric_summary'
               and x['service'] == 'checkoutservice' and x['metric'] == 'cpu')
    assert cpu['post']['mean'] == 2.0
    missing, _ = perturb(case, 'missing_logs', seed=7, missing_fraction=1,
                         target_service='checkoutservice')
    packet = build_summary(TelemetryView(missing))
    assert not any(x['kind'] == 'observation' and x['record']['source'] == 'logs'
                   for x in packet['items'])


def test_long_unicode_logs_are_explicitly_truncated(case):
    case.logs.loc[case.logs.timestamp_us >= case.incident_time_us, 'message'] = '錯誤' * 100
    packet = build_summary(TelemetryView(case), max_text_chars=12, max_bytes=5000)
    logs = [x for x in packet['items'] if x['kind'] == 'observation' and x['record']['source'] == 'logs']
    assert logs and all('message' in x['truncated_fields'] for x in logs)
    assert len(serialize(packet).encode()) <= 5000
    json.loads(serialize(packet))


@pytest.mark.parametrize('kwargs', [{'max_bytes': 10}, {'records_per_source': 0}, {'max_text_chars': -1}])
def test_invalid_or_insufficient_budget(case, kwargs):
    with pytest.raises(ValueError):
        build_summary(TelemetryView(case), **kwargs)


def valid_output(packet):
    return {'top_service': 'checkoutservice', 'abstain': False,
            'evidence_ids': [sorted(evidence_ids(packet))[0]], 'explanation': 'Observed anomaly.',
            'unreliable_evidence': False}


@pytest.mark.parametrize('change', [{'top_service': 'invented'}, {'evidence_ids': ['invented']},
                                   {'abstain': 'false'}, {'evidence_ids': []}, {'explanation': ''}])
def test_reject_invalid_diagnoses(case, change):
    packet = build_summary(TelemetryView(case))
    data = {**valid_output(packet), **change}
    with pytest.raises((ValueError, TypeError)):
        parse_diagnosis(json.dumps(data), packet)


def test_single_call_and_retained_usage_on_bad_json(case):
    packet = build_summary(TelemetryView(case))

    class Fake:
        calls = 0
        def complete(self, messages, *, max_output_tokens):
            self.calls += 1
            assert len(messages) == 2 and max_output_tokens == 100
            return {'usage': {'prompt_tokens': 123, 'completion_tokens': 20},
                    'choices': [{'finish_reason': 'stop', 'message': {'content': 'not json'}}]}

    fake = Fake()
    result = infer_b1(packet, fake, max_output_tokens=100)
    assert fake.calls == 1 and result['status'] == 'error'
    assert result['raw_response'] and result['diagnosis'] is None
    assert result['usage']['input_tokens'] == 123
    assert result['usage']['estimated_cost_usd'] is None


def test_valid_and_abstaining_outputs(case):
    packet = build_summary(TelemetryView(case))
    data = {**valid_output(packet), 'abstain': True, 'evidence_ids': []}
    assert parse_diagnosis(json.dumps(data), packet).top_service == 'checkoutservice'

    class Fake:
        def complete(self, *args, **kwargs):
            return {'usage': {'prompt_tokens': 123, 'completion_tokens': 20},
                    'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]}
    assert infer_b1(packet, Fake())['status'] == 'ok'


@pytest.mark.parametrize('finish,usage', [('length', {'prompt_tokens': 10, 'completion_tokens': 20}),
                                        ('stop', {}), ('stop', {'prompt_tokens': True, 'completion_tokens': 20})])
def test_incomplete_reply_or_unknown_usage_is_not_success(case, finish, usage):
    packet = build_summary(TelemetryView(case))
    class Fake:
        def complete(self, *args, **kwargs):
            return {'usage': usage, 'choices': [{'finish_reason': finish,
                    'message': {'content': json.dumps(valid_output(packet))}}]}
    result = infer_b1(packet, Fake())
    assert result['status'] == 'error' and result['diagnosis'] is None
