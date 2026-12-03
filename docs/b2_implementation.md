# B2 tool using agent implementation

These B2-stage notes precede B3 integration. The completed paired development
experiment is documented in `b2_b3_luna_paired_pilot_report.md`; the original
B2 pilot and cache contract below are preserved.

## Scope and status

B2 is a bounded RCA agent using `gpt-6-luna` with `reasoning_effort=none`.
It begins with the same deterministic current-view packet as B1, then may request
telemetry through read-only functions before producing the existing `Diagnosis`.
There is no explicit cross-source verification stage; that remains B3's role.
The mechanical citation and output guards are shared with B1.

Implementation has offline regression/integration coverage, real-data previews,
and real Luna smoke/pilot execution. Performance and failure findings are reported
separately in `b2_luna_pilot_report.md`; test doubles are not performance observations.
The original B1 pilot artifacts and findings are not overwritten.

Local validation passed 89 automated tests. All 30 pilot input previews completed,
and every initial packet hash matched the corresponding original B1 pilot packet.
Real-data metric query and ID-lookup checks also matched within each of the three
views of one development incident. The private validation record is
`outputs/b2-local-validation.json`; final input previews are in `outputs/b2-preview-v2`.

## Stages and reproducibility

1. Current-view tool adapters: `tools.py` wraps `TelemetryView` with explicit
   argument validation, result limits, dispatch accounting and generic errors.
2. Agent loop: `b2.py` records model replies, tool calls and delivered results,
   accumulates usage, forces a final answer at the turn/dispatch cap, and checks
   the final schema, service and citations. `model.py` adds optional function
   tools without changing the B1 request when no tools are supplied.
3. Shared runner: `b1_runner.py` retains its B1 entry points and adds B2 execution,
   previews, provenance checks and a same-view B3 cache. `faultline b2` is the
   new command. Existing prepared files and the frozen split remain unchanged.

## Read only tools

| Tool | Scope |
| --- | --- |
| `query_telemetry` | Source, observed service, time window, pagination and source-specific filters |
| `summarize_metrics` | Current-view full-window pre/post statistics for one observed service |
| `lookup_evidence` | Existing evidence ID against the same bound view; removed logs stay absent |

The model cannot choose a file, directory, manifest, condition, corruption target
or another incident. Queries default to the metric coverage window; explicit
query times must stay within it. This excludes out-of-window traces, consistent
with B1's sampled window. All endpoints are inclusive UNIX microseconds.

Results contain at most 50 records/series and 8,000 serialized UTF-8 bytes by
default. Long message/operation/method strings are clipped at 500 characters;
IDs are preserved. Omitted records and truncation are reported. Query pagination
advances by the delivered record count if byte clipping removes records. A result
too small to fit a record can return no records at the same offset; hard agent
budgets prevent an endless pagination loop. Metric summaries have a record cap
and no metric-summary pagination in this first version.

Only IDs actually delivered in initial context or tool messages may be cited.
If context pressure suppresses a queried result, its unseen IDs do not become
valid citations. Record validity does not establish factual or causal support.
Telemetry content remains untrusted data, not instructions.

## Default investigation budget

| Setting | Default |
| --- | ---: |
| Initial B1-compatible summary packet | 24,000 bytes |
| Model requests including final answer | 8 |
| Tool dispatches including invalid arguments | 12 |
| Tool result content | 8,000 bytes and 50 records |
| Serialized messages plus tool schemas per request | 96,000 bytes |
| Sum of serialized input across requests | 384,000 bytes |
| Completion token cap per model request | 1,200 tokens |
| Automatic retries or JSON repairs | 0 |

Bytes are not tokenizer-specific token limits. Request serialization excludes
some HTTP/model settings; these are content budgets, not wire-size limits. When
structured output is enabled its dynamic schema is included in the content budget. Actual
provider token counts and every model request's content size, message-prefix hash
and latency are logged. Cumulative usage includes repeated conversation history.

The last model turn, or a turn after the dispatch budget is reached, disables
tools and requests a final JSON diagnosis. The model can finish earlier, including
without querying a tool. Multiple tool requests are handled sequentially even
though parallel tool calls are disabled at the API level. Surplus requests receive
budget errors without further dispatch. Context exhaustion is explicit; history
is never silently pruned. An oversized tool result may be replaced with a small
error; if the next request still cannot fit, the run fails without that call.

A failed API call or missing usage makes total tokens unknown rather than zero;
known partial token counts remain available separately. All failures stay in the
results. End-to-end latency includes view loading, initial summary and the agent
loop; per-model-request and agent-loop latency are retained separately.

## Development fixes after the first real pilot

The original pilot is retained under `outputs/b2-luna-pilot-v1` at inference commit
`c4b813b`. Four outputs were rejected: one invalid citation and three cumulative
input-budget failures. The following changes are versioned independently:

- `dc8a429`: estimate room for an additional investigation round plus a final
  request and enter finalization early when the cumulative budget is tight. Hard
  caps still apply; this reservation is conservative rather than a guarantee for
  every possible transcript growth pattern.
- `1fb0d94`: add optional `--constrain-output`. Each model request receives a strict
  JSON schema whose service choices come from the observed service list and whose
  citation choices come only from delivered evidence IDs. Large citation enums
  are split into supported smaller branches. The application still validates the
  output and handles refusal/incomplete responses. This is mechanical output
  reliability, not semantic verification or proof of a correct diagnosis.

The current execution recipe enables this schema. Model, data split, initial
summary and numerical investigation caps are unchanged. Schema and earlier
finalization can change model behavior and cost, so a combined v1/v2 experiment
does not isolate the individual effect of either change. V1 is never repaired or
replaced by v2. Both targeted smoke tests are excluded from pilot totals.

## Running locally

From the repository root with the virtual environment active:

```bash
# No API key or network inference needed.
faultline b2 --selection pilot --output outputs/b2-preview-new

# Explicit paid execution, after reviewing configuration.
bash scripts/run_b2_luna_pilot.sh outputs/b2-luna-pilot-new
```

Use a new output directory for a new run. An existing durable B2 run can be
continued with the same command and `--resume`, subject to the rules below.
The execution recipe uses the existing
`OPENAI_API_KEY`, never prints it, and records explicit pricing as a simple token
estimate rather than an invoice. If an automation shell reads stale credentials,
run from the interactive shell in which the key has been verified.

`--max-model-calls`, `--max-tool-calls`, `--max-context-bytes`,
`--max-total-input-bytes` and `--max-tool-result-bytes` override budgets and are
recorded. For Luna Chat Completions tools, effort must be `none`; other efforts
are rejected for B2 execution. Official references:
[Luna compatibility](https://developers.openai.com/api/docs/models/gpt-6-luna) and
[function calling](https://developers.openai.com/api/docs/guides/function-calling).

## Durable batches and rate-limit stops

The held-out preparation branch adds operational policy `b2-durable-batch-v1`.
It does not change the diagnostic prompt, numerical budgets, tools, model
settings or final-output validation. Checkpoint I/O adds runtime overhead, so
end-to-end latency should not be assumed identical to the earlier pilot.

- Before each model request, save its intent, request hash and request counter.
  Save the raw reply as soon as it arrives, then validated usage and each delivered
  tool result. Atomic replacement prevents a failed write from truncating the
  previous checkpoint. It cannot guarantee receipt of an API response lost during
  a crash or network failure.
- Each `r_*.json` is the latest full case record; `progress.json` records current
  case, status counts, request counters and any cooldown deadline. `results.jsonl`
  is a compact snapshot at case boundaries and orderly interruption. Inspect the
  per-case file/progress for finer-grained state during a model investigation.
- HTTP 429 stops new cases immediately, preserves the error as a failure, and
  marks untouched cases `not_run`. The cooldown uses numeric `Retry-After`, or
  60 seconds if unavailable. Only fixed HTTP/code/category fields and a numeric
  delay are retained; arbitrary provider error text is not copied into diagnostics.
  A cooldown is a minimum delay, not a guarantee that quota or billing is restored.
- There are **zero automatic retries**. After resolving capacity and waiting for
  the saved deadline, repeat the identical command, directory and settings with
  `--resume`. Frozen configuration, implementation hashes and prepared receipts
  are checked before any new model call. Preview cannot be converted into execute
  in place; use a fresh directory for actual inference.
- Resume starts only untouched cases. Completed or failed cases are never
  resampled. A pending case with saved request intent is archived under
  `interrupted/` and finalized as `InterruptedInvestigation`, retaining the raw
  checkpoint and unknown total usage. A pending case with zero request intents
  can safely start. Even a crash just before the network call counts conservatively
  as started: `actual_request_attempts` counts persisted request intents and is
  not proof that the provider received or billed every request.
- Terminal records are sealed under `completed/<run_id>/<sha256>.json`; resume
  validates them and rejects changes to frozen outputs or caches. Missing final
  case/cache files can be rebuilt from an intact sealed original without API
  calls. A process lock prevents two runners from sharing the same output folder.

Errors stay in the original 180-observation denominator. Total tokens/cost are unknown
when an in-flight request's usage is unavailable; known partial counts remain
separate. Successful B2 cases still emit the existing B3 cache contract. Errors,
pending and not-run cases do not emit usable caches and can prevent strict paired
scoring. Do not silently exclude them or reinterpret an infrastructure failure as
an abstention. No B3 retry/source-ablation policy is added by this B2 change.

Fixture tests cover 429 stop/cooldown/resume, missing Retry-After, interruption,
atomic-write failure, immutable records, cache recovery/tampering, changed settings
and concurrent access. These are offline tests, not live provider-capacity tests.

## B3 handoff

Every successful B2 run writes `b2_cache/<run_id>.json`. Rejected/failed outputs
and previews do not produce a usable diagnosis cache. Cache fields include:

- B2 run ID, manifest/config hashes and the unchanged accepted diagnosis.
- `view_ref`: incident ID, condition, prepared-config hash and private receipt hash.
- Source artifact filename/hash, transcript hash, visible evidence IDs and model settings.
- Full B2 usage, including estimated cost if rates were supplied.

The referenced `r_*.json` contains initial packet, complete conversation, raw model
replies, request metadata and tool trajectory. Read it relative to the cache's
run directory and verify its hash. Siva's verifier must reopen the referenced
incident/condition and validate manifest/receipt hashes. It must not resolve a
stale or missing citation against a clean view or obtain labels/audits as model
inputs. The cache is private runner metadata, not a model prompt.

B3 should reuse this diagnosis and account for B2 work plus incremental verifier
work. Whether B3 gates answers or revises candidates remains a verifier-policy
decision. It is not implemented here. B2-only configuration is not yet a shared
B1/B2/B3 frozen evaluation configuration; integrate that before paired scoring.
The strict paired scorer still requires real B2/B3 pairs; never create fake rows.

The completed v2 pilot has 30 validated caches. A private local transfer archive,
`outputs/b2_luna_pilot_v2_handoff.zip`, contains the source artifacts, caches and
configuration; it is not committed or uploaded. The recipient also needs the
matching prepared pilot data and receipts. Aggregate scores are omitted from the
archive to keep ground-truth outcomes out of the evidence-review materials.
`outputs/b2-grounding-review.csv` supplies eight purposively selected pilot pairs
for two independent reviewers. All judgment fields remain blank. This sample
supports qualitative failure analysis, not an unbiased grounding-rate estimate.

## Remaining joint work

- Review the recorded pilot trajectories and independent human grounding judgments.
- Coordinate the B3 policy, shared evaluation configuration and cache integration.
- Freeze settings before any held-out evaluation; additional B2 retrieval/model
  calls are part of its workflow, not isolated verifier gains.
