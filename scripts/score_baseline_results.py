"""Strictly score a complete successful B1 or B2 run; never exclude failed rows."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.evaluation import score_baseline_results

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('directory', type=Path)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
a = p.parse_args()
config = json.loads((a.directory/'config.json').read_text())
plan = json.loads((a.directory/'plan.json').read_text())
if len(config['systems']) != 1:
    p.error('Expected one baseline system')
rows = [json.loads(x) for x in (a.directory/'results.jsonl').read_text().splitlines() if x.strip()]
report = score_baseline_results(rows, json.loads(a.manifest.read_text()), config,
                                selection=plan['selection'], system=config['systems'][0])
write_json(a.directory/'scores.json', report)
print(json.dumps(report, indent=2))
