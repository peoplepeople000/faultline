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
