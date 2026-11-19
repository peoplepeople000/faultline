import json

import pytest

from faultline.b1 import evidence_ids
from faultline.b1_runner import run_b2
from faultline.b3 import MAX_CITATIONS, SYSTEM_PROMPT
from faultline.b3_context_preview import build_context_preview, delivered_observations, preview_cached_context
from faultline.contracts import Diagnosis


class View:
    def __init__(self, *records):
        self.records = {r['evidence_id']: r for r in records}

    def lookup_evidence(self, eid):
        return self.records.get(eid)

    def describe(self):
        return dict(incident_time_us=10, window_start_us=0, window_end_us=30,
                    services=['checkout', 'payment'], condition='private runner metadata')


def trace(eid, service='checkout', time=11, **fields):
    return dict(evidence_id=eid, source='traces', service=service, timestamp_us=time,
                spanID=eid, traceID='trace1', parentSpanID=None, duration_us=200,
                operationName='request', statusCode=0) | fields


def metric(eid, service='checkout', time=11, value=20):
    return dict(evidence_id=eid, source='metrics', service=service, timestamp_us=time,
                metric='cpu', value=value)


def preview(cited, rows, *, view=None, summaries=()):
    return build_context_preview(Diagnosis('checkout', False, cited, 'Private B2 explanation'),
                                 view or View(*rows), rows, {r['evidence_id'] for r in rows},
                                 metric_summaries=summaries)


def test_linked_context_is_delivered_only_and_has_no_decision_or_private_metadata():
    original = trace('parent')
    child = trace('child', 'payment', parentSpanID='parent', root_cause_service='private label')
    unseen = trace('not_delivered', 'payment', parentSpanID='parent')
    result = preview(['parent'], [original, child], view=View(original, child, unseen))
    packet = json.loads(result['messages'][1]['content'])
    assert result['model_requests'] == 0 and result['kind'] == 'input_preview_only'
    assert not {'verdict', 'decision', 'diagnosis', 'judge_reply'} & result.keys()
    assert packet['original_b2_citation_ids'] == ['parent']
    assert packet['additional_context_ids'] == ['child']
    assert packet['cited_observations'] == [original]
    assert 'not_delivered' not in json.dumps(packet)
    assert 'root_cause_service' not in json.dumps(packet)
    assert 'condition' not in json.dumps(packet)
    assert 'Private B2 explanation' not in json.dumps(packet)
    assert result['messages'][0]['content'] == SYSTEM_PROMPT


def test_same_trace_id_without_parent_child_link_is_not_linked_context():
    result = preview(['a'], [trace('a'), trace('b', 'payment')])
    assert result['selected_context'] == []


def test_baseline_and_complementary_modality_selection_is_order_independent():
    rows = [metric('post'), metric('pre', time=9, value=2), trace('span')]
    first = preview(['post'], rows)
    second = preview(['post'], list(reversed(rows)))
    assert first == second
    assert {r['evidence_id'] for r in first['selected_context']} == {'pre', 'span'}


def test_redundant_baselines_and_empty_context_do_not_fill_slots():
    rows = [metric('post'), metric('nearest_pre', time=9, value=2), metric('older_pre', time=8, value=1),
            metric('null_pre', time=9, value=None), trace('near_span'), trace('later_span', time=12),
            dict(evidence_id='empty_log', source='logs', service='checkout', timestamp_us=11, message='')]
    result = preview(['post'], rows)
    assert {r['evidence_id'] for r in result['selected_context']} == {'nearest_pre', 'near_span'}


def test_clipped_text_is_not_restored_from_the_canonical_view():
    full = dict(evidence_id='log', source='logs', service='checkout', timestamp_us=11,
                message='B2 saw this prefix. Undelivered suffix.')
    delivered = full | {'message': 'B2 saw this prefix.'}
    result = preview(['log'], [delivered], view=View(full))
    packet = json.loads(result['messages'][1]['content'])
    assert packet['cited_observations'][0]['message'] == delivered['message']
    assert packet['cited_observations'][0]['truncated_fields'] == ['message']
    assert 'Undelivered suffix' not in json.dumps(packet)


def test_same_id_with_clean_value_cannot_replace_a_stale_view_value():
    with pytest.raises(ValueError, match='differs from bound view'):
        preview(['m'], [metric('m', value=20)], view=View(metric('m', value=2)))


def test_context_never_evicts_original_citations_or_exceeds_record_cap():
    originals = [trace(str(i)) for i in range(MAX_CITATIONS)]
    extra = trace('extra', 'payment', parentSpanID='0')
    result = preview([r['evidence_id'] for r in originals], originals + [extra])
    assert result['original_citation_ids'] == [r['evidence_id'] for r in originals]
    assert result['selected_context'] == []
    assert len(json.loads(result['messages'][1]['content'])['cited_observations']) == MAX_CITATIONS


def test_byte_budget_is_checked_in_utf8_without_dropping_originals():
    rows = [dict(evidence_id=str(i), source='logs', service='checkout', timestamp_us=11,
                 message='💡' * 500) for i in range(MAX_CITATIONS)]
    result = preview([r['evidence_id'] for r in rows], rows)
    assert not result['ready_within_input_budget']
    assert len(json.loads(result['messages'][1]['content'])['cited_observations']) == MAX_CITATIONS
    assert result['selected_context'] == []


def test_observations_are_taken_from_packet_and_tools_not_assistant_explanations():
    artifact = {'packet': {'record': metric('p')}, 'messages': [
        {'role': 'assistant', 'content': json.dumps(trace('invented'))},
        {'role': 'tool', 'content': json.dumps({'records': [trace('delivered')]})}]}
    assert [r['evidence_id'] for r in delivered_observations(artifact)] == ['p', 'delivered']


def test_preview_preflight_binds_all_three_condition_views(prepared, tmp_path):
    class B2Fixture:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[1]['content'])
            candidates = list(delivered_observations({'packet': packet, 'messages': []}))
            record = next(r for r in candidates if r['evidence_id'] in evidence_ids(packet)
                          and r.get('service') == 'checkoutservice' and r.get('metric') == 'cpu'
                          and r['timestamp_us'] >= packet['incident']['incident_time_us'])
            diagnosis = Diagnosis('checkoutservice', False, [record['evidence_id']], 'Scripted unit fixture')
            return {'usage': {'prompt_tokens': 10, 'completion_tokens': 10}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(diagnosis.to_dict())}}]}

    out = tmp_path / 'b2'
    summary = run_b2(**prepared, output=out, execute=True, client=B2Fixture(), model='fixture')
    assert summary['failures'] == 0
    values = {}
    for line in (out / 'results.jsonl').read_text().splitlines():
        row = json.loads(line)
        result = preview_cached_context(run_dir=out, run_id=row['run_id'],
                                         prepared=prepared['prepared'], manifest=prepared['manifest'])
        packet = json.loads(result['messages'][1]['content'])
        values[row['condition']] = packet['cited_observations'][0]['value']
        assert result['model_requests'] == 0 and result['ready_within_input_budget']
        artifact = json.loads((out / (row['run_id'] + '.json')).read_text())
        assert set(packet['additional_context_ids']) <= set(artifact['visible_evidence_ids'])
        assert packet['additional_context_ids'] == [r['evidence_id'] for r in packet['additional_observations']]
    assert values == {'clean': 30.0, 'missing_logs': 30.0, 'stale_metrics': 2.0}
