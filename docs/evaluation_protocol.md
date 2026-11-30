# Experiment protocol and TA feedback response

This document records the original data handoff protocol. Subsequent real B1/B2
development runs and engineering iterations are documented in
`b1_luna_pilot_report.md`, `b2_luna_pilot_report.md` and
`b2_b3_luna_paired_pilot_report.md`. Statements below about no
LLM runs describe that earlier handoff, not the current repository state. The
frozen data split and corruption policies are unchanged; no held-out inference
has been performed in these development runs.

## Frozen data design

The pinned RE2-OB inventory has 90 incidents: five injected root services, six
fault types, three repeated injections per service–fault pair (30 groups).
`manifests/cases.json` fixes 10 groups / 30 incidents for development and 20 groups /
60 incidents for held-out evaluation. Each service has two development groups;
all six fault types occur in development. The previously inspected checkout/cpu
group is reserved for development. `pilot=true` selects repetition 1 of each
of the 10 development groups. Pilot results are development results.

The split was selected using group labels and a fixed hash seed before any LLM
experiments. It is balanced by service and constrained for fault coverage, not
selected by observed performance. Do not regenerate it after seeing results.
`make_manifest.py` refuses to replace a different existing split. Structural
validation of held-out files does not use LLM predictions or optimize a system.

## Three paired evidence conditions

| Condition | Exact operation |
| --- | --- |
| clean | No telemetry modification |
| missing_logs | Remove floor(0.25 × eligible rows) logs at or after injection, across all services. Hash-rank original log row IDs using incident ID and seed 20261115. Keep all pre-fault logs, metrics, and traces. |
| stale_metrics | For every metric of the labeled root service, replace finite post-fault values with the last finite pre-fault value. Preserve observation timestamps, null cells, other services, logs, and traces. Skip a column if it has no finite pre-fault value and record that fact. |

The stale target uses ground truth ONLY in the offline perturbation generator.
This is a targeted stress test, not an unbiased simulation of natural data outages.
Neither the target, modified-column list, original values, condition name nor audit
receipt may reach B2/B3. Ground-truth root labels do not change. The tests make
observations less informative; they do not create new physical incidents.

Retained timestamps simulate a cache returning stale values as current. A verifier
cannot simply flag an old timestamp. Flat values alone may also be legitimate.
Missing logs may be unobservable without a known expected logging rate. Report
those limits and clean false alarms instead of treating all corruption as detectable.

These precise defaults operationalize the proposal; they replace the earlier
single-case feasibility description, whose sampling window was not fully verified.
Only one missing severity and one stale policy are core, avoiding thin subgroups.
Contradictory evidence, more severities, another system, and alternative verifiers
are stretch work, not required for this handoff.

## Main comparison and execution

1. Ta-Chun and Siva freeze model/provider/version, shared diagnostic prompt,
   tool schemas, token/context budget, sampling settings, retries, and verifier
   policy on development cases. Save prompt/config versions with each run.
2. Run B1 and B2 on the same incident/condition selections. B1's fixed-budget
   deterministic summary must be generated from the SAME condition, not clean data.
3. Reuse B2's cached initial diagnosis and evidence for B3 on that same view. Run
   Siva's verifier. This isolates a verification-stage addition without introducing
   a second independent diagnostic sample. B3 is not a separate stronger agent.
4. Log all verifier calls, tool outputs, decisions, revisions and reasons. The
   proposed budgets in `configs/pilot.json` are defaults for development, not a
   completed model configuration. Record/freeze the final choices before testing.
5. Run all selected pairs; resolve failures or document a protocol change rather
   than dropping troublesome cases. Never tune on held-out answers.

Pilot plan: 10 original incidents × 3 conditions × 3 systems = 90 output records,
including 30 B2/B3 pairs. This is NOT 90 independent incidents and does not imply
90 independent diagnostic LLM calls: B3 reuses B2, while agents may use several calls.
Final plan: 60 held-out incidents, 180 incident/condition pairs, up to 540 B1/B2/B3
records. Group-level inference still has only 20 service–fault groups.

To generate a plan after recording agreed settings in a new config file:

```bash
python scripts/make_run_plan.py --selection pilot --config configs/pilot.json
python scripts/make_run_plan.py --selection held_out --config configs/pilot.json --output outputs/held_out_plan.json
```

These commands generate records only; they do not execute inference. If settings
change, prepare a new output directory with that config so audit/provenance hashes
remain consistent, even if only the inference-budget fields changed.

## Metrics

- Top-1: correct top candidate / all cases, including abstentions.
- Unsafe diagnosis rate: wrong candidate AND definitive answer / all cases.
  This measures wrong definitive answers, not every form of unsupported reasoning.
- Coverage: definitive answers / all cases.
- Answered-case precision: correct definitive answers / definitive answers;
  undefined (`null`) if there are no answers. Always show coverage alongside it.
- Corruption detection recall: fraction flagged in an injected-corruption condition;
  also report clean false-alarm rate. Check audits for effective perturbations.
- Grounding: mechanical ID/time validity PLUS a small independently human-reviewed
  set assessing actual support. These are separate measurements.
- Efficiency: input/output tokens, tool calls, latency and estimated API cost.

For gate-only B3, candidate Top-1 must remain unchanged. Improvement can appear
as reduced unsafe diagnoses at lower coverage. Do not claim accuracy improvement
from abstention. If revisions are enabled, define their trigger and budget and
study both beneficial and harmful candidate changes.

## Small-sample interpretation (TA issue 2)

Primary comparison is paired B3 minus B2 over held-out incidents. Show raw counts,
accuracy, unsafe rate, coverage, and the paired differences for each condition.
The combined-condition result equally weights the configured conditions and is a
synthetic benchmark aggregate, not an estimate of real-world corruption frequency.

The scorer resamples entire service–fault groups (including repeated injections
and all conditions) for descriptive percentile bootstrap intervals. This is more
conservative about dependence than treating 180 condition variants as independent.
With only 20 held-out groups, intervals still have limitations. Do not interpret
zero-width intervals or no detected difference as proof of equivalence. Per-fault
and per-service results are exploratory; print denominators and avoid broad claims.

## Results JSONL contract

One record per incident/condition/system. See `contracts.Diagnosis` for diagnosis
validation. Every row must contain:

- `manifest_sha256`: from `manifests/cases.json`.
- `config_sha256`: SHA-256 of `json.dumps(config, sort_keys=True)` (same as plan).
- `incident_id`, `condition`, `system` (`B1`, `B2`, `B3`), `status` (`ok`).
- `diagnosis`: `top_service`, `abstain`, `evidence_ids`, `explanation`, `unreliable_evidence`.
- `usage`: nonnegative `input_tokens`, `output_tokens`, `tool_calls`,
  `latency_seconds`, `estimated_cost_usd`.

Also retain `run_id`, model/version, prompt versions, API request IDs if available,
raw model outputs, failures, trajectory logs and B2-to-B3 lineage in private run
artifacts. The scorer validates pair completeness/provenance but cannot establish
that prompts, models, usage measurements or manual judgments were truthful.

B3 usage must include its cached B2 diagnostic work PLUS incremental verification
work to reflect deployed end-to-end cost/latency. Store incremental usage separately
for ablation analysis. Experiment billing may be lower due to reuse; do not confuse
billing total with per-incident deployment cost. No pricing is assumed by this package.

```bash
python scripts/score_results.py outputs/actual_results.jsonl --selection pilot
# After model/config freeze and actual held-out runs:
python scripts/score_results.py outputs/held_out_results.jsonl --selection held_out
```

Missing pairs, duplicate rows, failed runs, wrong manifest/config hashes and invalid
usage fail scoring. B1 is optional to the scorer; if supplied it must cover the same
selection. There are no actual LLM results in this handoff.

## Verifier design and audit (TA issue 1)

Siva owns the remaining decisions:

- Choose deterministic, LLM or hybrid verification and state the rationale.
- Define supported, contradicted, insufficient, and invalid evidence separately.
- Define accept/flag/abstain behavior and whether revision is allowed.
- Check causal relevance and dependency direction, not merely matching service names.
- Use only the current view; never use labels, corruption audits or clean variants.
- Assess verifier false acceptance and false rejection with human review.

Suggested development audit: review 6–10 pilot incident/condition examples spanning
clean/missing/stale and any observed helpful, harmful and unchanged outcomes. Do
not invent a category if it does not occur. Review cited evidence before inspecting
corruption metadata; record support judgments separately from root-cause correctness.
Use the CSV template in `docs/grounding_audit_template.csv`. Where feasible, have
both teammates review independently and resolve disagreements. Small purposive
samples support qualitative findings, not precise population rates.

A verifier that only checks IDs/timestamps should be described as an evidence
validity checker, not a demonstrated cross-source causal verifier. A negative or
mixed result is acceptable if failure analysis and trade-offs are explained honestly.
