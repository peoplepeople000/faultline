"""Paired B2 replay and B3 verification; preview by default, no diagnostic reruns."""
import copy
import json
import os
from pathlib import Path

from .b1 import serialize
from .b3 import MAX_CITATIONS, MAX_INPUT_BYTES, MAX_OUTPUT_TOKENS, POLICY_VERSION, SYSTEM_PROMPT
from .b3_cache import load_cached_b2, verify_cached_b2
from .b3_context_preview import CONTEXT_VERSION, preview_cached_context
from .b3_context_verify import RESPONSE_SCHEMA_VERSION, review_response_format, verify_cached_b2_context
from .common import digest, sha256_file, write_json
from .experiment import run_plan
from .evaluation import score_results
from .model import ChatClient
from . import b3_support

RUNNER_VERSION = 'b2-b3-cache-paired-v1'


def run_paired(*, prepared, manifest, b2_run_dir, output, selection='pilot', execute=False, client=None,
               with_delivered_context=False, strict_review_schema=False, diagnostic_support=False,
               stop_on_rate_limit=False):
    """Preflight every pair, preserve failures, and write to a fresh directory.

    Original B2 artifacts and their config remain untouched. Normalized paired
    rows receive a new shared config hash and explicit original-B2 lineage.
    """
    prepared, b2_run_dir, output = Path(prepared), Path(b2_run_dir), Path(output)
    if diagnostic_support:
        with_delivered_context = strict_review_schema = stop_on_rate_limit = True
    if strict_review_schema and not with_delivered_context:
        raise ValueError('The strict schema ablation requires explicit delivered-context mode')
    if execute and client is None:
        raise ValueError('Execution requires a configured verifier client')
    if output.exists():
        raise FileExistsError('Use a new paired output directory')
    source_config_path = b2_run_dir / 'config.json'
    source_config = json.loads(source_config_path.read_text())
    if source_config.get('systems') != ['B2'] or source_config['inference'].get('mode') != 'execute':
        raise ValueError('Expected an executed B2 source run')
    source_plan = run_plan(manifest, source_config, selection)
    if not source_plan['runs']:
        raise ValueError('Empty paired selection')
    source_config_file_hash = sha256_file(source_config_path)
    replays = []
    for run in source_plan['runs']:
        context = load_cached_b2(run_dir=b2_run_dir, run_id=run['run_id'], prepared=prepared,
                                 manifest=manifest, selection=selection)
        if context['config'] != source_config:
            raise ValueError('B2 config changed during preflight')
        cache = context['cache']
        replays.append(dict(b2_run_id=run['run_id'], incident_id=run['incident_id'], condition=run['condition'],
                            cache_sha256=sha256_file(b2_run_dir / 'b2_cache' / (run['run_id'] + '.json')),
                            source_artifact_sha256=cache['source_artifact_sha256']))
        if with_delivered_context:
            preview = (b3_support.prepare_support(context) if diagnostic_support else
                       preview_cached_context(run_dir=b2_run_dir, run_id=run['run_id'], prepared=prepared,
                                              manifest=manifest, selection=selection))
            if not preview['ready_within_input_budget']:
                raise ValueError('A context packet exceeds the byte budget before inference')
            if strict_review_schema and not diagnostic_support:
                ids = preview['original_citation_ids'] + [r['evidence_id'] for r in preview['selected_context']]
                preview['response_format'] = review_response_format(ids)
                if preview['input_bytes'] + len(serialize(preview['response_format']).encode()) > MAX_INPUT_BYTES:
                    raise ValueError('Context plus response schema exceeds the byte budget')
            replays[-1]['context_preview'] = preview
    if execute:
        for key in ('model', 'base_url', 'temperature', 'reasoning_effort'):
            value = source_config['inference'][key]
            if key == 'base_url':
                value = value.rstrip('/')
            if getattr(client, key, value) != value:
                raise ValueError('Verifier client does not match B2 settings')

    config = copy.deepcopy(source_config)
    config['systems'] = ['B2', 'B3']
    config['paired_execution'] = dict(version=RUNNER_VERSION, mode='execute' if execute else 'preview',
                                      selection=selection, retries=0, b2_is_cached=True)
    if stop_on_rate_limit:
        config['paired_execution']['stop_on_rate_limit'] = True
    config['b2_replay'] = dict(source_config_sha256=source_plan['config_sha256'],
                                source_config_file_sha256=source_config_file_hash, runs=replays)
    config['b3_verifier'] = dict(policy_version=POLICY_VERSION, kind='hybrid_gate_only',
                                 prompt_sha256=digest(SYSTEM_PROMPT), max_citations=MAX_CITATIONS,
                                 max_input_bytes=MAX_INPUT_BYTES, max_output_tokens=MAX_OUTPUT_TOKENS,
                                 max_judge_calls=1, retries=0)
    if with_delivered_context:
        config['b3_verifier']['context_version'] = CONTEXT_VERSION
        config['b3_verifier']['kind'] = 'hybrid_gate_only_with_delivered_context'
        config['b2_replay']['runs'] = [
            {k: v for k, v in replay.items() if k != 'context_preview'} |
            {'context_prompt_sha256': replay['context_preview']['prompt_sha256']} for replay in replays]
        if strict_review_schema:
            config['b3_verifier']['response_schema_version'] = RESPONSE_SCHEMA_VERSION
            for frozen, replay in zip(config['b2_replay']['runs'], replays):
                frozen['context_response_format_sha256'] = digest(serialize(replay['context_preview']['response_format']))
    if diagnostic_support:
        config['b3_verifier'].update(policy_version=b3_support.POLICY_VERSION,
                                     kind='hybrid_joint_diagnostic_support',
                                     prompt_sha256=digest(b3_support.SYSTEM_PROMPT),
                                     max_citations=b3_support.MAX_EVIDENCE_RECORDS,
                                     context_version='joint-visible-evidence-v2',
                                     response_schema_version='joint-support-schema-v2',
                                     max_input_bytes=b3_support.MAX_INPUT_BYTES,
                                     max_output_tokens=b3_support.MAX_OUTPUT_TOKENS)
    config['paired_implementation_sha256'] = {
        name: sha256_file(Path(__file__).with_name(name)) for name in
        ('b3.py', 'b3_cache.py', 'b3_runner.py', 'model.py', 'telemetry.py', 'b1.py',
         'tools.py', 'contracts.py', 'common.py', 'experiment.py', 'evaluation.py')}
    if with_delivered_context:
        config['paired_implementation_sha256'].update({
            name: sha256_file(Path(__file__).with_name(name)) for name in
            ('b3_context_preview.py', 'b3_context_verify.py')})
    if diagnostic_support:
        config['paired_implementation_sha256']['b3_support.py'] = sha256_file(Path(__file__).with_name('b3_support.py'))
    plan = run_plan(manifest, config, selection)
    runs = {(r['incident_id'], r['condition'], r['system']): r for r in plan['runs']}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'config.json', config)
    write_json(output / 'plan.json', plan)
    if with_delivered_context:
        preview_dir = output / 'input_previews'
        preview_dir.mkdir()
        for replay in replays:
            write_json(preview_dir / (replay['b2_run_id'] + '.json'), replay['context_preview'])
    write_json(output / 'source.json', {'b2_run_dir': str(b2_run_dir.resolve()),
                                      'prepared': str(prepared.resolve()),
                                      'note': 'Private runner paths; never model inputs.'})
    failures = 0
    provider_blocked = False
    paired_rows = []
    with (output / 'results.jsonl').open('w') as stream:
        for replay in replays:
            key = (replay['incident_id'], replay['condition'])
            b2_id = replay['b2_run_id']
            cache_path = b2_run_dir / 'b2_cache' / (b2_id + '.json')
            # Freeze both the config and each cache as checked before inference.
            if (sha256_file(source_config_path) != source_config_file_hash
                    or sha256_file(cache_path) != replay['cache_sha256']):
                raise ValueError('B2 source changed after paired preflight')
            cache = json.loads(cache_path.read_text())

            def row_for(system):
                return dict(run_id=runs[(*key, system)]['run_id'], incident_id=key[0], condition=key[1],
                            system=system, manifest_sha256=plan['manifest_sha256'],
                            config_sha256=plan['config_sha256'], b2_run_id=b2_id,
                            b2_config_sha256=cache['config_sha256'],
                            b2_source_artifact_sha256=cache['source_artifact_sha256'])

            b2_row = row_for('B2') | dict(status='ok' if execute else 'preview', replayed=True,
                                         diagnosis=cache['diagnosis'], usage=cache['usage'])
            b3_row = row_for('B3') | {'status': 'pending' if execute else 'preview'}
            write_json(output / (b3_row['run_id'] + '.json'), b3_row)
            if execute and provider_blocked:
                b3_row.update(status='not_run', verdict='unverified', judge_calls=0, actual_request_attempts=0,
                              blocked_by='prior_provider_http_429',
                              incremental_usage={field: 0 for field in ('input_tokens', 'output_tokens', 'tool_calls',
                                                                         'latency_seconds', 'estimated_cost_usd')},
                              usage={field: None for field in ('input_tokens', 'output_tokens', 'tool_calls',
                                                                'latency_seconds', 'estimated_cost_usd')})
            elif execute:
                try:
                    verifier = (b3_support.verify_cached_b2_support if diagnostic_support else
                                verify_cached_b2_context if with_delivered_context else verify_cached_b2)
                    extra_args = ({'expected_prompt_sha256': replay['context_preview']['prompt_sha256']}
                                  if with_delivered_context else {})
                    if strict_review_schema:
                        extra_args.update(strict_review_schema=True,
                                          expected_response_format_sha256=digest(serialize(replay['context_preview']['response_format'])))
                    verified = verifier(run_dir=b2_run_dir, run_id=b2_id, prepared=prepared,
                                         manifest=manifest, client=client, selection=selection, **extra_args)
                    final = verified['diagnosis']
                    if (final['top_service'] != cache['diagnosis']['top_service']
                            or (cache['diagnosis']['abstain'] and not final['abstain'])):
                        raise ValueError('Verifier violated the gate-only policy')
                    b3_row.update(verified)
                    b3_row.update(run_id=runs[(*key, 'B3')]['run_id'], config_sha256=plan['config_sha256'])
                    if stop_on_rate_limit and b3_row.get('provider_http_status') == 429:
                        provider_blocked = True
                except Exception as exc:
                    # Preserve unknown effort rather than treating an unexpected
                    # adapter failure as a free, successfully verified abstention.
                    b3_row.update(status='error', error_type=type(exc).__name__, verdict='unverified',
                                  usage={field: None for field in
                                         ('input_tokens', 'output_tokens', 'tool_calls',
                                          'latency_seconds', 'estimated_cost_usd')})
            failures += b3_row['status'] in ('error', 'not_run')
            for row in (b2_row, b3_row):
                write_json(output / (row['run_id'] + '.json'), row)
                compact = {k: v for k, v in row.items() if k not in ('judge_messages', 'judge_reply')}
                paired_rows.append(compact)
                stream.write(serialize(compact) + '\n')
            stream.flush()
            print(f"{b3_row['status']}: {b3_row['run_id']} ({key[1]}; {b3_row.get('verdict', 'preview')})", flush=True)
    summary = dict(mode='execute' if execute else 'preview', selection=selection, pairs=len(replays),
                   records=2 * len(replays), failures=failures, diagnostic_api_calls=0,
                   performance_results=execute, b2_source_config_sha256=source_plan['config_sha256'],
                   config_sha256=plan['config_sha256'],
                   note='B3 deployment usage includes original B2 plus incremental verification; replay billing is incremental only.')
    if with_delivered_context:
        summary['context_version'] = CONTEXT_VERSION
    if strict_review_schema:
        summary['response_schema_version'] = RESPONSE_SCHEMA_VERSION
    if diagnostic_support:
        summary.update(policy_version=b3_support.POLICY_VERSION, context_version='joint-visible-evidence-v2',
                       response_schema_version='joint-support-schema-v2')
    if stop_on_rate_limit:
        summary['rate_limit_circuit_opened'] = provider_blocked
    if execute:
        verifier_rows = [row for row in paired_rows if row['system'] == 'B3']
        summary['judge_calls'] = (sum(row['judge_calls'] for row in verifier_rows)
                                  if all('judge_calls' in row for row in verifier_rows) else None)
        summary['incremental_usage_totals'] = {}
        for field in ('input_tokens', 'output_tokens', 'tool_calls', 'latency_seconds', 'estimated_cost_usd'):
            values = [row.get('incremental_usage', {}).get(field) for row in verifier_rows]
            summary['incremental_usage_totals'][field] = sum(values) if all(v is not None for v in values) else None
        try:
            scores = score_results(paired_rows, manifest, selection=selection, conditions=config['conditions'],
                                    seed=config['seed'], expected_config_sha256=plan['config_sha256'])
        except ValueError:
            summary['scoring'] = 'blocked: failed records or unknown/invalid usage; no exclusions or repairs'
        else:
            write_json(output / 'scores.json', scores)
            summary['scoring'] = 'complete'
    else:
        summary['scoring'] = 'preview: no performance scores'
    write_json(output / 'summary.json', summary)
    return summary


def add_parser(sub):
    p = sub.add_parser('paired', help='Preview or execute B3 over an unchanged B2 cache selection')
    p.add_argument('--b2-run', type=Path, required=True)
    p.add_argument('--prepared', type=Path, default=Path('data/prepared'))
    p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
    p.add_argument('--selection', choices=['pilot', 'development', 'held_out'], default='pilot')
    p.add_argument('--output', type=Path, required=True, help='New directory; never overwritten')
    p.add_argument('--execute', action='store_true', help='Send cited telemetry to the B2-configured API')
    p.add_argument('--api-key-env', default='OPENAI_API_KEY')
    p.add_argument('--with-delivered-context', action='store_true',
                   help='Separate input ablation: add bounded B2-delivered context, keeping v1 gate criteria')
    p.add_argument('--strict-review-schema', action='store_true',
                   help='Separate response-format ablation enforcing the existing required review fields')
    p.add_argument('--diagnostic-support', action='store_true',
                   help='Explicit v2 joint-evidence policy; strict schema and 429 circuit breaker enabled')
    p.add_argument('--stop-on-rate-limit', action='store_true', help='Keep remaining pairs as not_run after first HTTP 429')


def from_args(args):
    client = None
    if args.execute:
        inference = json.loads((args.b2_run / 'config.json').read_text())['inference']
        client = ChatClient(api_key=os.environ.get(args.api_key_env),
                            **{key: inference[key] for key in ('model', 'base_url', 'temperature', 'reasoning_effort')})
    return run_paired(prepared=args.prepared, manifest=json.loads(args.manifest.read_text()),
                       b2_run_dir=args.b2_run, output=args.output, selection=args.selection,
                       execute=args.execute, client=client,
                       with_delivered_context=getattr(args, 'with_delivered_context', False),
                       strict_review_schema=getattr(args, 'strict_review_schema', False),
                       diagnostic_support=getattr(args, 'diagnostic_support', False),
                       stop_on_rate_limit=getattr(args, 'stop_on_rate_limit', False))
