import json
from pathlib import Path

import pytest

from faultline.b2_progress import Progress, atomic_text


def settings():
    return {'frozen': True}, {'manifest_sha256': 'manifest', 'config_sha256': 'config',
                              'runs': [{'run_id': 'r_example', 'incident_id': 'i_example', 'condition': 'clean'}]}


def test_terminal_record_and_missing_final_write_are_recovered_without_resampling(tmp_path):
    config, plan = settings(); out = tmp_path / 'batch'
    with Progress(out, config, plan) as store:
        row = store.base(plan['runs'][0]) | {'status': 'ok', 'model_calls': 1, 'diagnosis': {'example': True}}
        store.save(row, terminal=True)
    expected = (out / 'r_example.json').read_bytes()
    (out / 'r_example.json').unlink()  # Crash before materializing the final view.
    with Progress(out, config, plan, resume=True) as store:
        assert store.artifacts['r_example']['status'] == 'ok'
        assert (out / 'r_example.json').read_bytes() == expected


def test_interrupted_request_is_archived_and_becomes_error_not_a_fresh_case(tmp_path):
    config, plan = settings(); out = tmp_path / 'batch'
    with pytest.raises(KeyboardInterrupt):
        with Progress(out, config, plan) as store:
            store.save(store.base(plan['runs'][0]) | {'status': 'pending', 'model_calls': 1,
                                                    'checkpoint': {'phase': 'before_model_request'}})
            raise KeyboardInterrupt()
    old = (out / 'r_example.json').read_bytes()
    with Progress(out, config, plan, resume=True) as store:
        row = store.artifacts['r_example']
        assert row['status'] == 'error' and row['error_type'] == 'InterruptedInvestigation'
        assert row['usage']['input_tokens'] is None
        assert row['actual_request_attempts'] == 1
        assert next((out / 'interrupted').glob('*.json')).read_bytes() == old


@pytest.mark.parametrize('target', ['config', 'completed', 'artifact'])
def test_changed_frozen_or_terminal_records_are_rejected(tmp_path, target):
    config, plan = settings(); out = tmp_path / 'batch'
    with Progress(out, config, plan) as store:
        store.save(store.base(plan['runs'][0]) | {'status': 'ok', 'model_calls': 1}, terminal=True)
    if target == 'config':
        (out / 'config.json').write_text('{}')
    elif target == 'completed':
        next((out / 'completed').rglob('*.json')).write_text('{}')
    else:
        path = out / 'r_example.json'; value = json.loads(path.read_text()); value['model_calls'] = 2
        path.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        with Progress(out, config, plan, resume=True): pass


def test_second_process_cannot_open_active_batch(tmp_path):
    config, plan = settings(); out = tmp_path / 'batch'
    with Progress(out, config, plan):
        with pytest.raises(ValueError, match='Another process'):
            with Progress(out, config, plan, resume=True): pass


def test_atomic_write_failure_keeps_previous_checkpoint(tmp_path, monkeypatch):
    path = tmp_path / 'progress.json'; path.write_text('original')
    def fail(*args): raise OSError('fixture disk error')
    monkeypatch.setattr('faultline.b2_progress.os.replace', fail)
    with pytest.raises(OSError): atomic_text(path, 'replacement')
    assert path.read_text() == 'original'
    assert list(tmp_path.iterdir()) == [path]
