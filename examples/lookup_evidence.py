"""Siva: mechanical evidence lookup is not a causal-support verdict."""
import argparse
import json
from pathlib import Path
from faultline.telemetry import TelemetryView

p = argparse.ArgumentParser()
p.add_argument('directory', type=Path)
p.add_argument('--condition', choices=['clean','missing_logs','stale_metrics'], default='clean')
p.add_argument('--evidence-id')
a = p.parse_args()
view = TelemetryView.open(a.directory, a.condition)
eid = a.evidence_id or view.query('traces', limit=1)['records'][0]['evidence_id']
print(json.dumps({'requested_evidence_id': eid, 'observation': view.lookup_evidence(eid)}, indent=2))
