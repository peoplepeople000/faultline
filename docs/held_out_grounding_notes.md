# Selected evidence review

## Scope

These are eight outcome-aware qualitative reviews of the actual saved inputs and selected judgments. Selection covers all four wrong-candidate decision changes, two correct gains, one correct loss and the recovered clean output failure. Siva reviewed the eight case summaries case by case, considered the evidence and reasoning, and confirmed the assessments. AI assistance was used to prepare the analysis. The review was outcome-aware, not blinded. This records review of the summaries, not an independent inspection of every underlying telemetry record. The review does not estimate a population grounding rate.

Benchmark correctness and evidential support are separate. A correct candidate can lack enough evidence. A wrong candidate can have real symptoms without being the root cause. No review below changes a saved verdict, gate, citation or benchmark score.

Evidence IDs refer to the full-source input catalogs under `output/handoff/v2/outputs/b3-source-held-out-v3/inputs/inputs/full_source`. Match each incident and condition through the source artifacts under `output/handoff/v2/outputs/b3-source-completion-recovery-v1/secondary`. Follow `selected_source_artifact` for recovery cases. The shared metric packets were verified equal between settings.

## Confirmed judgments

| Case | Siva's confirmed assessment | Interpretation |
| --- | --- | --- |
| 1 | Insufficient evidence | Payment symptoms do not establish the initiating fault |
| 2 | Insufficient evidence | Memory change adds weak support to recommendation latency |
| 3 | Insufficient evidence | Payment latency with falling traffic and CPU leaves the cause unclear |
| 4 | Insufficient evidence | Nearly unchanged workload is not a meaningful second fault signal |
| 5 | Supported as a working diagnosis by metrics | Strong email latency and resource changes, without proven cross-source agreement |
| 6 | Borderline | Strong checkout resource changes but incomplete performance and localization evidence |
| 7 | Insufficient evidence | One latency family and a plausible dependency explanation remain unresolved |
| 8 | Supported as a working diagnosis by metrics | Product-catalog latency and errors provide complementary local evidence |

The eight summaries received five insufficient judgments, two metric-supported working diagnoses and one borderline judgment. Borderline remains unresolved and is not counted as supported or as a proven verifier error. These are qualitative review labels, not changes to model outputs or benchmark scores.

## 1. Wrong payment diagnosis blocked

Incident `i_bf1694cec4ac1f8d`, stale metrics. The candidate is paymentservice and the benchmark root is checkoutservice. Metrics-only accepts and full-source withholds.

Payment latency-90 mean rises from 0.00710 to 0.02692, while workload mean falls from 1.00660 to 0.38105. These are real changes but do not establish that payment is the initiating fault. The supporting metric IDs are `e_eba750352d9fa506882fa2d3` and `e_b868db3557451f16752638fc`.

The full-source packet includes a checkout-originated PaymentService/Charge span lasting 1,319,314 microseconds at 5.506 seconds, a routine payment log and short payment health checks. The span ID is `e_c2d43a2c41805b2273c8eb5b`. It shows a slow interaction but does not alone localize the delay inside paymentservice. Full-source explicitly says independent corroboration is absent and withholds because the metric explanation remains ambiguous. This is a useful withheld wrong answer, not a positive cross-source confirmation of the true root.

## 2. Wrong recommendation diagnosis blocked

Incident `i_bfe9fc2760666d37`, stale metrics. The candidate is recommendationservice and the root is productcatalogservice. Metrics-only accepts and full-source withholds.

Recommendation latency-90 mean rises from 0.009576 to 0.090623. Memory mean falls from about 52.50 million to 45.02 million, and its post maximum of 45.26 million remains inside the pre range of 43.24 million to 86.84 million. The IDs are `e_68b00bfb998b0a8e95ebb55f` and `e_17e4d9bd59025b19e30b3498`.

The model-only acceptance counts latency and memory as complementary signals despite the weak diagnostic meaning of the memory change. The full-source assessment questions that second signal and identifies the logs and early traces as routine. The normal recommendation span `e_e9958b76c47fe078105dbd4e` lasts 2,936 microseconds near onset. Withholding is reasonable because the packet establishes a symptom more clearly than a root cause. The decision difference may reflect a different interpretation of the same metrics rather than useful new cross-source evidence.

## 3. Recovered wrong payment diagnosis blocked

Incident `i_c2dd671c78fb3e27`, stale metrics. Paymentservice is the candidate and checkoutservice is the root. Both judgments here come from the paired recovery. The original metrics-only output was incomplete. The recovered metrics-only judgment accepts and recovered full-source withholds.

Payment latency-50 mean rises from 0.006987 to 0.023450. CPU mean falls from 0.90339 to 0.69496 and workload mean falls from 0.98095 to 0.46046. The IDs are `e_1385c79ae524044d10788443`, `e_8446422ab3fdf9d942b04432` and `e_868881bbf00c08de52969253`.

Metrics-only acknowledges that increased resource pressure is not demonstrated but still accepts. Full-source describes the same observations as a latency symptom without a clear complementary failure mechanism. Its ordinary payment logs and successful early traces do not resolve that uncertainty. This supports investigating how the model distinguishes a meaningful local fault signal from a change caused by reduced traffic or propagation.

## 4. Wrong checkout diagnosis introduced

Incident `i_7faa290d42435b06`, stale metrics. Checkoutservice is the candidate and emailservice is the root. Metrics-only withholds but full-source accepts. This is the only wrong acceptance in the full-source supplement.

Checkout latency-90 mean rises from 0.24135 to 1.84097. Workload mean changes only from 0.93468 to 0.93601, roughly 0.14 percent. CPU mean changes from 0.40404 to 0.41372, with the post maximum still within the pre range. The latency and workload IDs are `e_7007d2a8bde4e465e83c1cfe` and `e_e6fcd01eaa7192b6dcc9598d`.

Full-source explicitly calls the workload roughly stable yet cites it as a second supporting metric family. The structural gate permits this because the comparison has a nonzero change. That checks eligibility, not whether the change is informative. The added logs and traces are described by the judge as lacking useful corroboration. This is a concrete example of weak semantic support passing the mechanical gate. It should not be described as a hallucinated citation because the cited records are real.

## 5. Correct email diagnosis recovered

Incident `i_241fb0e28e98802c`, clean. Emailservice is both candidate and root. Metrics-only withholds and full-source accepts.

Email latency-90 mean rises from 0.004698 to 1.61068, CPU from 0.30728 to 18.55507 and memory from about 42.19 million to 212.41 million. The IDs are `e_1b8be15d8759fafbc8a38ba5`, `e_258b400674feb41d34ed971a` and `e_9668a17eabcce2c8c8ecea8f`.

This is a coherent working diagnosis based on several strong candidate-local metric changes. Metrics-only treats checkout's increased latency as a comparable alternative. Full-source treats it as possible propagation and accepts, while explicitly saying its support is metric-only. The packet includes email traces lasting about 86 and 99 milliseconds, but lacks a matched trace baseline proving they corroborate the fault. The gain is real against the benchmark, but the source-specific reason for the changed alternative assessment remains uncertain.

## 6. Correct checkout diagnosis withheld

Incident `i_1bba53561d01ffa2`, clean. Checkoutservice is both candidate and root. Metrics-only accepts and full-source withholds.

Checkout CPU mean rises from 0.36403 to 18.04786 and memory from about 11.27 million to 255.64 million. Disk I/O rises from a zero baseline to a mean of about 9.84 billion in the source units. The IDs are `e_cf9ccfd5abfffc637fd7b67f`, `e_a9f79681ea7114bcc1adb52b` and `e_9c90b9d66102cf544be6127a`.

The packet has isolated checkout latency values but no checkout latency baseline comparison. Full-source says the resource changes do not establish a coherent performance impact. Its rejection of disk I/O merely because the baseline is zero is questionable since zero baselines are not mechanically disallowed, although that extreme scale also needs measurement validation. This case suggests both evidence-selection limitations and inconsistent semantic standards. A working diagnosis has plausible metric support, but that is not proof of causal direction.

## 7. Correct candidate still lacks enough supplied evidence

Incident `i_bf1694cec4ac1f8d`, clean. Checkoutservice is both candidate and root. Both recovery judgments withhold. The original full-source output was incomplete, so the review uses the two selected recovery judgments.

Checkout latency-50 mean rises from 0.25548 to 4.75511, with a post maximum of 22. The comparison ID is `e_c3f0abea378f581e0a4e8ba3`. The other checkout latency values are isolated samples of the same metric family. Payment latency also rises, leaving a plausible dependency explanation.

The packet includes checkout and payment spans near onset but no matched trace comparison that establishes which service initiated the fault. A metric peak hundreds of seconds later is not an onset estimate, so peak time alone cannot make an early span irrelevant. Even with that caution, the saved packet lacks two clear independent local signals. Withholding a benchmark-correct candidate is defensible here and should not automatically be counted as an overly strict verification error.

## 8. Correct product-catalog diagnosis recovered

Incident `i_e7a6b3674619a17a`, missing logs. Productcatalogservice is both candidate and root. Metrics-only withholds and full-source accepts.

Product-catalog latency-90 mean rises from 0.004503 to 1.517564. Its error mean rises from zero to 0.011089, with a post maximum of 0.533. The IDs are `e_9d4f930af0f89cb8c4e7ce41` and `e_774625f4196b07960b45c33f`. Recommendation latency also rises substantially.

Metrics-only treats recommendation as a comparable alternative. Full-source accepts a working metric-based diagnosis and regards peer latency as possible propagation. Its 17-microsecond product-catalog span near onset, `e_e7938c4a4f2beb3b23d2eaff`, does not establish later health or fault. This is plausible metric support for the right service, but the added evidence does not clearly explain why the alternative stopped being comparable.

## What the cases suggest

The useful distinction is not simply strict versus lenient. The verifier needs to separate strong localized changes from small fluctuations and downstream symptoms. It also needs better-matched evidence when the available metric packet lacks a performance comparison or the added traces do not address the same failure period.

The selected cases show both beneficial and harmful decision changes. They do not demonstrate a general cross-source causal mechanism. No positive cross-source acceptance occurred anywhere in the supplement. A further study should examine whether targeted, time-aligned retrieval creates genuinely informative source agreement while measuring the extra tool and token costs.
