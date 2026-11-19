# Ta Chun baseline and experiment contribution for Milestone 3

This is a report-ready contribution, not the complete team submission. Combine
with Jim's data-method notes and Siva's actual grounding review/failure analysis.
Measurements below describe development pilots, not held-out performance.

## System implemented

We implemented B1, a single-call Luna baseline over a deterministic telemetry
summary, and B2, a bounded tool-using agent starting from the same summary.
Read-only tools query logs/metrics/traces, summarize metrics and resolve evidence
IDs against the current view. Model inputs exclude labels and perturbation metadata.
Prompts, replies, trajectories, failures, hashes and usage are retained.

Siva implemented B3 as a hybrid gate: Python validates provenance, evidence, time
and trace relationships; one call to the same Luna model judges cited evidence.
Acceptance requires candidate-local initiating-cause evidence and another modality
supporting that mechanism. Contradiction or insufficient support causes abstention.
The candidate is fixed and a B2 abstention cannot become an answer.
The separately versioned v2 judges operational support and distinguishes positive
cross-source corroboration from weaker convergent local metrics with another
source checked. Both routes preserve the candidate and existing abstentions.

Ta-Chun integrated whole-selection cache preflight, paired execution, shared
configuration, failure preservation and strict scoring. B3 reuses exact B2 v2
diagnoses/citations. Its usage includes cached B2 plus incremental verification.
The integration passed 124 tests before the full paired run.

## Experiments and results

We ran B1, two B2 iterations and complete B2/B3 v1 and v2 development pilots.
Each uses 10 incidents under clean, missing-log and stale-metric views: 30
observations per system but only 10 service-fault groups. Luna used reasoning
effort `none` and provider-default temperature.

| Aggregate metric | B1 | B2 v2 | B3 v1 | B3 support v2 |
| --- | --- | --- | --- | --- |
| Candidate correct / all | 21/30 | 22/30 | 22/30 | 22/30 |
| Answered / all | 26/30 | 29/30 | 0/30 | 7/30 |
| Wrong definitive / all | 6/30 | 8/30 | 0/30 | 0/30 |
| Answered-case precision | 76.9% | 72.4% | Undefined | 100% (7/7) |
| Estimated cost USD | 0.0262 | 0.2221 | 0.2295 | 0.2346 |
| Mean seconds | 3.37 | 10.12 | 13.99 | 15.72 |

Candidate accuracy includes abstentions. Wrong definitive means an incorrect
candidate with `abstain=false`, divided by all observations. B1's figures audit
original replies; one correct reply had an invalid citation, giving accepted-and-
correct/all of 20/30. All 30 B2 v2 outputs and all 60 paired records passed strict
validation. The paired run made 30 verifier calls and no new B2 calls.
Incremental verification cost was estimated at $0.0074 for v1 and $0.0125 for v2
using simplified token rates, not invoices. Controls were scored separately.

## What worked, failed and changed

B2 v1 had one invalid-citation rejection and three input-budget failures. Early
final-budget reservation and strict service/citation schemas reduced rejections
from 4/30 to 0/30 in a complete new v2 run. Original failures were retained;
the two changes were not experimentally isolated. Mechanical validity does not
establish causal support.

The original B3 integration worked operationally, but every judgment was `insufficient`.
The judge labeled all 133 observations as context; no origin/corroboration pair
qualified. B3 withheld all eight wrong B2 answers and all 21 correct answers,
retaining one existing abstention. Even clean and missing-log coverage fell from
10/10 each to zero. Gate-only candidate accuracy stayed unchanged. The zero wrong-
answer rate therefore does not demonstrate useful selective verification.

Five citation sets had only one modality, but the other 25 also failed.
Possible causes include limited cited evidence, conservative origin criteria and
judge calibration. These remain hypotheses. Benchmark-correct answers are not
automatically supported, so the 21 withheld correct answers cannot yet be called
human-verified false rejections. Independent support review is pending.

V2 controls initially encountered HTTP 500, then succeeded unchanged; a complete
four-control set passed before the full new pilot. All 30 v2 results were valid.
Seven correct answers remained answered, 14 correct answers and all eight wrong
answers became abstentions, and one original abstention was retained. All seven
accepts (four unique incidents) used convergent metrics; positive cross-source
accepts remained zero. This improves on v1's complete abstention but does not
establish the original cross-source verification benefit. Criterion, context and
schema changes are bundled, so their individual effects were not isolated.

## Remaining gaps and prioritized final two weeks

The main comparison now executes, but useful coverage and independent grounding
have not been demonstrated. No held-out inference was performed. First, Siva will
review a small citation sample independently with another reviewer, preserving
judgments before unblinding where feasible, and analyze rejection causes. Prepared
packets omit conditions, labels and B3 outcomes; they are not completed reviews.

Next, use the review to decide whether policy revision is justified. Version
any change and run a complete new development iteration, retaining v1. Report
both withheld wrong and withheld correct answers; do not tune only for zero wrong
answers. Then freeze the policy/configuration before the final week's 60-incident
held-out evaluation across three conditions, followed by report/demo integration.
New datasets, UI work and broader agent features remain outside the core scope.
The absence of positive cross-source accepts and low coverage remain limitations,
not evidence that the project's success criteria have been met.
