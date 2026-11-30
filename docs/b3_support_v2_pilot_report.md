# B3 v2 paired development pilot

## Outcome

After the unchanged failed request and all four controls succeeded, we completed
the full 30-pair v2 pilot on November 19. All 30 B3 calls returned valid results;
there were no HTTP 500s, other errors, retries or unrun cases. Strict scoring of
all 60 paired rows succeeded and was independently replayed. B1/B2 were not rerun.

V2 answered seven cases, all benchmark-correct, and abstained on 23. It withheld
all eight wrong B2 answers and 14 correct B2 answers, retaining one original
abstention. **All seven accepts used the weaker convergent-metrics route. Positive
cross-source accepts remained zero.** Thus this is evidence of limited operational
selection on this pilot, not proof that positive cross-source verification improved.

The seven answers cover only four unique incidents. There are 10 incidents/groups
overall, with three paired views each; neither the 30 observations nor the seven
answers should be treated as independent incidents. No held-out inference or
independent human grounding adjudication is complete.

## Frozen execution

The policy is Siva's `b3-operational-support-v2` from `0f9433d`; the execution
checkout was `b12c88a`. Original B2 v2 (`1fb0d94`) diagnoses, usage and artifact
hashes were reused exactly. No production code, prompt, schema, model setting or
cap was changed during the HTTP investigation or this pilot.

The model was `gpt-6-luna`, effort `none`, provider-default temperature. V2 used
one call per case, 800 output tokens, a 14,000-byte joint input/schema budget and
at most 24 evidence IDs. It added bounded context already delivered to B2 and
compact metric comparisons, not unrestricted new retrieval. The frozen shared
configuration hash is:
`f72cb19536d9a889d7954b76a01eba104f2dfc5778c570da7ebb31ec29600215`.

V1 versus v2 bundles changed acceptance criteria, delivered context, output schema
and budgets. Their difference is descriptive, not an isolated estimate of which
change caused improvement. Controls and diagnostic requests are separate from
pilot usage. See `b3_http500_diagnosis.md` for the request investigation.

## Results and tradeoff

Candidate accuracy scores the retained top service, including abstentions.
Wrong definitive means an incorrect candidate with `abstain=false`, divided by
all observations. Coverage is answered/all; precision is correct answers/answers.

| Condition | B2 answered | V2 answered | B2 wrong definitive | V2 wrong definitive | Correct B2 answers withheld | V2 accepted support mode |
| --- | --- | --- | --- | --- | --- | --- |
| Clean | 10/10 | 4/10 | 0/10 | 0/10 | 6 | 4 convergent metrics |
| Missing logs | 10/10 | 3/10 | 0/10 | 0/10 | 7 | 3 convergent metrics |
| Stale metrics | 9/10 | 0/10 | 8/10 | 0/10 | 1 | None |
| Equal-weight aggregate | 29/30 | 7/30 | 8/30 | 0/30 | 14 | 7 convergent metrics; 0 cross-source |

Candidate accuracy remains 22/30 (73.3%) in B2, B3 v1 and B3 v2, as required by
gate-only design. V1 coverage was 0%; v2 coverage is 23.3%, versus B2's 96.7%.
V2 answered-case precision is 7/7 (100%), compared with B2's 21/29 (72.4%). This
small development result is not a guarantee of future precision. Stale-only v2
precision is undefined because no answers were given.

The model judged eight cases supported and 22 insufficient. One supported case
was already a B2 abstention and correctly remained abstained. No B2 candidate was
changed or original abstention upgraded. The eight wrong B2 answers all became
abstentions; seven correct answers remained answered and 14 became abstentions.

The nontrivial coverage is an improvement over v1's always-abstain behavior, with
substantial remaining loss of correct answers. All accepts relied on multiple
local metric families after another source was checked; that is explicitly weaker
than positive corroboration from independent modalities. Label correctness does
not establish semantic evidence support. Human review must determine whether
these seven accepts are justified under the operational criterion and whether
withheld answers were actually supported. Do not call all 14 withheld correct
answers human-verified false rejections or all seven accepts cross-source-supported.

## Efficiency and validation

The new API work was 30 verifier calls: 67,850 input tokens, 11,411 output tokens
and a simplified incremental cost estimate of $0.0124905. Deployed B3 totals,
including the cached B2 work, were 2,227,198 input tokens, 23,799 output tokens,
126 diagnostic tool dispatches and $0.2346193 estimated cost. Mean deployed
latency was 15.72 seconds, versus B2's 10.12; mean incremental latency was 5.61.
These use the original $0.10/$0.50 per-million-token rates, not invoice amounts.
Replayed B2 usage is not an additional API bill for this experiment.

For all 30 cases, original B2 diagnosis/usage and source hashes matched; actual
judge messages/schemas matched their frozen previews; parsed reviews matched raw
provider replies; token totals matched provider usage; and candidates/abstentions
obeyed the gate-only constraints. Source hashes matched the saved configuration.
The offline suite remains at 160 passing tests; no dependency was added.

## Handoff and remaining work

Tracked aggregate evidence is `results/b3_support_v2_paired_pilot.json`. Original
private results are in `outputs/b2-b3-support-v2-pilot-maxtai-v1`. Local-only transfer
archives are `outputs/b3_support_v2_pilot_review.zip` and
`outputs/b3_support_v2_pilot_results.zip`; neither was uploaded to Drive.

The review archive contains the exact 30 model-input packets and blank templates,
omitting conditions, root labels and B3 decisions. It separates positive cross-source
support from operational metric support. Siva and another reviewer should select
6-10 cases independently before outcome inspection where feasible, retain individual
judgments and adjudicate separately. Prior knowledge must be recorded honestly.
The full result archive includes model replies, previews, scores and the private
review-ID mapping. Templates are not completed human review.

Priorities are independent grounding and failure analysis, then a decision about
the evidence-support claim and frozen policy before held-out evaluation. The
absence of positive cross-source accepts is a material limitation for the original
research focus. Do not add more techniques or tune on held-out labels to conceal it.
