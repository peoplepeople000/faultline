# Completion failures: impact and resolved analysis inputs

The two failures were incomplete model outputs (`finish_reason=length`, 800
tokens), not HTTP errors. They occurred in different incident/condition pairs:
the original run had 179 valid judgments per arm but only 178 fully valid pairs.
Treating them as ordinary abstentions would distort blocked-wrong-answer and
withheld-correct-answer counts. Precision can be especially sensitive to a
small number of missing judgments because it has a smaller answer denominator.

## What was done

The separately documented post-hoc recovery plan was committed before new calls
(`83da124`, implementation `0aca125`, frozen attempt inventory `78d48f2`). Both
arms of each affected pair were rejudged once, four calls total. Inputs, candidate,
evidence, model settings, schema, gate and 800-token cap were identical. No
partial output was repaired, no cap was raised and no retry-until-success loop
was used. Original primary records, seals and scores remain unchanged.

All four requests returned valid assessments. The two originally valid opposite
arms were also replaced with their new draws, regardless of outcome; their
accept/abstain decisions happened to remain unchanged. New API usage was 10,071
input tokens and 1,302 output tokens, an estimated $0.0016581 at the project's
configured rates. Study spending now includes 364 held-out judge requests.

| Dataset | Metrics-only | Full-source | Complete pairs | Strict scoring |
| --- | ---: | ---: | ---: | --- |
| Original frozen primary | 179 valid + 1 error | 179 valid + 1 error | 178/180 | Blocked, preserved |
| Post-hoc paired recovery supplement | 180 valid | 180 valid | 180/180 | Complete for both B2/B3 projections |

The supplement retains 178 untouched pairs and uses both new judgments for each
of the two affected pairs. Every row records its original/recovery origin and
source hash. Costs include the original plus repeated judge work for recovered
cases, with B2 counted once; selected-judgment usage remains separate. This
experimental pair remeasurement is not a validated deployment retry policy.

## What Siva should use

- Original failures and execution quality: `outputs/b3-source-held-out-v3/` and
  `docs/results/b3_source_execution.json`.
- Complete secondary comparison: `outputs/b3-source-completion-recovery-v1/secondary/metrics_only/paired/`
  and the corresponding `full_source/paired/` directory. Each contains all
  360 B2/B3 rows and a successful strict `scores.json`.
- Full recovery evidence and lineage: `outputs/b3-source-completion-recovery-v1/plan.json`,
  `attempts/`, `summary.json`, and `secondary_summary.json`.
- Verification summary: `docs/results/b3_source_recovery_results.json`.

Report the original failure rate and the complete post-hoc comparison separately.
The original single-attempt study did not become zero-failure; the secondary
sample is failure-selected, not a fresh held-out replication. Do not silently
replace the primary or exclude its two missing judgments. Preserve the 180-pair
denominator and group dependence in final uncertainty analysis.

Technical recovery and compatible scoring inputs are now complete. Siva can
focus on comparison, grounding and failure analysis without implementing a
repair or rerunning model calls. On 2026-12-02, branch
`feat/b3-source-comparison` was pushed and the verified
`FAULTLINE_COMPLETED_EXPERIMENTS_v2.zip` bundle was uploaded to Final Project.
The [live delivery README](https://drive.google.com/file/d/138mevfyc2lMjGQEoNGyIQxO8xhMn5CnA/view)
contains the current download links and analysis responsibilities. No teammate
message has been sent; the user can send the prepared chat handoff.

For grounding the secondary comparison, follow each source row's
`selected_source_artifact`, mapping its original local path to the recipient's
repository root. The two replaced pairs require their selected recovery
judgments; the original primary audit remains the record of the original study.
The README inside the immutable ZIP predates transfer; the live README records
delivery status. Bundle hashes and cloud checks are in
`docs/results/b3_source_bundle_v2.json` and
`docs/results/siva_held_out_drive_handoff.json`.
