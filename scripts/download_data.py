"""Download pinned files; no Hugging Face account or API key is required."""
import argparse
import json
from pathlib import Path
from faultline.download import download
from faultline.experiment import select_cases

p = argparse.ArgumentParser()
p.add_argument('--lock', type=Path, default=Path('manifests/source_lock.json'))
p.add_argument('--destination', type=Path, default=Path('data/raw'))
selection = p.add_mutually_exclusive_group()
selection.add_argument('--cases', nargs='+', help='Explicit source cases; omit to download all 90 cases')
selection.add_argument('--selection', choices=['pilot', 'development', 'held_out', 'all'],
                       help='Use the existing frozen manifest selection')
p.add_argument('--manifest', type=Path, default=Path('manifests/cases.json'))
p.add_argument('--workers', type=int, default=4)
a = p.parse_args()
cases = ([row['source_case'] for row in select_cases(json.loads(a.manifest.read_text()), a.selection)]
         if a.selection else a.cases)
print(download(a.lock, a.destination, cases, a.workers))
