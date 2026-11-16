"""Maintainer-only: create a pinned file inventory before preparing any results."""
import concurrent.futures
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = json.loads((ROOT / "configs/source.json").read_text())
base = "https://huggingface.co/api/datasets/" + source["repo_id"]
revision = source["revision"]


def get(url):
    return json.loads(subprocess.check_output(["curl", "-LsSf", "--retry", "3", "--max-time", "90", url]))


def files(case):
    entries = get(f"{base}/tree/{revision}/{case}")
    return [{"path": e["path"], "size": e["size"],
             "sha256": e.get("lfs", {}).get("oid"), "git_blob_sha1": e["oid"]}
            for e in entries if e["type"] == "file"]


def main():
    entries = get(f"{base}/tree/{revision}")
    cases = sorted(e["path"] for e in entries if e["type"] == "directory" and e["path"].startswith("re2ob_"))
    if len(cases) != 90:
        raise ValueError(f"Expected 90 RE2-OB cases, found {len(cases)}; inspect upstream pagination")
    index = next(e for e in entries if e["path"] == "cases.parquet")
    inventory = [{"path": index["path"], "size": index["size"],
                  "sha256": index.get("lfs", {}).get("oid"), "git_blob_sha1": index["oid"]}]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for batch in pool.map(files, cases):
            inventory.extend(batch)
    result = {**source, "cases": cases, "files": inventory}
    (ROOT / "manifests/source_lock.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"Locked {len(cases)} cases, {len(inventory)} files, {sum(f['size'] for f in inventory):,} bytes")

if __name__ == "__main__":
    main()
