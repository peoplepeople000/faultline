# FAULTLINE: data and experiment handoff

Jim Lo's Milestone 3 contribution for Ta-Chun Tai and Siva Srinivas Venigalla.

**Implemented:** pinned RCAEval ingestion, normalized telemetry, reproducible
missing/stale views, grouped splits, evidence access, paired scoring and validation.
**B1 implementation added:** bounded deterministic summaries, a replaceable
single-call model client, strict diagnosis validation, and a preview/execution
runner. Offline tests are not LLM performance results.
**B2 implementation added:** bounded telemetry tools, a Luna tool-calling loop,
shared baseline execution, private trajectories and B3 reuse caches. Real Luna
smoke/pilot runs and failure-driven development changes are recorded separately.
**B3 verifier added:** a same-view cache adapter and a hybrid gate over the
original B2 candidate. See [B3 implementation and handoff](docs/b3_implementation.md).
The `faultline paired` runner integrates cached B2/B3 execution and strict
scoring; the final Milestone 3 team report is not complete.
**First paired pilot completed:** all 30 B3 calls succeeded, but all cases were
judged insufficient and abstained. See [paired results and coverage tradeoffs](docs/b2_b3_luna_paired_pilot_report.md).
**Diagnostic-support v2 candidate:** an opt-in joint assessment adds explicit
alternative checks and separates positive cross-source support from convergent
metrics with other sources checked. It preserves B2, original citations, metric
baseline ranges and timing, and stops on provider rate limits. See
[v2 criteria and safeguards](docs/b3_support_v2.md). The offline suite passes 160
tests and all 30 preview inputs validate. The previously failing request subsequently
succeeded unchanged and all four controls passed. The complete v2 pilot accepted
7/30 (all correct) with zero wrong definitive answers, but all accepts used the
weaker convergent-metrics route, with zero positive cross-source accepts. See
[HTTP diagnosis](docs/b3_http500_diagnosis.md) and
[the measured v2 pilot](docs/b3_support_v2_pilot_report.md).
[Earlier context-trial failures](docs/b3_context_luna_pilot_report.md)
remain preserved, with no claimed improvement from incomplete runs.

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

## B1 direct LLM baseline

After preparing the pilot, inspect B1 inputs without a model or API key:

```bash
faultline b1 --selection pilot --output outputs/b1-preview
```

This creates 30 **preview** records (10 incidents × three conditions), not
diagnoses or accuracy results. Output directories must be new; existing results
are never overwritten. The runner checks prepared-file hashes and their frozen
data configuration before processing any case. The source configuration and
preparation receipts are not changed by inference settings.

The summary uses only `TelemetryView` public methods on the selected condition.
It visits services/modalities round-robin, selects up to two metric series per
service by absolute relative pre/post mean change, and samples the first two
post-onset logs and traces per service within the metric coverage window. Metric
summaries retain pre/post counts, means, extrema and cited maximum observations.
Long observation strings are explicitly marked as truncated. JSON items that do
not fit are omitted intact. The summary is incomplete: chronological sampling,
service ordering, metric ranking and the common window can hide useful evidence.
These are baseline limitations to investigate, not a learned anomaly detector.

The default packet cap is **24,000 UTF-8 bytes**, not 24,000 model tokens. System
instructions and JSON message framing add input beyond this packet. Choose the
packet budget conservatively for the selected model's context limit and record
actual provider usage; no tokenizer or total-token enforcement is claimed here.
`--max-summary-bytes`, `--records-per-source` (per service, maximum 100), and
`--max-output-tokens` are recorded in each run configuration.

The team's initial model is `gpt-6-luna` (the CLI default). For Luna, reasoning
effort defaults explicitly to `none`, keeping the first diagnostic baseline
simple and avoiding implicit provider reasoning defaults. This is a development
choice, not evidence that other settings perform worse. `--reasoning-effort`
overrides it; all choices are recorded. Other models omit effort unless specified.
There is no automatic model fallback.

For a real run, set `OPENAI_API_KEY` privately in your shell. Never commit the
key. To use another key variable, specify `--api-key-env VARIABLE_NAME`.
Only the following explicit flag sends data to the API:

```bash
faultline b1 --execute --model gpt-6-luna --output outputs/b1-luna-run \
  --input-usd-per-million 0.10 --output-usd-per-million 0.50
```

The default endpoint is `https://api.openai.com/v1`; `--base-url` can select a
compatible endpoint. This small standard-library adapter uses Chat Completions
with JSON-object output and `max_completion_tokens`; providers must support that
request shape and report `prompt_tokens`/`completion_tokens`. Compatibility with
every model/provider is not asserted. Temperature is omitted unless explicitly
set with `--temperature`; freeze that choice before held-out evaluation. Request
format reference: [official API documentation](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

The example rates are Luna Standard uncached text rates checked on November 16,
2026; recheck [model pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)
before a later run. Rates remain explicit arguments, so changing models cannot
silently reuse Luna pricing. An environment variable's presence does not establish
valid credentials; an HTTP 401 requires fixing authentication before running a batch.

There is exactly one diagnostic request per incident/condition, with no tools,
automatic retries or JSON repair. Transport errors, incomplete output, missing
usage, unknown services, invalid JSON and citations outside the packet remain
failed records. A definitive answer requires a citation. These mechanical guards
do **not** judge causal support and are not B3 verification. An abstention still
requires a candidate service.

Artifacts in the new output directory:

- `config.json` / `plan.json`: inference settings, frozen data hashes, prompt and
  summary versions, implementation file hashes and B1-only run plan.
- `r_*.json`: exact packet/messages, raw provider reply, diagnosis or failure,
  prompt/summary hashes, provider IDs/model metadata where returned, and usage.
- `results.jsonl`: compact per-run records, including failures.
- `summary.json`: counts and preview/execution mode.

Execution latency includes view loading, summary construction and inference;
API latency is also retained separately. B1 model tool calls are zero; deterministic
preprocessing queries are not agent tool calls. Missing usage/cost is unknown,
never fabricated as zero. To estimate cost, supply both `--input-usd-per-million`
and `--output-usd-per-million` using your verified provider rates. This simple
uncached token estimate does not account for cached-token discounts or actual
invoices. Without prices, `estimated_cost_usd` is null and the strict paired
scorer will reject those records.

B1-only JSONL is intentionally not a completed paired evaluation: the existing
scorer requires actual B2/B3 pairs with the same configuration hash. Joint
execution/configuration integration belongs to the next stage; do not insert fake
B2/B3 rows to score B1. Preview and test-double outputs must never appear as real
Milestone 3 results. Execution can send private telemetry to the selected API.

### Completed Luna development pilot

The first full B1 pilot contains 30 real calls, 29 accepted outputs and one
invalid-citation rejection. Read [the results and failure analysis](docs/b1_luna_pilot_report.md)
and [aggregate provenance](docs/results/b1_luna_pilot_v1.json). A raw-decision audit
separates correct candidate selection from citation acceptance; it never repairs
or replaces failed records. Strict scoring remains unchanged.

```bash
# Audit all original decisions, including rejected application outputs.
python scripts/audit_b1_results.py outputs/b1-luna-pilot-v1
# Strict B1 scoring: intentionally rejects this v1 run's failed citation row.
python scripts/score_b1_results.py outputs/b1-luna-pilot-v1
```

These are development findings, not held-out results or evidence of B3 benefit.

## B2 tool using agent

```bash
# Input preview only: no model calls.
faultline b2 --selection pilot --output outputs/b2-preview-new
```

See [B2 implementation and B3 handoff](docs/b2_implementation.md) for budgets,
execution, test scope and the cache contract. B2 uses the same initial summary as
B1, with additional bounded read-only investigation; it has no explicit verifier.
Only successful diagnoses produce B3 caches. All current runs are development runs.
See [the B2 pilot report](docs/b2_luna_pilot_report.md) for actual results and limits.

## What teammates implement next

Ta-Chun: support review handoff, preserve paired provenance, and integrate measured
findings into the team report. The first complete paired pilot is available.
Siva: complete v2 grounding review and analyze withheld answers and the absence
of positive cross-source accepts; assess the weaker metric-support route separately.
Both: decide whether a versioned development revision is justified, freeze policy
before held-out evaluation, and integrate/submit the report. Read the original
TA follow-up checklist in `docs/handoff.md`.

The initial model is Luna. `configs/pilot.json` retains Jim's original data
configuration; baseline-specific inference settings are recorded separately in
each output directory. No B2/B3 accuracy gains are claimed.
