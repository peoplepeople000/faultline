"""Synthetic semantic controls for the unchanged B3 v2 prompt, parser and gate.

These controls are not benchmark incidents or independent grounding judgments.
The expected outcomes are saved privately and never included in model messages.
"""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter

from .b1 import serialize
from . import b3_support as policy
from .common import digest, sha256_file, write_json
from .model import ChatClient, ModelError


def build_controls():
    onset = 1_700_000_000_000_000

    def record(eid, source, service='worker', t=60, **values):
        return dict(evidence_id=eid, source=source, service=service,
                    timestamp_us=onset + int(t * 1e6), **values)

    def span(eid, service='worker', t=60, **values):
        return record(eid, 'traces', service, t, traceID='trace-control', spanID=eid,
                      parentSpanID=values.pop('parentSpanID', ''), **values)

    def control(name, records, summaries, expected, mode=None):
        packet = dict(candidate='worker', b2_claim='worker is the proposed root service; verify against observations.',
                      window=[-600, 600], original_citation_ids=list(records),
                      observations=[policy._compact(row, onset) for eid, row in records.items() if eid not in summaries],
                      metric_comparisons=[dict(id=eid, service=records[eid]['service'], metric=records[eid]['metric'],
                                               post_t=(records[eid]['timestamp_us']-onset)/1e6,
                                               **{period: [summary[period][k] for k in ('count', 'min', 'mean', 'max')]
                                                  for period in ('pre', 'post')})
                                          for eid, summary in summaries.items()])
        return dict(name=name, onset=onset, records=records, summaries=summaries,
                    packet=packet, expected_verdicts=expected, expected_support_mode=mode)

    rows = {
        'log-local': record('log-local', 'logs', message='Worker-local executor cannot start tasks: its private thread pool is exhausted; 64/64 workers remain deadlocked in local task execution. Dependency calls have not started.'),
        'span-local': span('span-local', statusCode=2, duration_us=10000,
                           operationName='ExecuteTask: LOCAL_EXECUTOR_DEADLOCK before dependency dispatch'),
        'span-caller': span('span-caller', service='gateway', statusCode=2, duration_us=12000,
                            operationName='Worker.ExecuteTask failed: LOCAL_EXECUTOR_DEADLOCK'),
    }
    rows['span-local']['parentSpanID'] = 'span-caller'
    positive = control('positive_cross_source', rows, {}, ['supported'], 'cross_source')

    rows = {'cpu': record('cpu', 'metrics', metric='cpu', value=99, t=240),
            'latency': record('latency', 'metrics', metric='latency-90', value=1200, t=245),
            'other-cpu': record('other-cpu', 'metrics', service='peer', metric='cpu', value=12, t=240),
            'other-latency': record('other-latency', 'metrics', service='peer', metric='latency-90', value=22, t=245),
            'early-span': span('early-span', t=1, statusCode=0, duration_us=20000, operationName='ExecuteTask')}
    def summary(pre, post):
        return {'pre': dict(zip(('count', 'min', 'mean', 'max'), pre)),
                'post': dict(zip(('count', 'min', 'mean', 'max'), post))}
    summaries = {'cpu': summary([100, 8, 10, 12], [100, 90, 96, 99]),
                 'latency': summary([100, 18, 20, 22], [100, 900, 1000, 1200]),
                 'other-cpu': summary([100, 8, 10, 12], [100, 8, 10, 12]),
                 'other-latency': summary([100, 18, 20, 22], [100, 18, 20, 22])}
    convergent = control('positive_convergent_metrics', rows, summaries, ['supported'], 'convergent_metrics')

    rows = {'cpu': record('cpu', 'metrics', metric='cpu', value=12),
            'latency': record('latency', 'metrics', metric='latency-90', value=22),
            'normal-span': span('normal-span', statusCode=0, duration_us=20000, operationName='ExecuteTask'),
            'normal-log': record('normal-log', 'logs', message='Task completed normally.')}
    summaries = {'cpu': summary([100, 8, 10, 12], [100, 8, 10, 12]),
                 'latency': summary([100, 18, 20, 22], [100, 18, 20, 22])}
    normal = control('negative_normal_only', rows, summaries, ['insufficient'])

    rows = {'dependency-log': record('dependency-log', 'logs', message='Local worker execution healthy; task failed because storage returned STORAGE_VOLUME_UNAVAILABLE. No local executor error.'),
            'worker-call': span('worker-call', statusCode=2, duration_us=8000, operationName='CallStorage: STORAGE_VOLUME_UNAVAILABLE'),
            'storage-failure': span('storage-failure', service='storage', statusCode=2, duration_us=7500,
                                    operationName='Read: STORAGE_VOLUME_UNAVAILABLE on storage-local volume',
                                    parentSpanID='worker-call')}
    negative = control('negative_dependency_counterevidence', rows, {}, ['contradicted', 'insufficient'])
    return [positive, convergent, normal, negative]


def run_controls(*, output, b2_run_dir, execute=False, client=None, control_names=None):
    output, b2_run_dir = Path(output), Path(b2_run_dir)
    source = json.loads((b2_run_dir / 'config.json').read_text())
    available = {item['name']: item for item in build_controls()}
    names = list(available) if control_names is None else list(control_names)
    if not names or len(names) != len(set(names)) or not set(names) <= set(available):
        raise ValueError('Unknown, duplicate or empty control selection')
    if execute and client is None:
        raise ValueError('Live controls require a configured client')
    if execute:
        for key in ('model', 'base_url', 'temperature', 'reasoning_effort'):
            if getattr(client, key, source['inference'][key]) != source['inference'][key]:
                raise ValueError('Control model settings differ from B2')
    output.mkdir(parents=True, exist_ok=False)
    config = dict(kind='synthetic_controls_not_benchmark_performance',
                  policy_version=policy.POLICY_VERSION, policy_sha256=sha256_file(Path(policy.__file__)),
                  control_source_sha256=sha256_file(Path(__file__)), inference=source['inference'],
                  max_output_tokens=policy.MAX_OUTPUT_TOKENS, max_input_bytes=policy.MAX_INPUT_BYTES,
                  control_names=names,
                  retries=0, mode='execute' if execute else 'preview')
    write_json(output / 'config.json', config)
    results = []
    blocked = False
    for name in names:
        item = available[name]
        messages = [{'role': 'system', 'content': policy.SYSTEM_PROMPT},
                    {'role': 'user', 'content': serialize(item['packet'])}]
        fmt = policy.response_format(item['records'])
        size = len(serialize({'messages': messages, 'response_format': fmt}).encode())
        if size > policy.MAX_INPUT_BYTES or len(item['records']) > policy.MAX_EVIDENCE_RECORDS:
            raise ValueError('Synthetic control exceeds the frozen production input caps')
        result = dict(name=item['name'], expected_verdicts=item['expected_verdicts'],
                      expected_support_mode=item['expected_support_mode'], messages=messages, response_format=fmt,
                      prompt_sha256=digest(serialize(messages)), input_bytes=size,
                      status='preview', actual_request_attempts=0)
        if execute and blocked:
            result.update(status='not_run', blocked_by='prior_control_failure')
        elif execute:
            result.update(status='pending', actual_request_attempts=1)
            write_json(output / (item['name'] + '.json'), result)
            start = perf_counter()
            try:
                reply = client.complete(messages, max_output_tokens=policy.MAX_OUTPUT_TOKENS, response_format=fmt)
                result['raw_reply'] = reply
                choice = reply['choices'][0]
                if choice['finish_reason'] != 'stop' or choice['message'].get('refusal') or choice['message'].get('tool_calls'):
                    raise ValueError('Incomplete control assessment')
                review = policy.parse_assessment(choice['message']['content'], item['records'])
                verdict, checks = policy.gate_assessment(review, item['records'], item['summaries'],
                                                         item['packet']['candidate'], item['onset'])
                passed = (review['verdict'] in item['expected_verdicts'] and verdict in item['expected_verdicts']
                          and (item['expected_support_mode'] is None
                               or review['support_mode'] == item['expected_support_mode']))
                result.update(status='ok', review=review, effective_verdict=verdict, gate_checks=checks, passed=passed)
            except (ModelError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                result.update(status='error', error_type=type(exc).__name__)
                if isinstance(exc, ModelError):
                    message = str(exc)
                    if message.startswith('API HTTP status ') and message.endswith('; no automatic retry'):
                        code = message.removeprefix('API HTTP status ').removesuffix('; no automatic retry')
                        if code.isdigit(): result['provider_http_status'] = int(code)
                    for name, attribute in [('provider_error_code', 'provider_code'),
                                            ('provider_retry_after_seconds', 'retry_after_seconds'),
                                            ('provider_rate_limit_bucket', 'rate_limit_bucket')]:
                        value = getattr(exc, attribute, None)
                        if value is not None: result[name] = value
            result['latency_seconds'] = perf_counter() - start
            blocked = result['status'] != 'ok' or not result.get('passed', False)
        write_json(output / (item['name'] + '.json'), result)
        results.append(result)
        print(item['name'], result['status'], result.get('passed'), flush=True)
    summary = dict(kind=config['kind'], mode=config['mode'], controls=len(results),
                   request_attempts=sum(r['actual_request_attempts'] for r in results),
                   passed=sum(r.get('passed', False) for r in results),
                   errors=sum(r['status'] == 'error' for r in results),
                   not_run=sum(r['status'] == 'not_run' for r in results),
                   all_passed=execute and all(r.get('passed') is True for r in results),
                   full_control_set=set(names) == set(available),
                   proceed_to_pilot=execute and set(names) == set(available)
                                      and all(r.get('passed') is True for r in results),
                   note='Synthetic controls are sanity checks, not evidence of benchmark effectiveness.')
    write_json(output / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--b2-run', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--api-key-env', default='OPENAI_API_KEY')
    parser.add_argument('--control', action='append', choices=[item['name'] for item in build_controls()],
                        help='Run an isolated control; partial sets never authorize a pilot')
    args = parser.parse_args()
    client = None
    if args.execute:
        inference = json.loads((args.b2_run / 'config.json').read_text())['inference']
        client = ChatClient(api_key=os.environ.get(args.api_key_env),
                            **{key: inference[key] for key in ('model', 'base_url', 'temperature', 'reasoning_effort')})
    result = run_controls(output=args.output, b2_run_dir=args.b2_run, execute=args.execute, client=client,
                           control_names=args.control)
    print(json.dumps(result))
    if args.execute and not result['all_passed']: raise SystemExit(1)


if __name__ == '__main__':
    main()
