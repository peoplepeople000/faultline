"""Direct-LLM baseline: deterministic evidence preparation, with no agent tools."""
import json
from collections import deque


SUMMARY_VERSION = 'b1-summary-v1'


def serialize(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def build_summary(view, *, max_bytes=24000, records_per_source=2, max_text_chars=500):
    """Use public current-view methods only; budget the serialized UTF-8 packet.

    Visit services and modalities round-robin. Metrics are ordered by absolute
    relative pre/post mean change within each service. Logs/traces are bounded
    chronological post-onset samples, not exhaustive anomaly detection.
    """
    for name, value in [('max_bytes', max_bytes), ('records_per_source', records_per_source),
                        ('max_text_chars', max_text_chars)]:
        if type(value) is not int or value < 1:
            raise ValueError(f'{name} must be a positive integer')
    desc = view.describe()
    descriptor = {k: desc[k] for k in ('schema_version', 'incident_id', 'incident_time_us',
                                      'window_start_us', 'window_end_us', 'time_unit', 'services')}
    descriptor['services'] = sorted(descriptor['services'])
    packet = {'summary_version': SUMMARY_VERSION, 'incident': descriptor,
              'sampling': 'Bounded deterministic summaries and chronological samples; not all evidence.',
              'items': []}
    if len(serialize(packet).encode()) > max_bytes:
        raise ValueError('Summary budget cannot fit the incident descriptor')
    queues = {source: [] for source in ('metrics', 'logs', 'traces')}
    for service in descriptor['services']:
        metrics = view.summarize_metrics(service)

        def change(item):
            pre, post = item['pre']['mean'], item['post']['mean']
            return abs(post-pre)/max(abs(pre), 1e-9) if pre is not None and post is not None else -1

        metrics.sort(key=lambda x: (-change(x), x['metric']))
        queues['metrics'].append(deque({'kind': 'metric_summary', **m}
                                      for m in metrics[:records_per_source]))
        for source in ('logs', 'traces'):
            records = view.query(source, service=service, start_us=desc['incident_time_us'],
                                 end_us=desc['window_end_us'], limit=min(records_per_source, 100))['records']
            bounded = []
            for record in records:
                copied = dict(record)
                truncated = [k for k, v in copied.items() if isinstance(v, str) and len(v) > max_text_chars]
                # IDs and service names must remain intact for citation validation.
                truncated = [k for k in truncated if k not in ('evidence_id', 'service', 'source')]
                for key in truncated:
                    copied[key] = copied[key][:max_text_chars]
                bounded.append({'kind': 'observation', 'record': copied, 'truncated_fields': truncated})
            queues[source].append(deque(bounded))
    # One item per source and service per round prevents the first service from
    # consuming the entire packet. Oversized items are skipped, never cut JSON.
    for _ in range(records_per_source):
        for index in range(len(descriptor['services'])):
            for source in queues:
                queue = queues[source][index]
                if not queue:
                    continue
                item = queue.popleft()
                packet['items'].append(item)
                if len(serialize(packet).encode()) > max_bytes:
                    packet['items'].pop()
    return packet


def evidence_ids(packet):
    ids = set()
    for item in packet['items']:
        if item['kind'] == 'observation':
            ids.add(item['record']['evidence_id'])
        else:
            for period in ('pre', 'post'):
                record = item[period]['max_evidence']
                if record is not None:
                    ids.add(record['evidence_id'])
    return ids
