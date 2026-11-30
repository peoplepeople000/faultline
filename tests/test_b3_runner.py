import json

import pytest

from faultline.b1_runner import run_b2
from faultline.b3_runner import run_paired
from faultline.common import sha256_file
from faultline.evaluation import score_results
from faultline.model import ModelError


@pytest.fixture
def cached(prepared, tmp_path):
    class Baseline:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[1]['content'])
            summary = next(item for item in packet['items'] if item['kind'] == 'metric_summary'
                           and item['service'] == 'checkoutservice' and item['post']['max_evidence'])
            diagnosis = dict(top_service='checkoutservice', abstain=False,
                             evidence_ids=[summary['post']['max_evidence']['evidence_id']],
                             explanation='Scripted B2 fixture.', unreliable_evidence=False)
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(diagnosis)}}]}
    folder = tmp_path / 'original-b2'
    run_b2(**prepared, output=folder, execute=True, client=Baseline(), model='fixture', input_rate=1, output_rate=2)
    return folder


class ContextJudge:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, **kwargs):
        self.calls += 1
        packet = json.loads(messages[-1]['content'])
        assert set(packet) <= {'candidate', 'incident_time_us', 'cited_observations', 'metric_comparisons'}
        review = dict(judgments=[dict(evidence_id=r['evidence_id'], role='context', origin_id=None,
                                     reason='Scripted context, not a semantic evaluation.')
                                for r in packet['cited_observations']],
                      disagreement_ids=[], disagreement_reason='')
        return {'usage': {'prompt_tokens': 50, 'completion_tokens': 10}, 'choices': [
            {'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}


def test_preview_preflights_all_pairs_without_inference(prepared, cached, tmp_path):
    judge = ContextJudge()
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=tmp_path / 'preview', client=judge)
    assert summary['pairs'] == 3 and summary['records'] == 6 and summary['failures'] == 0
    assert judge.calls == 0 and summary['performance_results'] is False
    rows = [json.loads(line) for line in (tmp_path / 'preview/results.jsonl').read_text().splitlines()]
    assert all(row['status'] == 'preview' for row in rows)


def test_execution_rebinds_both_rows_to_shared_config_and_preserves_originals(prepared, cached, tmp_path):
    before = {str(p.relative_to(cached)): sha256_file(p) for p in cached.rglob('*.json')}
    out = tmp_path / 'paired'
    judge = ContextJudge()
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=judge)
    assert summary['failures'] == 0 and judge.calls == 3 and summary['diagnostic_api_calls'] == 0
    assert summary['scoring'] == 'complete' and (out / 'scores.json').exists()
    assert summary['judge_calls'] == 3 and summary['incremental_usage_totals']['input_tokens'] == 150
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert len(rows) == 6 and {r['config_sha256'] for r in rows} == {summary['config_sha256']}
    assert all(r['b2_config_sha256'] != r['config_sha256'] for r in rows)
    for b2, b3 in zip(rows[::2], rows[1::2]):
        assert b2['system'] == 'B2' and b3['system'] == 'B3'
        assert b3['b2_run_id'] == b2['run_id']
        assert b3['b2_diagnosis'] == b2['diagnosis']
        assert b3['usage']['input_tokens'] == b2['usage']['input_tokens'] + 50
        assert b3['usage']['estimated_cost_usd'] == pytest.approx(b2['usage']['estimated_cost_usd'] + .00007)
        assert b3['diagnosis']['abstain'] is True
        assert 'judge_messages' not in b3
        assert 'judge_messages' in json.loads((out / (b3['run_id'] + '.json')).read_text())
    scored = score_results(rows, prepared['manifest'], bootstrap_samples=100,
                            expected_config_sha256=summary['config_sha256'])
    assert scored['by_condition']['all_conditions']['systems']['B3']['coverage'] == 0
    assert before == {str(p.relative_to(cached)): sha256_file(p) for p in cached.rglob('*.json')}


def test_bad_later_cache_fails_before_any_call_or_output(prepared, cached, tmp_path):
    path = sorted((cached / 'b2_cache').glob('*.json'))[-1]
    data = json.loads(path.read_text()); data['source_artifact_sha256'] = 'wrong'
    path.write_text(json.dumps(data))
    judge = ContextJudge()
    with pytest.raises(ValueError, match='artifact hash'):
        run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                    output=tmp_path / 'bad', execute=True, client=judge)
    assert judge.calls == 0 and not (tmp_path / 'bad').exists()


def test_provider_errors_are_retained_and_cannot_be_strictly_scored(prepared, cached, tmp_path):
    class Broken:
        def complete(self, *args, **kwargs):
            raise ModelError('API HTTP status 429; no automatic retry')
    out = tmp_path / 'failed'
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=Broken())
    assert summary['failures'] == 3
    assert summary['scoring'].startswith('blocked:') and not (out / 'scores.json').exists()
    assert summary['incremental_usage_totals']['input_tokens'] is None
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    assert len(rows) == 6
    assert all(r['status'] == 'error' and r['provider_http_status'] == 429 for r in rows if r['system'] == 'B3')
    with pytest.raises(ValueError, match='Failed runs'):
        score_results(rows, prepared['manifest'], bootstrap_samples=100)


def test_mismatched_client_and_existing_output_fail_before_calls(prepared, cached, tmp_path):
    judge = ContextJudge(); judge.model = 'different-model'
    with pytest.raises(ValueError, match='settings'):
        run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                    output=tmp_path / 'mismatch', execute=True, client=judge)
    with pytest.raises(FileExistsError):
        run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                    output=cached)
    assert judge.calls == 0


def test_cli_previews_cached_selection_without_a_key(prepared, cached, tmp_path, monkeypatch, capsys):
    from faultline.cli import main
    path = tmp_path / 'manifest.json'; path.write_text(json.dumps(prepared['manifest']))
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setattr('sys.argv', ['faultline', 'paired', '--b2-run', str(cached),
                                   '--prepared', str(prepared['prepared']), '--manifest', str(path),
                                   '--output', str(tmp_path / 'cli-preview')])
    main()
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert summary['mode'] == 'preview' and summary['records'] == 6


def test_cli_uses_the_original_model_settings(prepared, cached, tmp_path, monkeypatch):
    from argparse import Namespace
    from faultline import b3_runner
    path = tmp_path / 'manifest.json'; path.write_text(json.dumps(prepared['manifest']))
    captured = {}
    def client(**kwargs):
        captured.update(kwargs)
        return ContextJudge()
    monkeypatch.setattr(b3_runner, 'ChatClient', client)
    monkeypatch.setenv('TEST_PAIRED_KEY', 'test-only-key')
    summary = b3_runner.from_args(Namespace(b2_run=cached, prepared=prepared['prepared'], manifest=path,
                                            output=tmp_path / 'cli-run', selection='pilot', execute=True,
                                            api_key_env='TEST_PAIRED_KEY'))
    assert summary['failures'] == 0
    assert captured == dict(api_key='test-only-key', model='fixture', base_url='https://api.openai.com/v1',
                            temperature=None, reasoning_effort=None)
    assert 'test-only-key' not in (tmp_path / 'cli-run/config.json').read_text()


class ExpandedContextJudge:
    """Scripted fixture for mechanics; never a semantic performance result."""
    def __init__(self, *, support=False):
        self.calls = 0
        self.support = support

    def complete(self, messages, **kwargs):
        self.calls += 1
        packet = json.loads(messages[-1]['content'])
        originals = packet['cited_observations']
        added = packet['additional_observations']
        assert packet['original_b2_citation_ids'] == [r['evidence_id'] for r in originals]
        assert packet['additional_context_ids'] == [r['evidence_id'] for r in added]
        local_trace = next((r for r in added if r['source'] == 'traces'
                            and r['service'] == packet['candidate']
                            and r['timestamp_us'] >= packet['incident_time_us']), None)
        origin = originals[0]['evidence_id']
        judgments = []
        for row in originals + added:
            role, link = 'context', None
            if self.support and local_trace:
                if row['evidence_id'] == origin:
                    role = 'origin'
                elif row['evidence_id'] == local_trace['evidence_id']:
                    role, link = 'corroborates', origin
            judgments.append(dict(evidence_id=row['evidence_id'], role=role, origin_id=link,
                                  reason='Scripted gate fixture, not a semantic finding.'))
        review = dict(judgments=judgments, disagreement_ids=[], disagreement_reason='')
        return {'usage': {'prompt_tokens': 50, 'completion_tokens': 10}, 'choices': [
            {'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}


def test_context_ablation_previews_and_executes_with_original_b2_unchanged(prepared, cached, tmp_path):
    before = {str(p.relative_to(cached)): sha256_file(p) for p in cached.rglob('*.json')}
    judge = ExpandedContextJudge()
    preview_dir = tmp_path / 'context-preview'
    preview = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                         output=preview_dir, client=judge, with_delivered_context=True)
    assert judge.calls == 0 and preview['performance_results'] is False
    assert len(list((preview_dir / 'input_previews').glob('*.json'))) == 3
    out = tmp_path / 'context-executed-fixture'
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                         output=out, execute=True, client=judge, with_delivered_context=True)
    assert summary['scoring'] == 'complete' and summary['failures'] == 0 and judge.calls == 3
    config = json.loads((out / 'config.json').read_text())
    assert config['b3_verifier']['context_version'] == summary['context_version']
    assert {'b3_context_preview.py', 'b3_context_verify.py'} <= config['paired_implementation_sha256'].keys()
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    for b2, b3 in zip(rows[::2], rows[1::2]):
        original = json.loads((cached / (b3['b2_run_id'] + '.json')).read_text())
        assert b3['b2_diagnosis'] == b2['diagnosis'] == original['diagnosis']
        assert b2['usage'] == original['usage']
        assert b3['actual_request_attempts'] == 1 and b3['decision'] == 'abstain'
        assert b3['context_prompt_sha256'] == b3['judge_prompt_sha256']
        assert b3['usage']['input_tokens'] == b2['usage']['input_tokens'] + 50
        artifact = json.loads((out / (b3['run_id'] + '.json')).read_text())
        packet = json.loads(artifact['judge_messages'][1]['content'])
        assert set(b3['effective_roles']) == set(packet['original_b2_citation_ids'] + packet['additional_context_ids'])
    assert before == {str(p.relative_to(cached)): sha256_file(p) for p in cached.rglob('*.json')}


def test_added_context_can_supply_a_qualifying_role_without_changing_gate_criteria(prepared, cached, tmp_path):
    judge = ExpandedContextJudge(support=True)
    out = tmp_path / 'supported-context-fixture'
    result = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                        output=out, execute=True, client=judge, with_delivered_context=True)
    assert result['failures'] == 0
    rows = [json.loads(line) for line in (out / 'results.jsonl').read_text().splitlines()]
    clean = next(r for r in rows if r['system'] == 'B3' and r['condition'] == 'clean')
    assert clean['verdict'] == 'supported' and clean['decision'] == 'accept'
    assert clean['diagnosis']['top_service'] == clean['b2_diagnosis']['top_service']
    assert any(eid in {r['evidence_id'] for r in clean['selected_context']}
               for eid in clean['diagnosis']['evidence_ids'])


def test_changed_context_prompt_fails_before_request(prepared, cached):
    from faultline.b3_context_verify import verify_cached_b2_context
    run = json.loads((cached / 'results.jsonl').read_text().splitlines()[0])
    judge = ExpandedContextJudge()
    with pytest.raises(ValueError, match='changed after paired preflight'):
        verify_cached_b2_context(run_dir=cached, run_id=run['run_id'], prepared=prepared['prepared'],
                                 manifest=prepared['manifest'], client=judge, expected_prompt_sha256='wrong')
    assert judge.calls == 0


def test_strict_response_schema_is_frozen_and_sent_without_editing_reply(prepared, cached, tmp_path):
    class StrictFixture(ExpandedContextJudge):
        def complete(self, messages, **kwargs):
            fmt = kwargs['response_format']
            assert fmt['type'] == 'json_schema' and fmt['json_schema']['strict'] is True
            entry = fmt['json_schema']['schema']['properties']['judgments']['items']
            assert set(entry['required']) == {'evidence_id', 'role', 'reason', 'origin_id'}
            assert set(entry['properties']['role']['enum']) == {'origin', 'corroborates', 'contradicts', 'context'}
            return super().complete(messages, **kwargs)
    out = tmp_path / 'strict-fixture'
    judge = StrictFixture()
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=judge,
                          with_delivered_context=True, strict_review_schema=True)
    assert summary['failures'] == 0 and summary['scoring'] == 'complete' and judge.calls == 3
    config = json.loads((out / 'config.json').read_text())
    assert config['b3_verifier']['response_schema_version'] == summary['response_schema_version']
    assert all('context_response_format_sha256' in row for row in config['b2_replay']['runs'])
    for row in map(json.loads, (out / 'results.jsonl').read_text().splitlines()):
        if row['system'] == 'B3':
            artifact = json.loads((out / (row['run_id'] + '.json')).read_text())
            raw = json.loads(artifact['judge_reply']['choices'][0]['message']['content'])
            assert artifact['review'] == raw
            assert artifact['judge_response_format']['json_schema']['strict'] is True


def test_missing_origin_id_remains_a_failure_even_in_strict_mode(prepared, cached, tmp_path):
    class MissingField(ExpandedContextJudge):
        def complete(self, messages, **kwargs):
            reply = super().complete(messages, **kwargs)
            content = json.loads(reply['choices'][0]['message']['content'])
            del content['judgments'][0]['origin_id']
            reply['choices'][0]['message']['content'] = json.dumps(content)
            return reply
    out = tmp_path / 'invalid-strict-fixture'
    summary = run_paired(prepared=prepared['prepared'], manifest=prepared['manifest'], b2_run_dir=cached,
                          output=out, execute=True, client=MissingField(),
                          with_delivered_context=True, strict_review_schema=True)
    assert summary['failures'] == 3 and summary['scoring'].startswith('blocked')
