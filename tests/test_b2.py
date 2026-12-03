import json
from faultline.b1 import build_summary, evidence_ids
from faultline.b2 import infer_b2, initial_messages, request_bytes, diagnosis_format
from faultline.telemetry import TelemetryView


def reply(content=None, calls=None, usage=True):
    value = {'choices': [{'finish_reason': 'tool_calls' if calls else 'stop',
                         'message': {'content': content, 'tool_calls': calls}}]}
    if usage: value['usage'] = {'prompt_tokens': 100, 'completion_tokens': 20}
    return value


def query(cid='q1', arguments=None):
    return {'id': cid, 'type': 'function', 'function': {'name': 'query_telemetry',
            'arguments': json.dumps(arguments or {'source': 'logs', 'service': 'frontend'})}}


def diagnosis(eid):
    return json.dumps({'top_service': 'checkoutservice', 'abstain': False,
                       'evidence_ids': [eid], 'explanation': 'Synthetic fixture.', 'unreliable_evidence': False})


def test_tool_roundtrip_citations_and_cumulative_usage(case):
    view = TelemetryView(case)
    packet = build_summary(view)
    class Fake:
        n = 0
        def complete(self, messages, **kwargs):
            self.n += 1
            if self.n == 1: return reply(calls=[query()])
            assert messages[-1]['role'] == 'tool' and messages[-1]['tool_call_id'] == 'q1'
            eid = json.loads(messages[-1]['content'])['records'][0]['evidence_id']
            return reply(diagnosis(eid))
    result = infer_b2(packet, view, Fake())
    assert result['status'] == 'ok' and result['model_calls'] == 2
    assert result['usage']['input_tokens'] == 200 and result['usage']['tool_calls'] == 1
    assert result['tool_trajectory'][0]['dispatched']


def test_budget_forces_final_and_cannot_be_exceeded(case):
    view = TelemetryView(case); packet = build_summary(view)
    eid = sorted(evidence_ids(packet))[0]
    class Fake:
        n = 0
        def complete(self, messages, **kwargs):
            self.n += 1
            if self.n == 1:
                return reply(calls=[query('a'), query('b')])
            assert kwargs['tool_choice'] == 'none'
            return reply(diagnosis(eid))
    result = infer_b2(packet, view, Fake(), max_tool_calls=1)
    assert result['status'] == 'ok' and result['usage']['tool_calls'] == 1
    assert result['tool_requests'] == 2
    assert result['tool_trajectory'][-1]['result']['error'] == 'tool_budget_exhausted'


def test_unknown_citation_and_missing_usage_remain_failures(case):
    view = TelemetryView(case); packet = build_summary(view)
    class Fake:
        def complete(self, *args, **kwargs): return reply(diagnosis('not-delivered'))
    result = infer_b2(packet, view, Fake())
    assert result['status'] == 'error' and result['diagnosis'] is None
    class NoUsage:
        def complete(self, *args, **kwargs): return reply('{}', usage=False)
    result = infer_b2(packet, view, NoUsage())
    assert result['usage']['input_tokens'] is None


def test_context_budget_stops_before_network_call(case):
    view = TelemetryView(case); packet = build_summary(view)
    class Forbidden:
        def complete(self, *args, **kwargs): raise AssertionError('Must not call')
    result = infer_b2(packet, view, Forbidden(), max_context_bytes=1)
    assert result['status'] == 'error' and result['model_calls'] == 0


def test_transport_failure_preserves_prior_usage_without_claiming_total(case):
    view = TelemetryView(case); packet = build_summary(view)
    class Fake:
        n = 0
        def complete(self, *args, **kwargs):
            self.n += 1
            if self.n == 1: return reply(calls=[query()])
            raise TimeoutError('secret/path')
    result = infer_b2(packet, view, Fake())
    assert result['status'] == 'error' and result['usage']['input_tokens'] is None
    assert result['known_token_usage']['input_tokens'] == 100
    assert 'secret/path' not in json.dumps(result)


def test_context_suppressed_result_does_not_grant_unseen_citations(case):
    view = TelemetryView(case); packet = build_summary(view)
    hidden = view.query('logs', service='frontend', limit=1)['records'][0]['evidence_id']
    assert hidden not in evidence_ids(packet)
    class Fake:
        n = 0
        def complete(self, messages, **kwargs):
            self.n += 1
            if self.n == 1:
                return reply(calls=[query(arguments={'source': 'logs', 'service': 'frontend', 'limit': 1})])
            delivered = next(m for m in messages if m['role'] == 'tool')
            assert json.loads(delivered['content'])['error'] == 'context_budget_exhausted'
            return reply(diagnosis(hidden))
    result = infer_b2(packet, view, Fake(), max_context_bytes=request_bytes(initial_messages(packet))+1200, max_model_calls=2)
    assert result['status'] == 'error' and hidden not in result['visible_evidence_ids']
    assert result['failure_stage'] == 'final_validation'


def test_duplicate_tool_call_ids_fail_before_execution(case):
    view = TelemetryView(case); packet = build_summary(view)
    class Fake:
        def complete(self, *args, **kwargs): return reply(calls=[query('same'), query('same')])
    result = infer_b2(packet, view, Fake())
    assert result['status'] == 'error' and result['usage']['tool_calls'] == 0
    assert result['failure_stage'] == 'tool_protocol'


def test_cumulative_budget_reserves_a_final_request(case):
    view = TelemetryView(case); packet = build_summary(view)
    eid = sorted(evidence_ids(packet))[0]
    class Fake:
        calls = 0
        def complete(self, messages, **kwargs):
            self.calls += 1
            if kwargs['tool_choice'] == 'none': return reply(diagnosis(eid))
            return reply(calls=[query(str(self.calls))])
    budget = 5*request_bytes(initial_messages(packet))+10000
    result = infer_b2(packet, view, Fake(), max_total_input_bytes=budget)
    assert result['status'] == 'ok' and result['stop_reason'] == 'forced_final'
    assert result['finalization_trigger'] == 'input_budget_reserve'
    assert result['serialized_input_bytes'] <= budget and result['model_calls'] < 8


def test_structured_schema_adds_only_delivered_tool_ids(case):
    view = TelemetryView(case); packet = build_summary(view)
    hidden = view.query('logs', service='frontend', limit=1)['records'][0]['evidence_id']
    class Fake:
        n = 0
        def complete(self, messages, **kwargs):
            self.n += 1
            encoded = json.dumps(kwargs['response_format'])
            if self.n == 1:
                assert hidden not in encoded
                return reply(calls=[query(arguments={'source':'logs','service':'frontend','limit':1})])
            assert hidden in encoded
            return reply(diagnosis(hidden))
    result = infer_b2(packet, view, Fake(), constrain_output=True)
    assert result['status'] == 'ok'
    assert result['model_requests'][-1]['response_format']['json_schema']['strict']


def test_large_citation_enums_are_chunked(case):
    packet = build_summary(TelemetryView(case))
    schema = diagnosis_format(packet, {f'e_{i:024x}' for i in range(500)})
    branches = schema['json_schema']['schema']['properties']['evidence_ids']['items']['anyOf']
    assert len(branches) == 3 and all(len(b['enum']) <= 200 for b in branches)


def test_rate_limit_preserves_only_safe_diagnostics_and_known_partial_usage(case):
    from faultline.model import ModelError
    class Limited:
        calls = 0
        def complete(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1: return reply(calls=[query()])
            raise ModelError('API HTTP status 429; no automatic retry', provider_code='rate_limit_exceeded',
                             retry_after_seconds=120, rate_limit_bucket='tokens')
    snapshots=[]; view=TelemetryView(case); client=Limited()
    result=infer_b2(build_summary(view),view,client,progress_callback=snapshots.append)
    assert client.calls == 2 and result['provider_http_status'] == 429
    assert result['provider_retry_after_seconds'] == 120 and result['provider_rate_limit_bucket'] == 'tokens'
    assert result['usage']['input_tokens'] is None and result['known_token_usage']['input_tokens'] == 100
    assert snapshots[-1]['checkpoint'] == {'phase':'before_model_request','request_in_flight':True}
    assert snapshots[-1]['model_calls'] == 2 and len(snapshots[-1]['model_responses']) == 1
    assert snapshots[-1]['messages'][-1]['role'] == 'tool'


def test_checkpoints_do_not_change_messages_tool_choices_or_schema(case):
    import copy
    view=TelemetryView(case); packet=build_summary(view); eid=sorted(evidence_ids(packet))[0]
    class Recorder:
        def __init__(self): self.requests=[]
        def complete(self,messages,**kwargs):
            self.requests.append(copy.deepcopy((messages,kwargs)))
            return reply(diagnosis(eid))
    first,second=Recorder(),Recorder(); snapshots=[]
    a=infer_b2(packet,view,first,constrain_output=True)
    b=infer_b2(packet,view,second,constrain_output=True,progress_callback=snapshots.append)
    assert first.requests == second.requests and a['diagnosis'] == b['diagnosis']
    assert a['model_calls'] == b['model_calls'] == 1
    assert snapshots[0]['usage']['input_tokens'] is None
    assert snapshots[-1]['known_token_usage'] == {'input_tokens':100,'output_tokens':20}
    assert snapshots[0]['model_responses'] == []  # Earlier snapshots cannot mutate later.


def test_arbitrary_provider_exception_text_is_not_logged(case):
    from faultline.model import ModelError
    class Broken:
        def complete(self,*args,**kwargs): raise ModelError('private-server-detail-with-key')
    view=TelemetryView(case)
    result=infer_b2(build_summary(view),view,Broken())
    assert result['status']=='error' and 'private-server-detail' not in json.dumps(result)
