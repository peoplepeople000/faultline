"""Normalize the pinned RE2-OB Parquet representation without imputing telemetry."""
from dataclasses import dataclass
from pathlib import Path
import json
import numpy as np
import pandas as pd
from .common import incident_id, write_json

ALIASES = {"frontendservice": "frontend"}


def canonical_service(value):
    return ALIASES.get(str(value), str(value))


def required(frame, columns, name):
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"{name}: missing columns {sorted(missing)}")


def integer_time(series, multiplier, name):
    values = pd.to_numeric(series, errors="raise")
    if values.isna().any() or not np.isfinite(values.astype(float)).all():
        raise ValueError(f"{name}: missing/nonfinite timestamp")
    if not (values == np.floor(values)).all():
        raise ValueError(f"{name}: expected integer timestamp")
    result = values.astype('int64') * multiplier
    # RE2-OB contains contemporary UNIX timestamps, not relative or mixed units.
    if not result.between(946684800_000000, 4102444800_000000).all():
        raise ValueError(f"{name}: timestamp unit or range mismatch")
    return result


@dataclass
class NormalizedCase:
    incident_id: str
    incident_time_us: int
    metrics: pd.DataFrame
    logs: pd.DataFrame
    traces: pd.DataFrame

    def frames(self):
        return {"metrics": self.metrics, "logs": self.logs, "traces": self.traces}

    def descriptor(self):
        return {"schema_version": 1, "incident_id": self.incident_id,
                "incident_time_us": self.incident_time_us,
                "window_start_us": int(self.metrics.timestamp_us.min()),
                "window_end_us": int(self.metrics.timestamp_us.max()),
                "time_unit": "unix_microseconds_utc"}

    def save(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        for name, frame in self.frames().items():
            frame.to_parquet(directory / f"{name}.parquet", index=False)
        write_json(directory / 'incident.json', self.descriptor())

    @classmethod
    def open(cls, directory: Path):
        meta = json.loads((directory / 'incident.json').read_text())
        return cls(meta['incident_id'], meta['incident_time_us'],
                   *(pd.read_parquet(directory / f'{name}.parquet') for name in ('metrics', 'logs', 'traces')))


def load_raw(raw_root: Path, case_name: str):
    if Path(case_name).name != case_name or not case_name.startswith('re2ob_'):
        raise ValueError('Expected a single RE2-OB case directory name')
    path = raw_root / case_name
    metrics = pd.read_parquet(path / 'metrics.parquet')
    logs = pd.read_parquet(path / 'logs.parquet')
    traces = pd.read_parquet(path / 'traces.parquet')
    required(metrics, ['time'], 'metrics')
    required(logs, ['timestamp', 'container_name', 'message'], 'logs')
    required(traces, ['startTime', 'startTimeMillis', 'serviceName', 'traceID', 'spanID',
                      'parentSpanID', 'duration', 'statusCode', 'operationName', 'methodName'], 'traces')
    if metrics.empty or logs.empty or traces.empty:
        raise ValueError('RE2-OB core evaluation requires nonempty metrics, logs and traces')
    if logs.container_name.isna().any() or traces.serviceName.isna().any():
        raise ValueError('Missing service identity')
    metric_cols = [c for c in metrics if c != 'time']
    if not metric_cols or any('_' not in c for c in metric_cols):
        raise ValueError('Unexpected metric column convention')
    metrics = metrics.rename(columns={'time': 'timestamp_us'})
    metrics['timestamp_us'] = integer_time(metrics.timestamp_us, 1_000_000, 'metrics')
    if metrics.timestamp_us.duplicated().any():
        raise ValueError('Duplicate metric timestamps')
    for col in metric_cols:
        metrics[col] = pd.to_numeric(metrics[col], errors='raise').replace([np.inf, -np.inf], np.nan)
    logs = logs.rename(columns={'timestamp': 'timestamp_us', 'container_name': 'raw_service'})
    logs['timestamp_us'] = integer_time(logs.timestamp_us, 1_000_000, 'logs')
    logs['service'] = logs.raw_service.map(canonical_service)
    traces = traces.rename(columns={'serviceName': 'raw_service', 'duration': 'duration_us'})
    traces['timestamp_us'] = integer_time(traces.startTime, 1, 'traces')
    millis = integer_time(traces.startTimeMillis, 1000, 'traces millis')
    if not (traces.timestamp_us - millis).between(0, 999).all():
        raise ValueError('Trace microsecond/millisecond timestamps disagree')
    traces['service'] = traces.raw_service.map(canonical_service)
    if traces.duration_us.isna().any() or (traces.duration_us < 0).any():
        raise ValueError('Invalid span duration')
    traces = traces[['timestamp_us', 'service', 'raw_service', 'traceID', 'spanID', 'parentSpanID',
                     'duration_us', 'statusCode', 'operationName', 'methodName']]
    for frame in (metrics, logs, traces):
        frame['_row'] = np.arange(len(frame), dtype=np.int64)
        frame.sort_values(['timestamp_us', '_row'], kind='stable', inplace=True)
        frame.reset_index(drop=True, inplace=True)
    injection = int((path / 'inject_time.txt').read_text().strip()) * 1_000_000
    if not metrics.timestamp_us.min() < injection <= metrics.timestamp_us.max():
        raise ValueError('Injection outside metric coverage or missing pre-fault window')
    return NormalizedCase(incident_id(case_name), injection, metrics, logs, traces)


def validate_case(case: NormalizedCase):
    report = {**case.descriptor(), 'sources': {}}
    for name, frame in case.frames().items():
        report['sources'][name] = {
            'rows': len(frame), 'start_us': int(frame.timestamp_us.min()),
            'end_us': int(frame.timestamp_us.max()),
            'pre_fault_rows': int((frame.timestamp_us < case.incident_time_us).sum()),
            'post_fault_rows': int((frame.timestamp_us >= case.incident_time_us).sum()),
            'null_cells': int(frame.isna().sum().sum()),
            'outside_metric_window': int((~frame.timestamp_us.between(
                case.metrics.timestamp_us.min(), case.metrics.timestamp_us.max())).sum())}
    report['metric_columns'] = len([c for c in case.metrics if c not in ('timestamp_us', '_row')])
    report['services_by_source'] = {
        'metrics': sorted({c.split('_', 1)[0] for c in case.metrics if c not in ('timestamp_us', '_row')}),
        'logs': sorted(case.logs.service.unique().tolist()),
        'traces': sorted(case.traces.service.unique().tolist())}
    return report
