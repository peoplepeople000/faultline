# B2/B3 paired Luna development pilot

## Outcome

On November 18, 2026, we completed 30 B2/B3 pairs from 10 development incidents
under clean, missing-log and stale-metric conditions. All 30 verifier calls
completed without provider, schema or adapter errors. The strict scorer accepted
all 60 paired records, and its scores were independently replayed.

**B3 judged every case insufficient and abstained on all 30.** It withheld all
eight wrong B2 answers but also all 21 correct B2 answers, retaining one existing
abstention. Coverage fell from 29/30 to 0/30. On this pilot its answer behavior
matches an always-abstain policy; this is not useful selective verification.

No independent human grounding review or held-out inference is complete.
Benchmark correctness and evidence support differ: the 21 correct answers
withheld are not automatically 21 semantically supported false rejections.
Siva's independent review is needed to assess that distinction.

## Implemented system and experiment

Siva implemented a hybrid, gate-only verifier: deterministic provenance,
evidence, time and relationship checks plus one Luna call assigning citation
roles. Acceptance requires candidate-local initiating-cause evidence and a second
modality supporting the specific mechanism. Contradiction, insufficient support
or invalid evidence causes abstention. It never changes the candidate or upgrades
a B2 abstention. The judge receives the fixed hypothesis and same-view cited
observations, with eligible metric comparisons already delivered to B2. It cannot
consult labels, clean alternatives or unrestricted additional evidence.

Ta-Chun integrated whole-selection cache preflight, paired execution, shared
configuration, failure preservation, usage accounting and strict scoring. Original
B2 files remain unchanged. Normalized paired rows reference their original
B2 config/source hashes and the new shared experiment hash. API failures remain
error rows; they are not relabeled as ordinary abstentions or dropped.

Versions and settings:

- B2 v2 inference: `1fb0d94`; all 30 diagnoses and usage records reused exactly.
- Siva verifier source: `f8a727e`; integration commits `7ab3109`, `bce7d62`, `fa2d7e7`.
- Paired inference checkout: `fa2d7e7`; policy `b3-cross-source-gate-v1`.
- Model: `gpt-6-luna`, effort `none`, provider-default temperature, same endpoint
  as B2. All verifier response model fields were `gpt-6-luna`.
- Verifier caps: one request, 12 citations, 16,000 UTF-8 message bytes,
  1,600 completion tokens, no tools or retries. B2 budgets are unchanged.
- Shared config:
  `ac4bbd3667469aa9c4994e1bec6ceb6a8f033ba2cbdc69234750b2e62dee7aa2`.

The shared config and source hashes were saved before the first verifier call.
This is development over previously observed B2 results, not preregistration or
held-out evaluation. No verifier tuning or selective retry followed this pilot.

## Results

Candidate accuracy scores `top_service` even when abstaining. Coverage is
non-abstaining decisions / all observations. Wrong-definitive rate is incorrect,
non-abstaining decisions / all observations. Answered-case precision is correct
answers / all answers and is undefined when there are no answers.

| Condition | B2/B3 candidate correct | B2 answered | B3 answered | B2 wrong definitive | B3 wrong definitive | Correct B2 answers withheld |
| --- | --- | --- | --- | --- | --- | --- |
| Clean | 10/10; 10/10 | 10/10 | 0/10 | 0/10 | 0/10 | 10 |
| Missing logs | 10/10; 10/10 | 10/10 | 0/10 | 0/10 | 0/10 | 10 |
| Stale metrics | 2/10; 2/10 | 9/10 | 0/10 | 8/10 | 0/10 | 1 |
| Equal-weight aggregate | 22/30; 22/30 | 29/30 | 0/30 | 8/30 | 0/30 | 21 |

Candidate accuracy remained 73.3%, as required by gate-only design. B2 coverage
was 96.7%, wrong-definitive rate 26.7% and answered-case precision 72.4%; B3 values
were 0%, 0% and **null**. Null precision must not be represented as 100%.
B3 preserved B2's one unreliable-evidence flag and introduced zero new disagreement
flags. Abstention did not identify corruption.

Transitions: 21 correct answers to correct abstentions; eight wrong answers to
wrong abstentions; one correct abstention unchanged. Descriptive group-bootstrap
intervals are retained in the JSON report. The wrong-definitive difference was
-26.7 percentage points (percentile interval -33.3 to -16.7); coverage declined
96.7 points (interval -100 to -90). These are only 10 service-fault groups.
Intervals do not establish useful selectivity or generalization. Condition
variants do not increase the independent incident count.

B1 remains contextual: original raw candidate accuracy 21/30 (70%), coverage
26/30 and wrong definitive count 6/30. One correct reply had an invalid citation,
so accepted-and-correct/all was 20/30 (66.7%). B1 was not rerun or rebound to the
paired config. Its workflow and output mode differ from B2.

## What worked and what failed

Same-view resolution, parsing, lineage and accounting worked. All 30 source hashes,
unchanged B2 diagnoses/usage, gate-only constraints and saved provider token counts
were checked. Inference source hashes matched the frozen configuration. Prompts
excluded condition, labels and receipts. Before inference, 124 automated tests
passed and all 30 offline paired previews completed.

The judge itself assigned **all 133 cited observations the role `context`**.
The deterministic gate therefore had no origin/corroboration pair to accept;
this was not an API failure or output-repair artifact. Five citation sets had
only one modality, structurally preventing acceptance. However, the other 25 had
two or three modalities and still failed, so source count alone is not sufficient.

For example, in clean B2 run `r_932ba4b9a263948a215b`, the judge treated increased
CPU as change without proof of initiation, increased latency as a symptom, a
pre-onset CPU sample as context, and a successful ListProducts span as lacking an
initiating mechanism. This illustrates the rejection rationale; it is not an
independent human support judgment.

Possible causes include limited cited evidence, conservative origin criteria,
judge calibration or sparse telemetry that cannot establish an explicit mechanism.
These explanations are not isolated. Grounding review should distinguish them
before policy changes. No additional retrieval, prompt relaxation or stronger
model was silently introduced.

## Efficiency

| Measure, all 30 observations | B2 | B3 deployed total | Incremental verifier |
| --- | ---: | ---: | ---: |
| Input tokens | 2,159,348 | 2,191,143 | 31,795 |
| Output tokens | 12,388 | 20,858 | 8,470 |
| Tool dispatches | 126 | 126 | 0 |
| Model requests | 156 | 186 | 30 |
| Estimated cost USD | 0.2221288 | 0.2295433 | 0.0074145 |
| Mean seconds per observation | 10.12 | 13.99 | 3.87 |

B3 also made 133 local evidence-ID lookups. Deployed totals include original B2
plus verification; this replay incurred only incremental verifier API usage.
Integrity-check time is separate from deployed latency. Prices use the original
simplified $0.10 input/$0.50 output per million-token estimate, not invoices;
cache-related charges can differ. Smoke tests are excluded. This paired run
made no B2 diagnostic API calls.

## Review handoff and remaining work

Private files: `outputs/b2_b3_pilot_blinded_review.zip` and
`outputs/b2_b3_luna_pilot_v1_results.zip`. The first contains all 30 citation
packets and blank independent-review templates, omitting conditions, labels and
B3 outcomes. Select 6-10 packets before consulting outcomes; preserve two
independent reviews and adjudicate separately. Record prior knowledge honestly:
the team has seen some pilot outcomes, so blinding cannot be assumed.
The second includes full results, judge replies, scores and the private ID mapping.
Consult it after the corresponding blinded review where feasible. Templates are
not completed human judgments.

Siva owns grounding review and failure analysis. First determine whether any
withheld answers meet a defensible cross-source support criterion. If supported
cases were rejected, revise policy explicitly, version it and run a full new
development iteration without replacing v1. If evidence really lacks sufficient
support, report that limitation instead of claiming success. Freeze the resulting
policy before any 60-incident held-out evaluation. The pilot has not demonstrated
reliability at useful coverage or independent semantic grounding.

## Evidence and reproduction

Aggregate measurements and provenance are tracked in
`results/b2_b3_luna_pilot_v1.json`. Private results remain under
`outputs/b2-b3-luna-pilot-v1`; original B2 v2 is unchanged.

```bash
faultline paired --b2-run outputs/b2-luna-pilot-v2 --execute \
  --output outputs/NEW_PAIRED_RUN
python scripts/score_results.py outputs/NEW_PAIRED_RUN/results.jsonl \
  --config outputs/NEW_PAIRED_RUN/config.json --selection pilot \
  --output outputs/NEW_PAIRED_RUN/replayed_scores.json
```

Use the inference checkout and saved config to replay this version. New calls
to a model alias need not reproduce the same judgments.
