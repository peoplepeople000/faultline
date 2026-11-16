# FAULTLINE: data and experiment handoff

Jim Lo's Milestone 3 contribution for Ta-Chun Tai and Siva Srinivas Venigalla.

**Implemented:** pinned RCAEval ingestion, normalized telemetry, reproducible
missing/stale views, grouped splits, evidence access, paired scoring and validation.
**Not implemented:** B1/B2 LLM agents, the B3 semantic verifier, an inference runner,
actual LLM experiments, or the final Milestone 3 report.

## Quick start

Use Python 3.10–3.12 and `curl` (for downloading). Commands below run from this
repository directory. About 1 GB is downloaded; allow at least 4 GB free for a full
working copy and generated data. No API key or Hugging Face account is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pip install --no-build-isolation --no-deps -e .
python -m pytest -q

# Resumes by skipping files with valid content hashes; downloads all 90 cases.
python scripts/download_data.py
python scripts/validate_data.py

# Prepare the 10-incident development pilot (all three evidence conditions).
faultline prepare --selection pilot
```

Alternatively install with `python -m pip install -e '.[dev]'`; this pins core
runtime/test versions but lets pip resolve transitive dependencies. The lock file
records the environment tested for this handoff.

To download only the pilot, use the Python interface from the repository root:

```python
import json
from pathlib import Path
from faultline.download import download
from faultline.experiment import select_cases
manifest = json.loads(Path('manifests/cases.json').read_text())
cases = [r['source_case'] for r in select_cases(manifest, 'pilot')]
download(Path('manifests/source_lock.json'), Path('data/raw'), cases=cases)
```

Full `validate_data.py` expects all 90 cases; use its `--cases` option when only
selected source cases were downloaded. `verify_handoff.py --selection pilot`
validates prepared pilot data without requiring all raw cases.

## First integration examples

Find an opaque incident ID in `manifests/cases.json` with `pilot: true`, or list
`data/prepared/evidence/`. Replace `<incident_id>` below with that ID.

```bash
python examples/inspect_incident.py data/prepared/evidence/<incident_id>
python examples/lookup_evidence.py data/prepared/evidence/<incident_id> --condition stale_metrics
faultline inspect data/prepared/evidence/<incident_id> --condition missing_logs
```

The first example demonstrates agent data access; the second demonstrates verifier
lookup. Neither calls an LLM. The condition/path arguments are runner-only; the
model sees only returned observations.

## Prepare and verify everything

```bash
faultline prepare --selection all
python scripts/verify_handoff.py --selection all
```

Preparation is resumable and verifies existing receipt/file hashes. It refuses to
reuse outputs under different settings. For a changed configuration, supply a new
`--output` directory. Do not edit prepared files manually. To recover an interrupted
incident with missing receipt, remove only that incomplete generated incident
directory and rerun. Raw files are immutable inputs; a failed checksum can be
repaired by rerunning the downloader.

## Team reading order

1. [Handoff and ownership](docs/handoff.md)
2. [Data/API contract](docs/data_contract.md)
3. [Experiment protocol and the two TA concerns](docs/evaluation_protocol.md)
4. [Validation report](docs/validation_report.md)
5. [Jim's report-method contribution](docs/report_notes.md)
6. [Sources and reproducibility](docs/provenance.md)

## Layout

| Path | Purpose |
| --- | --- |
| `src/faultline/` | Data, perturbation, evidence, planning and scoring code |
| `configs/` | Pinned source and pilot settings; inference defaults still need team decisions |
| `manifests/` | Frozen case labels/splits and paired pilot plan; never model-visible |
| `scripts/` | Download, validation, planning and scoring commands |
| `examples/` | Ta-Chun and Siva integration examples |
| `tests/` | Offline synthetic regression tests |
| `docs/` | English handoff, protocol and validation evidence |
| `data/raw/` | Downloaded upstream files; ignored by Git |
| `data/prepared/evidence/` | Normalized clean data and condition overlays; ignored by Git |
| `data/prepared/private/` | Offline perturbation audits and receipts; ignored by Git |
| `outputs/` | Generated validation and future experiment outputs; ignored by Git |

No secrets or large telemetry are tracked. The LLM must not have filesystem access
to the repository or private metadata. The source manifest contains answers because
it serves the offline runner/evaluator, not the model.

## What teammates implement next

Ta-Chun: B1/B2, tool adapters, model integration, trajectories and inference runner.
Siva: verifier policy, B3 integration, reliability/grounding review.
Both: actual paired experiments, failure-driven iteration, report integration and
submission. Read the explicit TA follow-up checklist in `docs/handoff.md`.

Model/provider selection is intentionally unset. Do not interpret proposed inference
budgets as a completed experiment configuration. No accuracy gains are claimed.
