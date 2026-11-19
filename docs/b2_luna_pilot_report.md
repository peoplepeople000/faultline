# B2 Luna development pilot and baseline comparison

Historical B2-stage report (November 17). Subsequent B3 implementation and the
November 18 paired pilot are in `b2_b3_luna_paired_pilot_report.md`; statements
below about B3 availability describe the earlier stage.

## Outcome

We completed two full B2 development runs on November 17, 2026, using the same
10 pilot incidents and three conditions as B1. V1 produced 26 accepted outputs
and four failures. After two targeted engineering changes, v2 produced 30 accepted
outputs and 30 B3 caches. Smoke tests are excluded from all pilot counts.

B2 v2 corrected one B1 candidate, increasing raw candidate accuracy from 21/30
to 22/30. However, wrong definitive answers increased from 6/30 to 8/30 while
coverage increased from 26/30 to 29/30. More investigation did not establish
greater reliability. This is development evidence for further verification work,
not evidence that B3 will help or that Luna should be replaced.

There are **10 incidents and 10 service-fault groups**, not 30 independent
incidents. No held-out inference, verifier experiment or independent human
grounding audit has been completed. Siva's verifier is not yet available.

## Settings and versions

Both B2 runs use `gpt-6-luna`, `reasoning_effort=none`, provider-default temperature,
the fixed pilot manifest, and byte-identical B1 initial packets on all 30 pairs.
Caps remain eight model calls, 12 tool dispatches, 1,200 completion tokens per
request, 96,000 serialized input-content bytes per request, and 384,000 cumulative
input-content bytes. These byte caps are not tokenizer-specific token limits.
Neither run uses automatic retries, a stronger model or privileged clean evidence.

| Run | Inference version | Output mode | Accepted | Missing final decisions |
| --- | --- | --- | --- | --- |
| B1 v1 | Existing B1 baseline | JSON object | 29/30 | 0 |
| B2 v1 | `c4b813b` | JSON object | 26/30 | 3 |
| B2 v2 | `1fb0d94` | Dynamic strict JSON schema plus early budget reservation | 30/30 | 0 |

One B1 clean output and one B2 v1 clean output had readable, correct candidates
but invalid citations. Their error statuses remain unchanged. B2 v1's other three
failures were cumulative input-budget failures with no final diagnosis.

## Changes attempted and observed effects

1. `dc8a429` reserves room for another investigation round and a final request.
   The original reactive cap could stop a run after seven calls without allowing
   it to finalize. The reservation enters finalization earlier under pressure.
2. `1fb0d94` adds `--constrain-output`: the service must come from observed
   services and citation IDs from evidence actually delivered. Strict decoding
   restricts identifier generation; it does not decide whether evidence supports
   a root cause. The ordinary output guards remain active.

The v1 artifacts were not repaired, deleted or selectively retried. Two targeted
development smoke tests passed, followed by a full new 30-case-condition v2 run.
Rejections fell from 4/30 to 0/30; v2 had no invalid citation or context-budget
failure. Eight v2 runs used forced finalization. Both changes were enabled together
and model outputs can vary, so individual effects and accuracy changes are not
causally isolated. These are baseline reliability changes, not the project's
cross-source verification contribution.

## Diagnostic results

These B1 values audit original model decisions, including its rejected but readable
clean reply. All B2 v2 replies passed the strict scorer. Reporting acceptance
separately prevents a correct candidate from concealing an invalid citation.

Candidate accuracy counts a correct `top_service` even when the agent abstains.
Coverage is the fraction with `abstain=false`; answered-case precision divides
correct non-abstaining decisions by all non-abstaining decisions. Wrong-definitive
rate divides incorrect non-abstaining decisions by all scheduled observations.
Accepted-and-correct/all additionally requires output/citation validation to pass.
Wrong definitive is a label-based diagnostic outcome, not a synonym for an
unsupported diagnosis; causal evidence support still requires grounding review.

| Condition | B1 correct / all | B2 v2 correct / all | B1 wrong definitive / all | B2 v2 wrong definitive / all | B1 answered / all | B2 v2 answered / all |
| --- | --- | --- | --- | --- | --- | --- |
| Clean | 10/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 |
| Missing logs | 10/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 |
| Stale metrics | 1/10 | 2/10 | 6/10 | 8/10 | 6/10 | 9/10 |
| Equal-weight aggregate | 21/30 (70%) | 22/30 (73.3%) | 6/30 (20%) | 8/30 (26.7%) | 26/30 (86.7%) | 29/30 (96.7%) |

Answered-case precision was 20/26 (76.9%) for B1 and 21/29 (72.4%) for B2.
Under stale metrics alone it was 0/6 versus 1/9 (11.1%). B2's only abstention
retained a correct candidate. Accepted-and-correct/all was 20/30 (66.7%) for B1
and 22/30 (73.3%) for B2. This operational figure counts B1's invalid citation
as unusable rather than dropping it.

B2 flagged unreliable evidence once in stale metrics, versus zero B1 flags.
That B2 case still had an incorrect definitive diagnosis. Both systems had zero
clean false alarms and zero missing-log flags. A flag is not an independent
verification that injected corruption was observable or correctly identified.

The incomplete B2 v1 run is not presented as a successful strict score. Its
accepted-and-correct/all was 20/30. Among its final replies, 21 candidates were
correct and three final decisions were missing, giving a logical accuracy range
of 21/30 to 24/30, **not** a confidence interval. Stale-only raw accuracy was
unavailable (logical range 1/10 to 4/10). No missing decision is guessed correct,
treated as abstention or silently excluded.

## Efficiency and trajectory observations

| Metric | B1 v1 | B2 v1 | B2 v2 |
| --- | --- | --- | --- |
| Model requests | 30 | 170 | 156 |
| Tool dispatches | 0 | 143 | 126 |
| Input tokens | 232,698 | 2,039,968 | 2,159,348 |
| Output tokens | 5,839 | 12,496 | 12,388 |
| Mean end-to-end seconds | 3.37 | 9.89 | 10.12 |
| Median seconds | 3.31 | 9.89 | 9.77 |
| P95 seconds | 4.10 | 13.38 | 13.99 |
| Simplified token-rate cost USD | 0.0261893 | 0.2102448 | 0.2221288 |

B2 v2 used about 8.5 times B1's estimated cost and three times its mean latency.
The estimate uses $0.10 input/$0.50 output per million tokens, includes failed
v1 attempts, and is not an invoice. Cache-write charges or discounts can differ.
Smoke-test expense is separate. Structured-schema tokens and repeated history
contribute to v2 input even though its model-call count is lower than v1.

V2 dispatched 51 trace queries, 42 metric queries, 11 log queries and 22 metric
summaries. There were zero tool error responses. Actual provider usage totals
match the saved replies. All 30 cached source-artifact hashes, transcript hashes,
request-prefix hashes and cited-ID current-view lookups were checked. No original
record was overwritten or rebound to a different condition.

## Representative help and failure cases

### A useful additional trace query

In stale incident `i_bfb82a89009fe769`, B1 tentatively selected checkout and
abstained. B2 queried checkout traces and then email traces, citing order
confirmation spans around 76.7 ms and 75.5 ms. It selected the labeled
`emailservice` and answered. This is the only B1-to-v2 candidate correction;
the other 21 correct candidates were already correct in B1. It is a mechanism
example rather than general proof of trace-based causal identification.

### Additional evidence increased incorrect confidence

In stale incident `i_a1992041b64608bb`, the labeled root is `emailservice`.
Both systems selected frontend, but B1 abstained whereas B2 answered. B2 queried
adservice/redis metrics and frontend/currency traces. It interpreted a discrepancy
between roughly 95–100 ms client-side calls and sub-millisecond service spans
as frontend-side delay. Those observations do not establish the labeled initiating
fault. More queries supplied a plausible narrative without a reliable acceptance
policy. Stale incident `i_efb7244ea748982e` similarly changed from a wrong abstention
in B1 to a wrong definitive frontend diagnosis in B2.

### A latency symptom remained misleading

For stale incident `i_99457ccfa6253f70`, the root is currencyservice but B2 named
checkout. It queried checkout metrics and a matching trace, reasoning from a
large checkout latency increase and short sampled dependencies. This illustrates
the remaining symptom/root-cause distinction even when metric and trace evidence
are both available. It does not establish the exact failure mechanism.

## Interpretation and limits

The pipeline now demonstrates functioning multi-step tool use and reproducible
records. Engineering completion improved, but semantic reliability remains weak
under the targeted stale-value stress test. Additional lookups cannot recover the
hidden original metrics; B2 is intentionally bound to the degraded view. Partial
trace/log sampling, missing observability, model judgment and answer calibration
remain plausible contributors. The current experiments do not isolate them.

B1/B2 use different workflows, prompts/output modes and inference resources, so
the comparison is contextual, not an isolated test of verification. V1/v2 also
bundle two engineering changes. These are descriptive development results on
the same 10 groups; no significance, model-equivalence or held-out claim is made.
The case inspections above were performed by the assistant and are **not** an
independent two-person human grounding review.

## Integration and remaining work

- B2 v2 provides 30 successful same-view caches with full B2 usage. Siva can
  implement verification from those diagnoses without resampling B2. Gate-only
  verification cannot improve candidate accuracy; revision rules need an explicit
  trigger and budget. Charge B3 for B2 work plus incremental verification.
- Siva has no verifier branch available yet. The main research question remains
  unanswered until B3 and the paired comparison are implemented.
- Two reviewers should assess evidence support before unblinding ground truth.
  A prepared review worksheet is not a completed audit.
- Freeze the shared B2/B3 configuration, verify cache/view provenance, run the
  paired development comparison, then evaluate the unchanged 60-incident held-out
  split across the three conditions. Variants remain paired observations, not
  additional independent incidents. Do not tune using held-out outcomes.

## Evidence and reproduction

Tracked summaries: `results/b2_luna_pilot_v1.json`, `results/b2_luna_pilot_v2.json`
and `results/b1_b2_pilot_comparison.json`. Private artifacts remain under
`outputs/b2-luna-pilot-v1` and `outputs/b2-luna-pilot-v2`; original B1 results are
unchanged. The tracked summaries pin private-file hashes and inference versions.

```bash
bash scripts/run_b2_luna_pilot.sh outputs/NEW_B2_RUN
python scripts/audit_baseline_results.py outputs/NEW_B2_RUN
python scripts/score_baseline_results.py outputs/NEW_B2_RUN
python scripts/compare_baseline_audits.py \
  outputs/b1-luna-pilot-v1/raw_decision_audit.json \
  outputs/NEW_B2_RUN/raw_decision_audit.json --output outputs/NEW_COMPARISON.json
```

Strict scoring intentionally rejects v1; it succeeds for v2. Checkout inference
commit `c4b813b` to reproduce the original v1 implementation. Future calls to a
model alias need not reproduce the same outputs.
