"""Build a provenance-checked B1/B2 table and an unfilled grounding handoff."""
import argparse
import json
from pathlib import Path
from faultline.baseline_report import generate_report

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--b1', type=Path, required=True)
p.add_argument('--b2', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
p.add_argument('--selection', choices=['pilot', 'development', 'held_out'], default='held_out')
if __name__ == '__main__':
    a = p.parse_args()
    report = generate_report(first=a.b1, second=a.b2, output=a.output,
                             manifest=json.loads(a.manifest.read_text()), selection=a.selection)
    print(json.dumps({k: report[k] for k in ('selection', 'input_equivalence', 'strict_scoring', 'pending')}))
