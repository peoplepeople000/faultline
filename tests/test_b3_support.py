import json

import pytest

from faultline.b3_support import gate_assessment, parse_assessment, response_format
from faultline.b3_runner import run_paired
from faultline.model import ModelError
from faultline.b1_runner import run_b2
from faultline.contracts import Diagnosis
from test_b3_runner import cached  # shared original-cache fixture, not model results


def metric(eid, name, value=10, service='a', time=11):
    return dict(evidence_id=eid, source='metrics', service=service, timestamp_us=time, metric=name, value=value)


def assessment(**updates):
    return dict(verdict='supported', support_mode='convergent_metrics', supporting_ids=['cpu', 'latency'],
                checked_ids=['trace'], counter_ids=[], alternative_ids=[], alternative_strength='not_established',
                localization='Synthetic fixture localization.', cross_source_check='Synthetic source check.',
                alternative_check='Synthetic alternative check.', limitations='Fixture, not a semantic result.') | updates


def fixture_records():
    records = {'cpu': metric('cpu', 'cpu'), 'latency': metric('latency', 'latency-90'),
               'trace': dict(evidence_id='trace', source='traces', service='a', timestamp_us=11,
                             statusCode=0, duration_us=20)}
    summaries = {eid: {'pre': {'count': 10, 'mean': 1, 'max': 2},
                       'post': {'count': 10, 'mean': 9, 'max': 10}} for eid in ('cpu', 'latency')}
    return records, summaries


def test_convergent_metrics_are_explicitly_separate_from_positive_cross_source_support():
    rows, summaries = fixture_records()
    verdict, checks = gate_assessment(assessment(), rows, summaries, 'a', 10)
    assert verdict == 'supported'
    assert checks == ['convergent_local_metrics_other_source_checked_not_positive_corroboration']
    verdict, checks = gate_assessment(assessment(support_mode='cross_source', supporting_ids=['cpu', 'trace']),
                                      rows, summaries, 'a', 10)
    assert verdict == 'supported' and checks == ['positive_cross_source_support']


@pytest.mark.parametrize('change', ['same_family', 'missing_baseline', 'flat', 'no_source_check', 'preonset_check', 'alternative'])
def test_unsupported_evidence_cannot_pass_structural_gate(change):
    rows, summaries = fixture_records()
    review = assessment()
    if change == 'same_family':
        rows['cpu']['metric'] = 'latency-50'
    elif change == 'missing_baseline':
        summaries['cpu']['pre']['count'] = 0
    elif change == 'flat':
        summaries['cpu']['post'] = summaries['cpu']['pre'].copy()
    elif change == 'no_source_check':
        review['checked_ids'] = []
    elif change == 'preonset_check':
        rows['trace']['timestamp_us'] = 9
    elif change == 'alternative':
        review['alternative_strength'] = 'comparable'
    assert gate_assessment(review, rows, summaries, 'a', 10)[0] == 'insufficient'


def test_missing_or_normal_evidence_is_not_automatic_contradiction():
    rows, summaries = fixture_records()
    review = assessment(verdict='contradicted', support_mode='none', supporting_ids=[], counter_ids=[])
    assert gate_assessment(review, rows, summaries, 'a', 10)[0] == 'insufficient'
    review['counter_ids'] = ['trace']
    assert gate_assessment(review, rows, summaries, 'a', 10)[0] == 'contradicted'


def test_schema_and_parser_leave_all_verdicts_available_and_never_fill_fields():
    rows, _ = fixture_records()
    schema = response_format(rows)['json_schema']['schema']
    assert schema['properties']['verdict']['enum'] == ['supported', 'contradicted', 'insufficient']
    assert parse_assessment(json.dumps(assessment()), rows) == assessment()
    missing = assessment()
    del missing['limitations']
    with pytest.raises(ValueError):
        parse_assessment(json.dumps(missing), rows)
    with pytest.raises(ValueError):
        parse_assessment(json.dumps(assessment(supporting_ids=['fabricated'])), rows)


class JointFixture:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, **kwargs):
        self.calls += 1
        assert kwargs['response_format']['json_schema']['strict'] is True
        packet = json.loads(messages[-1]['content'])
        assert 'metric_comparisons' in packet and 'b2_claim' in packet
        review = assessment(verdict='insufficient', support_mode='none', supporting_ids=[], checked_ids=[])
        return {'usage': {'prompt_tokens': 50, 'completion_tokens': 30}, 'choices': [
            {'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}


def test_v2_runner_uses_actual_joint_response_with_shared_original_b2(prepared, cached, tmp_path):
    judge = JointFixture()
    out = tmp_path / 'joint-fixture'
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=judge, diagnostic_support=True)
    assert summary['failures'] == 0 and summary['scoring'] == 'complete' and judge.calls == 3
    config = json.loads((out / 'config.json').read_text())
    assert config['b3_verifier']['policy_version'] == 'b3-operational-support-v2'
    assert config['paired_execution']['stop_on_rate_limit']
    for line in (out / 'results.jsonl').read_text().splitlines():
        row = json.loads(line)
        if row['system'] == 'B3':
            assert row['verdict'] == 'insufficient' and row['decision'] == 'abstain'
            artifact = json.loads((out / (row['run_id'] + '.json')).read_text())
            raw = json.loads(artifact['judge_reply']['choices'][0]['message']['content'])
            assert raw == row['review']
            assert row['diagnosis']['top_service'] == row['b2_diagnosis']['top_service']
            packet = json.loads(artifact['judge_messages'][1]['content'])
            cpu = next(s for s in packet['metric_comparisons']
                       if s['service'] == 'checkoutservice' and s['metric'] == 'cpu')
            assert cpu['pre'] == [2, 1.0, 1.5, 2.0]
            assert len(cpu['post']) == 4 and 'post_t' in cpu
            assert packet['window'][0] <= 0 <= cpu['post_t'] <= packet['window'][1]
            if row['condition'] == 'clean':
                assert cpu['post'] == [2, 20.0, 25.0, 30.0] and cpu['post_t'] == 1.0
            elif row['condition'] == 'stale_metrics':
                assert cpu['post'] == [2, 2.0, 2.0, 2.0] and cpu['post_t'] == 0.0


def test_rate_limit_opens_circuit_and_preserves_unrun_pairs(prepared, cached, tmp_path):
    class Limited:
        calls = 0
        def complete(self, *args, **kwargs):
            self.calls += 1
            raise ModelError('API HTTP status 429; no automatic retry')
    judge = Limited()
    out = tmp_path / 'rate-limit-fixture'
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=judge, diagnostic_support=True)
    assert judge.calls == 1 and summary['failures'] == 3 and summary['rate_limit_circuit_opened']
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    verifier = [row for row in rows if row['system'] == 'B3']
    assert [row['status'] for row in verifier] == ['error', 'not_run', 'not_run']
    assert [row['actual_request_attempts'] for row in verifier] == [1, 0, 0]
    assert len(rows) == 6 and summary['scoring'].startswith('blocked')


@pytest.mark.parametrize('original_abstain', [False, True])
def test_supported_joint_reply_preserves_candidate_and_original_abstention(prepared, tmp_path, original_abstain):
    class B2Fixture:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[1]['content'])
            cpu = next(row for row in packet['items'] if row['kind'] == 'metric_summary'
                       and row['service'] == 'checkoutservice' and row['metric'] == 'cpu')
            diagnosis = Diagnosis('checkoutservice', original_abstain,
                                  [cpu['post']['max_evidence']['evidence_id']], 'Scripted cache fixture')
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(diagnosis.to_dict())}}]}
    class PositiveFixture:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[-1]['content'])
            cpu = next(row for row in packet['metric_comparisons']
                       if row['service'] == packet['candidate'] and row['metric'] == 'cpu')
            span = next(row for row in packet['observations']
                        if row['service'] == packet['candidate'] and row['source'] == 'traces' and row['t'] >= 0)
            # This fixture exercises the accept path; it is not a semantic label.
            review = assessment(support_mode='cross_source', supporting_ids=[cpu['id'], span['id']],
                                 checked_ids=[span['id']])
            return {'usage': {'prompt_tokens': 50, 'completion_tokens': 30}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}
    baseline = tmp_path / 'original'
    run_b2(**prepared, output=baseline, execute=True, client=B2Fixture(), model='fixture', input_rate=1, output_rate=2)
    out = tmp_path / 'joint-supported'
    result = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=baseline,
                        output=out, execute=True, client=PositiveFixture(), diagnostic_support=True)
    assert result['failures'] == 0 and result['scoring'] == 'complete'
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    clean = next(row for row in rows if row['system'] == 'B3' and row['condition'] == 'clean')
    assert clean['verdict'] == 'supported'
    assert clean['diagnosis']['abstain'] is original_abstain
    assert clean['decision'] == ('abstain' if original_abstain else 'accept')
    assert clean['diagnosis']['top_service'] == clean['b2_diagnosis']['top_service']
    assert clean['usage']['input_tokens'] == 150 and clean['usage']['output_tokens'] == 50
    assert clean['usage']['estimated_cost_usd'] == pytest.approx(.00025)
