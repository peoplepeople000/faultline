"""Shared baseline execution; backwards-compatible B1 entry points, preview default."""
import copy
import json
import math
import os
from pathlib import Path
from time import perf_counter
from .b1 import build_summary, infer_b1, messages_for, serialize, PROMPT_VERSION, SUMMARY_VERSION
from .common import digest, sha256_file, write_json
from .experiment import select_cases, run_plan
from .model import ChatClient
from .telemetry import TelemetryView
from .b2 import infer_b2, initial_messages, DEFAULT_BUDGETS, PROMPT_VERSION as B2_PROMPT_VERSION
from .tools import TOOL_SCHEMAS, TOOLS_VERSION


def run_baseline(*, prepared, manifest, source_config, output, selection='pilot',
           execute=False, client=None, model=None, base_url='https://api.openai.com/v1',
           temperature=None, reasoning_effort=None, max_bytes=24000, records_per_source=2,
           max_output_tokens=1200, input_rate=None, output_rate=None, system='B1', agent_options=None,
           constrain_output=False):
    if system not in ('B1', 'B2'):
        raise ValueError('Unsupported baseline system')
    budgets = {**DEFAULT_BUDGETS, **(agent_options or {})}
    if set(budgets) != set(DEFAULT_BUDGETS) or any(type(v) is not int or v < 1 for v in budgets.values()):
        raise ValueError('Invalid B2 budgets')
    if budgets['max_tool_result_bytes'] < 512:
        raise ValueError('Tool result budget must be at least 512 bytes')
    if system == 'B2' and execute and model == 'gpt-6-luna' and reasoning_effort != 'none':
        raise ValueError('Luna Chat Completions tools require reasoning effort none')
    if type(max_output_tokens) is not int or max_output_tokens < 1:
        raise ValueError('Output token cap must be positive')
    if (input_rate is None) != (output_rate is None):
        raise ValueError('Supply both per-million-token prices, or neither')
    for value in (input_rate, output_rate):
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError('Prices must be finite and nonnegative')
    if temperature is not None and (not math.isfinite(temperature) or not 0 <= temperature <= 2):
        raise ValueError('Temperature must be finite and between zero and two')
    if execute and (client is None or not model):
        raise ValueError('Execution requires an explicit model and client')
    if type(max_bytes) is not int or max_bytes < 1 or type(records_per_source) is not int or not 1 <= records_per_source <= 100:
        raise ValueError('Invalid summary budget')
    rows = select_cases(manifest, selection)
    source_hash = digest(json.dumps(source_config, sort_keys=True))
    # Check all selected inputs before any paid call, without modifying receipts.
    for row in rows:
        directory = prepared / 'evidence' / row['incident_id']
        receipt = json.loads((prepared / 'private' / (row['incident_id'] + '.json')).read_text())
        if receipt['manifest_sha256'] != manifest['manifest_sha256'] or receipt['config_sha256'] != source_hash:
            raise ValueError('Prepared data provenance mismatch')
        for filename, expected in receipt['output_sha256'].items():
            if sha256_file(directory / filename) != expected:
                raise ValueError('Prepared evidence integrity mismatch')
    config = copy.deepcopy(source_config)
    config['systems'] = [system]
    config['inference'] = {'model': model, 'base_url': base_url, 'temperature': temperature,
                           'reasoning_effort': reasoning_effort,
                           'max_output_tokens': max_output_tokens, 'retries': 0,
                           'prompt_version': PROMPT_VERSION if system == 'B1' else B2_PROMPT_VERSION,
                           'mode': 'execute' if execute else 'preview'}
    if system == 'B2':
        config['b2_budgets'] = budgets
        config['tools_version'] = TOOLS_VERSION
        config['inference']['constrain_output'] = constrain_output
        config['inference']['final_budget_reservation'] = True
    config['b1_summary'] = {'version': SUMMARY_VERSION, 'max_bytes': max_bytes,
                            'records_per_source': records_per_source, 'max_text_chars': 500}
    config['pricing_usd_per_million'] = {'input': input_rate, 'output': output_rate,
                                       'method': 'uncached token-rate estimate; not an invoice'}
    config['prepared_config_sha256'] = source_hash
    config['implementation_sha256'] = {name: sha256_file(Path(__file__).with_name(name))
                                       for name in ('b1.py', 'b1_runner.py', 'model.py', 'telemetry.py', 'contracts.py')}
    if system == 'B2':
        config['implementation_sha256'].update({name: sha256_file(Path(__file__).with_name(name))
                                                for name in ('b2.py', 'tools.py')})
    plan = run_plan(manifest, config, selection)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'config.json', config)
    write_json(output / 'plan.json', plan)
    failures = 0
    with (output / 'results.jsonl').open('w') as stream:
        for run in plan['runs']:
            artifact = {'run_id': run['run_id'], 'incident_id': run['incident_id'],
                        'condition': run['condition'], 'system': system,
                        'manifest_sha256': plan['manifest_sha256'], 'config_sha256': plan['config_sha256']}
            path = output / (run['run_id'] + '.json')
            start = perf_counter()
            view = None
            try:
                view = TelemetryView.open(prepared / 'evidence' / run['incident_id'], run['condition'])
                packet = build_summary(view, max_bytes=max_bytes, records_per_source=records_per_source)
                artifact.update({'packet': packet, 'messages': messages_for(packet) if system == 'B1' else initial_messages(packet),
                                 'summary_sha256': digest(serialize(packet)), 'status': 'pending'})
                if system == 'B2':
                    artifact['tool_schemas'] = TOOL_SCHEMAS
                write_json(path, artifact)  # Preserve intent if interrupted during the API call.
                if execute:
                    inference = infer_b1(packet, client, max_output_tokens=max_output_tokens) if system == 'B1' else infer_b2(
                        packet, view, client, max_output_tokens=max_output_tokens,
                        constrain_output=constrain_output, **budgets)
                    artifact.update(inference)
                    usage = artifact['usage']
                    artifact['api_latency_seconds' if system == 'B1' else 'agent_latency_seconds'] = usage['latency_seconds']
                    usage['latency_seconds'] = perf_counter() - start
                    if input_rate is not None and all(usage[k] is not None for k in ('input_tokens', 'output_tokens')):
                        usage['estimated_cost_usd'] = (usage['input_tokens']*input_rate + usage['output_tokens']*output_rate)/1e6
                else:
                    artifact['status'] = 'preview'
            except Exception as exc:
                artifact.update({'status': 'error', 'error_type': type(exc).__name__})
            finally:
                del view
            failures += artifact['status'] == 'error'
            write_json(path, artifact)
            if system == 'B2' and artifact['status'] == 'ok':
                # An invalid output must never masquerade as a reusable initial
                # diagnosis. B3 receives a pointer to this exact transcript/view.
                receipt = prepared/'private'/(run['incident_id']+'.json')
                write_json(output/'b2_cache'/(run['run_id']+'.json'), {
                    'schema_version': 1, 'b2_run_id': run['run_id'], 'system': 'B2',
                    'manifest_sha256': plan['manifest_sha256'], 'config_sha256': plan['config_sha256'],
                    'view_ref': {'incident_id': run['incident_id'], 'condition': run['condition'],
                                 'prepared_config_sha256': source_hash, 'receipt_sha256': sha256_file(receipt)},
                    'diagnosis': artifact['diagnosis'], 'usage': artifact['usage'],
                    'source_artifact': path.name, 'source_artifact_sha256': sha256_file(path),
                    'transcript_sha256': artifact['transcript_sha256'],
                    'visible_evidence_ids': artifact['visible_evidence_ids'],
                    'inference_config': config['inference'],
                })
            stream.write(serialize({k: v for k, v in artifact.items()
                                    if k not in ('packet', 'messages', 'raw_response', 'tool_schemas',
                                                 'model_responses', 'tool_trajectory')}) + '\n')
            stream.flush()
            print(f"{artifact['status']}: {run['run_id']}", flush=True)
    summary = {'mode': 'execute' if execute else 'preview', 'selection': selection,
               'original_incidents': len(rows), 'records': len(plan['runs']), 'failures': failures,
               'performance_results': execute, 'pricing_supplied': input_rate is not None,
               'system': system, 'note': 'Baseline-only artifacts; paired scoring still requires actual B2/B3 results.'}
    write_json(output / 'summary.json', summary)
    return summary


def run_b1(**kwargs):
    return run_baseline(**kwargs)


def run_b2(**kwargs):
    return run_baseline(system='B2', **kwargs)


def add_parser(sub, *, system='B1'):
    p = sub.add_parser(system.lower(), help='Preview or execute the baseline')
    p.add_argument('--prepared', type=Path, default=Path('data/prepared'))
    p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
    p.add_argument('--config', type=Path, default=Path('configs/pilot.json'))
    p.add_argument('--output', type=Path, required=True, help='New directory; never overwritten')
    p.add_argument('--selection', choices=['pilot', 'development', 'held_out'], default='pilot')
    p.add_argument('--execute', action='store_true', help='Actually send telemetry to the configured API')
    p.add_argument('--model', default='gpt-6-luna')
    p.add_argument('--base-url', default='https://api.openai.com/v1')
    p.add_argument('--api-key-env', default='OPENAI_API_KEY')
    p.add_argument('--temperature', type=float, default=None)
    p.add_argument('--reasoning-effort', choices=['none', 'low', 'medium', 'high', 'xhigh', 'max'])
    p.add_argument('--max-summary-bytes', type=int, default=24000)
    p.add_argument('--records-per-source', type=int, default=2)
    p.add_argument('--max-output-tokens', type=int, default=1200)
    p.add_argument('--input-usd-per-million', type=float)
    p.add_argument('--output-usd-per-million', type=float)
    if system == 'B2':
        p.add_argument('--constrain-output', action='store_true', help='Constrain service and citation IDs using a strict JSON schema')
        for name, default in DEFAULT_BUDGETS.items():
            p.add_argument('--'+name.replace('_', '-'), type=int, default=default)


def from_args(a):
    # Freeze a simple non-reasoning starting point for Luna. Other models keep
    # their own defaults unless the operator explicitly selects an effort.
    effort = a.reasoning_effort
    if effort is None and a.model == 'gpt-6-luna':
        effort = 'none'
    client = None
    if a.execute:
        client = ChatClient(model=a.model, api_key=os.environ.get(a.api_key_env),
                            base_url=a.base_url, temperature=a.temperature, reasoning_effort=effort)
    runner = run_b2 if a.command == 'b2' else run_b1
    extra = {'agent_options': {name: getattr(a, name) for name in DEFAULT_BUDGETS},
             'constrain_output': a.constrain_output} if a.command == 'b2' else {}
    return runner(prepared=a.prepared, manifest=json.loads(a.manifest.read_text()),
                  source_config=json.loads(a.config.read_text()), output=a.output, selection=a.selection,
                  execute=a.execute, client=client, model=a.model, base_url=a.base_url,
                  temperature=a.temperature, reasoning_effort=effort, max_bytes=a.max_summary_bytes,
                  records_per_source=a.records_per_source, max_output_tokens=a.max_output_tokens,
                  input_rate=a.input_usd_per_million, output_rate=a.output_usd_per_million, **extra)
