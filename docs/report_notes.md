# Data-method notes for the Milestone 3 report

These notes cover Jim's implemented contribution. They are not the complete
2–3-page report and contain no LLM performance claims. Condense them when merging
with actual baseline, verifier, experiment, failure and iteration findings.

## Implemented data pipeline

We implemented a reproducible offline data pipeline for the 90 RE2–Online Boutique
incidents in RCAEval. The upstream dataset snapshot is pinned by revision, and all
361 required files (the case index and four files per incident) are checked against
upstream content hashes. We normalize metric and log timestamps from seconds to
UNIX microseconds and use microsecond trace start times, cross-checked against the
millisecond field. We preserve missing observations without interpolation and
canonicalize the observed frontend service alias across modalities.

Each observation is addressable by a stable evidence ID through a read-only query
interface. The interface supports bounded time/service queries, literal log search,
trace filtering, current-view metric summaries, and evidence lookup. Ground-truth
labels, source directory names and perturbation metadata remain in the offline
runner, outside model-visible outputs. The known injection time is supplied equally
to all system variants as a benchmark assumption.

## Controlled evidence degradation

For each incident we construct clean, missing-log and stale-metric views. Missing
logs remove a deterministic 25% (rounded down) of post-injection log records across
services. Stale metrics replace finite post-injection values for the labeled root
service with the last finite pre-injection values, preserving observation timestamps
and nulls. Ground truth is used only by the offline corruption generator. This is
a targeted robustness stress test, not a model of the natural frequency or location
of telemetry outages. Other telemetry remains unchanged. Private receipts record
the settings, actual changes and prepared-file checksums.

## Evaluation design

The 90 incidents form 30 service–fault groups with three repetitions each. We keep
groups intact, assigning 10 groups (30 incidents) to development and 20 groups
(60 incidents) to held-out evaluation. A 10-incident development pilot selects one
repetition from each development group. All three evidence conditions are evaluated
on the same incidents; B3 reuses B2's initial diagnosis before applying verification.
The primary analysis is the paired B2/B3 comparison, reporting candidate accuracy,
unsafe definitive diagnoses, coverage, answered-case precision and overhead.
Uncertainty summaries resample whole service–fault groups to retain dependence
among repeated injections and corruption variants. Small subgroup results remain
exploratory. Pilot scores must not be presented as held-out estimates.

## Engineering findings and limitations

Structural checks found missing metric values and optional trace fields, as well
as traces beyond the metric coverage window. We preserve these observations and
require explicit query windows rather than silently deleting or imputing evidence.
Service-name normalization and timestamp-unit checks are necessary for cross-source
lookup. A serialization check also identified a dataframe-index mismatch after log
removal; resetting the internal dataframe index while preserving original row IDs
made in-memory and saved-view replay consistent.

Record existence and temporal relevance are not proof of causal support. In
particular, stale values retain current timestamps, so timestamp validity alone
cannot detect them. Missing corroboration also does not necessarily refute a root
cause. The verifier's semantic criteria and human-audited support judgments remain
the verification owner's responsibility. The data-validation results establish
pipeline correctness, not diagnostic accuracy or verification effectiveness.

## Team must supply before submission

- Implemented B1/B2/B3 behavior and the exact verifier decision policy.
- Actual model settings, case counts, baseline/current result table and overhead.
- Representative failures, their likely causes, attempted changes and measured effects.
- Grounding review and cases where verification helps, fails or causes harm.
- Remaining gaps and a prioritized final-two-week plan.

Use the measured counts and limitations in `validation_report.md` when needed.
Do not convert example outputs, synthetic tests or data integrity checks into LLM
accuracy results.
