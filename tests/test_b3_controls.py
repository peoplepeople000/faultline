import json

from faultline.b3_controls import build_controls, run_controls
from faultline.b3_support import gate_assessment
from faultline.model import ModelError


def source(tmp_path):
    folder = tmp_path / 'b2'; folder.mkdir()
    (folder / 'config.json').write_text(json.dumps({'inference': dict(
        model='fixture', base_url='https://api.openai.com/v1', temperature=None, reasoning_effort='none')}))
    return folder


def test_controls_are_private_expectations_and_preview_does_not_call(tmp_path):
    class Forbidden:
        def complete(self, *args, **kwargs): raise AssertionError('No model call allowed')
    folder = tmp_path / 'preview'
    result = run_controls(output=folder, b2_run_dir=source(tmp_path), client=Forbidden())
    assert result['request_attempts'] == 0 and not result['proceed_to_pilot']
    assert result['controls'] == 4
    for p in folder.glob('*positive*.json'):
        content = json.loads(p.read_text())
        assert 'expected_verdicts' not in content['messages'][-1]['content']
        assert content['input_bytes'] <= 14000


def test_control_circuit_stops_after_first_capacity_error(tmp_path):
    class Limited:
        calls = 0
        def complete(self, *args, **kwargs):
            self.calls += 1
            raise ModelError('API HTTP status 429; no automatic retry', provider_code='rate_limit_exceeded',
                             rate_limit_bucket='tokens', retry_after_seconds=60)
    judge = Limited(); folder = tmp_path / 'limited'
    result = run_controls(output=folder, b2_run_dir=source(tmp_path), execute=True, client=judge)
    assert judge.calls == result['request_attempts'] == 1
    assert result['errors'] == 1 and result['not_run'] == 3 and not result['proceed_to_pilot']
    error = json.loads((folder / 'positive_cross_source.json').read_text())
    assert error['provider_retry_after_seconds'] == 60 and error['provider_rate_limit_bucket'] == 'tokens'


def test_positive_fixture_can_pass_production_structural_gate():
    positive = build_controls()[0]
    review = dict(verdict='supported', support_mode='cross_source', supporting_ids=['log-local', 'span-local'],
                  checked_ids=['span-caller'], counter_ids=[], alternative_ids=[], alternative_strength='not_established')
    assert gate_assessment(review, positive['records'], positive['summaries'], 'worker', positive['onset'])[0] == 'supported'


def test_semantic_control_failure_blocks_remaining_calls(tmp_path):
    class AlwaysInsufficient:
        calls = 0
        def complete(self, *args, **kwargs):
            self.calls += 1
            review = dict(verdict='insufficient', support_mode='none', supporting_ids=[], checked_ids=[],
                          counter_ids=[], alternative_ids=[], alternative_strength='not_established',
                          localization='Fixture.', cross_source_check='Fixture.', alternative_check='Fixture.', limitations='Fixture.')
            return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}
    judge = AlwaysInsufficient()
    result = run_controls(output=tmp_path / 'semantic-fail', b2_run_dir=source(tmp_path), execute=True, client=judge)
    assert judge.calls == 1 and result['passed'] == 0 and result['not_run'] == 3
    assert result['errors'] == 0 and not result['proceed_to_pilot']


def test_isolated_control_pass_never_authorizes_a_full_pilot(tmp_path):
    class NegativeFixture:
        def complete(self, *args, **kwargs):
            review = dict(verdict='insufficient', support_mode='none', supporting_ids=[], checked_ids=[],
                          counter_ids=[], alternative_ids=[], alternative_strength='not_established',
                          localization='Fixture.', cross_source_check='Fixture.', alternative_check='Fixture.', limitations='Fixture.')
            return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(review)}}]}
    result = run_controls(output=tmp_path / 'isolated', b2_run_dir=source(tmp_path), execute=True,
                           client=NegativeFixture(), control_names=['negative_normal_only'])
    assert result['all_passed'] is True and result['full_control_set'] is False
    assert result['proceed_to_pilot'] is False and result['request_attempts'] == 1
