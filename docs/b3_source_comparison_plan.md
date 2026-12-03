# B3 source comparison: implementation and execution plan

December 1, 2026. Max requests completing implementation, integration and B2/B3
inference before a single handoff of complete outputs to Siva for comparison and
analysis. Earlier proposed back-and-forth ownership is superseded. No further
Drive handoff update or teammate message is part of development.

## Scope and stages

1. Implement a separately versioned common support policy and paired source
   packets, with offline tests. Preserve the original v2 module and all old runs.
2. Add durable one-call B3 execution, explicit resume of untouched cases only,
   rate-limit stops, original B2 replay lineage, and fixture integration tests.
3. Run both arms on positive/negative synthetic controls and the fixed 30-view
   development pilot. Inspect protocol/software failures and source leakage;
   any revision stays in development, preserving earlier attempts.
4. Freeze code/config and preflight both arms for all 180 held-out observations,
   then run each arm once using the same immutable B2 caches. Retain every error
   or unrun case. No automatic retries or B1/B2 resampling.
5. Verify outputs and prepare the complete experiment bundle for Siva's final
   comparison, grounding review and failure analysis. No interim handoff.

## Common policy and source intervention

The old support-v2 requirement for a non-metric check is unsuitable as a common
metrics-only acceptance rule. The new common rule will permit either meaningful
convergent candidate-local metric families or positive support across modalities.
The same prompt, schema fields, candidate, metric evidence, interpretation rules,
model/settings and caps apply to both arms. Only visible non-metric evidence and
its corresponding allowed citation IDs differ. Positive cross-source support and
weaker convergent-metric support remain separately labeled.

Each packet uses only already-delivered B2 observations resolved against the same
condition-bound view. Select a common metric packet first: at most three distinct
candidate-local metric families and three competing services, ranked by the
existing per-series relative-change rule. Original cited metrics may remain as
context; they do not gain missing baseline information. Add bounded original and
candidate/competing log/trace observations deterministically to the full-source
arm. Preserve all common metrics; if necessary drop only trailing non-metric
context to fit the 14,000-byte/24-ID cap. No new diagnostic retrieval or labels.

Remove B2's rationale, unreliable-evidence flag, original citation lists and
abstention state from both model packets. The runner privately preserves the
candidate and original abstention. Metrics-only must contain no log/trace record,
text, ID enum or summary derived from those modalities. Metric packet hashes
must match between paired arms, including comparisons and timestamps.

Restrict positive-support citation IDs to usable post-onset records. A metric
qualifies structurally only with a supplied, nonempty, finite pre/post comparison
and a nonzero within-series change. Other metrics remain visible as context or
counterevidence; their absence of a baseline must not invalidate unrelated valid
signals. This eligibility rule is label-free and is not a causal anomaly test.
The model must still judge the selected signals informative, localized and
stronger than the alternatives. Missing evidence or normal spans alone do not
establish contradiction. The gate preserves the candidate and any B2 abstention.

## Controls, freezing and limits

Use the existing synthetic local-failure, convergent-metric, normal-only and
dependency-counterevidence scenarios under both source settings. Metrics-only
must pass its own positive convergent-metric control; removing all non-metric
records from a non-metric-only scenario should instead produce insufficiency.
Control expectations are private, never prompt text. Both arms use one Luna
judge call, effort none, provider-default temperature and 800 output tokens.

All policy development uses development/synthetic evidence. B1/B2 held-out
aggregate outcomes are already known, so record that exposure; do not inspect
individual held-out evidence to tune policy, thresholds or source selection.
Held-out preflight checks structure/provenance/caps only. Once frozen, do not
revise policy in response to held-out accept counts or benchmark accuracy.

The study conditions on the same multimodal B2 candidate; it does not compare
entire metrics-only and multimodal diagnostic pipelines. There are 60 held-out
incidents and 20 service-fault groups, not 180 independent samples. Siva's source
comparison should pair accept/abstain transitions and retain all repetitions and
conditions together when bootstrapping over groups. Record blocked wrong answers,
withheld correct answers, remaining wrong accepts, support modes and incremental
cost/latency; citation validity alone is not grounding.

## Development log

The first live control set (`outputs/b3-source-controls-v1`) stopped after its
third request. Both source-removal/cross-source controls passed. In the positive
metrics-only control, the raw judge said supported and described normal peers as
supporting localization, but placed those same normal peer IDs in `counter_ids`.
The unchanged conservative counterevidence guard therefore returned insufficient.
No API/schema error occurred, and no benchmark inference was started.

Common-source policy v2 clarifies the field roles: normal-peer comparisons belong
in `checked_ids`; `counter_ids` is only affirmative evidence against the candidate,
and `alternative_ids` needs positive evidence for a competing root. Gate logic,
control fixtures, selection rules and numerical caps are unchanged. This is a
development-only prompt revision, not a repair of saved judgments. Preserve v1
controls and input previews; rebuild new snapshots and rerun the full control set.

The v2 control set passed 8/8. Its metrics-only development arm completed all
30 attempts, with 29 valid outputs and one error: a four-element checked-ID list
contained a duplicate ID. The provider finished normally with a valid schema;
the old uniqueness parser rejected it, so scoring remained blocked and the
full-source arm did not start. Preserve this run without repair or exclusions.

Prospective common-source v3 treats citation arrays as sets, retaining raw
assessment JSON and an explicit duplicate-removal annotation. Raw length limits,
field types, ID membership and positive-support eligibility remain enforced;
verdicts/explanations are unchanged. Unique support IDs are counted by the gate,
so repeating one observation cannot create two signals. No evidence is invented
and no model request is retried. New complete development runs are required,
with the same gate, data selection and caps; no held-out inference has occurred.

The v3 controls passed 8/8. Both complete development arms then passed 30/30
outputs, with 60 original judge replies and no failed or retried requests.
Independent software replay checked source removal, identical common metrics,
raw versus canonical assessments, every gate decision, completion seals and
B2 usage reuse. Two development observations had explicitly logged citation
deduplication. This is an integrity result, not human grounding or a benchmark
accuracy claim. The complete code suite passed 211 tests.

## Reproduction and operational behavior

Production modules are `b3_source` (packets/policy), `b3_source_controls`,
`b3_source_runner` and `b3_source_audit`. They add no dependencies and leave old
baseline/verifier modules unchanged. Run from the repository root with `.venv`.
All output directories below are new; existing runs must not be overwritten.

```bash
.venv/bin/python -m faultline.b3_source_controls \
  --b2-run outputs/b2-luna-pilot-v2 --output outputs/b3-source-controls-v3 --execute
.venv/bin/python -m faultline.b3_source_runner prepare \
  --b2-run outputs/b2-luna-pilot-v2 --prepared data/prepared --selection pilot \
  --output outputs/b3-source-development-v3/inputs
# Run once for each ARM: metrics_only and full_source.
.venv/bin/python -m faultline.b3_source_runner run \
  --inputs outputs/b3-source-development-v3/inputs --arm ARM \
  --output outputs/b3-source-development-v3/ARM \
  --controls outputs/b3-source-controls-v3 --execute
.venv/bin/python -m faultline.b3_source_audit \
  --inputs outputs/b3-source-development-v3/inputs \
  --runs outputs/b3-source-development-v3 --output outputs/b3-source-development-v3/audit
```

For held-out, prepare with `--selection held_out`,
`--b2-run outputs/b2-luna-held-out-v1`, `--prepared data/prepared-held-out-v1`
and a fresh held-out input directory. Each execution additionally requires
`--development outputs/b3-source-development-v3`; both pilot arms and matching
controls are validated before paid calls. Omit `--execute` for an offline preview.

Runtime freezes original cache/artifact and both input hashes before calls. The
judge sees candidate plus allowed telemetry only. One request per case is
checkpointed before dispatch and immediately after receiving its raw reply.
The durable store seals completions and prevents concurrent ownership. HTTP 429
stops the arm and sets a shared provider cooldown for both settings. After the
deadline, explicit `--resume` starts only untouched cases; errors/interrupted
requests remain recorded and cannot be resampled. Request counters conservatively
count persisted intent, not proof of provider receipt/billing.

Each arm has 180 source records and its own derived `paired/` projection with
360 B2/B3 rows for the existing strict scorer. B2 is replayed, never called again.
Only incremental verifier usage represents new API work; deployment totals also
include the reused B2 usage. Errors/not-run records block strict scoring without
shrinking the cohort. Source-arm records must not be concatenated as duplicate
B3 labels in the old scorer; Siva's final direct arm comparison pairs by incident,
condition, original B2 lineage and the common-metric packet hash.
