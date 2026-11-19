"""Small replaceable Chat Completions client; standard library only, no retries."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class ModelError(RuntimeError):
    def __init__(self, message, *, provider_code=None, retry_after_seconds=None, rate_limit_bucket=None):
        super().__init__(message)
        self.provider_code = provider_code if provider_code in (
            'rate_limit_exceeded', 'insufficient_quota', 'billing_hard_limit_reached') else None
        self.rate_limit_bucket = rate_limit_bucket if rate_limit_bucket in ('requests', 'tokens') else None
        self.retry_after_seconds = (retry_after_seconds if type(retry_after_seconds) in (int, float)
                                    and 0 <= retry_after_seconds <= 86400 else None)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ChatClient:
    def __init__(self, *, model, api_key, base_url='https://api.openai.com/v1',
                 temperature=None, reasoning_effort=None, timeout=120):
        url = urlsplit(base_url)
        if url.scheme != 'https' and not (url.scheme == 'http' and url.hostname in ('localhost', '127.0.0.1', '::1')):
            raise ValueError('Use HTTPS or an explicit localhost HTTP endpoint')
        if url.username or url.password or url.query or url.fragment or not url.hostname:
            raise ValueError('Invalid API base URL')
        if not model or not api_key or timeout <= 0:
            raise ValueError('Model, API key and positive timeout are required')
        self.model, self.api_key = model, api_key
        self.base_url, self.temperature, self.timeout = base_url.rstrip('/'), temperature, timeout
        self.reasoning_effort = reasoning_effort

    def complete(self, messages, *, max_output_tokens, tools=None, tool_choice=None, response_format=None):
        payload = {'model': self.model, 'messages': messages,
                   'max_completion_tokens': max_output_tokens,
                   'response_format': response_format if response_format is not None else {'type': 'json_object'}}
        if tools is not None:
            payload['tools'] = tools
            payload['tool_choice'] = tool_choice or 'auto'
            payload['parallel_tool_calls'] = False
        if self.temperature is not None:
            payload['temperature'] = self.temperature
        if self.reasoning_effort is not None:
            payload['reasoning_effort'] = self.reasoning_effort
        req = Request(self.base_url + '/chat/completions',
                      data=json.dumps(payload, allow_nan=False).encode(),
                      headers={'Authorization': 'Bearer ' + self.api_key, 'Content-Type': 'application/json'})
        try:
            with build_opener(NoRedirect()).open(req, timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as exc:
            details = {}
            try:
                body = json.loads(exc.read(65536))
                if isinstance(body, dict) and isinstance(body.get('error'), dict):
                    details = body['error']
            except (ValueError, OSError, AttributeError, TypeError, KeyError):
                pass
            retry = (exc.headers or {}).get('Retry-After', '')
            seconds = float(retry) if isinstance(retry, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', retry) else None
            # Only fixed code/category enums and numeric delay survive. Never save
            # arbitrary messages, account IDs, URLs or the provider's error body.
            raise ModelError(f'API HTTP status {exc.code}; no automatic retry',
                              provider_code=details.get('code'), rate_limit_bucket=details.get('type'),
                              retry_after_seconds=seconds) from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise ModelError('API transport or JSON response failure; no automatic retry') from None
