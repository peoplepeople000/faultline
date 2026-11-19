# Milestone 3 handoff: Jim's completed data work

Historical data-handoff record: the text below describes Jim's original delivery.
Ta-Chun's subsequent baseline implementations and real development experiments
are available on `feat/b1-baseline`; see `b2_implementation.md`,
`b1_luna_pilot_report.md`, `b2_luna_pilot_report.md` and
`milestone3_tachun_contribution.md`. Original data-validation claims below are
preserved as historical results. Subsequent B3 integration and the first complete
paired pilot are recorded in `b2_b3_luna_paired_pilot_report.md`; independent
grounding review remains pending.

Prepared for Ta-Chun Tai and Siva Srinivas Venigalla. All work in this handoff is
local; no GitHub repository has been created or pushed. Jim will review before
publishing. The Milestone 3 deadline in the supplied course screenshot is
November 19, 2026, 11:59 PM; use the course platform's displayed timezone.

## Start here

1. Follow `README.md` to install, download, test and prepare the pilot.
2. Read `docs/data_contract.md` before connecting an LLM.
3. Read `docs/evaluation_protocol.md` before changing experiment settings.
4. Run both examples locally and confirm that cited evidence can be retrieved.
5. Choose the final model/provider and agree on the verifier policy and total
   context budget. The data pipeline does not need API credentials.

## What Jim has delivered

- Pinned, checksum-verified download inventory for all 90 RE2-OB cases.
- General loader, time/service normalization, null preservation, and validation.
- Model-facing read-only evidence queries, metric summaries and citation lookup.
- Reproducible clean / missing-log / stale-metric data views and private audits.
- A frozen grouped 30-development / 60-held-out split and a 10-incident pilot.
- A paired B1/B2/B3 pilot plan, output contract and strict scoring helper.
- Tests, real-data validation scripts, provenance, and English handoff/report notes.

See `docs/validation_report.md` and its machine-readable evidence files for the
actual tested scope. This is data infrastructure and experiment setup. It is NOT
an implemented LLM system, semantic verifier, or a completed Milestone 3 report.

## Ta-Chun: next implementation tasks

1. Wrap `TelemetryView` methods as bounded read-only tools; keep the view selected
   by the runner, never by the model. Enforce a total context/token budget and
   include queried records' evidence IDs. Do not leak private metadata.
2. Build B1 from a deterministic, fixed-budget summary of the selected view.
   Build B2 using the same model with telemetry tools and the `Diagnosis` contract.
3. Implement the inference runner using `manifests/pilot_runs.json`; save initial
   B2 results so B3 can reuse them. Preserve full tool trajectories privately.
4. Record failures, prompts/model versions, usage and hashes in results JSONL.
   Account for B3's diagnostic + incremental verification cost/latency.
5. Integrate Siva's verifier, run paired pilot comparisons, and use the scoring
   helper. After development decisions are frozen, run the held-out selection.
6. Supply the report's implemented-agent description, baseline/current results,
   completed comparisons and efficiency findings. Do not call pilot scores held-out.

## Siva: next implementation tasks

1. Decide and document deterministic / LLM / hybrid verification. The TA did not
   mandate hybrid. Treat the mechanical lookup interface as a foundation only.
2. Specify a policy for supported, contradicted, insufficient and invalid evidence.
   Explain how cross-service symptoms and dependency direction are considered.
3. Implement B3 over the same B2 diagnosis and same condition-bound view. Decide
   whether it only gates answers or can revise a candidate; define any extra budget.
4. Review representative evidence using `grounding_audit_template.csv`. Separate
   record validity from causal support, and inspect verifier false acceptance and
   false rejection. Log disagreements and failure reasons.
5. Supply reliability results, grounding findings, transitions and failure analysis.
   Gate-only abstention must not be presented as candidate-accuracy improvement.

## Joint tasks before submission

- Confirm one report integrator and one submitter before Jim becomes unavailable.
  Suggested arrangement: Ta-Chun integrates the report; Siva reviews verification
  claims and results. These roles are proposed, not a record of their acceptance.
- Record at least one real baseline failure, a targeted change and its measured
  effect. If verification does not help, report that result and the likely reason.
- Include observed helpful/harmful/unchanged cases where they actually occur.
- Produce the 2–3-page English Milestone 3 document. Use `report_notes.md` for Jim's
  data-method contribution; replace result placeholders only with real outputs.
- State incomplete components honestly and prioritize 1–2 improvements for the
  final two weeks. Full final deliverables are due December 3, per course material.

## Two TA concerns: what is resolved and what remains

| Concern | Foundation delivered | Still required from teammates |
| --- | --- | --- |
| How does the verifier establish support? | Stable, current-view evidence lookup; normalized time/service metadata; explicit diagnosis contract; audit template | Siva's support/contradiction criteria, policy implementation, human audit and real B2/B3 examples. ID existence alone is insufficient. |
| Are small subsets interpretable? | Fixed group split; paired conditions; explicit denominators; group bootstrap scorer; development/test separation | Run complete matched cases, report uncertainty and limits, keep small per-fault analyses exploratory, avoid claims based on pseudo-replicated variants. |

The first concern is not fully solved until a concrete verifier is implemented and
evaluated. The second is addressed methodologically, but 90 incidents / 30 groups
remain a small benchmark. Neither issue guarantees positive results.

## Integration acceptance checklist

- [ ] Both teammates can install and run the examples on their own machines.
- [ ] B2 emits a canonical service candidate even when abstaining.
- [ ] B3 resolves citations only against the same corrupted/clean view as B2.
- [ ] Private filenames, ground truth and perturbation audits never enter prompts.
- [ ] Model/version, prompts, context budget, retry policy and verifier rules frozen.
- [ ] Actual pilot results produced with complete pairs and valid provenance hashes.
- [ ] Human support review performed; examples show mechanisms and limitations.
- [ ] Report integrator and submitter confirmed; report uses real results only.

## If time is short

First run a small number of pilot cases end to end, then complete the 10-case pilot.
If an exploratory subset is reported, list exactly which cases ran, why, and label
it a development subset. The strict scorer intentionally requires the full selected
manifest; do not bypass checks or silently score only successful cases. Create a
separate explicitly documented subset protocol if genuinely necessary.

Prioritize a simple working B2 and interpretable verifier over a complex unfinished
system. B1 is a contextual baseline, while B2/B3 is the primary research comparison.
Do not add contradictory-signal synthesis, a UI, a second dataset, live Kubernetes,
or automatic remediation to the core work before Milestone 3.
