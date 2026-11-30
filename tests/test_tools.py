import pytest
from faultline.tools import TelemetryTools, collect_evidence_ids
from faultline.telemetry import TelemetryView
from faultline.perturb import perturb
from faultline.b1 import serialize


def test_tools_use_current_values_and_lookup_does_not_restore_deleted_logs(case):
    stale, _ = perturb(case, 'stale_metrics', target_service='checkoutservice')
    tools = TelemetryTools(TelemetryView(stale))
    result = tools.call('summarize_metrics', {'service': 'checkoutservice'})
    cpu = next(r for r in result['records'] if r['metric'] == 'cpu')
    assert cpu['post']['mean'] == 2
    original = TelemetryView(case).query('logs', start_us=case.incident_time_us, limit=1)['records'][0]
    missing, _ = perturb(case, 'missing_logs', missing_fraction=1)
    tools = TelemetryTools(TelemetryView(missing))
    assert tools.call('lookup_evidence', {'evidence_id': original['evidence_id']})['records'] == []


@pytest.mark.parametrize('name,args', [
    ('read_file', {'path': '/private/file'}),
    ('query_telemetry', {'source': 'logs', 'service': 'frontend', 'condition': 'clean'}),
    ('query_telemetry', {'source': 'logs', 'service': 'frontend', 'limit': True}),
    ('query_telemetry', {'source': 'logs', 'service': 'frontend', 'start_us': 0}),
    ('query_telemetry', {'source': 'logs', 'service': 'frontend', 'limit': 51}),
])
def test_disallowed_tools_and_arguments_consume_budget(case, name, args):
    tools = TelemetryTools(TelemetryView(case), max_calls=1)
    assert 'error' in tools.call(name, args)
    assert tools.call('summarize_metrics', {'service': 'frontend'})['error'] == 'tool_budget_exhausted'
    assert tools.calls == 1


def test_byte_bound_clipping_and_delivered_citations(case):
    case.logs['message'] = '錯誤' * 1000
    tools = TelemetryTools(TelemetryView(case), max_result_bytes=2200)
    result = tools.call('query_telemetry', {'source': 'logs', 'service': 'frontend'})
    assert len(serialize(result).encode()) <= 2200
    assert result['omitted_due_to_budget'] > 0 and result['truncated_string_fields']
    assert tools.seen_ids == collect_evidence_ids(result)
    assert result['next_offset'] == len(result['records'])


def test_tool_errors_do_not_expose_private_paths(case, monkeypatch):
    view = TelemetryView(case)
    def broken(**kwargs):
        raise RuntimeError('/private/answers/source_case')
    monkeypatch.setattr(view, 'query', broken)
    result = TelemetryTools(view).call('query_telemetry', {'source': 'logs', 'service': 'frontend'})
    assert result == {'error': 'tool_execution_failed'}


def test_metric_summary_also_obeys_record_cap(case):
    for i in range(60):
        case.metrics[f'checkoutservice_extra{i}'] = 1.
    tools = TelemetryTools(TelemetryView(case), max_result_bytes=1000000)
    result = tools.call('summarize_metrics', {'service': 'checkoutservice'})
    assert len(result['records']) == 50 and result['omitted_due_to_record_limit'] > 0
