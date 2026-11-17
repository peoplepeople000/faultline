# Ta Chun baseline and experiment contribution for Milestone 3

This is a report-ready contribution, not a complete team submission. Merge with
Jim's data-method notes and Siva's actual verifier work. No verifier results should
be inserted until measured.

## System implemented

We implemented B1, a single-call Luna baseline over a deterministic current-view
summary, and B2, a Luna agent with bounded telemetry queries, metric summaries
and evidence lookup. Both use the same initial packets on every pilot pair.
B2 permits up to eight model requests and 12 tool dispatches; byte-based context
budgets, completion caps and explicit stopping rules bound investigation. Model
inputs exclude ground truth, answer-bearing filenames and perturbation metadata.

The shared runner validates prepared-data provenance and preserves prompts,
provider replies, tool trajectories, failures, hashes, tokens, cost estimates and
latency. Successful B2 runs emit same-view diagnosis caches for B3, including the
full B2 cost. B3 itself is not yet implemented.

## Baseline and current results

We ran 10 development-pilot incidents under clean, missing-log and stale-metric
conditions: 30 observations per system, but only 10 incidents/groups. No held-out
inference was performed. Both systems used `gpt-6-luna`, reasoning effort `none`,
and provider-default temperature.

Candidate accuracy scores `top_service`, including abstentions. Wrong definitive
means a wrong candidate with `abstain=false`, divided by all observations;
coverage is the fraction answered. Semantic support is a separate human-review
outcome and has not been measured yet.

| Condition | B1 candidate correct | B2 v2 candidate correct | B1 wrong definitive | B2 v2 wrong definitive | B1/B2 answered |
| --- | --- | --- | --- | --- | --- |
| Clean | 10/10 | 10/10 | 0/10 | 0/10 | 10/10; 10/10 |
| Missing logs | 10/10 | 10/10 | 0/10 | 0/10 | 10/10; 10/10 |
| Stale metrics | 1/10 | 2/10 | 6/10 | 8/10 | 6/10; 9/10 |

B1 raw candidate accuracy was 21/30 (70%); one correct clean reply had an invalid
citation, giving accepted-and-correct/all of 20/30 (66.7%). B2 v2 was 22/30
(73.3%), with all 30 outputs accepted. B2 answered more often but increased
aggregate wrong definitive answers from 20% to 26.7%. Estimated cost increased
from $0.0262 to $0.2221 and mean latency from 3.37 to 10.12 seconds. Estimates
exclude smoke tests and are simplified token-rate estimates, not invoices.

## Experiments and changes attempted

B2 v1 completed 30 attempts but produced one invalid-citation rejection and three
input-budget failures. We added early final-budget reservation and dynamic strict
output schemas restricting services/citations to supplied choices. A complete
new v2 run had zero rejected outputs and generated all 30 reusable caches.
V1 was retained without repair or selective retry. Both changes were enabled
together; stochastic variation and their individual effects were not isolated.
Schema validity is mechanical reliability, not semantic evidence verification.

## What worked and failed

Tool calling, current-view access, trajectory capture and usage accounting worked.
B2 made 156 model requests and 126 tool dispatches, including 51 trace queries.
For one stale emailservice incident, extra traces identified slow confirmation
calls and corrected B1's wrong candidate. However, eight stale cases still ended
in incorrect definitive diagnoses. In two cases B1 had abstained but B2 answered
incorrectly after additional investigation. Plausible trace narratives and latency
symptoms did not reliably establish the initiating service. Targeted stale values
hide root metrics, and querying the same view cannot recover their originals.

## Remaining gaps and final two weeks

The primary B2/B3 research comparison, independent human grounding review and
held-out evaluation remain incomplete. Siva's verifier is not available yet.
Current baseline comparisons are descriptive development findings, not evidence
of verification benefit or generalization.

First priority is to implement and integrate explicit support/contradiction/
insufficiency criteria over cached B2 diagnoses and complete a small independent
grounding review. Next, freeze the shared model, budgets, verifier policy and
evaluation configuration; run paired B2/B3 development tests and inspect harmful
as well as helpful decisions. In the final week, run the fixed 60-incident held-out
selection under all three conditions without test-driven tuning, analyze reliability/cost tradeoffs, and
finish the team report and replay demo. Contradictory-signal synthesis, new
datasets and UI work remain outside the core scope.
