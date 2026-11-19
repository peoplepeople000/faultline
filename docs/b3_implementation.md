# B3: evidence verification gate

The first complete paired pilot is now documented in
[`b2_b3_luna_paired_pilot_report.md`](b2_b3_luna_paired_pilot_report.md): all 30
verifier calls succeeded but all decisions were insufficient/abstain. Grounding
review remains pending. Policy details below describe that measured version.

B3 reuses the **exact cached B2 candidate and citations**. It does not rerun the
diagnostic agent, search for a better service, or convert a B2 abstention into an
answer. The primary comparison is paired B2 vs. B3; B1 is contextual.

## What qualifies as support?

The policy is **hybrid**. Python validates provenance, evidence IDs, service,
time, and trace relationships and applies the decision policy. A single call to
the same provider/model/settings as B2 assesses what the observations mean. The
model assigns a role and an auditable reason to each citation; it cannot decide
acceptance or change the candidate. The verified claim is the initiating service,
not every sentence in B2's rationale. B3 retains the initial rationale privately
and writes a separate evidence-based explanation.

| Verdict | Criterion | Gate |
| --- | --- | --- |
| `supported` | A usable post-onset record local to the candidate indicates the fault originated there; a second modality corroborates that specific mechanism and identifies the origin citation. | Accept only if B2 already answered. |
| `contradicted` | A usable post-onset record affirmatively points against candidate origin. A different-service span counts only if an exact same-trace parent link shows the candidate called that service, and the judge identifies affirmative dependency failure. | Abstain, even when some other citations support the candidate. |
| `insufficient` | Valid evidence lacks a supported origin/corroboration pair, has unresolved comparable cross-source disagreement, or exceeds the review budget. Missing data, a flat metric and a slow or failing request are not affirmative contradictions by themselves. | Abstain. |
| `invalid` | Candidate is not observed, or a citation was not delivered to B2, is absent from this view, or has invalid record metadata/out-of-window time. | Abstain without a model call. |
| `unverified` | API failure, refusal, truncation or bad response schema. | Operational abstention with `status=error`. Keep the failure; do not count as a successfully verified result. |

Pre-onset and null observations can provide context but cannot establish origin
or corroboration. For cross-service corroboration, a cited candidate span must
have an explicit same-trace parent/child relationship with the other cited span;
the direction and observed mechanism still matter. Same trace ID or service
co-occurrence alone never passes the relationship check. In either direction the
span link describes call hierarchy, not causality by itself. For instance, a
candidate-local log identifying an exhausted worker pool and a candidate-local
trace that independently records that failure could support origin. A slow
candidate span alongside an unrelated metric spike cannot.

The packet contains only the fixed service hypothesis, supplied onset, resolved
citations, and eligible metric comparisons. A comparison is reused only if B2
was actually shown it and its post-onset maximum matches a raw metric citation
exactly. B3 has no unrestricted lookup capability or access to alternate views.
An isolated or unchanged metric cannot occupy an affirmative evidence role:
code requires a differing non-null pre-onset citation from the same series or a
change in the delivered pre/post summaries. A change permits semantic review,
but does not establish significance or causal support by itself.
It sends at most 12 distinct citations and 16,000 UTF-8 bytes of message content
including prompt overhead, clips long log/span text at 500 characters (marked),
and uses one completion up to 1,600 tokens with no retries or tools. Over-budget
sets abstain without choosing a subset. This can reduce recall when decisive
evidence was not cited, was truncated, or requires a second investigation.

The judge may flag a same-candidate, post-onset cross-source disagreement only
when it can name two records of comparable scope/time and explain why their
facts are incompatible. Code checks the IDs, service, time relative to onset,
and distinct modalities; the judge, not code, checks whether scope and values
are comparable. This is a suspicion signal, not proof that corruption occurred.
The output preserves any B2 flag and logs B3's incremental flag separately.
Abstention alone does not flag corruption. Injected stale metrics preserve their
timestamps, and missing logs may be invisible; neither is assumed detectable.

## Runner handoff

The integrated `faultline paired` command preflights every selected B2 cache and
its prepared files before inference. It preserves the original B2 run, writes
normalized B2/B3 rows under a shared configuration, and pins original cache and
artifact hashes plus current verifier/runner sources. Use a new output directory.
The model/provider/sampling settings and pricing come from B2's saved config;
the verifier retains its separate 1,600-token completion cap.

```bash
# Offline integrity checks and a complete paired plan, without API credentials.
faultline paired --b2-run outputs/b2-luna-pilot-v2 \
  --output outputs/NEW_PAIRED_PREVIEW

# Explicit inference: original B2 work is replayed, never called again.
faultline paired --b2-run outputs/b2-luna-pilot-v2 --execute \
  --output outputs/NEW_PAIRED_RUN

# Optional independent replay of the strict scorer after a successful full run.
python scripts/score_results.py outputs/NEW_PAIRED_RUN/results.jsonl \
  --config outputs/NEW_PAIRED_RUN/config.json --selection pilot \
  --output outputs/NEW_PAIRED_RUN/replayed_scores.json
```

Successful complete runs write `scores.json`. API/schema/adapter failures remain
error rows, suppress strict scoring, and are never retried or dropped. Summary
totals distinguish incremental verification effort from B3 deployment totals.
Full per-run artifacts contain judge prompts/replies; compact JSONL retains
decisions, reviews and lineage. These files remain private under `outputs/`.

Use Ta-Chun's private v2 run directory (`config.json`, `r_*.json`, and `b2_cache/`)
and the matching prepared pilot data/receipts. Do not write results over the
existing run. The Git checkout does not include these private artifacts.

```python
from faultline.b3_cache import verify_cached_b2

result = verify_cached_b2(
    run_dir=b2_run_dir, run_id=b2_run_id, prepared=prepared_dir,
    manifest=manifest, client=judge_client, selection='pilot',
)
```

Use `ChatClient` configured with the same provider, model, temperature and
reasoning effort as the B2 config; credentials stay outside the repo. This call
can send cited telemetry to that configured API. The adapter validates the
frozen manifest/selection and B2 config hash, source artifact and transcript,
actual delivered IDs, final B2 reply, receipt hash and relevant prepared files.
Any bad reference fails before inference. It does not pass private fields,
condition labels, ground truth, B2 tool transcripts or receipt data to the judge.

Save the returned result privately, including `b2_run_id`, `b2_diagnosis`,
`view_ref`, `review`, `effective_roles`, raw judge reply/messages and provenance
hashes. Use `diagnosis`, `status` and `usage` in the paired result row. The joint
runner assigns its frozen **shared** config hash and B3 run ID; do not use
`b2_config_sha256` as the shared experiment hash. Freeze the verifier policy
version, source hash and budgets in that config before held-out evaluation.

`usage` sums original B2 effort and `incremental_usage` for B3. Verifier tokens
come from the provider; price is computed only when B2 supplied rates. Local
lookups and the judge-call count are separate from model tool dispatches. Added
latency includes reopening the view, lookups and the verifier; offline integrity
checks are timed separately. Cached replay's actual API spend is incremental
only, unlike reported deployed end-to-end cost.

## Pilot and grounding review

1. Run all 30 matched B2/B3 pairs (10 original incidents, three views each).
   Preserve B2 artifacts, and report errors as errors rather than omitting rows
   or relabeling them as ordinary abstentions. Run `scripts/score_results.py` on
   the complete paired records to get coverage, wrong definitive diagnoses,
   answered-case precision, flags, group bootstrap and paired transitions.
   Candidate accuracy cannot change in this gate-only design.
2. Use the existing grounding-audit worksheet. Have two people independently
   judge a 6–10-pair sample before seeing ground truth, condition labels or B3's
   adjudication. Inspect the same B2 citation footprint, distinguish record
   validity from semantic support, and document parent/child direction, competing
   explanations and missing evidence. Retain independent reviews and agree on
   one adjudicated verdict per run. Join with condition labels only afterward.
3. `faultline.b3_evaluation.summarize_grounding` accepts private B3 results and
   adjudicated rows with `b2_run_id`, `support_verdict` and
   `review_before_ground_truth=True`. It reports unsupported B3 accepts per
   reviewed B3 accept, newly rejected human-supported answers per reviewed
   human-supported B2 answer, verdict disagreements and verification errors. An
   empty denominator is `null`; a purposive sample is not a rate estimate for
   the whole benchmark. These are support judgments, not benchmark correctness.
4. After unblinding, inspect the trade-off: wrong definitive answers that become
   abstentions, correct answers that become abstentions, and mistaken accepts.
   The stale-metric frontend and checkout failures in the B2 report are concrete
   starting points. Test whether unsupported latency narratives are blocked and
   whether correct but singly sourced diagnoses are also lost. These are questions
   for the pilot, not B3 outcomes already observed.

## Verification status

Provider failures remain `status=error`, not ordinary verified abstentions.
When the client supplies its fixed HTTP-status error message, B3 records the
numeric status; it never records arbitrary exception messages or error-response
bodies. Transport/JSON failures remain distinct from HTTP errors, and no
automatic retry is performed. Check the Python CA trust store when TLS fails;
do not disable certificate verification.

On a local Python installation with no trusted CA bundle, install `certifi` and
select its bundle for the process that runs the test. This retains certificate
verification and does not change the verifier policy or API settings:

```bash
python -m pip install certifi
export SSL_CERT_FILE="$(python -m certifi)"
```

Offline tests exercise the policy with scripted judgments and the original B2
runner's cache format on prepared fixtures, including replacing a metric value
while keeping its evidence ID and timestamp. The fixtures test mechanics only.
The judge can still confuse symptoms with origins or be influenced by telemetry
text; prompt instructions and structural checks do not establish semantic
correctness. Actual pilot results are reported separately above; independent
human grounding judgments remain pending.
