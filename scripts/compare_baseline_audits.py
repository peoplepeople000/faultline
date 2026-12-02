"""Compare original-decision audits on a complete matched frozen selection."""
import argparse
import json
from pathlib import Path
from faultline.common import write_json
from faultline.evaluation import compare_baseline_audits

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('first', type=Path, help='First raw_decision_audit.json')
p.add_argument('second', type=Path, help='Second raw_decision_audit.json')
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
report = compare_baseline_audits(json.loads(a.first.read_text()), json.loads(a.second.read_text()))
write_json(a.output, report)
print(json.dumps(report, indent=2))
