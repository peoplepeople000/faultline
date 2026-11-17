import json
import pytest
from faultline.b1_runner import run_b2
from faultline.common import sha256_file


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
