# One-shot paired completion recovery — post-hoc supplement

The original common-source v3 experiment is immutable: 360 attempted judgments,
358 valid outputs and two length-limited incomplete responses. Its single-call
protocol and reported failures remain the primary execution record. This plan
is a separately named post-hoc sensitivity analysis, not a repair or replacement
of that frozen study. No new recovery request has been made when writing this plan.

## Eligibility and fixed procedure

- Select the union of incident/condition pairs with an original `status=error`,
  `failure_stage=assessment_validation`, `finish_reason=length` and exactly the
  frozen 800 output tokens. Selection must not use benchmark correctness,
  accept/abstain outcomes or grounding judgments. This selects two pairs.
- Rejudge BOTH arms of each selected pair once: four calls total. This includes
  the originally valid opposite arm. Alternate the order of arms across the two
  pairs using the fixed pair ordering. No repeated sampling until success.
- Keep exact input messages, citation schema, candidate, B2 evidence/view, model
  settings, semantic gate and 800-token cap unchanged. Do not feed the partial
  response to the model or increase budgets for failures.
- Freeze the selected pairs, input/source hashes, settings and attempt inventory
  in a new plan before calls. Persist intent and raw replies. Stop on HTTP 429;
  preserve all attempted failures and untouched remaining calls.
- If all four calls are valid, create a SECONDARY 180-pair projection: retain the
  178 untouched pairs and use both new draws for each of the two recovered pairs.
  Always select the new draw for both arms, irrespective of which decision is
  preferable. Keep original/recovery lineage on every row. If recovery fails,
  report it and do not publish complete secondary scores.

## Interpretation and cost

The original experiment still has one error per arm (0.56%) and only 178 fully
valid matched pairs. Errors are not valid abstentions. Treating the failed
metrics-only case as abstention would falsely credit blocking a wrong B2 answer;
treating the failed full-source case as abstention would count withholding a
correct B2 answer. These facts describe impact, not the recovery selection rule.

For binary endpoints over a fixed 180 denominator, each missing judgment can
contribute 0.56 percentage points; the source-difference uncertainty width can
be 1.11 points. Precision has a conditional denominator and can be more sensitive.
Primary missing-outcome handling and secondary complete scores must be labeled
separately. The secondary sample is failure-selected and post-hoc; it is not a
fresh held-out replication or proof that output failures never occur.

Study spending includes all original 360 calls plus up to four recovery calls.
Recovery-workflow usage counts original and repeated judgment work for selected
cases, with B2 counted once. Preserve selected-judgment usage separately from
workflow usage. Symmetric pair recovery is an experimental remeasurement, not a
newly validated deployment retry policy. B1/B2 and all original B3 outputs stay
unchanged. No cloud handoff or teammate message is authorized by this supplement.
