"""Audit a complete B1 or B2 run, preserving rejected outputs and original replies."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.evaluation import audit_baseline_outputs

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('directory', type=Path)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
a = p.parse_args()
plan = json.loads((a.directory/'plan.json').read_text())
config = json.loads((a.directory/'config.json').read_text())
systems = config['systems']
if len(systems) != 1 or systems[0] not in ('B1', 'B2'):
    p.error('Expected a single B1 or B2 run')
artifacts = [json.loads((a.directory/(r['run_id']+'.json')).read_text()) for r in plan['runs']]
report = audit_baseline_outputs(artifacts, json.loads(a.manifest.read_text()), config,
                                selection=plan['selection'], system=systems[0])
write_json(a.directory/'raw_decision_audit.json', report)
print(json.dumps({k:v for k,v in report.items() if k != 'records'}, indent=2))
