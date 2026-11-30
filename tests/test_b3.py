import json

import pytest

from faultline.b1_runner import run_b2
from faultline.b3 import MAX_CITATIONS, verify_diagnosis
from faultline.b3_cache import load_cached_b2, verify_cached_b2
from faultline.b3_evaluation import summarize_grounding
from faultline.common import write_json
from faultline.contracts import Diagnosis
from faultline.model import ModelError


class View:
    def __init__(self, *records):
        self.records = {r['evidence_id']: r for r in records}
        self.lookups = []

    def describe(self):
        return {'incident_time_us': 10, 'window_start_us': 0, 'window_end_us': 20,
                'services': ['checkout', 'payment'], 'condition': 'must not be forwarded'}

    def lookup_evidence(self, eid):
        self.lookups.append(eid)
        return self.records.get(eid)


def observation(eid, source='logs', service='checkout', time=11, **fields):
    values = {'logs': {'message': 'Local worker pool failed.'}, 'metrics': {'value': 5, 'metric': 'errors'},
              'traces': {'statusCode': 2, 'duration_us': 200}}
    return dict(evidence_id=eid, source=source, service=service, timestamp_us=time, **(values[source] | fields))


def judge(entries, disagreement=()):
    review = {'judgments': [dict(evidence_id=eid, role=role, origin_id=origin,
                                reason='Scripted fixture reason, not a semantic evaluation.')
                            for eid, role, origin in entries],
              'disagreement_ids': list(disagreement), 'disagreement_reason': 'Fixture conflict' if disagreement else ''}

    class Client:
        calls = 0

        def complete(self, messages, **kwargs):
            self.calls += 1
            assert kwargs.keys() == {'max_output_tokens'}
            packet = json.loads(messages[-1]['content'])
            assert set(packet) - {'metric_comparisons'} == {'candidate', 'incident_time_us', 'cited_observations'}
            return {'usage': {'prompt_tokens': 250, 'completion_tokens': 60},
                    'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}

    return Client()


def verify(view, entries, *, abstain=False, disagreement=()):
    ids = list(view.records)
    d = Diagnosis('checkout', abstain, ids, 'Private B2 explanation')
    return verify_diagnosis(d, view, set(ids), judge(entries, disagreement), input_rate=1, output_rate=2)


@pytest.mark.parametrize('abstain', [False, True])
def test_cross_source_support_never_overrides_a_b2_abstention(abstain):
    view = View(observation('l'), observation('t', 'traces'), observation('ctx', time=2))
    result = verify(view, [('l', 'origin', None), ('t', 'corroborates', 'l'), ('ctx', 'context', None)], abstain=abstain)
    assert result['verdict'] == 'supported'
    assert result['diagnosis']['top_service'] == 'checkout'
    assert result['diagnosis']['abstain'] is abstain
    if not abstain:
        assert result['diagnosis']['evidence_ids'] == ['l', 't']
    assert result['incremental_usage']['estimated_cost_usd'] == pytest.approx(0.00037)
    assert result['judge_calls'] == 1 and result['incremental_usage']['tool_calls'] == 0


@pytest.mark.parametrize('second', [observation('b'), observation('b', 'traces', 'payment'),
                                   observation('b', 'traces', time=5), observation('b', 'metrics', value=None)])
def test_same_modality_unlinked_preonset_and_null_cannot_corroborate(second):
    result = verify(View(observation('a'), second), [('a', 'origin', None), ('b', 'corroborates', 'a')])
    assert (result['verdict'], result['decision']) == ('insufficient', 'abstain')


def test_confirmation_must_link_to_an_actual_origin_role():
    view = View(observation('l'), observation('t', 'traces'), observation('ctx'))
    result = verify(view, [('l', 'origin', None), ('t', 'corroborates', 'ctx'), ('ctx', 'context', None)])
    assert result['verdict'] == 'insufficient'


@pytest.mark.parametrize(('prior', 'verdict'), [(None, 'insufficient'), (5, 'insufficient'), (0, 'supported')])
def test_metric_sanity_check_requires_a_change_from_usable_preonset_evidence(prior, verdict):
    view = View(observation('l'), observation('m', 'metrics'), observation('pre', 'metrics', time=8, value=prior))
    result = verify(view, [('l', 'origin', None), ('m', 'corroborates', 'l'), ('pre', 'context', None)])
    assert result['verdict'] == verdict


@pytest.mark.parametrize(('parents', 'expected'), [((None, 'checkout-span'), 'contradicted'),
                                                   (('payment-span', None), 'supported'),
                                                   ((None, 'other-span'), 'supported')])
def test_cross_service_contradiction_requires_candidate_to_callee_direction(parents, expected):
    view = View(observation('l'), observation('t', 'traces', traceID='1', spanID='checkout-span', parentSpanID=parents[0]),
                observation('dep', 'traces', 'payment', traceID='1', spanID='payment-span', parentSpanID=parents[1]))
    result = verify(view, [('l', 'origin', None), ('t', 'corroborates', 'l'), ('dep', 'contradicts', None)])
    assert result['verdict'] == expected


def test_disagreement_stops_acceptance_without_claiming_corruption():
    view = View(observation('l'), observation('t', 'traces'), observation('p', 'traces', 'payment'))
    entries = [('l', 'origin', None), ('t', 'corroborates', 'l'), ('p', 'context', None)]
    flagged = verify(view, entries, disagreement=('l', 't'))
    assert flagged['verdict'] == 'insufficient' and flagged['diagnosis']['unreliable_evidence']
    unrelated = verify(view, entries, disagreement=('l', 'p'))
    assert unrelated['verdict'] == 'supported' and not unrelated['diagnosis']['unreliable_evidence']


def test_invalid_and_removed_citations_never_reach_judge():
    view = View(observation('late', time=21))
    d = Diagnosis('checkout', False, ['unseen', 'removed', 'late'])
    result = verify_diagnosis(d, view, {'removed', 'late'}, None)
    assert result['decision'] == 'abstain' and result['verdict'] == 'invalid'
    assert result['invalid_evidence'] == {'unseen': 'not_delivered_to_b2', 'removed': 'absent_from_bound_view',
                                          'late': 'invalid_record_or_window'}
    assert view.lookups == ['removed', 'late'] and result['judge_calls'] == 0


def test_budgets_never_silently_drop_citations():
    ids = [str(i) for i in range(MAX_CITATIONS + 1)]
    view = View()
    result = verify_diagnosis(Diagnosis('checkout', False, ids), view, set(ids), None)
    assert result['verdict'] == 'insufficient' and not view.lookups
    view = View(*(observation(eid, message=chr(0x1F4A1) * 600) for eid in ids[:MAX_CITATIONS]))
    result = verify_diagnosis(Diagnosis('checkout', False, ids[:MAX_CITATIONS]), view, set(ids), None)
    assert result['verdict'] == 'insufficient' and result['judge_calls'] == 0


def test_malformed_judgment_is_error_not_a_measured_abstention():
    result = verify(View(observation('a')), [('invented-id', 'origin', None)])
    assert (result['status'], result['verdict'], result['decision']) == ('error', 'unverified', 'abstain')
    assert result['incremental_usage']['input_tokens'] == 250


@pytest.mark.parametrize(('message', 'expected'), [
    ('API HTTP status 401; no automatic retry', {'provider_http_status': 401}),
    ('API HTTP status 429; no automatic retry', {'provider_http_status': 429}),
    ('API transport or JSON response failure; no automatic retry', {'provider_failure': 'transport_or_json'}),
    ('private-provider-detail', {}),
])
def test_provider_failures_keep_only_allowlisted_diagnostics_and_do_not_retry(message, expected):
    class BrokenClient:
        calls = 0

        def complete(self, *args, **kwargs):
            self.calls += 1
            raise ModelError(message)

    client = BrokenClient()
    result = verify_diagnosis(Diagnosis('checkout', False, ['l']), View(observation('l')), {'l'}, client)
    assert result['status'] == 'error' and result['verdict'] == 'unverified'
    assert client.calls == result['judge_calls'] == 1
    assert {key: result[key] for key in ('provider_http_status', 'provider_failure') if key in result} == expected
    assert result['incremental_usage']['input_tokens'] is None
    assert result['incremental_usage']['estimated_cost_usd'] is None
    assert 'private-provider-detail' not in json.dumps(result)


@pytest.fixture
def b2_output(prepared, tmp_path):
    class B2:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[1]['content'])
            from faultline.b1 import evidence_ids
            # Return a delivered, candidate-local post-onset CPU observation.
            def observations(node):
                if isinstance(node, list):
                    for item in node:
                        yield from observations(item)
                elif isinstance(node, dict):
                    if node.get('evidence_id') in evidence_ids(packet):
                        yield node
                    for item in node.values():
                        yield from observations(item)
            record = next(r for r in observations(packet) if r.get('service') == 'checkoutservice'
                          and r.get('metric') == 'cpu' and r['timestamp_us'] >= packet['incident']['incident_time_us'])
            d = Diagnosis('checkoutservice', False, [record['evidence_id']], 'B2 fixture diagnosis')
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(d.to_dict())}}]}

    out = tmp_path / 'b2'
    summary = run_b2(**prepared, output=out, execute=True, client=B2(), model='fixture', input_rate=1, output_rate=2)
    assert summary['failures'] == 0 and summary['records'] == 3
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    return out, {r['condition']: r for r in rows}


def test_cache_replay_uses_stale_value_not_clean_value(prepared, b2_output):
    out, rows = b2_output
    values = {}
    for name, row in rows.items():
        client = judge([(row['diagnosis']['evidence_ids'][0], 'context', None)])
        result = verify_cached_b2(run_dir=out, run_id=row['run_id'], prepared=prepared['prepared'],
                                  manifest=prepared['manifest'], client=client)
        packet = json.loads(result['judge_messages'][-1]['content'])
        assert set(packet) == {'candidate', 'incident_time_us', 'cited_observations', 'metric_comparisons'}
        values[name] = packet['cited_observations'][0]['value']
        assert packet['metric_comparisons'][0]['post']['max'] == values[name]
        assert packet['metric_comparisons'][0]['pre']['mean'] == 1.5
        assert result['b2_diagnosis'] == row['diagnosis'] and result['b2_run_id'] == row['run_id']
        assert result['usage']['input_tokens'] == 350 and result['usage']['output_tokens'] == 80
        assert result['usage']['estimated_cost_usd'] == pytest.approx(0.00051)
        assert result['status'] == 'ok' and result['decision'] == 'abstain'
    assert values['clean'] == values['missing_logs'] == 30.0
    assert values['stale_metrics'] == 2.0


def test_cache_preflight_needs_no_client_and_preserves_original_artifact(prepared, b2_output):
    out, rows = b2_output
    row = rows['stale_metrics']
    before = (out / (row['run_id'] + '.json')).read_bytes()
    context = load_cached_b2(run_dir=out, run_id=row['run_id'], prepared=prepared['prepared'],
                             manifest=prepared['manifest'])
    assert context['cache']['diagnosis'] == row['diagnosis']
    assert context['directory'] == prepared['prepared'] / 'evidence' / row['incident_id']
    assert context['cache']['view_ref']['condition'] == 'stale_metrics'
    assert (out / (row['run_id'] + '.json')).read_bytes() == before


@pytest.mark.parametrize(('target', 'error'), [('condition', 'cache provenance'), ('artifact', 'artifact hash'),
                                              ('receipt', 'receipt hash'), ('evidence', 'evidence hash')])
def test_cache_rejects_condition_and_provenance_mismatches(prepared, b2_output, target, error):
    out, rows = b2_output
    row = rows['stale_metrics']
    run_id, incident = row['run_id'], row['incident_id']
    path = prepared['prepared']
    if target == 'condition':
        cache_path = out / 'b2_cache' / (run_id + '.json')
        cache = json.loads(cache_path.read_text())
        cache['view_ref']['condition'] = 'clean'
        write_json(cache_path, cache)
    else:
        changed = {'artifact': out / (run_id + '.json'), 'receipt': path / 'private' / (incident + '.json'),
                   'evidence': path / 'evidence' / incident / 'stale_metrics' / 'metrics.parquet'}[target]
        changed.write_bytes(changed.read_bytes() + b' ')
    with pytest.raises(ValueError, match=error):
        verify_cached_b2(run_dir=out, run_id=run_id, prepared=path, manifest=prepared['manifest'], client=None)


def test_grounding_audit_keeps_errors_and_existing_b2_abstentions_separate():
    def result(run, before, after, verdict, status='ok'):
        return dict(b2_run_id=run, status=status, verdict=verdict,
                    b2_diagnosis=Diagnosis('checkout', before).to_dict(),
                    diagnosis=Diagnosis('checkout', after).to_dict())

    rows = [result('a', False, False, 'supported'), result('b', False, True, 'insufficient'),
            result('c', True, True, 'supported'), result('d', False, True, 'unverified', 'error')]
    reviews = [dict(b2_run_id=run, support_verdict=verdict, review_before_ground_truth=True)
               for run, verdict in [('a', 'insufficient'), ('b', 'supported'), ('c', 'supported'), ('d', 'supported')]]
    totals = summarize_grounding(rows, reviews)
    assert totals['reviewed_records'] == 4 and totals['reviewed_verification_errors'] == 1
    assert totals['reviewed_b3_accepts'] == totals['false_accepts'] == 1
    assert totals['reviewed_human_supported_b2_answers'] == totals['false_rejects'] == 1
    with pytest.raises(ValueError, match='blinded'):
        summarize_grounding(rows, [reviews[0] | {'review_before_ground_truth': False}])
