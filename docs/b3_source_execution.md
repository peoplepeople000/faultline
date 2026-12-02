# Completed B3 source experiments: execution and data quality

Max completed the implementation, controls, integration and all planned inference before a single analysis handoff to Siva.
This records execution/integrity, not the final source-effect or grounding analysis.

**Completion follow-up:** The original results below remain unchanged. A
separately frozen four-call post-hoc recovery supplement now provides 180/180
valid pairs and complete strict secondary scores for both arms. See
`docs/b3_completion_recovery_results.md`; it must not be relabeled as the
original single-attempt experiment.

| Source setting | Planned / attempted | Valid outputs | Invalid outputs | Strict paired scoring |
| --- | ---: | ---: | ---: | --- |
| metrics_only | 180 / 180 | 179 | 1 | blocked_without_exclusions |
| full_source | 180 / 180 | 179 | 1 | blocked_without_exclusions |

There are 60 held-out incidents, 20 service-fault groups and 180 paired conditions per arm. All 360 requests were attempted once. 2 outputs are errors and remain in the cohort. No B1/B2 diagnosis was rerun or modified.

## What was implemented and verified

Policy `b3-common-source-policy-v3` is a hybrid LLM assessment plus deterministic eligibility, source/time, candidate and gate checks. Both source settings use the same prompt, decision rules, model settings and caps. They share every metric comparison/observation; the full-source arm adds bounded already-delivered logs/traces.
B2 rationale, original flags, benchmark labels, corruption receipts and original citation lists are absent from both judge prompts. The candidate is fixed, and upstream B2 abstention is preserved. Convergent metrics are allowed in both settings and remain distinct from positive cross-source corroboration.
The policy/code and 360 input snapshots were frozen before held-out calls in `docs/results/b3_source_policy_freeze.json` (commit `e555d8a`). Controls passed 8/8 and the final development pilot produced 60/60 valid outputs. The full code suite passed 211 tests.
Earlier controls and the 29-valid/1-error development attempt are preserved; prompt role clarification and explicitly logged citation-set normalization were developed before held-out evaluation. See `docs/b3_source_comparison_plan.md` for that history and reproduction commands.

## Completion failures are not semantic abstentions

- `metrics_only/r_27405c92b21b38337180` (stale_metrics): ValueError at assessment_validation; provider finish reason `length`, 800 output tokens, no HTTP error recorded. Original response: `outputs/b3-source-held-out-v3/metrics_only/r_27405c92b21b38337180.json`.
- `full_source/r_b27dce0ffaeb36d8b1b4` (clean): ValueError at assessment_validation; provider finish reason `length`, 800 output tokens, no HTTP error recorded. Original response: `outputs/b3-source-held-out-v3/full_source/r_b27dce0ffaeb36d8b1b4.json`.

A length-limited reply has no valid final assessment. Retain `status=error` and `verdict=unverified`; do not count its fallback `decision=abstain` as an actual supported/contradicted/insufficient judgment. Do not repair the JSON, extend the cap for that case, resample, or silently remove it.
The existing strict scorer deliberately refuses an incomplete-validity cohort. Any analysis using observed valid outputs, operational failure rates or logical bounds must declare its endpoint and keep the original 180-observation denominators visible. A complete-case subset is not the full paired primary comparison.

## Audit and analysis files

All 360 source records passed the input/lineage replay appropriate to their status; valid records also passed raw/canonical assessment and deterministic gate replay. Citation deduplication was explicitly logged in one observation. All 366 original B1/B2 files in the comparison inventory remain byte-identical.

- `outputs/b3-source-held-out-v3/audit/integrity.json`: completeness, validity, provenance and request inventory.
- `outputs/b3-source-held-out-v3/audit/analysis_records.json`: both arms aligned by incident/condition, with raw and canonical judgments, decisions, gate checks, usage, failure fields and original B2 lineage.
- `outputs/b3-source-held-out-v3/audit/grounding_review.csv`: 360 unfilled human-review rows; selecting a review sample is an analysis decision and must be described.
- `outputs/b3-source-held-out-v3/{metrics_only,full_source}/r_*.json`: original responses and immutable completions; `inputs/inputs/ARM/` contains the exact model-facing packets and private catalogs.
- Each arm has a separate `paired/` B2/B3 projection. Do not concatenate duplicate B3 labels or count replayed B2 twice.
- `outputs/held-out-baseline-comparison-v1/`: contextual B1/B2 audit/table, including all nine B1 validation failures.

The review sheet includes condition, source setting and outcome fields; it is not a blinded annotation sheet. Describe sampling, reviewer status and any AI assistance. Selected examples do not establish a population grounding rate.

## Final analysis handoff

The delivered result bundle is `outputs/FAULTLINE_COMPLETED_EXPERIMENTS_v2.zip`; it includes the original primary study and the separately labeled post-hoc recovery supplement. The original v1 archive is preserved. Matching telemetry remains the existing complete `faultline-held-out-prepared-v1.zip`; its direct link is in the live Drive README. No data split/restore step is needed. The bundle includes evaluator manifests and outcome records for analysis; these must never become model inputs.
Branch `feat/b3-source-comparison` and the v2 bundle were delivered on 2026-12-02. Start with `docs/b3_completion_recovery_results.md` and the [live delivery README](https://drive.google.com/file/d/138mevfyc2lMjGQEoNGyIQxO8xhMn5CnA/view). The original primary still has two errors and 178 complete pairs; the separate secondary comparison has 180 valid pairs per arm. Ground secondary rows against their `selected_source_artifact`, including the four recovery judgments, rather than silently reusing original primary judgments.
Siva owns the final B1/B2/B3-metrics-only/B3-full-source comparison, source-effect uncertainty, grounding review and failure analysis. Implementation, integration and all planned model calls are complete; no verifier branch needs to return to Max to finish this experiment.
Pair the two B3 arms on original B2 lineage and common metric hash. Distinguish wrong B2 answers blocked, correct B2 answers withheld, remaining wrong accepts, support modes, invalid outputs and coverage/precision. Candidate Top-1 cannot change in a gate-only design. Benchmark correctness is not the same as evidence support.
For source-effect uncertainty, resample the 20 service-fault groups with all repetitions/conditions together. Do not subtract endpoints of separate B3-minus-B2 intervals. The sample is small, source selection is bounded, the candidate was produced from multimodal B2 evidence, and one-shot judge variability remains a limitation.
For optional audit replay on another machine, update only `inputs/source.json` private directory locators to that machine's B2/prepared paths; keep config, prompts, responses and receipts unchanged. Comparison/grounding work can read the exported analysis records directly without any model API key.
