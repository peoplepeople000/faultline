import json
import pytest
from faultline.b1_runner import run_b2
from faultline.common import sha256_file
from faultline.b1 import evidence_ids
from faultline.model import ModelError


def test_b2_runner_saves_current_view_lineage_and_transcript(prepared, tmp_path):
    class Fake:
        def complete(self, messages, **kwargs):
            if messages[-1]['role'] == 'user':
                content = {'content': None, 'tool_calls': [{'id': 'q1', 'type': 'function', 'function': {
                    'name': 'query_telemetry', 'arguments': '{"source":"logs","service":"frontend"}'}}]}
                finish = 'tool_calls'
            else:
                eid = json.loads(messages[-1]['content'])['records'][0]['evidence_id']
                content = {'content': json.dumps({'top_service': 'checkoutservice', 'abstain': False,
                    'evidence_ids': [eid], 'explanation': 'Test double, not a measured diagnosis.',
                    'unreliable_evidence': False})}
                finish = 'stop'
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20},
                    'choices': [{'finish_reason': finish, 'message': content}]}
    out = tmp_path/'b2'
    summary = run_b2(**prepared, output=out, client=Fake(), execute=True, model='fixture', input_rate=1, output_rate=2)
    assert summary['records'] == 3 and summary['failures'] == 0
    caches = [json.loads(p.read_text()) for p in (out/'b2_cache').glob('*.json')]
    assert len(caches) == 3
    assert {c['view_ref']['condition'] for c in caches} == {'clean', 'missing_logs', 'stale_metrics'}
    for c in caches:
        path = out/c['source_artifact']
        assert sha256_file(path) == c['source_artifact_sha256']
        artifact = json.loads(path.read_text())
        assert len(artifact['model_responses']) == 2 and len(artifact['tool_trajectory']) == 1
        assert c['usage']['tool_calls'] == 1 and c['usage']['input_tokens'] == 200
        assert c['diagnosis'] == artifact['diagnosis']
        assert set(c['diagnosis']['evidence_ids']).issubset(c['visible_evidence_ids'])
        assert 'root_cause_service' not in json.dumps(artifact['messages'])


def test_preview_has_no_diagnosis_or_b3_cache(prepared, tmp_path):
    class Forbidden:
        def complete(self, *args, **kwargs): raise AssertionError('No network')
    out = tmp_path/'preview'
    summary = run_b2(**prepared, output=out, client=Forbidden())
    assert summary['failures'] == 0 and not (out/'b2_cache').exists()
    row = json.loads((out/'results.jsonl').read_text().splitlines()[0])
    artifact = json.loads((out/(row['run_id']+'.json')).read_text())
    assert artifact['status'] == 'preview' and artifact['tool_schemas']


def test_failures_cannot_generate_reusable_b3_diagnoses(prepared, tmp_path):
    class Broken:
        def complete(self, *args, **kwargs): raise TimeoutError('secret')
    out = tmp_path/'failed'
    summary = run_b2(**prepared, output=out, client=Broken(), execute=True, model='fixture')
    assert summary['failures'] == 3 and not (out/'b2_cache').exists()
    rows = [json.loads(line) for line in (out/'results.jsonl').read_text().splitlines()]
    assert len(rows) == 3 and all(r['usage']['input_tokens'] is None for r in rows)


def test_invalid_agent_budget_rejected_before_creating_artifacts(prepared, tmp_path):
    out = tmp_path/'invalid'
    with pytest.raises(ValueError):
        run_b2(**prepared, output=out, agent_options={'max_model_calls': 0})
    assert not out.exists()


class FinalReply:
    def __init__(self): self.calls = 0
    def complete(self, messages, **kwargs):
        self.calls += 1
        packet = json.loads(messages[1]['content'])
        diagnosis = dict(top_service='checkoutservice', abstain=False, evidence_ids=[sorted(evidence_ids(packet))[0]],
                         explanation='Fixture, not a performance result.', unreliable_evidence=False)
        return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'choices': [
            {'finish_reason': 'stop', 'message': {'content': json.dumps(diagnosis)}}]}


def test_rate_limit_stops_batch_and_resume_only_starts_untouched_cases(prepared, tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from faultline.b3_cache import load_cached_b2
    clock = [datetime.now(timezone.utc)]
    monkeypatch.setattr('faultline.b2_progress.utcnow', lambda: clock[0])
    class Limited(FinalReply):
        def complete(self, *args, **kwargs):
            if self.calls == 1:
                self.calls += 1
                raise ModelError('API HTTP status 429; no automatic retry', retry_after_seconds=120,
                                 provider_code='rate_limit_exceeded', rate_limit_bucket='tokens')
            return super().complete(*args, **kwargs)
    out = tmp_path / 'limited'; judge = Limited()
    summary = run_b2(**prepared, output=out, execute=True, client=judge, model='fixture', input_rate=1, output_rate=2)
    assert judge.calls == 2 and summary['not_run'] == 1 and summary['rate_limit_events'] == 1
    rows = [json.loads(x) for x in (out / 'results.jsonl').read_text().splitlines()]
    assert [r['status'] for r in rows] == ['ok', 'error', 'not_run']
    assert rows[1]['usage']['input_tokens'] is None and rows[2]['actual_request_attempts'] == 0
    assert rows[2]['blocked_by'] == 'prior_provider_http_429'
    original = {r['run_id']: (out / (r['run_id'] + '.json')).read_bytes() for r in rows[:2]}
    next_client = FinalReply()
    with pytest.raises(ValueError, match='cooldown'):
        run_b2(**prepared, output=out, execute=True, client=next_client, model='fixture',
                input_rate=1, output_rate=2, resume=True)
    assert next_client.calls == 0
    clock[0] += timedelta(seconds=121)
    resumed = run_b2(**prepared, output=out, execute=True, client=next_client, model='fixture',
                      input_rate=1, output_rate=2, resume=True)
    assert next_client.calls == 1 and resumed['successful'] == 2 and resumed['failures'] == 1
    assert resumed['not_run'] == 0 and resumed['state'] == 'complete_with_errors'
    for rid, data in original.items(): assert (out / (rid + '.json')).read_bytes() == data
    for path in (out / 'b2_cache').glob('*.json'):
        load_cached_b2(run_dir=out, run_id=path.stem, prepared=prepared['prepared'], manifest=prepared['manifest'])


def test_resume_recovers_completed_cache_without_any_model_call(prepared, tmp_path):
    out = tmp_path / 'healthy'; judge = FinalReply()
    run_b2(**prepared, output=out, execute=True, client=judge, model='fixture', input_rate=1, output_rate=2)
    cache = next((out / 'b2_cache').glob('*.json')); data = cache.read_bytes()
    source = out / json.loads(data)['source_artifact']; artifact = source.read_bytes()
    source.unlink(); cache.unlink()
    next_client = FinalReply()
    resumed = run_b2(**prepared, output=out, execute=True, client=next_client, model='fixture',
                      input_rate=1, output_rate=2, resume=True)
    assert next_client.calls == 0 and resumed['successful'] == 3
    assert cache.read_bytes() == data and source.read_bytes() == artifact


def test_interrupted_investigation_is_preserved_and_not_requeried(prepared, tmp_path):
    class Interrupt(FinalReply):
        def complete(self, *args, **kwargs):
            if self.calls == 1: raise KeyboardInterrupt()
            return super().complete(*args, **kwargs)
    out = tmp_path / 'interrupted'
    with pytest.raises(KeyboardInterrupt):
        run_b2(**prepared, output=out, execute=True, client=Interrupt(), model='fixture')
    rows = [json.loads(x) for x in (out / 'results.jsonl').read_text().splitlines()]
    assert [r['status'] for r in rows] == ['ok', 'pending', 'not_run']
    next_client = FinalReply()
    summary = run_b2(**prepared, output=out, execute=True, client=next_client, model='fixture', resume=True)
    assert next_client.calls == 1 and summary['failures'] == 1
    assert len(list((out / 'interrupted').glob('*.json'))) == 1
    rows = [json.loads(x) for x in (out / 'results.jsonl').read_text().splitlines()]
    assert rows[1]['error_type'] == 'InterruptedInvestigation' and rows[1]['usage']['input_tokens'] is None


def test_semantic_failure_and_changed_settings_are_never_retried(prepared, tmp_path):
    class Invalid(FinalReply):
        def complete(self, *args, **kwargs):
            reply = super().complete(*args, **kwargs)
            if self.calls == 1:
                data = json.loads(reply['choices'][0]['message']['content']); data['evidence_ids'] = ['invented']
                reply['choices'][0]['message']['content'] = json.dumps(data)
            return reply
    out = tmp_path / 'invalid'
    run_b2(**prepared, output=out, execute=True, client=Invalid(), model='fixture')
    judge = FinalReply()
    with pytest.raises(ValueError, match='unchanged'):
        run_b2(**prepared, output=out, execute=True, client=judge, model='different-model', resume=True)
    summary = run_b2(**prepared, output=out, execute=True, client=judge, model='fixture', resume=True)
    assert judge.calls == 0 and summary['failures'] == 1


def test_missing_retry_after_uses_fallback_and_changed_cache_blocks_new_calls(prepared, tmp_path):
    from datetime import datetime, timezone, timedelta
    clock = [datetime.now(timezone.utc)]
    # A provider without Retry-After must still stop all subsequent cases.
    class Limited(FinalReply):
        def complete(self, *args, **kwargs):
            if self.calls == 1:
                self.calls += 1
                raise ModelError('API HTTP status 429; no automatic retry')
            return super().complete(*args, **kwargs)
    from unittest.mock import patch
    with patch('faultline.b2_progress.utcnow', lambda: clock[0]):
        out = tmp_path / 'fallback'; first = Limited()
        summary = run_b2(**prepared, output=out, execute=True, client=first, model='fixture')
        assert first.calls == 2
        assert datetime.fromisoformat(summary['blocked_until_utc']) == clock[0] + timedelta(seconds=60)
        cache = next((out / 'b2_cache').glob('*.json'))
        changed = json.loads(cache.read_text()); changed['transcript_sha256'] = 'changed'
        cache.write_text(json.dumps(changed))
        clock[0] += timedelta(seconds=61)
        next_client = FinalReply()
        with pytest.raises(ValueError, match='cache was changed'):
            run_b2(**prepared, output=out, execute=True, client=next_client, model='fixture', resume=True)
        assert next_client.calls == 0
