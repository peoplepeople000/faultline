"""Audit raw B1 decisions while preserving every application rejection."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.evaluation import audit_b1_outputs

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('directory', type=Path)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
a = p.parse_args()
plan = json.loads((a.directory/'plan.json').read_text())
artifacts = [json.loads((a.directory/(r['run_id']+'.json')).read_text()) for r in plan['runs']]
report = audit_b1_outputs(artifacts, json.loads(a.manifest.read_text()),
                         json.loads((a.directory/'config.json').read_text()), selection=plan['selection'])
write_json(a.directory/'raw_decision_audit.json', report)
print(json.dumps({k: v for k, v in report.items() if k != 'records'}, indent=2))
