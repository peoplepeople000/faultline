# B3 context improvement: offline preview

The paired v1 pilot abstained on every case. Its judge assigned all 133 cited
observations `context`, before any deterministic role demotion. One plausible
limitation is that the judge sees only the final citations and eligible summaries,
while B2 used additional evidence in reaching its diagnosis. This candidate
improvement tests the input footprint separately from the acceptance criterion.

This implementation **only prepares inputs**. It cannot call a model or produce
an answer, verdict or measured accuracy. B1/B2, the v1 verifier, its system prompt,
and the paired runner are unchanged. A real context ablation still requires explicit
runner integration, frozen configuration and new paired verifier calls. Human
support adjudication remains separate work.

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

## Integration proposal

First compare the preview footprint with v1 on the reviewed packets. If the team
pursues live inference, use a separate versioned context experiment, all 30 fixed
B2 caches, the original model settings and unchanged v1 acceptance criteria. The
new runner must validate judgment coverage against the union of original and
added IDs, preserve the original B2 diagnosis/usage, bind all records to the
current view and freeze hashes of both gate and context-selection code. Added
context is not part of the original B2 citation set; retain that distinction in
artifacts and any new human review.

The existing paired runner does not consume this new packet schema yet. Do not
feed these preview JSONs to the scorer or reuse v1 judge replies for a changed
prompt. Report actual coverage and wrong definitive answers together after new
inference; retaining zero coverage would remain an unhelpful outcome. Any change
to acceptance criteria should be a separate ablation, so context and policy
effects can be distinguished. Nothing here establishes that richer context will
improve the judge's decisions.
