import json
from pathlib import Path
import pytest
from faultline.b1_runner import run_b1
from faultline.b1 import evidence_ids
from faultline.common import digest, incident_id, sha256_file
from faultline.prepare import prepare


@pytest.fixture
def prepared(raw_case, tmp_path):
    root, name = raw_case
    manifest = {'source_revision': 'fixture', 'cases': [{'incident_id': incident_id(name),
        'source_case': name, 'root_cause_service': 'checkoutservice', 'fault': 'cpu',
        'group_id': 'checkoutservice|cpu', 'split': 'development', 'pilot': True}]}
    manifest['manifest_sha256'] = digest(json.dumps(manifest, sort_keys=True))
    lock = {'revision': 'fixture', 'files': [{'path': str(p.relative_to(root)), 'size': p.stat().st_size,
            'sha256': sha256_file(p)} for p in (root/name).iterdir()]}
    config = json.loads(Path('configs/pilot.json').read_text())
    folder = tmp_path/'prepared'
    prepare(root, folder, manifest, lock, config)
    return {'prepared': folder, 'manifest': manifest, 'source_config': config}


def test_preview_never_calls_client_and_refuses_overwrite(prepared, tmp_path):
    class Forbidden:
        def complete(self, *args, **kwargs):
            raise AssertionError('Preview must not call a provider')
    out = tmp_path/'preview'
    result = run_b1(**prepared, output=out, client=Forbidden())
    assert result['records'] == 3 and result['failures'] == 0
    rows = [json.loads(x) for x in (out/'results.jsonl').read_text().splitlines()]
    assert all(r['status'] == 'preview' and 'diagnosis' not in r for r in rows)
    with pytest.raises(FileExistsError):
        run_b1(**prepared, output=out)


def test_execution_preserves_complete_conditions_and_prices(prepared, tmp_path):
    class Fake:
        def complete(self, messages, **kwargs):
            packet = json.loads(messages[1]['content'])
            data = {'top_service': 'checkoutservice', 'abstain': False,
                    'evidence_ids': [sorted(evidence_ids(packet))[0]],
                    'explanation': 'Synthetic test only.', 'unreliable_evidence': False}
            return {'model': 'fixture', 'usage': {'prompt_tokens': 100, 'completion_tokens': 20},
                    'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]}
    out = tmp_path/'execution'
    result = run_b1(**prepared, output=out, execute=True, client=Fake(), model='fixture',
                    input_rate=1, output_rate=2)
    assert result['failures'] == 0
    rows = [json.loads(x) for x in (out/'results.jsonl').read_text().splitlines()]
    assert {r['condition'] for r in rows} == {'clean', 'missing_logs', 'stale_metrics'}
    assert all(r['status'] == 'ok' and r['usage']['tool_calls'] == 0 for r in rows)
    assert all(r['usage']['estimated_cost_usd'] == pytest.approx(.00014) for r in rows)


def test_failures_remain_in_results_and_tampered_inputs_block_calls(prepared, tmp_path):
    class Broken:
        def complete(self, *args, **kwargs):
            raise RuntimeError('secret must not be logged')
    out = tmp_path/'failed'
    result = run_b1(**prepared, output=out, execute=True, client=Broken(), model='fixture')
    assert result['failures'] == 3
    assert len((out/'results.jsonl').read_text().splitlines()) == 3
    assert 'secret' not in (out/'results.jsonl').read_text()
    path = next((prepared['prepared']/'evidence').glob('*/clean/incident.json'))
    path.write_text('{}')
    with pytest.raises(ValueError, match='integrity'):
        run_b1(**prepared, output=tmp_path/'tampered', execute=True, client=Broken(), model='fixture')


@pytest.mark.parametrize('rates', [{'input_rate': 1}, {'input_rate': float('nan'), 'output_rate': 2}])
def test_invalid_pricing_is_rejected_before_creating_output(prepared, tmp_path, rates):
    out = tmp_path/'bad-pricing'
    with pytest.raises(ValueError):
        run_b1(**prepared, output=out, **rates)
    assert not out.exists()


@pytest.mark.parametrize('model,expected_effort', [(None, 'none'), ('another-model', None)])
def test_cli_freezes_luna_effort_without_applying_it_to_other_models(monkeypatch, tmp_path, model, expected_effort):
    import argparse
    from faultline.b1_runner import add_parser, from_args
    parser = argparse.ArgumentParser()
    add_parser(parser.add_subparsers(dest='command'))
    argv = ['b1', '--output', str(tmp_path/'preview')]
    if model is not None:
        argv.extend(['--model', model])
    monkeypatch.setattr('faultline.b1_runner.run_b1', lambda **kwargs: kwargs)
    captured = from_args(parser.parse_args(argv))
    assert captured['reasoning_effort'] == expected_effort
    assert captured['model'] == (model or 'gpt-6-luna')
    assert captured['client'] is None and not captured['execute']
    assert captured['input_rate'] is None and captured['output_rate'] is None
