"""Score actual results JSONL. This command does not call any model."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json, digest
from faultline.evaluation import score_results

p = argparse.ArgumentParser()
p.add_argument('results', type=Path)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
p.add_argument('--config', type=Path, default=Path('configs/pilot.json'))
p.add_argument('--selection', choices=['pilot','development','held_out'], default='pilot')
p.add_argument('--output', type=Path, default=Path('outputs/scores.json'))
a = p.parse_args()
config = json.loads(a.config.read_text())
rows = [json.loads(line) for line in a.results.read_text().splitlines() if line.strip()]
report = score_results(rows, json.loads(a.manifest.read_text()), selection=a.selection,
                       conditions=config['conditions'], seed=config['seed'],
                       expected_config_sha256=digest(json.dumps(config, sort_keys=True)))
write_json(a.output, report)
print(f'Scored {len(rows)} records; wrote {a.output}')
