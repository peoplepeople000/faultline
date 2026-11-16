"""Validate every requested raw case; report errors rather than silently skip them."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.data import load_raw, validate_case
from faultline.download import verify

p = argparse.ArgumentParser()
p.add_argument('--raw', type=Path, default=Path('data/raw'))
p.add_argument('--lock', type=Path, default=Path('manifests/source_lock.json'))
p.add_argument('--output', type=Path, default=Path('outputs/data_validation.json'))
p.add_argument('--cases', nargs='+')
a = p.parse_args()
lock = json.loads(a.lock.read_text())
cases = a.cases or lock['cases']
if not set(cases).issubset(lock['cases']):
    p.error('Unknown case requested')
reports, failures = [], []
for name in cases:
    try:
        for entry in lock['files']:
            if entry['path'].startswith(name + '/') and not verify(a.raw / entry['path'], entry):
                raise ValueError('File integrity failure: ' + entry['path'])
        reports.append(validate_case(load_raw(a.raw, name)))
    except Exception as e:
        failures.append({'case': name, 'error': str(e)})
    print(f'Validated {len(reports) + len(failures)}/{len(cases)}', flush=True)
write_json(a.output, {'source_revision': lock['revision'], 'passed': len(reports),
                      'failed': len(failures), 'cases': reports, 'failures': failures})
raise SystemExit(bool(failures))
