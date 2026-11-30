"""Private runner adapter; never forwards cache or manifest contents to the judge."""
import json
import math
from pathlib import Path
import re
from time import perf_counter

from .b1 import evidence_ids, parse_diagnosis, serialize
from .b3 import verify_diagnosis
from .common import digest, sha256_file
from .contracts import Diagnosis
from .experiment import run_plan
from .telemetry import TelemetryView
from .tools import collect_evidence_ids


def _read_json(path):
    return json.loads(path.read_text())


def _require(check, reason):
    if not check:
        raise ValueError(reason)


def load_cached_b2(*, run_dir, run_id, prepared, manifest, selection='pilot'):
    """Validate a cached run and its bound evidence without opening a model client.

    The returned context is private runner metadata, never a model prompt. This
    also lets the paired runner preflight its entire selection before inference.
    """
    provenance_start = perf_counter()
    run_dir, prepared = Path(run_dir), Path(prepared)
    _require(isinstance(run_id, str) and re.fullmatch(r'r_[0-9a-f]{20}', run_id), 'Invalid B2 run ID')
    config = _read_json(run_dir / 'config.json')
    _require(config['systems'] == ['B2'] and config['inference']['mode'] == 'execute',
             'Expected an executed B2 run directory')
    plan = run_plan(manifest, config, selection)
    matches = [run for run in plan['runs'] if run['run_id'] == run_id]
    _require(len(matches) == 1, 'B2 run outside the expected selection')
    run = matches[0]
    incident, condition = run['incident_id'], run['condition']
    _require(re.fullmatch(r'i_[0-9a-f]{16}', incident), 'Invalid incident ID')
    hashes = {key: plan[key] for key in ('manifest_sha256', 'config_sha256')}

    cache = _read_json(run_dir / 'b2_cache' / (run_id + '.json'))
    view_ref = cache['view_ref']
    _require(cache['schema_version'] == 1 and cache['system'] == 'B2'
             and cache['b2_run_id'] == run_id and all(cache[k] == v for k, v in hashes.items())
             and cache['inference_config'] == config['inference']
             and view_ref['incident_id'] == incident and view_ref['condition'] == condition
             and view_ref['prepared_config_sha256'] == config['prepared_config_sha256'],
             'B2 cache provenance mismatch')

    artifact_name = run_id + '.json'
    _require(cache['source_artifact'] == artifact_name, 'Unexpected B2 artifact filename')
    artifact_path = run_dir / artifact_name
    _require(sha256_file(artifact_path) == cache['source_artifact_sha256'], 'B2 artifact hash mismatch')
    artifact = _read_json(artifact_path)
    _require(artifact['status'] == 'ok' and artifact['system'] == 'B2' and artifact['run_id'] == run_id
             and artifact['incident_id'] == incident and artifact['condition'] == condition
             and all(artifact[k] == v for k, v in hashes.items())
             and all(cache[k] == artifact[k] for k in ('diagnosis', 'usage', 'visible_evidence_ids', 'transcript_sha256'))
             and digest(serialize(artifact['messages'])) == cache['transcript_sha256'],
             'B2 artifact contents do not match the cache')
    packet = artifact['packet']
    _require(artifact['messages'][1] == {'role': 'user', 'content': serialize(packet)}
             and digest(serialize(packet)) == artifact['summary_sha256'],
             'B2 summary does not match the delivered initial packet')
    visible_ids = evidence_ids(packet)
    summaries = [item for item in packet['items'] if item['kind'] == 'metric_summary']
    for message in artifact['messages']:
        if message['role'] == 'tool':
            delivered = json.loads(message['content'])
            visible_ids.update(collect_evidence_ids(delivered))
            summaries.extend(record for record in delivered.get('records', [])
                             if 'pre' in record and 'post' in record)
    _require(sorted(visible_ids) == cache['visible_evidence_ids'], 'B2 visible evidence does not match delivered records')
    final_message = artifact['messages'][-1]
    _require(final_message['role'] == 'assistant'
             and parse_diagnosis(final_message['content'], packet, allowed_evidence=visible_ids).to_dict()
             == cache['diagnosis'], 'B2 cached diagnosis does not match the final reply')

    receipt_path = prepared / 'private' / (incident + '.json')
    _require(sha256_file(receipt_path) == view_ref['receipt_sha256'], 'Prepared receipt hash mismatch')
    receipt = _read_json(receipt_path)
    _require(receipt['incident_id'] == incident and receipt['manifest_sha256'] == hashes['manifest_sha256']
             and receipt['config_sha256'] == view_ref['prepared_config_sha256'], 'Prepared receipt provenance mismatch')
    files = ['clean/incident.json', 'clean/metrics.parquet', 'clean/logs.parquet', 'clean/traces.parquet']
    overlay = {'missing_logs': 'missing_logs/logs.parquet', 'stale_metrics': 'stale_metrics/metrics.parquet'}
    if condition in overlay:
        files.append(overlay[condition])
    directory = prepared / 'evidence' / incident
    for name in files:
        _require(sha256_file(directory / name) == receipt['output_sha256'].get(name), 'Prepared evidence hash mismatch')
    provenance_seconds = perf_counter() - provenance_start

    prices = config['pricing_usd_per_million']
    rates = [prices[key] for key in ('input', 'output')]
    _require(all(value is None or (type(value) in (float, int) and math.isfinite(value) and value >= 0)
                 for value in rates) and (rates[0] is None) == (rates[1] is None), 'Invalid B2 prices')
    return dict(config=config, cache=cache, artifact=artifact, directory=directory,
                visible_ids=visible_ids, summaries=summaries, rates=rates,
                provenance_check_seconds=provenance_seconds)


def verify_cached_b2(*, run_dir, run_id, prepared, manifest, client, selection='pilot'):
    """Review one validated B2 candidate; retain lineage and combined usage.

    The joint runner assigns its frozen shared config hash and B3 run ID.
    Revalidate at use time even if the runner previously preflighted the cache.
    """
    context = load_cached_b2(run_dir=run_dir, run_id=run_id, prepared=prepared,
                             manifest=manifest, selection=selection)
    config, cache = context['config'], context['cache']
    view_ref = cache['view_ref']
    incident, condition = view_ref['incident_id'], view_ref['condition']
    directory, rates = context['directory'], context['rates']
    for key, value in {'model': config['inference']['model'], 'base_url': config['inference']['base_url'].rstrip('/'),
                       'temperature': config['inference']['temperature'],
                       'reasoning_effort': config['inference']['reasoning_effort']}.items():
        _require(getattr(client, key, value) == value, 'Verifier client does not match B2 inference config')

    load_start = perf_counter()
    view = TelemetryView.open(directory, condition=condition)
    _require(view.describe()['incident_id'] == incident, 'Unexpected incident in prepared view')
    load_seconds = perf_counter() - load_start
    diagnosis = Diagnosis(**cache['diagnosis'])
    result = verify_diagnosis(diagnosis, view, context['visible_ids'], client, metric_summaries=context['summaries'],
                              input_rate=rates[0], output_rate=rates[1])
    extra = result['incremental_usage']
    extra['latency_seconds'] += load_seconds
    baseline = cache['usage']
    usage = {key: None if baseline.get(key) is None or value is None else baseline[key] + value
             for key, value in extra.items()}
    result.update(system='B3', incident_id=incident, condition=condition, usage=usage,
                  manifest_sha256=cache['manifest_sha256'], b2_config_sha256=cache['config_sha256'],
                  b2_run_id=run_id, b2_diagnosis=diagnosis.to_dict(),
                  b2_source_artifact_sha256=cache['source_artifact_sha256'],
                  b2_transcript_sha256=cache['transcript_sha256'], view_ref=view_ref,
                  provenance_check_seconds=context['provenance_check_seconds'])
    return result
