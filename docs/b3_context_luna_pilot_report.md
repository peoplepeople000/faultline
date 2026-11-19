# B3 delivered-context development trials

On November 19, 2026, Siva's context candidate was integrated into the paired
runner and executed locally against the original 30 cached B2 views. Two complete
selections were attempted, with separate frozen configurations and fresh output
directories. B2 was never rerun or changed. **Neither new trial is a complete,
strictly scorable performance comparison.** This report preserves the failures
rather than presenting them as ordinary abstentions.

## Results

| Variant | Valid verifier replies | Insufficient verdicts | Error records | Strict scoring |
| --- | ---: | ---: | ---: | --- |
| Original B3 v1, Ta-Chun's completed run | 30/30 | 30 | 0 | Complete |
| Context trial 1, JSON-object format | 28/30 | 28 | 2 response-schema failures | Blocked |
| Context trial 2, strict JSON schema | 8/30 | 8 | 22 HTTP 429 errors | Blocked |

All valid replies in the new trials remained insufficient. This gives no evidence
that the bounded extra context restores useful answer coverage. The new error
rows cannot be counted as insufficient verdicts, zero-cost calls or successful
verification. We cannot publish a new full-selection accuracy/coverage comparison
by dropping them, filling missing fields, borrowing results across trials or
reusing old judgments for changed inputs. The complete original v1 result remains
the valid reference: 21 correct B2 answers and eight wrong ones withheld, with one
existing abstention retained.

These are repeated development attempts over the same 30 condition views of
**10 original incidents**, not 60 independent cases. No held-out inference or
independent human support adjudication was performed.

## What changed

The candidate adds 2–6 observations already delivered to B2, preserving its
original citations. Structural selection includes exact parent/child trace links,
matching-signal baselines, complementary local modalities and other-service metric
comparisons. It does not use benchmark root labels, conditions or desired-answer
filters. The same `gpt-6-luna` alias, effort `none`, omitted temperature, v1 system
prompt, causal acceptance criteria, 12-observation limit and 1,600-output-token
cap were retained. The input messages and, in trial 2, their schema together fit
within 16,000 bytes. Raw responses and provider usage are saved.

The v1 verifier gained an optional packet-format branch for context mode; its
default path and deterministic acceptance logic were retained. Before inference,
all 30 saved original v1 replies were replayed through the updated default path,
reproducing every saved decision, diagnosis, role and prompt. The full test suite
passed with 139 tests after the schema-contract change. Scripted tests check
mechanics and do not constitute model performance evidence.

Trial 1 used source commit `dc74a73` and config hash
`81e754824cb2405e397f5ec23744e2f7c47a1949dc515477596bf830e4758896`.
Trial 2 used source commit `4365525` and config hash
`af4ed1cd4432e991231a84d0908556eae0b3864852c28a4d1172ff56de26ba43`.
All source hashes and exact preflighted inputs were checked by an offline audit
at the corresponding source version. Both original B2 diagnoses and usage were
unchanged. A changing model alias and sampling can still introduce variability;
the trials are descriptive development evidence.

## Diagnosis of the failures

**Trial 1: missing required fields.** Two otherwise complete JSON replies omitted
`origin_id` from every judgment (10 and 11 judgments respectively). They finished
normally with 629 and 705 completion tokens; output truncation was not the cause.
The existing parser correctly rejected them as `status=error, verdict=unverified`.
No fields were added to those replies and no retries were made within that trial.
The other 28 replies assigned all 281 reviewed observations `context`, with zero
deterministic role demotions.

**Trial 2: enforce representation, then hit the provider limit.** A strict JSON
schema was added as a separate opt-in format variant. It requires all existing
fields, permits all four roles, and constrains IDs to the supplied observations.
The LLM still generates each role, reason and link. The parser and semantic gate
remain unchanged, and replies are never repaired locally. Schema hashes are
frozen per input. The first eight responses validated and assigned all 82 of
their observations `context`, with zero role demotions. The remaining 22 calls
returned HTTP 429 with no saved model reply or token usage. All 30 planned rows
were retained, and the strict scorer refused to score the run.

A separate one-token provider diagnostic identified `rate_limit_exceeded` with
error type `requests`, request limit **50**, remaining requests **0**, remaining
tokens **0**, and `Retry-After: 1728` seconds. The diagnostic was saved separately
and is not a performance sample. The indicated earliest retry time was
**November 19, 2026, approximately 1:57 AM America/New_York**. This does not
guarantee available capacity if the key has other users. No further model calls
were made during this cooldown. The original client saved only the HTTP status,
so the separate diagnostic was needed to distinguish rate limiting from quota
exhaustion. OpenAI documents both possible 429 causes in its
[error-code guide](https://developers.openai.com/api/docs/guides/error-codes).

The strict output contract follows the
[Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs).
It addresses a representation failure; it does not establish that any verdict is
semantically correct or that this verifier is selective.

## Accounting and retained artifacts

There were **60 verifier request attempts**, zero new B2 diagnostic calls, and
one separate provider-diagnostic attempt. Trial 1 reports 56,753 input and 18,273
output tokens, with the original simplified estimate of **$0.0148118**. Trial 2's
eight returned replies report 20,386 input and 4,747 output tokens, with a known
subtotal estimate of **$0.0044121**. Its 22 error rows have unknown usage, so its
full aggregate cost remains null. The combined known subtotal is $0.0192239,
not a total invoice. Cache charges can differ from these simplified estimates;
current rates are listed on the [model page](https://developers.openai.com/api/docs/models/gpt-6-luna).

Aggregate measurements are in
[`results/b3_context_development_trials.json`](results/b3_context_development_trials.json).
Private artifacts remain in the original project checkout:

- `outputs/b2-b3-context-luna-pilot-v1/`: all first-trial inputs, replies, errors,
  lineage, usage and offline audit.
- `outputs/b2-b3-context-luna-pilot-v2/`: all strict-schema trial inputs, eight
  replies, 22 provider errors, lineage, usage and offline audit.
- `outputs/b3-context-live-intent-v1.json` and `v2.json`: source commits, settings
  and request caps recorded before the runs.
- `outputs/b3-context-provider-diagnostic-v1.json`: allowlisted provider failure
  details and retry timing; no API key or arbitrary error body.

## Direction after this trial

After provider capacity is available, a new full-selection strict-schema run can
be made in a fresh directory, with the same frozen policy and explicit request
pacing/admission control. Do not patch the 22 failed rows or mix successful rows
from different trials into an apparently complete evaluation. Preserve both
attempts and include their effort in accounting.

For the semantic issue, the valid replies still provide no sign of recovered
coverage. More context alone is therefore unproven as a useful fix. Before another
acceptance-policy experiment, agree on what operational evidence should justify
a root-service diagnosis and independently review concrete packets against that
standard. Any revised criterion must be separately versioned and evaluated against
B2 and always-abstain, preserving the same caches. Do not relax a rule merely to
force some accepted answers. Independent human grounding review, a complete new
scorable run, and held-out evaluation remain pending.
