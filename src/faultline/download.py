"""Checksum-verified, resumable-by-file downloads from a pinned public snapshot."""
import concurrent.futures
import hashlib
import json
import subprocess
from pathlib import Path
from .common import sha256_file


def verify(path: Path, entry: dict) -> bool:
    if not path.is_file() or path.stat().st_size != entry["size"]:
        return False
    if entry.get("sha256"):
        return sha256_file(path) == entry["sha256"]
    content = path.read_bytes()
    return hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest() == entry["git_blob_sha1"]


def download(lock_path: Path, destination: Path, cases=None, workers=4):
    lock = json.loads(lock_path.read_text())
    if cases is not None and not set(cases).issubset(lock["cases"]):
        raise ValueError("Requested cases are outside the pinned subset")
    entries = [e for e in lock["files"] if e["path"] == "cases.parquet" or
               cases is None or e["path"].split('/')[0] in cases]

    def fetch(entry):
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Unsafe source path")
        target = destination / relative
        if verify(target, entry):
            return "cached"
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        url = f"https://huggingface.co/datasets/{lock['repo_id']}/resolve/{lock['revision']}/{entry['path']}"
        subprocess.run(["curl", "-LsSf", "--retry", "3", "--connect-timeout", "30",
                        "--max-time", "600", url, "-o", str(partial)], check=True)
        if not verify(partial, entry):
            partial.unlink(missing_ok=True)
            raise ValueError(f"Checksum mismatch: {entry['path']}")
        partial.replace(target)
        return "downloaded"

    counts = {"cached": 0, "downloaded": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for status in pool.map(fetch, entries):
            counts[status] += 1
    return counts
