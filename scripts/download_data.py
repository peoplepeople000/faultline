"""Download pinned files; no Hugging Face account or API key is required."""
import argparse
from pathlib import Path
from faultline.download import download

p = argparse.ArgumentParser()
p.add_argument('--lock', type=Path, default=Path('manifests/source_lock.json'))
p.add_argument('--destination', type=Path, default=Path('data/raw'))
p.add_argument('--cases', nargs='+', help='Omit to download all 90 cases')
p.add_argument('--workers', type=int, default=4)
a = p.parse_args()
print(download(a.lock, a.destination, a.cases, a.workers))
