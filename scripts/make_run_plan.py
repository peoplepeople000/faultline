"""Build a complete paired plan from an existing frozen case manifest."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.experiment import run_plan
from faultline.prepare import validate_config

p=argparse.ArgumentParser()
p.add_argument('--selection', choices=['pilot','development','held_out'], default='pilot')
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
p.add_argument('--config', type=Path, default=Path('configs/pilot.json'))
p.add_argument('--output', type=Path, default=Path('outputs/run_plan.json'))
a=p.parse_args()
manifest=json.loads(a.manifest.read_text())
config=json.loads(a.config.read_text())
validate_config(config)
plan=run_plan(manifest,config,a.selection)
write_json(a.output,plan)
print(f"Wrote {len(plan['runs'])} planned records; no inference was performed")
