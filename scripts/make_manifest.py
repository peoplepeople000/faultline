"""Create the locked case split and pilot plan; refuses accidental replacement."""
import json
from pathlib import Path
import pandas as pd
from faultline.common import write_json
from faultline.experiment import build_manifest, run_plan

out = Path('manifests/cases.json')
source = json.loads(Path('configs/source.json').read_text())
manifest = build_manifest(pd.read_parquet('data/raw/cases.parquet'), source['revision'])
if out.exists() and json.loads(out.read_text()) != manifest:
    raise SystemExit('Existing split differs. Do not replace after viewing experimental outcomes.')
write_json(out, manifest)
write_json(Path('manifests/pilot_runs.json'), run_plan(manifest, json.loads(Path('configs/pilot.json').read_text())))
print({split: sum(c['split'] == split for c in manifest['cases']) for split in ('development','held_out')})
print('pilot incidents:', sum(c['pilot'] for c in manifest['cases']))
