# Held-out verifier comparison

## Main finding

Adding logs and traces produced a small observed improvement over metrics alone. In the complete recovery supplement, full-source accepted 50 correct answers and one wrong answer. Metrics-only accepted 47 correct answers and three wrong answers. Full-source therefore blocked two more wrong B2 answers and withheld three fewer correct ones.

This is not strong evidence that positive cross-source agreement improves reliability. Every accepted answer in both settings used `convergent_metrics`. There were no accepted answers using `cross_source`. The experiment tests the effect of making additional evidence available to the verifier, while keeping the B2 candidate and metric evidence fixed. It does not compare two different diagnostic agents or prove that a particular added log or trace caused a decision change.

## What was compared

The data contains 60 held-out incidents from 20 service-fault groups. Each incident appears under clean, missing-log and stale-metric conditions, giving 180 paired observations. These are not 180 independent incidents.

Both verifier settings received the same B2 candidate and common metric packet. The common support policy, model settings and limits were frozen before held-out execution. Full-source additionally received a bounded selection of logs and traces already available to B2. The judge did not receive the benchmark answer or B2's explanation. A deterministic gate checked the LLM's assessment and citations. It could accept or withhold the existing candidate but could not replace it.

The intervention is limited to these saved evidence packets. It does not test every available log or trace. B2 had already used multimodal information when choosing the candidate, even in the metrics-only verifier setting.

## Original study and recovery

The original study made 360 judge requests. Each setting had 179 valid responses and one incomplete response at the 800-token output limit. The failures occurred in different pairs, leaving 178 jointly valid pairs. They are output failures, not evidence-based abstentions. Original strict scoring remains blocked.

A separate post-hoc recovery repeated both settings once for each affected pair. All four new responses were valid. Both sides of each pair were replaced regardless of the result, while the other 178 pairs were unchanged. The resulting 180-pair supplement is complete but is not a fresh replication or a zero-error original study. Total held-out judge usage covers 364 requests.

## Final comparison table

The B3 rows below use the post-hoc recovery supplement. B1 and B2 are unchanged. Answer precision is correct definitive answers divided by all definitive answers. Coverage uses all 180 observations. A correct candidate withheld by the verifier is not a correct definitive answer.

| System and reporting basis | Definitive answers | Correct definitive | Wrong definitive | Coverage | Answer precision |
| --- | ---: | ---: | ---: | ---: | ---: |
| B1 raw readable responses | 164 | 99 | 65 | 91.1% | 60.4% |
| B1 validation-passing responses | 155 | 93 | 62 | 86.1% | 60.0% |
| B2 | 174 | 111 | 63 | 96.7% | 63.8% |
| B3 metrics-only, recovery supplement | 50 | 47 | 3 | 27.8% | 94.0% |
| B3 full-source, recovery supplement | 51 | 50 | 1 | 28.3% | 98.0% |

B1 has nine citation-validation failures. Its raw row describes readable responses, including invalid outputs. Its validation-passing row describes 171 valid outputs using the full denominator of 180. Neither row silently converts the nine failures into abstentions or claims a complete strict score. All B2 outputs passed validation.

B1's raw candidate was correct in 108 of 180 observations. B2's candidate was correct in 113. Both B3 settings retain B2's 113 correct candidates, including two that B2 itself withheld. Verification changes willingness to answer, not candidate Top-1 accuracy.

| Recovery supplement | Wrong B2 answers blocked out of 63 | Correct B2 answers withheld out of 111 | B2 abstentions retained | Positive cross-source accepts |
| --- | ---: | ---: | ---: | ---: |
| Metrics-only | 60 | 64 | 6 | 0 |
| Full-source | 62 | 61 | 6 | 0 |

The large precision increase over B2 comes with a large loss of coverage. Full-source still withholds 61 of B2's 111 correct definitive answers. Correctness against the benchmark alone does not establish whether the supplied evidence was enough to justify those answers.

## Conditions and paired changes

Each condition has 60 observations. The following counts are from the recovery supplement.

| Condition | Setting | Answered | Correct | Wrong | Wrong blocked | Correct withheld |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Clean | Metrics-only | 24 | 24 | 0 | 8 | 27 |
| Clean | Full-source | 24 | 24 | 0 | 8 | 27 |
| Missing logs | Metrics-only | 23 | 23 | 0 | 9 | 26 |
| Missing logs | Full-source | 26 | 26 | 0 | 9 | 23 |
| Stale metrics | Metrics-only | 3 | 0 | 3 | 43 | 11 |
| Stale metrics | Full-source | 1 | 0 | 1 | 45 | 11 |

The settings disagree on 21 observations. Full-source newly accepts ten correct candidates but newly withholds seven correct candidates. It blocks three wrong answers accepted by metrics-only but also introduces one wrong acceptance. This gives the net improvement of three correct answers and two fewer wrong answers. Equal aggregate counts in the clean condition do not mean the settings made identical decisions.

The stale-metric condition remains a major limitation. Neither verifier returns a correct definitive answer there, although B2 returned eleven. Full-source reduces unsafe answers largely by withholding almost everything in that condition.

## Primary-study sensitivity

The original incomplete responses remain unresolved in this analysis. Bounds below consider either accept or abstain for each missing decision without changing the fixed candidate. These are logical bounds, not confidence intervals or invented model responses.

| Original study, all 180 observations | Answered bounds | Wrong answers bounds | Wrong blocked bounds | Correct withheld bounds | Precision bounds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Metrics-only | 49 to 50 | 2 to 3 | 60 to 61 | 64 | 94.0% to 95.9% |
| Full-source | 51 to 52 | 1 | 62 | 60 to 61 | 98.0% to 98.1% |

The failed metrics-only output concerned a wrong payment-service candidate under stale metrics. The failed full-source output concerned a correct checkout-service candidate in the clean condition. This explains why the two missing responses affect different measures.

An exploratory complete-case analysis of the 178 jointly valid pairs finds 47 correct and two wrong accepted answers for metrics-only, compared with 50 correct and one wrong for full-source. This analysis omits two observations and must not replace the complete primary-study accounting.

## Uncertainty

We used 10,000 paired bootstrap draws over the 20 service-fault groups with seed 20261202. All repetitions and conditions stayed together within each sampled group. The following percentile intervals describe the recovery supplement. Differences are full-source minus metrics-only in percentage points.

| Measure | Observed difference | 95% bootstrap interval |
| --- | ---: | ---: |
| Coverage | +0.56 | -6.11 to +8.33 |
| Correct definitive answers per observation | +1.67 | -3.89 to +7.78 |
| Wrong definitive answers per observation | -1.11 | -3.89 to +1.11 |
| Answer precision | +4.04 | -3.64 to +16.28 |

Every interval includes zero. The sample therefore supports a tentative directional finding, not a confident general claim that full-source verification is better. These intervals describe sampling variability across the observed groups. They do not measure repeated-model-call variability, account for recovery selection, or establish performance on other systems. The exploratory original complete-pair analysis also has intervals spanning zero.

## Cost and latency

Original metrics-only verification used 303,043 input tokens and 54,585 output tokens. Full-source used 590,441 input tokens and 57,317 output tokens. At the project's configured rates, the incremental estimates are $0.0575968 and $0.0877026 respectively for 180 requests. These are estimates, not invoices.

Mean added judge latency was 2.75 seconds for metrics-only and 2.95 seconds for full-source. B2 itself averaged 8.10 seconds, giving original one-pass deployment means of about 10.86 and 11.06 seconds. These are observed sequential-run timings, not a controlled latency benchmark.

The recovery adds $0.0006550 for metrics-only and $0.0010031 for full-source. All 364 verifier requests together cost an estimated $0.1469575. The reused B2 run cost $1.2381431 and must be counted only once in total experimental spending. B1 cost $0.1582693 separately. Recovery workflow costs are not the same as normal one-pass deployment costs.

## Failure analysis and next steps

The eight-case evidence review is in `held_out_grounding_notes.md`. It includes all four observations where the settings disagree about a wrong candidate, two correct candidates newly accepted with full-source, one correct candidate newly withheld, and the recovered clean failure. These are selected examples, not a random grounding sample.

After reviewing the case summaries in chat, Siva confirmed five as insufficient, two as supported working diagnoses based on metrics and one as borderline. The borderline case remains unresolved. These judgments do not change the numerical results or establish a benchmark-wide human grounding rate.

Three patterns deserve follow-up. First, small or downward changes sometimes count as a second metric signal even when they do not explain a local failure. Second, the supplied logs and traces often show routine or early activity and cannot settle the later metric changes. Third, the same resource evidence can be accepted in one setting and rejected in the other without useful new evidence resolving the alternative explanation.

The next iteration should test better time-aligned evidence selection and a clearer distinction between a meaningfully abnormal metric and a merely nonzero change. Reserve a latency comparison when resource metrics fill the candidate packet. These are proposed changes, not improvements already demonstrated. Develop them on development data and evaluate on new data or label further analysis exploratory. Do not tune against these held-out outcomes and reuse the same set as fresh confirmation.

Repeated paired judgments and an irrelevant-context control would help separate useful source content from model variability and sensitivity to a longer prompt. The present experiment has one selected draw per arm and cannot isolate those mechanisms.

## Reproduction and review status

Extract the shared `FAULTLINE_COMPLETED_EXPERIMENTS_v2.zip` into `output/handoff/v2` so that its `EXPERIMENT_TRANSFER_MANIFEST.json` is directly inside that directory. The downloaded ZIP should have SHA256 `32af89a9f94e3498889c9516bad8bd7bc4b52c4f9321dc7cc97085c24f2bdced`. The bundle is not committed to Git.

Run the offline analysis from this repository with `PYTHONPATH=src python scripts/analyze_held_out_sources.py --bundle output/handoff/v2 --output output/analysis/held_out_sources.json`.

The analysis verifies all 2,609 payload hashes, the frozen implementation hashes, common metric packets, raw assessments, citation normalization, deterministic gate decisions, completion seals, recovery lineage and B2 reuse. Baseline counts are independently recomputed from the supplied per-observation audits. The numerical audit replays the saved judge-visible evidence, not the full prepared telemetry archive.

Siva reviewed the eight case summaries case by case, considered the evidence and reasoning, and confirmed the assessments. AI assistance was used to prepare the analysis. The review was outcome-aware, not blinded. This records review of the summaries, not an independent inspection of every underlying telemetry record. No new model requests or original-output changes were made for this analysis.
