# B3 context improvement: offline preview

The paired v1 pilot abstained on every case. Its judge assigned all 133 cited
observations `context`, before any deterministic role demotion. One plausible
limitation is that the judge sees only the final citations and eligible summaries,
while B2 used additional evidence in reaching its diagnosis. This candidate
improvement tests the input footprint separately from the acceptance criterion.

The preview builder **only prepares inputs** and cannot produce a model answer.
A separate opt-in runner integration can now execute the context ablation with
`--with-delivered-context`. B1/B2 and the v1 system prompt/acceptance criteria are
unchanged; the default citation-only path remains available. The new input mode
explicitly distinguishes original B2 citations from additional delivered context.
Human support adjudication remains separate work.

## Selection and evidence boundaries

`faultline.b3_context_preview.preview_cached_context` uses the existing cache
preflight to validate source/transcript hashes, the prepared receipt and condition
view, and actual evidence IDs delivered to B2. It reads observations from B2's
initial packet and tool replies. It does not extract facts from assistant replies
or use B2's explanation as independent evidence.

Original citations are preserved. At most six extra observations are selected,
with at most 12 observations in total and 16,000 UTF-8 bytes for the full messages.
The same v1 system prompt is used for the input preview. Original citations and
additional observations are separately identified in the user packet.

Context is selected round-robin from four structural categories:

1. Direct parent/child spans of an original cited trace, matching both trace ID
   and span relationship. Sharing a trace ID alone is insufficient for selection.
2. Pre-onset samples for a cited series or trace operation, and already-delivered
   summary anchors for a cited metric series. One nearest baseline per signal is
   retained, rather than filling the budget with consecutive samples.
3. Candidate-local post-onset observations in a modality not already represented
   by local post-onset citations. Keep one nearest observation per missing modality.
4. Already-delivered post-summary anchors for the same cited candidate metric in
   another service, with their eligible pre/post comparisons.

Distance to original observations or onset orders records within each category;
opaque evidence ID breaks ties. Empty/null additional context is skipped. These
are deterministic input-selection heuristics, not causal judgments. Large changes
do not trigger acceptance, and source count does not imply independence. There is
no service-specific vocabulary, hidden-label filter or desired-answer selection.

Every candidate observation is checked against the same prepared view. The packet
retains only allowed telemetry fields and the text B2 actually received, including
prior truncation. Resolving an ID cannot restore a text suffix B2 never saw.
There are no new telemetry queries or newly computed metric summaries. Conditions,
root labels, receipts, provider settings and local paths are not added to the model
packet. Existing telemetry text remains untrusted observation data.

## Run the offline preview

From this checkout, with the project installed or `PYTHONPATH=src`:

```bash
python scripts/preview_b3_context.py \
  --b2-run /absolute/path/to/outputs/b2-luna-pilot-v2 \
  --prepared /absolute/path/to/data/prepared \
  --manifest /absolute/path/to/manifests/cases.json \
  --output /absolute/path/to/outputs/NEW_CONTEXT_PREVIEW
```

The output directory must be new. The complete pilot selection is preflighted
before the preview package is written. Outputs contain prompt hashes, original
citation IDs, added context with selection reasons, cache lineage and budget
checks. `kind=input_preview_only`, `model_requests=0` and
`performance_results=False` distinguish previews from executed results.

Tests cover record/byte limits, exact trace links, baseline deduplication,
deterministic order, preserving original citations, avoiding assistant-invented
observations, excluding undelivered evidence/private metadata, preserving text
clipping, and refusing a clean value substituted for a stale-view value. An
integration fixture checks clean, missing-log and stale-metric caches. Scripted
unit-test replies test mechanics only; they are not model performance evidence.

The local validation completed with **134 tests passed** and all **30 real cached
pilot inputs** within the record and byte limits. Each received 2–6 extra
observations (169 in total); the largest full input was 7,670 bytes. An independent
output check confirmed that every original cited observation and v1 system prompt
was unchanged, every added ID had already been delivered to B2, and every original
B2 artifact hash still matched. No model requests were made. The private checked
package is `outputs/b3-evidence-review/context_preview_candidate_2/` in the original
project checkout; the earlier draft preview is retained separately.

For example, the reviewed checkout resource packet originally cited four records.
The preview adds six contextual observations, including two explicitly linked
child spans for GetCart (4.647 ms) and GetProduct (2.379 ms) that B2 had already
received. This repairs an identifiable context omission. Those spans alone do not
establish a cause, and no new judgment about the packet has been generated.

## Paired execution

The opt-in runner uses all 30 fixed B2 caches, original model settings and
unchanged v1 acceptance criteria. It preflights the entire selection, saves every
context input before inference, freezes both gate and context implementation
hashes and rechecks the exact input hash at use time. An exact-input client guard
checks the generated request against the preview before sending it. Judgment
coverage includes both original and added IDs. Original B2 diagnoses/usage are
preserved, and the gate still cannot change a candidate or upgrade a B2 abstention.
The selected-record view preserves prior text clipping. Added context is not part
of the original B2 citation set; retain that distinction in artifacts and human
review. API/schema failures remain errors, and no retries are made.

```bash
python -m faultline.cli paired \
  --b2-run /absolute/path/to/outputs/b2-luna-pilot-v2 \
  --prepared /absolute/path/to/data/prepared \
  --manifest /absolute/path/to/manifests/cases.json \
  --output /absolute/path/to/outputs/NEW_CONTEXT_PAIRED_RUN \
  --with-delivered-context --strict-review-schema --execute
```

Omit `--execute` for a complete paired preview with zero model calls. The key
comes from the configured environment variable, never a notebook or result file.
Do not score standalone preview JSONs or reuse v1 replies for a changed prompt.
Compare actual coverage and wrong definitive answers together after new inference;
retaining zero coverage would remain an unhelpful outcome. Any acceptance change
should be a separate ablation, so context and policy effects can be distinguished.
The input builder and integration tests alone do not establish better decisions.

`--strict-review-schema` is an explicit response-format variant. It sends the
existing review fields as a strict JSON schema, including the required nullable
`origin_id`, all four possible roles and the actual supplied evidence IDs. The
parser/gate stays strict, and replies are never filled in or repaired locally.
The schema and its hash are frozen per input before inference and saved with the
raw reply. The complete messages plus schema must fit the input-byte budget.
This addresses two missing-field failures observed in the first real context
trial, which remains preserved and unscored. A new full-selection run must be
reported separately rather than replacing only the failed rows.

This use of required fields and nullable values follows the
[official Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs).

The existing API client uses `max_completion_tokens` with a 1,600-token cap and
JSON-object mode; actual usage and complete replies are saved. These parameters
were checked against the [official Chat Completions documentation](https://developers.openai.com/api/reference/python/resources/chat/subresources/completions/methods/create).
The same `gpt-6-luna` alias is retained, with no model substitution. The
[official model page](https://developers.openai.com/api/docs/models/gpt-6-luna)
lists standard input/output rates of $0.10/$0.50 per million tokens and distinct
cache read/write rates. The paired scorer retains the original simplified cost
estimate for comparability; it is not an invoice.
