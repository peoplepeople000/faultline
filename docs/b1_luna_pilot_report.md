# B1 Luna development pilot results

## Outcome and scope

On November 16, 2026, we completed 30 real B1 calls: 10 development-pilot
incidents, each with clean, missing-log and stale-metric telemetry. There were
29 accepted application outputs and one rejected output containing an evidence
ID absent from its input packet. No call was retried, repaired or replaced.

The original candidate was correct on all clean and missing-log cases, but only
one stale-metric case. Six stale cases produced incorrect definitive answers.
This establishes a development failure to investigate; it does not establish B2
or verifier performance, or justify generalization to held-out incidents.

The pilot contains **10 incidents and 10 service-fault groups**, not 30 independent
incidents. The 60 held-out incidents were not used for inference or tuning.

## Reproducible execution settings

- Model: `gpt-6-luna`; reasoning effort: `none`; temperature omitted, leaving the
  provider default. Model alias and raw provider metadata are recorded. There is
  no claim that a future call to the alias will be identical.
- One diagnostic call per incident/condition, zero model tool calls, zero retries.
- Summary version `b1-summary-v1`, prompt version `b1-diagnosis-v1`.
- Packet cap: 24,000 UTF-8 bytes; two records/series per service and source;
  observation strings capped at 500 characters. Output cap: 1,200 tokens.
- Existing frozen pilot manifest and data conditions were reused unchanged.
  Injection time is a benchmark-supplied hint available to every variant.
- Missing logs remove 25% of eligible post-onset rows; stale metrics replace
  the labeled root service's post-onset values with pre-onset values while
  retaining timestamps. The targeting label is offline-only, not model-visible.
- Recipe commit: `4520f31`; the inference implementation hashes did not change
  during the run. The prior single-case smoke test is excluded from all totals.

From a repository-root shell with valid `OPENAI_API_KEY`:

```bash
bash scripts/run_b1_luna_pilot.sh outputs/NEW_B1_PILOT_DIRECTORY
python scripts/audit_b1_results.py outputs/NEW_B1_PILOT_DIRECTORY
```

In the current desktop environment, a noninteractive shell returned 401 whereas
an interactive shell returned 200. This run loaded the interactive shell's
settings; no key was printed or persisted in the run artifacts.

## Results and denominators

The table audits the **original model candidate and answer/abstain fields**,
before application citation acceptance. All 30 replies had readable decision
fields. One correct clean candidate still failed citation validation.

| Condition | Original candidate correct | Wrong and definitive / all | Original answer coverage | Correct / definitive answers | Accepted outputs |
| --- | --- | --- | --- | --- | --- |
| Clean | 10/10 (100%) | 0/10 (0%) | 10/10 (100%) | 10/10 (100%) | 9/10 |
| Missing logs | 10/10 (100%) | 0/10 (0%) | 10/10 (100%) | 10/10 (100%) | 10/10 |
| Stale metrics | 1/10 (10%) | 6/10 (60%) | 6/10 (60%) | 0/6 (0%) | 10/10 |
| Equal-weight aggregate | 21/30 (70%) | 6/30 (20%) | 26/30 (86.7%) | 20/26 (76.9%) | 29/30 |

Raw decision auditing was added **after** observing the citation rejection to
separate localization from output validity. It is not a successful strict score:
`score_b1_results` and the existing B2/B3 scorer still reject failed rows. The
original rejected record remains `status=error` with `diagnosis=null`.

As a conservative operational view, counting every rejected output as incorrect
gives accepted-and-correct/all of **9/10 clean, 10/10 missing, 1/10 stale, or
20/30 overall (66.7%)**. These figures are reported alongside the raw 70%; neither
the failed row nor the 9 wrong stale candidates are hidden.

No original reply set `unreliable_evidence=true`: 0/10 clean false alarms,
0/10 missing-condition flags and 0/10 stale-condition flags. Thus abstention did
not function as corruption detection. This is consistent with the difficulty of
observing removed logs or stale values bearing current timestamps; it does not
prove that every injected corruption was identifiable from the supplied packet.

All four abstentions occurred under stale metrics. One retained the correct
candidate and three retained wrong candidates. The six answered stale cases
were all incorrect. Qualifying prose such as “not proof of causality” did not
change the machine-readable `abstain=false` decision.

## Efficiency

| Condition | Input tokens | Output tokens | Mean end-to-end seconds | Median seconds | P95 seconds | Simplified cost estimate USD |
| --- | --- | --- | --- | --- | --- | --- |
| Clean | 77,673 | 1,842 | 3.33 | 3.27 | 3.96 | 0.0086883 |
| Missing logs | 77,483 | 2,032 | 3.63 | 3.51 | 4.24 | 0.0087643 |
| Stale metrics | 77,542 | 1,965 | 3.17 | 3.14 | 3.68 | 0.0087367 |
| Total / pooled latency | 232,698 | 5,839 | 3.37 | 3.31 | 4.10 | 0.0261893 |

All usage includes the rejected output. Cost uses the frozen uncached token-rate
estimate of $0.10 input / $0.50 output per million tokens; it is **not an invoice**.
Provider replies contain cache metadata, including cache-write counts, which this
simple calculation does not price. Preflight integrity checks and shell startup
are outside per-case latency; view loading, summary construction and inference
are included. No confidence interval or significance claim is attached to these
small, single-run descriptive results.

## Failure cases and likely causes

All stale-metric cases are listed below so the representative discussion does not
hide any wrong candidate. All ten passed application output validation.

| Incident | Labeled service | Original candidate | Abstained | Candidate correct |
| --- | --- | --- | --- | --- |
| `i_55ad95685f109d10` | checkoutservice | checkoutservice | Yes | Yes |
| `i_efb7244ea748982e` | checkoutservice | frontend | Yes | No |
| `i_99457ccfa6253f70` | currencyservice | checkoutservice | No | No |
| `i_7d811d87da703889` | currencyservice | recommendationservice | No | No |
| `i_a1992041b64608bb` | emailservice | frontend | Yes | No |
| `i_bfb82a89009fe769` | emailservice | checkoutservice | Yes | No |
| `i_47cd73ee7239ba5e` | productcatalogservice | recommendationservice | No | No |
| `i_5674242b3fcf8010` | productcatalogservice | recommendationservice | No | No |
| `i_2ac2eca0e9cb3e28` | recommendationservice | frontend | No | No |
| `i_4f496d56403a687c` | recommendationservice | frontend | No | No |

### Correct candidate with an invalid citation

Clean incident `i_efb7244ea748982e`, run `r_dd09b6456db0b7086784`, correctly named
`checkoutservice`. However, one of four cited IDs was absent from the supplied
packet. The JSON structure was readable and the provider ended normally; the
application rejected the citation. This is an observed identifier-generation
failure, not a transport error. We did not fuzzy-match, rewrite the ID or rerun
the case. ID membership checks already belong to B1's output guard; causal
support verification would be a separate B3 contribution.

### A non-root latency symptom selected after root metrics were hidden

For stale incident `i_99457ccfa6253f70`, the labeled root is `currencyservice`,
but B1 definitively selected `checkoutservice`. The packet showed checkout
p90 mean latency rising from about 0.225 to 1.530 and p50 from 0.101 to 0.603.
These are genuine observations in the packet, yet they do not identify the
initiating fault. The targeted stale transformation obscured the root service's
metric changes. Symptom-driven localization is a plausible explanation; the
sampled traces do not establish a complete causal chain.

### A large anomaly treated as a root-cause explanation

For stale incident `i_5674242b3fcf8010`, the root is `productcatalogservice`.
B1 instead definitively selected `recommendationservice`, whose p90 mean latency
rose from about 0.00957 to 6.597. Its explanation also noted that a sampled
recommendation span was fast. The model nevertheless answered rather than
abstaining. This illustrates a gap between mentioning uncertainty in prose and
enforcing an answer policy; it is a concrete B3 review target.

### Correct candidate retained during abstention

For stale incident `i_55ad95685f109d10`, B1 retained the correct `checkoutservice`
candidate but abstained because the selected post-window series and a successful
log did not establish a clear fault. This is a useful contrast to the six wrong
definitive answers. Without independent answerability labels, it cannot be called
an objectively optimal abstention.

## What worked and what remains unproven

- The complete execution path, current-view inputs, usage logging and failure
  retention worked. All 30 JSONL rows matched their original per-run artifacts;
  run/source hashes were checked and were not modified to accept the failure.
- Clean and missing conditions were distinguishable inputs: none of the 10
  clean/missing packet hashes were identical. However, their selected metric
  items were identical in 8/10 pairs. Preserved metric signals plausibly explain
  why missing logs caused no localization decline here; broad missing-data
  robustness is not established.
- Stale metrics exposed a strong failure on this targeted stress test. Possible
  causes include loss of root-service signals, selection of propagated symptoms,
  chronological sampling, summary truncation and insufficient decision calibration.
  The run does not isolate their individual effects or show Luna is intrinsically
  incapable. It provides no evidence yet that a stronger model or B3 fixes them.
- Citation membership does not establish factual/causal grounding. The cases above
  are analyst inspections, not an independent two-person human grounding audit.

## Next priorities

1. Preserve this v1 baseline. Implement B2 with the same model and shared evidence
   boundary; measure whether targeted queries recover useful cross-source context.
2. With Siva, define B3's acceptance/abstention rules and whether candidate revision
   is allowed. Explicitly log evidence support and contradictions. Gate-only B3
   can change unsafe answers/coverage but cannot improve candidate accuracy.
3. Audit the wrong definitive stale cases and the invalid-citation case, including
   false acceptance/rejection. Evaluate a targeted change in a separate version;
   do not overwrite v1 or choose a model using held-out outcomes.
4. Freeze the shared B1/B2/B3 protocol before the held-out run. The current B1-only
   execution config must be integrated into a common config for paired scoring.

## Evidence locations

- Tracked aggregate and provenance: [results/b1_luna_pilot_v1.json](results/b1_luna_pilot_v1.json).
- Private local artifacts: `outputs/b1-luna-pilot-v1/`, including `config.json`,
  `plan.json`, `results.jsonl`, `raw_decision_audit.json`, and each `r_*.json`.
- The aggregate records hashes of private artifacts. Raw telemetry, complete
  prompts and provider replies remain ignored by Git; only aggregate findings
  and case paraphrases are committed. No API key is stored.
