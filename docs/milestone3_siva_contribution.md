# Siva: verification, reliability evaluation and failure analysis

This preserves Siva's pre-execution checkpoint. Subsequent unchanged-request
diagnostics and the complete v2 pilot are recorded in `b3_http500_diagnosis.md`
and `b3_support_v2_pilot_report.md`. Independent human grounding remains pending.

## Implemented contribution

I implemented B3 as a hybrid verification stage over the exact cached B2 diagnosis.
The runner binds each case to the same prepared telemetry view and validates
artifact/transcript hashes, evidence IDs, timestamps and original B2 usage. The
LLM evaluates the meaning of the supplied observations; deterministic checks
enforce evidence scope, output structure and the accept/abstain policy. B3 never
changes the candidate or upgrades an existing B2 abstention. Source/config hashes,
actual prompts/replies, incremental usage, errors and cached B2 lineage are saved.
No benchmark labels or corruption receipts are passed to the judge.

This directly addresses the implementation question raised in Milestone 2: valid
IDs are necessary but do not establish support. The original judge assessed
candidate-local initiating evidence, independent corroboration, affirmative
counterevidence and unresolved disagreement. Missing observations and flat
metrics were not treated as proof of contradiction or known corruption.

## Completed original paired result

Ta-Chun integrated this interface and completed all 30 original B2/B3 pairs over
10 development incidents and three evidence conditions. V1 abstained in every
case. It withheld eight wrong B2 answers and 21 correct answers, retaining one
existing abstention. Coverage fell from 29/30 to 0/30; candidate accuracy remained
22/30 because the candidate was preserved. B3 answered-case precision is undefined,
not 100%. An always-abstain policy produces the same answer behavior, so this
result does not demonstrate useful selective verification.

The judge itself assigned all 133 original observations context; the deterministic
gate demoted no roles. Preliminary inspection of eight fixed packets highlighted
large local metric changes, normal or early traces, incomplete dependency links
and ambiguous upstream logs. This inspection is not an independent human grounding
reference. Two independent human reviews and separate adjudication remain pending.
Benchmark correctness and evidence sufficiency must be assessed separately.

## Diagnosis and targeted development changes

V1 requested stronger causal proof than the practical task usually supplies and
required positive support in a second modality. A bounded context experiment
added already-delivered baselines and trace links while retaining the criterion.
Its valid replies remained insufficient. That experiment is incomplete: the
JSON-object trial had 28 valid replies and two missing-field failures; the
strict-schema trial had eight valid replies followed by 22 HTTP 429 errors.
All rows remain preserved, and strict scoring rejects both incomplete trials.
They are not evidence of improved accuracy or coverage.

The new opt-in v2 instead assesses operational diagnostic support jointly. It
checks baseline ranges and timing, competing services, meaningful cross-source
evidence and limitations. It distinguishes positive cross-source corroboration
from convergent local metric support with other sources checked; these modes must
be reported separately. Repeated samples, latency quantiles, routine logs and
normal status alone are insufficient. Comparable alternatives and affirmative
counterevidence block acceptance. The weaker metric route does not establish
cross-source causation and requires particular attention in the human audit.

Input compaction retains count/minimum/mean/maximum, the maximum's timestamp and
the shared incident window. Strict schema requires all assessment fields while
allowing every verdict. A rate-limit circuit stops further API calls after the
first HTTP 429 and retains remaining cases as not_run. Unknown failed-call usage
stays null; no failed outputs are repaired or relabeled as ordinary abstentions.

## Current validation and limits

The offline suite passes 155 tests, including positive/negative gate paths, same-
view stale-value binding, source preservation, candidate/abstention invariants,
usage accounting, strict parsing and provider failure handling. All 30 v2 input
previews validate; an independent software audit checks 395 supplied observations
against their original views. The eight-case review pack contains blank human
templates and no new model judgments. Software fixtures and previews are not LLM
performance results or human adjudication.

At this checkpoint, live v2 controls/pilot remain pending provider capacity. Four
positive synthetic-control requests received HTTP 429 before any model judgment;
no v2 pilot requests were made. A check after a complete cooldown identified an
exhausted token limit, and a replacement credential encountered the same token
limit. The latest Retry-After delay was 23,069 seconds.
The indicated next window is around 09:12 America/New_York on November 19. These
are capacity failures, not insufficient-evidence verdicts. No v2 benefit is
currently established; any later run must be reported from its saved outcomes.

The comparison remains paired over the same cached B2 views. Condition variants
and repeated development attempts do not increase the independent incident count.
Use the frozen policy before any held-out evaluation, report coverage with wrong
definitive answers and precision, and keep human support judgments separate from
root labels. Independent grounding adjudication, a complete new scorable v2 run,
and held-out evaluation remain outstanding.

Implementation: `b3_support_v2.md`. Original paired measurements:
`b2_b3_luna_paired_pilot_report.md`. Retained context trials:
`b3_context_luna_pilot_report.md`. Detailed source/config/usage aggregates are in
the corresponding `docs/results/` files and private output packages.
