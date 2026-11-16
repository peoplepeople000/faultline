"""Score a complete B1-only run without weakening the paired B2/B3 scorer."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.evaluation import score_b1_results

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('directory', type=Path)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
a = p.parse_args()
rows = [json.loads(line) for line in (a.directory/'results.jsonl').read_text().splitlines() if line.strip()]
config = json.loads((a.directory/'config.json').read_text())
selection = json.loads((a.directory/'plan.json').read_text())['selection']
report = score_b1_results(rows, json.loads(a.manifest.read_text()), config, selection=selection)
write_json(a.directory/'scores.json', report)
print(json.dumps(report, indent=2))
