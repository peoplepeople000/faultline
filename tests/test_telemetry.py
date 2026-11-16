import json
import pytest
from faultline.telemetry import TelemetryView
from faultline.perturb import perturb


def test_queries_and_lookup_are_current_view_only(case):
    clean = TelemetryView(case)
    all_logs = clean.query('logs')['records']
    assert len(all_logs) == 6
    assert clean.lookup_evidence(all_logs[-1]['evidence_id']) == all_logs[-1]
    altered, _ = perturb(case, 'missing_logs', missing_fraction=1)
    missing = TelemetryView(altered)
    assert missing.lookup_evidence(all_logs[-1]['evidence_id']) is None
    assert missing.lookup_evidence(all_logs[0]['evidence_id']) == all_logs[0]
    assert clean.lookup_evidence('invented') is None


def test_metric_citations_resolve_to_changed_values(case):
    clean = TelemetryView(case)
    record = clean.query('metrics', service='checkoutservice', metric='cpu', start_us=case.incident_time_us)['records'][0]
    assert record['value'] == 20
    altered, _ = perturb(case, 'stale_metrics', target_service='checkoutservice')
    stale = TelemetryView(altered)
    assert stale.lookup_evidence(record['evidence_id'])['value'] == 2
    summaries = stale.summarize_metrics('checkoutservice')
    cpu = next(s for s in summaries if s['metric'] == 'cpu')
    assert cpu['post']['mean'] == 2
    assert stale.lookup_evidence(cpu['post']['max_evidence']['evidence_id']) == cpu['post']['max_evidence']


def test_pagination_filters_and_no_private_metadata(case):
    view = TelemetryView(case)
    first = view.query('logs', service='frontendservice', text='timeout', limit=1)
    second = view.query('logs', text='timeout', limit=1, offset=first['next_offset'])
    assert first['total_matching'] == 2 and second['next_offset'] is None
    assert first['records'][0]['evidence_id'] != second['records'][0]['evidence_id']
    content = json.dumps([view.describe(),view.query('logs'),view.query('metrics'),view.query('traces')], allow_nan=False)
    for secret in ['source_case', 'root_cause_service', 'condition', 'split', 'target_policy', 're2ob_', '_row']:
        assert secret not in content
    assert view.query('traces', trace_id='0001')['total_matching'] == 2
    assert view.query('logs', text='.*')['total_matching'] == 0
    with pytest.raises(ValueError):
        view.query('logs', limit=101)
    with pytest.raises(ValueError):
        view.query('logs', start_us=2, end_us=1)


def test_saved_view_roundtrip(case, tmp_path):
    case.save(tmp_path/'clean')
    stale, _ = perturb(case, 'stale_metrics', target_service='checkoutservice')
    (tmp_path/'stale_metrics').mkdir()
    stale.metrics.to_parquet(tmp_path/'stale_metrics'/'metrics.parquet', index=False)
    view = TelemetryView.open(tmp_path,'stale_metrics')
    assert view.query('metrics', service='checkoutservice', metric='cpu')['records'][-1]['value'] == 2
