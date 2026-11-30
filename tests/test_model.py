import io
import json
from urllib.error import HTTPError
import pytest
from faultline.model import ChatClient, ModelError


def test_chat_request_has_no_tools_or_private_credentials(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            body = json.loads(request.data)
            assert body['model'] == 'test-model'
            assert body['max_completion_tokens'] == 123
            assert 'tools' not in body and 'temperature' not in body
            assert 'test-key' not in request.data.decode()
            return io.StringIO('{"id":"offline-test"}')
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: Opener())
    client = ChatClient(model='test-model', api_key='test-key')
    assert client.complete([], max_output_tokens=123)['id'] == 'offline-test'


def test_http_failure_does_not_expose_response_or_retry(monkeypatch):
    class Opener:
        calls = 0
        def open(self, *args, **kwargs):
            self.calls += 1
            raise HTTPError('https://secret.example', 429, 'secret', {}, None)
    opener = Opener()
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: opener)
    with pytest.raises(ModelError, match='429') as exc:
        ChatClient(model='m', api_key='key').complete([], max_output_tokens=10)
    assert 'secret' not in str(exc.value) and opener.calls == 1


def test_nonlocal_plain_http_is_rejected():
    with pytest.raises(ValueError):
        ChatClient(model='m', api_key='key', base_url='http://example.com/v1')


def test_explicit_reasoning_effort_reaches_provider(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            body = json.loads(request.data)
            assert body['model'] == 'gpt-6-luna'
            assert body['reasoning_effort'] == 'none'
            return io.StringIO('{}')
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: Opener())
    ChatClient(model='gpt-6-luna', api_key='test', reasoning_effort='none').complete([], max_output_tokens=100)


def test_tool_request_preserves_call_choice_and_disables_parallel_calls(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            body = json.loads(request.data)
            assert body['tools'] == [{'type': 'function'}]
            assert body['tool_choice'] == 'none' and body['parallel_tool_calls'] is False
            return io.StringIO('{}')
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: Opener())
    ChatClient(model='gpt-6-luna', api_key='test', reasoning_effort='none').complete(
        [], max_output_tokens=100, tools=[{'type': 'function'}], tool_choice='none')


def test_explicit_response_schema_is_transmitted(monkeypatch):
    schema = {'type': 'json_schema', 'json_schema': {'name':'test', 'strict':True, 'schema':{}}}
    class Opener:
        def open(self, request, timeout):
            assert json.loads(request.data)['response_format'] == schema
            return io.StringIO('{}')
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: Opener())
    ChatClient(model='gpt-6-luna', api_key='test').complete([], max_output_tokens=100, response_format=schema)


@pytest.mark.parametrize(('code', 'bucket', 'retry', 'expected'), [
    ('rate_limit_exceeded', 'requests', '1728', ('rate_limit_exceeded', 'requests', 1728)),
    ('insufficient_quota', 'insufficient_quota', '0', ('insufficient_quota', None, 0)),
    ('private-error-code', 'private-account', 'private-header', (None, None, None)),
])
def test_error_diagnostics_keep_only_safe_enums_and_numeric_delay(monkeypatch, code, bucket, retry, expected):
    class Opener:
        def open(self, *args, **kwargs):
            body = json.dumps({'error': {'code': code, 'type': bucket, 'message': 'private-secret-body'}}).encode()
            raise HTTPError('https://private-url.example', 429, 'private-reason',
                            {'Retry-After': retry}, io.BytesIO(body))
    monkeypatch.setattr('faultline.model.build_opener', lambda *_: Opener())
    with pytest.raises(ModelError) as exc:
        ChatClient(model='fixture', api_key='test-key').complete([], max_output_tokens=1)
    error = exc.value
    assert (error.provider_code, error.rate_limit_bucket, error.retry_after_seconds) == expected
    assert str(error) == 'API HTTP status 429; no automatic retry'
    assert 'private' not in str(error.__dict__)
