"""Durable B2 batch execution. Resume never resamples a started investigation."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter

from .b1 import build_summary, serialize
from .b2 import infer_b2, initial_messages
from .common import digest, sha256_file
from .telemetry import TelemetryView
from .tools import TOOL_SCHEMAS

POLICY = dict(version='b2-durable-batch-v1', stop_on_http_429=True,
              fallback_cooldown_seconds=60, automatic_retries=0,
              resume='never_resample_started_cases', checkpoint='atomic_per_request_and_tool',
              completed_records='immutable_sha256_seals')
TERMINAL = {'ok', 'error', 'preview'}
HEAVY = {'packet', 'messages', 'raw_response', 'tool_schemas', 'model_requests',
         'model_responses', 'tool_trajectory'}


def utcnow():
    return datetime.now(timezone.utc)


def atomic_text(path, text):
    """A failed write cannot truncate the last committed checkpoint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix='.' + path.name, delete=False) as f:
        temporary = Path(f.name)
        try:
            f.write(text); f.flush(); os.fsync(f.fileno())
            f.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def atomic_json(path, data):
    atomic_text(path, json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + '\n')


class Progress:
    def __init__(self, output, config, plan, *, resume=False):
        self.output, self.config, self.plan, self.resume = Path(output), config, plan, resume
        self.artifacts = {}
        self.lock = None
        self.blocked_until = None

    def base(self, run):
        return dict(run_id=run['run_id'], incident_id=run['incident_id'], condition=run['condition'],
                    system='B2', manifest_sha256=self.plan['manifest_sha256'],
                    config_sha256=self.plan['config_sha256'])

    def fresh(self, run):
        return self.base(run) | dict(status='not_run', model_calls=0, actual_request_attempts=0,
                                    known_token_usage=dict(input_tokens=0, output_tokens=0),
                                    usage=dict(input_tokens=0, output_tokens=0, tool_calls=0,
                                               estimated_cost_usd=0.0, latency_seconds=0.0))

    def __enter__(self):
        if self.resume:
            if not self.output.is_dir(): raise ValueError('No batch to resume')
        else:
            self.output.mkdir(parents=True, exist_ok=False)
        self.lock = (self.output / '.execution.lock').open('a+')
        try:
            try: fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: raise ValueError('Another process owns this batch') from None
            if self.resume:
                self._restore()
            else:
                atomic_json(self.output / 'config.json', self.config)
                atomic_json(self.output / 'plan.json', self.plan)
                for run in self.plan['runs']:
                    row = self.fresh(run)
                    self.artifacts[run['run_id']] = row
                    atomic_json(self.output / (run['run_id'] + '.json'), row)
            self.flush('running')
            return self
        except BaseException:
            self.lock.close(); self.lock = None
            raise

    def _restore(self):
        read = lambda name: json.loads((self.output / name).read_text())
        if read('config.json') != self.config or read('plan.json') != self.plan:
            raise ValueError('Resume requires unchanged code, config, manifest and selection')
        previous = read('progress.json')
        if (previous.get('config_sha256') != self.plan['config_sha256']
                or previous.get('manifest_sha256') != self.plan['manifest_sha256']):
            raise ValueError('Progress provenance mismatch')
        if set(previous.get('run_states', {})) != {run['run_id'] for run in self.plan['runs']}:
            raise ValueError('Progress does not cover the frozen selection')
        blocked = previous.get('blocked_until_utc')
        if blocked and utcnow() < datetime.fromisoformat(blocked):
            raise ValueError('Provider cooldown is still active; read progress.json')
        for run in self.plan['runs']:
            rid = run['run_id']; path = self.output / (rid + '.json')
            seals = list((self.output / 'completed' / rid).glob('*.json'))
            if len(seals) > 1: raise ValueError('Multiple terminal records for one case')
            existing = json.loads(path.read_text()) if path.exists() else None
            if seals:
                sealed = seals[0]
                if sha256_file(sealed) != sealed.stem: raise ValueError('Completed record checksum mismatch')
                row = json.loads(sealed.read_text())
                if row['status'] not in TERMINAL: raise ValueError('Invalid terminal record')
                if any(row.get(key) != value for key, value in self.base(run).items()):
                    raise ValueError('Completed checkpoint provenance mismatch')
                if existing is not None and existing.get('status') in TERMINAL and existing != row:
                    raise ValueError('Completed artifact was changed')
                if existing != row: atomic_json(path, row)  # Recover a final-write crash window.
            else:
                state = previous['run_states'].get(rid, {})
                if existing is None:
                    if state.get('status') != 'not_run' or state.get('model_calls', 0):
                        raise ValueError('Missing checkpoint for a started case')
                    row = self.fresh(run)
                    atomic_json(path, row)
                else:
                    row = existing
                    if row.get('status') in TERMINAL: raise ValueError('Missing completed-record seal')
                    if row.get('status') == 'pending' and max(row.get('model_calls', 0), state.get('model_calls', 0)):
                        # Keep the exact interrupted checkpoint before closing it.
                        raw = path.read_text()
                        atomic_text(self.output / 'interrupted' / (rid + '_' + digest(raw) + '.json'), raw)
                        row = row | dict(status='error', error_type='InterruptedInvestigation',
                                         model_calls=max(row.get('model_calls', 0), state.get('model_calls', 0)),
                                         failure_stage=row.get('checkpoint', {}).get('phase', 'unknown'),
                                         interrupted_checkpoint_sha256=digest(raw))
                        row['usage'] = row.get('usage', {}) | dict(input_tokens=None, output_tokens=None,
                                                                  estimated_cost_usd=None)
                        row['actual_request_attempts'] = row['model_calls']
                        self._seal(row)
                        atomic_json(path, row)
                    elif row.get('status') == 'pending':
                        row = self.fresh(run)  # No request intent was persisted; safe to start.
                        atomic_json(path, row)
                    elif row.get('status') != 'not_run' or row.get('model_calls', 0):
                        raise ValueError('Invalid unstarted case')
            if any(row.get(key) != value for key, value in self.base(run).items()):
                raise ValueError('Case checkpoint provenance mismatch')
            self.artifacts[rid] = row

    def _seal(self, row):
        raw = json.dumps(row, indent=2, sort_keys=True, allow_nan=False) + '\n'
        directory = self.output / 'completed' / row['run_id']
        path = directory / (digest(raw) + '.json')
        existing = list(directory.glob('*.json'))
        if existing and (len(existing) != 1 or existing[0] != path):
            raise ValueError('A started case cannot be replaced by another attempt')
        if not path.exists(): atomic_text(path, raw)

    def save(self, row, *, terminal=False):
        row = dict(row)
        row['actual_request_attempts'] = row.get('model_calls', 0)
        if terminal: self._seal(row)
        atomic_json(self.output / (row['run_id'] + '.json'), row)
        self.artifacts[row['run_id']] = row
        self.flush('running', current=row['run_id'], results=terminal)

    def pause_for_rate_limit(self, row):
        seconds = row.get('provider_retry_after_seconds', POLICY['fallback_cooldown_seconds'])
        self.blocked_until = (utcnow() + timedelta(seconds=seconds)).isoformat()
        for rid, waiting in list(self.artifacts.items()):
            if waiting['status'] == 'not_run':
                self.artifacts[rid] = waiting | {'blocked_by': 'prior_provider_http_429'}
                atomic_json(self.output / (rid + '.json'), self.artifacts[rid])
        self.flush('paused_rate_limit')

    def flush(self, state, *, current=None, results=True):
        counts = Counter(row['status'] for row in self.artifacts.values())
        progress = dict(state=state, updated_at_utc=utcnow().isoformat(), current_run_id=current,
                        manifest_sha256=self.plan['manifest_sha256'], config_sha256=self.plan['config_sha256'],
                        planned=len(self.plan['runs']), counts=dict(counts), blocked_until_utc=self.blocked_until,
                        run_states={rid: {'status': row['status'], 'model_calls': row.get('model_calls', 0)}
                                    for rid, row in self.artifacts.items()})
        atomic_json(self.output / 'progress.json', progress)
        if results:
            compact = [{k: v for k, v in self.artifacts[run['run_id']].items() if k not in HEAVY}
                       for run in self.plan['runs']]
            atomic_text(self.output / 'results.jsonl', ''.join(serialize(row) + '\n' for row in compact))

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type: self.flush('interrupted')
        finally:
            fcntl.flock(self.lock, fcntl.LOCK_UN); self.lock.close()


def cache_record(artifact, config, prepared):
    rid = artifact['run_id']
    return dict(schema_version=1, b2_run_id=rid, system='B2',
                manifest_sha256=artifact['manifest_sha256'], config_sha256=artifact['config_sha256'],
                view_ref=dict(incident_id=artifact['incident_id'], condition=artifact['condition'],
                              prepared_config_sha256=config['prepared_config_sha256'],
                              receipt_sha256=sha256_file(prepared / 'private' / (artifact['incident_id'] + '.json'))),
                diagnosis=artifact['diagnosis'], usage=artifact['usage'], source_artifact=rid + '.json',
                source_artifact_sha256=digest(json.dumps(artifact, indent=2, sort_keys=True, allow_nan=False) + '\n'),
                transcript_sha256=artifact['transcript_sha256'], visible_evidence_ids=artifact['visible_evidence_ids'],
                inference_config=config['inference'])


def run_batch(*, config, plan, prepared, output, selection, execute, client, resume=False):
    prepared, output = Path(prepared), Path(output)
    rates = config['pricing_usd_per_million']
    with Progress(output, config, plan, resume=resume) as store:
        # Check every completed cache before starting any remaining case.
        for old in store.artifacts.values():
            if old['status'] == 'ok':
                expected = cache_record(old, config, prepared)
                path = output / 'b2_cache' / (old['run_id'] + '.json')
                if path.exists() and json.loads(path.read_text()) != expected:
                    raise ValueError('Completed B2 cache was changed')
                if not path.exists(): atomic_json(path, expected)
        for run in plan['runs']:
            if store.artifacts[run['run_id']]['status'] in TERMINAL:
                continue
            artifact = store.base(run) | dict(status='pending', model_calls=0)
            store.save(artifact)
            start = perf_counter()
            view = None
            try:
                view = TelemetryView.open(prepared / 'evidence' / run['incident_id'], run['condition'])
                packet = build_summary(view, max_bytes=config['b1_summary']['max_bytes'],
                                       records_per_source=config['b1_summary']['records_per_source'])
                artifact.update(packet=packet, messages=initial_messages(packet),
                                summary_sha256=digest(serialize(packet)), tool_schemas=TOOL_SCHEMAS)
                store.save(artifact)

                def checkpoint(snapshot):
                    pending = artifact | snapshot
                    pending['usage'] = dict(snapshot['usage'])
                    pending['agent_latency_seconds'] = pending['usage']['latency_seconds']
                    pending['usage']['latency_seconds'] = perf_counter() - start
                    store.save(pending)

                if execute:
                    artifact.update(infer_b2(packet, view, client, **config['b2_budgets'],
                                             max_output_tokens=config['inference']['max_output_tokens'],
                                             constrain_output=config['inference']['constrain_output'],
                                             progress_callback=checkpoint))
                    usage = artifact['usage']
                    artifact['agent_latency_seconds'] = usage['latency_seconds']
                    usage['latency_seconds'] = perf_counter() - start
                    if rates['input'] is not None and all(usage[k] is not None for k in ('input_tokens', 'output_tokens')):
                        usage['estimated_cost_usd'] = (usage['input_tokens'] * rates['input'] + usage['output_tokens'] * rates['output']) / 1e6
                else:
                    artifact['status'] = 'preview'
            except Exception as exc:
                artifact.update(status='error', error_type=type(exc).__name__)
            finally:
                del view
            store.save(artifact, terminal=True)
            artifact = store.artifacts[run['run_id']]
            if artifact['status'] == 'ok':
                atomic_json(output / 'b2_cache' / (run['run_id'] + '.json'), cache_record(artifact, config, prepared))
            print(f"{artifact['status']}: {run['run_id']}", flush=True)
            if artifact.get('provider_http_status') == 429:
                store.pause_for_rate_limit(artifact)
                break
        counts = Counter(row['status'] for row in store.artifacts.values())
        state = ('paused_rate_limit' if store.blocked_until else
                 'complete' if not counts['error'] else 'complete_with_errors')
        store.flush(state)
        summary = dict(mode='execute' if execute else 'preview', selection=selection,
                       original_incidents=len({r['incident_id'] for r in plan['runs']}), records=len(plan['runs']),
                       failures=counts['error'] + counts['not_run'] + counts['pending'],
                       successful=counts['ok'], not_run=counts['not_run'], pending=counts['pending'],
                       status_counts=dict(counts), state=state, blocked_until_utc=store.blocked_until,
                       performance_results=execute, pricing_supplied=rates['input'] is not None, system='B2',
                       actual_request_attempts=sum(r.get('model_calls', 0) for r in store.artifacts.values()),
                       rate_limit_events=sum(r.get('provider_http_status') == 429 for r in store.artifacts.values()),
                       note='Resume only starts untouched cases; failed/interrupted cases remain errors. No automatic retries.')
        atomic_json(output / 'summary.json', summary)
        return summary
