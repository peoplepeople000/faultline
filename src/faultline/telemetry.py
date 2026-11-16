"""Read-only bounded evidence interface for B2 and B3; not an LLM tool adapter."""
import json
import math
from pathlib import Path
import pandas as pd
from .common import digest
from .data import NormalizedCase, canonical_service


def native(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, 'item') else value


class TelemetryView:
    def __init__(self, case: NormalizedCase):
        self._case = case
        self._lookup = {}
        self._indexed = False

    @classmethod
    def open(cls, directory: Path, condition='clean'):
        if condition not in ('clean', 'missing_logs', 'stale_metrics'):
            raise ValueError('Unknown condition')
        case = NormalizedCase.open(directory / 'clean')
        if condition == 'missing_logs':
            case.logs = pd.read_parquet(directory / condition / 'logs.parquet')
        elif condition == 'stale_metrics':
            case.metrics = pd.read_parquet(directory / condition / 'metrics.parquet')
        return cls(case)

    def describe(self):
        """Incident timing is a supplied benchmark hint, not an inferred onset."""
        services = {c.split('_', 1)[0] for c in self._case.metrics if c not in ('timestamp_us','_row')}
        services.update(self._case.logs.service)
        services.update(self._case.traces.service)
        return {**self._case.descriptor(), 'services': sorted(services)}

    def _id(self, source, row, metric=''):
        return 'e_' + digest(f'{self._case.incident_id}:{source}:{int(row)}:{metric}')[:24]

    def _record(self, source, row, metric=''):
        eid = self._id(source, row['_row'], metric)
        if source == 'metrics':
            service, name = metric.split('_', 1)
            result = {'evidence_id': eid, 'source': source, 'timestamp_us': int(row['timestamp_us']),
                      'service': service, 'metric': name, 'value': native(row[metric])}
        else:
            result = {k: native(v) for k, v in row.items() if k != '_row'}
            result.update({'evidence_id': eid, 'source': source})
        return result

    def query(self, source, *, service=None, start_us=None, end_us=None, text=None,
              metric=None, trace_id=None, offset=0, limit=50):
        if source not in ('metrics', 'logs', 'traces'):
            raise ValueError('Unknown telemetry source')
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0:
            raise ValueError('limit must be 1..100 and offset must be a nonnegative integer')
        if start_us is not None and end_us is not None and start_us > end_us:
            raise ValueError('Reversed time window')
        if text is not None and source != 'logs' or metric is not None and source != 'metrics' or trace_id is not None and source != 'traces':
            raise ValueError('Filter is not applicable to this source')
        frame = self._case.frames()[source]
        if start_us is not None:
            frame = frame.loc[frame.timestamp_us >= start_us]
        if end_us is not None:
            frame = frame.loc[frame.timestamp_us <= end_us]
        if service is not None:
            service = canonical_service(service)
        if source == 'metrics':
            cols = sorted(c for c in frame if c not in ('timestamp_us','_row') and
                          (service is None or c.split('_',1)[0] == service) and
                          (metric is None or c.split('_',1)[1] == metric))
            total = len(frame) * len(cols)
            records = []
            if cols:
                for pos in range(offset, min(offset+limit,total)):
                    row = frame.iloc[pos//len(cols)]
                    records.append(self._record(source, row, cols[pos%len(cols)]))
        else:
            if service is not None:
                frame = frame.loc[frame.service == service]
            if text is not None:
                frame = frame.loc[frame.message.str.contains(text, regex=False, na=False)]
            if trace_id is not None:
                frame = frame.loc[frame.traceID == trace_id]
            total = len(frame)
            records = [self._record(source, row) for row in frame.iloc[offset:offset+limit].to_dict('records')]
        return {'records': records, 'total_matching': total,
                'next_offset': offset+len(records) if offset+len(records) < total else None}

    def summarize_metrics(self, service=None):
        """Deterministic per-series pre/post summaries computed on the CURRENT view."""
        frame = self._case.metrics
        if service is not None:
            service = canonical_service(service)
        output = []
        for col in sorted(c for c in frame if c not in ('timestamp_us','_row')):
            if service and col.split('_',1)[0] != service:
                continue
            item = {'service': col.split('_',1)[0], 'metric': col.split('_',1)[1]}
            for label, mask in [('pre', frame.timestamp_us < self._case.incident_time_us),
                                ('post', frame.timestamp_us >= self._case.incident_time_us)]:
                part = frame.loc[mask]
                valid = part.loc[part[col].notna()]
                item[label] = {'count': len(valid), 'missing': int(part[col].isna().sum()),
                               'mean': native(valid[col].mean()), 'min': native(valid[col].min()),
                               'max': native(valid[col].max()), 'max_evidence': None}
                if not valid.empty:
                    row = valid.loc[valid[col].idxmax()]
                    item[label]['max_evidence'] = self._record('metrics', row, col)
            output.append(item)
        return output

    def lookup_evidence(self, evidence_id):
        # Index hashes against existing rows only. Deleted evidence must not resolve.
        if not self._indexed:
            for source, frame in self._case.frames().items():
                cols = [c for c in frame if c not in ('timestamp_us','_row')] if source == 'metrics' else ['']
                for position, row in enumerate(frame['_row']):
                    for col in cols:
                        self._lookup[self._id(source, row, col)] = (source, position, col)
            self._indexed = True
        location = self._lookup.get(evidence_id)
        if location is None:
            return None
        source, position, col = location
        return self._record(source, self._case.frames()[source].iloc[position], col)
