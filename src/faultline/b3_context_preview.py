"""Offline input ablation: enrich a B3 packet from already-delivered B2 records.

This module cannot call a model, produce diagnoses, or change the v1 gate.
"""
from collections import deque
import json

from .b1 import serialize
from .b3 import MAX_CITATIONS, MAX_INPUT_BYTES, POLICY_VERSION, SYSTEM_PROMPT, _metric_context, _parent
from .b3_cache import load_cached_b2
from .common import digest
from .contracts import Diagnosis
from .telemetry import TelemetryView


CONTEXT_VERSION = 'b3-delivered-context-preview-v1'
MAX_ADDITIONAL_RECORDS = 6
COMMON_FIELDS = {'evidence_id', 'source', 'service', 'timestamp_us'}
SOURCE_FIELDS = {
    'metrics': {'metric', 'value'},
    'logs': {'raw_service', 'message'},
    'traces': {'raw_service', 'traceID', 'spanID', 'parentSpanID', 'operationName',
               'methodName', 'statusCode', 'duration_us'},
}
TEXT_FIELDS = {'message', 'operationName', 'methodName'}


def delivered_observations(artifact):
    """Read only B2's initial packet and tool replies, excluding assistant text."""
    def walk(node):
        if isinstance(node, dict):
            if node.get('source') in SOURCE_FIELDS and isinstance(node.get('evidence_id'), str):
                yield node
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    yield from walk(artifact['packet'])
    for message in artifact['messages']:
        if message['role'] == 'tool':
            yield from walk(json.loads(message['content']))


def _bound_records(delivered, visible_ids, view, descriptor):
    records = {}
    for delivered_row in delivered:
        eid, source = delivered_row['evidence_id'], delivered_row['source']
        if eid not in visible_ids:
            raise ValueError('Observation was not delivered to B2')
        row = {key: value for key, value in delivered_row.items()
               if key in COMMON_FIELDS | SOURCE_FIELDS[source]}
        if not COMMON_FIELDS <= row.keys() or type(row['timestamp_us']) is not int:
            raise ValueError('Malformed delivered observation')
        if not descriptor['window_start_us'] <= row['timestamp_us'] <= descriptor['window_end_us']:
            raise ValueError('Delivered observation outside bound window')
        current = view.lookup_evidence(eid)
        if current is None:
            raise ValueError('Delivered observation absent from bound view')
        for key, value in row.items():
            expected = current.get(key)
            # Retain the text B2 actually saw, including any existing clipping.
            matches = value == expected
            if key in TEXT_FIELDS and isinstance(value, str) and isinstance(expected, str):
                matches = expected.startswith(value)
            if not matches:
                raise ValueError('Delivered observation differs from bound view')
        clipped = []
        for key in TEXT_FIELDS:
            if isinstance(row.get(key), str):
                if len(row[key]) < len(current.get(key) or '') or len(row[key]) > 500:
                    clipped.append(key)
                row[key] = row[key][:500]
        if clipped:
            row['truncated_fields'] = sorted(clipped)
        records.setdefault(eid, row)
    return records


def build_context_preview(diagnosis, view, delivered, visible_ids, *, metric_summaries=()):
    """Build a bounded preview, never an acceptance or a semantic judgment.

    Selection uses trace identity, series identity and time; no fault labels,
    company/service-specific vocabulary, anomaly threshold or benchmark outcomes.
    """
    descriptor = view.describe()
    records = _bound_records(delivered, visible_ids, view, descriptor)
    cited_ids = list(dict.fromkeys(diagnosis.evidence_ids))
    if not cited_ids or len(cited_ids) > MAX_CITATIONS or any(eid not in records for eid in cited_ids):
        raise ValueError('Original citation set cannot be preserved within the budget')
    if diagnosis.top_service not in descriptor['services']:
        raise ValueError('Candidate absent from bound view')
    originals = {eid: records[eid] for eid in cited_ids}
    onset = descriptor['incident_time_us']
    traces = [row for row in originals.values() if row['source'] == 'traces']
    series = {(row['service'], row['metric']) for row in originals.values() if row['source'] == 'metrics'}
    candidate_sources = {row['source'] for row in originals.values()
                         if row['service'] == diagnosis.top_service and row['timestamp_us'] >= onset}
    metric_names = {metric for service, metric in series if service == diagnosis.top_service}
    summary_anchors = {item['post']['max_evidence']['evidence_id']
                       for item in metric_summaries if item['post'].get('max_evidence') is not None}
    buckets = [[], [], [], []]
    for eid in sorted(set(records) - set(cited_ids)):
        row = records[eid]
        usable = (row.get('value') is not None if row['source'] == 'metrics'
                  else bool((row.get('message') or '').strip()) if row['source'] == 'logs'
                  else row.get('statusCode') is not None or row.get('duration_us') is not None)
        if not usable:
            continue
        distance = min(abs(row['timestamp_us'] - original['timestamp_us']) for original in originals.values())
        if row['source'] == 'traces' and any(_parent(row, peer) or _parent(peer, row) for peer in traces):
            buckets[0].append((distance, eid, 'direct_parent_or_child_of_original_trace'))
        baseline = row['timestamp_us'] < onset and (
            (row['source'] == 'metrics' and (row['service'], row['metric']) in series)
            or (row['source'] == 'traces' and any(
                row['service'] == peer['service'] and bool(row.get('operationName'))
                and row.get('operationName') == peer.get('operationName') for peer in traces)))
        summary_anchor = (row['source'] == 'metrics' and (row['service'], row['metric']) in series
                          and eid in summary_anchors)
        if baseline or summary_anchor:
            buckets[1].append((abs(row['timestamp_us'] - onset), eid,
                               'same_signal_baseline' if baseline else 'already_delivered_summary_anchor'))
        if (row['service'] == diagnosis.top_service and row['timestamp_us'] >= onset
                and row['source'] not in candidate_sources):
            buckets[2].append((distance, eid, 'candidate_complementary_modality'))
        if (row['source'] == 'metrics' and row['service'] != diagnosis.top_service
                and row['metric'] in metric_names and eid in summary_anchors):
            buckets[3].append((distance, eid, 'same_metric_other_service_comparison'))
    queues = []
    for index, bucket in enumerate(buckets):
        seen = set()
        queue = deque()
        for entry in sorted(bucket):
            _, eid, reason = entry
            row = records[eid]
            key = eid
            if index == 1:
                key = (reason, row['source'], row['service'], row.get('metric'), row.get('operationName'))
            elif index == 2:
                key = row['source']
            if key not in seen:
                queue.append(entry)
                seen.add(key)
        queues.append(queue)
    chosen = dict(originals)
    additions, skipped = [], []

    def messages_for_current_selection():
        packet = {'candidate': diagnosis.top_service, 'incident_time_us': onset,
                  'original_b2_citation_ids': cited_ids,
                  'additional_context_ids': [eid for eid in chosen if eid not in originals],
                  'cited_observations': list(originals.values()),
                  'additional_observations': [row for eid, row in chosen.items() if eid not in originals]}
        comparisons = _metric_context(chosen, metric_summaries)
        if comparisons:
            packet['metric_comparisons'] = comparisons
        return [{'role': 'system', 'content': SYSTEM_PROMPT}, {'role': 'user', 'content': serialize(packet)}]

    messages = messages_for_current_selection()
    original_bytes = len(serialize(messages).encode('utf-8'))
    if original_bytes <= MAX_INPUT_BYTES:
        remaining = min(MAX_ADDITIONAL_RECORDS, MAX_CITATIONS - len(originals))
        # Round-robin buckets prevent a large trace family crowding out baselines.
        while remaining and any(queues):
            for queue in queues:
                while queue and queue[0][1] in chosen:
                    queue.popleft()
                if not queue or not remaining:
                    continue
                _, eid, reason = queue.popleft()
                chosen[eid] = records[eid]
                trial = messages_for_current_selection()
                if len(serialize(trial).encode('utf-8')) > MAX_INPUT_BYTES:
                    del chosen[eid]
                    skipped.append(eid)
                    continue
                additions.append({'evidence_id': eid, 'selection_reason': reason})
                messages = trial
                remaining -= 1
    size = len(serialize(messages).encode('utf-8'))
    return {'kind': 'input_preview_only', 'context_version': CONTEXT_VERSION,
            'gate_policy_version': POLICY_VERSION, 'model_requests': 0,
            'ready_within_input_budget': size <= MAX_INPUT_BYTES,
            'input_bytes': size, 'input_byte_cap': MAX_INPUT_BYTES,
            'original_citation_ids': cited_ids, 'selected_context': additions,
            'context_skipped_due_to_byte_budget': skipped,
            'delivered_observation_count': len(records), 'messages': messages,
            'prompt_sha256': digest(serialize(messages))}


def preview_cached_context(*, run_dir, run_id, prepared, manifest, selection='pilot'):
    """Preflight original cache/receipt lineage before building model-free inputs."""
    bound = load_cached_b2(run_dir=run_dir, run_id=run_id, prepared=prepared,
                           manifest=manifest, selection=selection)
    cache = bound['cache']
    view = TelemetryView.open(bound['directory'], condition=cache['view_ref']['condition'])
    result = build_context_preview(Diagnosis(**cache['diagnosis']), view,
                                   delivered_observations(bound['artifact']), bound['visible_ids'],
                                   metric_summaries=bound['summaries'])
    result.update(b2_run_id=run_id, b2_source_artifact_sha256=cache['source_artifact_sha256'],
                  b2_transcript_sha256=cache['transcript_sha256'],
                  manifest_sha256=cache['manifest_sha256'], b2_config_sha256=cache['config_sha256'])
    return result
