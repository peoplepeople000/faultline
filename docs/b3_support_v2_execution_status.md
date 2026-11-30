# B3 v2 controls and execution status: November 19

Historical checkpoint before the HTTP investigation. The unchanged request and
all four normal-client controls subsequently passed; see `b3_http500_diagnosis.md`.
Earlier errors and unrun rows below remain preserved as originally measured.

## Outcome

Ta-Chun integrated Siva's `feat/b3-diagnostic-support-v2` at `0f9433d` into
`feat/b1-baseline` without changing the frozen v2 policy. The expanded offline
suite passed 160 tests. All 30 input previews passed a separate same-view audit:
395 supplied observations were checked, original citations were preserved, and
baseline minima/maxima and post-maximum times matched their catalogs. The largest
input was 10,500 bytes with at most 17 IDs, within the 14,000-byte/24-ID caps.
Original B2 v2 and B3 v1 private artifact hashes remain unchanged.

**The full v2 pilot was not started.** Live controls are incomplete because the
convergent-metrics positive control returned HTTP 500 in two separately saved
control rounds. This is a provider failure with no model assessment, not an
insufficient-evidence or semantic-control verdict. No B1/B2 inference was run.

## Actual control results

The reproducible runner uses the production v2 prompt, response schema, parser,
structural gate, completion/input caps and original B2 model settings. Expected
outcomes stay outside model messages. The synthetic inputs are not benchmark
incidents or human grounding references.

| Control | First round | Second round | Isolated follow-up |
| --- | --- | --- | --- |
| Explicit local failure with positive cross-source evidence | Passed: supported / cross_source | Passed: supported / cross_source | Not repeated |
| Convergent local metrics with another source checked | HTTP 500; no verdict | HTTP 500; no verdict | Not repeated |
| Normal-only evidence | Not run | Not run | Passed: insufficient |
| Affirmative dependency counterevidence | Not run | Not run | Passed: contradicted |

There were six HTTP request attempts: two complete positive-control replies, two
complete negative-control replies and two HTTP 500 errors. Each full round stopped
at its first failure. Its negative rows remain `not_run`; later isolated calls
are recorded separately, not substituted into old runs. The second round was an
explicit new attempt after the first provider failure, with identical inputs;
the original round was not overwritten. There are no automatic retries.
Neither failed request provided an allowed retry delay or a quota/rate-limit code.
Do not infer the cause of HTTP 500 from that absence.

The live replies show acceptance of explicit cross-source support and rejection
of the two negative fixtures. Three distinct control types passed. The weaker
metric-support route remains unvalidated; calibration and benchmark selectivity
are not established. No v2 paired score is available.
Passing scripted offline gates is not a substitute for these missing observations.

## Next step and preserved evidence

Keep B1/B2 and the original B3 results unchanged. Once provider requests can
complete, run the unchanged controls in a new directory. Start the 30-pair pilot
only after `summary.json` reports `proceed_to_pilot=true`; retain separate mode
counts for positive cross-source and weaker convergent-metric support. Do not
change policy, evidence or budgets merely to obtain successful control responses.
Siva's independent grounding evaluation remains pending and requires actual
new pilot outputs before judging the revised system.

Tracked aggregate evidence: `results/b3_support_v2_maxtai_execution.json`.
Private records: `outputs/b3-support-v2-controls-maxtai-v1` and
`outputs/b3-support-v2-controls-maxtai-v2`. Their inference commit is `8996b18`.
Isolated negative calls are in `outputs/b3-support-v2-control-negative-normal-maxtai-v1`
and `outputs/b3-support-v2-control-negative-dependency-maxtai-v1` at `78190e1`.
Partial sets can never set `proceed_to_pilot=true`, even when their cases pass.
The original Siva capacity history remains in `b3_support_v2.md`; this follow-up
occurred after its recorded safe retry window. Original v1/context trials are
not replaced or reclassified by this attempt.

```bash
python -m faultline.b3_controls --b2-run outputs/b2-luna-pilot-v2 --execute \
  --output outputs/NEW_V2_CONTROLS
# Only after all four controls pass:
faultline paired --b2-run outputs/b2-luna-pilot-v2 --diagnostic-support --execute \
  --output outputs/NEW_V2_PAIRED_PILOT
```
