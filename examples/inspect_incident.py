"""Ta-Chun: model-safe data access; replace print with your bounded tool adapter."""
import argparse
import json
from pathlib import Path
from faultline.telemetry import TelemetryView

p = argparse.ArgumentParser()
p.add_argument('directory', type=Path, help='data/prepared/evidence/<incident_id>')
p.add_argument('--condition', choices=['clean','missing_logs','stale_metrics'], default='clean')
a = p.parse_args()
view = TelemetryView.open(a.directory, a.condition)  # condition is runner-only
print(json.dumps(view.describe(), indent=2))
print(json.dumps(view.query('logs', start_us=view.describe()['incident_time_us'], text='error', limit=5), indent=2))
print(json.dumps(view.summarize_metrics('checkoutservice'), indent=2, allow_nan=False))
