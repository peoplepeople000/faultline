# Held-out B2/B3 execution plan

Prepared December 1, 2026, from `main` at `0bc508d`. This is an execution plan,
not new benchmark results. No held-out model request was made while preparing it.
New implementation branches should start from this main revision or a reviewed
descendant, preserving the merged Milestone 3 results.

**Execution update (December 1):** B2 is now complete: 180/180 valid outputs,
882 model requests, zero HTTP/rate-limit failures or retries, and 180 validated
caches. The B1/B2 comparison and local ZIP handoff are documented in
`docs/b2_held_out_results.md`. B3 held-out inference has not run: the user confirmed
Siva has not yet supplied the common-policy metrics-only/full-source interface.
The stages below retain the execution recipe and remaining acceptance criteria.

**Proposed ownership revision (December 1; awaiting Siva's agreement):** Max's
front half is complete: B2/data preparation, the held-out B2 run, preserved
candidates/evidence, B1/B2 table and verified Drive handoff. Siva is asked to own
the remaining verifier implementation/integration, controls, both held-out B3
arms, final comparison table, grounding review and failure analysis. Methodology
and frozen B1/B2 artifacts are unchanged.

## 1. Handoff verified

Jim added two reports after the merged Milestone 3 commit `aa22942`; agent and
verifier code were unchanged. The local suite passed 160 tests on updated main.
The downloaded handoff is retained privately under
`outputs/jim-handoff-2026-12-01/`; its ZIP SHA-256 is
`83927a8c3db61a7beef0ec3ab602145710e1431373c194d843f69c02603014af`.
Its integrity/readback audit is `outputs/jim-handoff-validation-2026-12-01.json`.

- **B1:** 180 readable replies, 60 held-out incidents, 20 service-fault groups.
  The saved plan matches the current frozen manifest; recorded B1 implementation
  hashes match main. Independent raw-decision replay matches Jim's audit within
  floating-point summation tolerance. Preserve the originals; do not rerun B1.
- **Validation matters:** only 171 B1 outputs pass citation/format checks. All
  nine rejections cite an ID not supplied to B1. There are 164 raw definitive
  answers with 65 errors, versus 155 validated definitive answers with 62 errors
  and 93 correct answers. For stale metrics, these counts are 50 raw wrong answers
  versus 48 validated wrong answers. Always identify which definition is reported.
- **Review:** the ZIP contains filled `Jim_review.csv`, `Evidence.html` and
  `AI_assisted_review.md`. All 14 observations map to the original withheld-correct
  pilot cases: eight development incidents and 106 within-packet citation references.
  Verdicts are four supported, nine insufficient and one contradicted. All four
  supported cases hit the same baseline-comparison rejection. These are AI-drafted
  judgments endorsed by Jim, with selection outcomes known, not independent blind
  adjudication or a benchmark-wide false-rejection estimate.
- **Coverage control:** the ZIP's retrospective `pilot_coverage_control.md` shows
  that retaining B3's observed answer counts within each condition also yields
  seven correct pilot answers, because all eligible clean/missing-log B2 answers
  were correct. Those quotas use evaluator-only conditions and observed outcomes;
  they are descriptive, not a deployable policy or a significance test.

## 2. Readiness gaps before inference

Findings below distinguish the original main snapshot from preparation completed
on `feat/held-out-b2-readiness` (December 1). B2 inference is complete; B3 is pending.

| Gap | Current finding | Action/owner |
| --- | --- | --- |
| Held-out telemetry | Ready locally: all 60 incidents prepared separately; all 180 conditions pass data replay and match Jim's B1 initial-summary hashes. | Ta-Chun: retain validation artifacts and receipts; transfer only when requested. |
| Two verifier settings | No metrics-only source selector exists. Current v2 accepts only positive cross-source support or convergent metrics with a non-metric check. Removing logs/traces alone makes both routes impossible. | Siva: define and implement one common, meaningful decision policy for both source settings before freezing. |
| Rejection-rule revision | Main still rejects the entire assessment if any active supporting metric lacks a qualifying comparison. The same check also blocked one review-insufficient case. | Siva: test any eligibility annotation/filter/reassessment fix on development data; do not simply delete the guard based on the four positives. |
| B2 capacity/recovery | B2 now stops on HTTP 429, saves per-request/tool checkpoints, and supports explicit `--resume` for untouched cases. The real 180-observation batch finished with no errors or retries. B3 recovery still needs review for the eventual two-arm runner. | Ta-Chun: B2 complete; preserve original caches. See `docs/b2_implementation.md`. |
| Final table | Provenance-checked B1/B2 table is complete, with B1 raw/validated definitions separate. B3 rows remain explicitly pending; no source effect is claimed. | Proposed Siva handoff: integrate/run the two arms after controls pass, score separately, and complete the table. |

## 3. Stage A: acquire and validate data (Ta-Chun, can start first)

1. Use the unchanged `manifests/cases.json`, `manifests/source_lock.json` and
   `configs/pilot.json`. The source-data configuration hash matches Jim's
   `1d0805c256f3f741bdf9e15156146769fff99fca6583a945c39adc0b36312173`.
2. Download the 60 manifest-selected held-out source cases with the existing
   checksum-verified downloader. They contain 240 case files, 622,240,333 bytes
   (593.4 MiB), plus the small pinned index. Existing valid files can be reused.
3. Prepare into `data/prepared-held-out-v1`, leaving pilot data and receipts intact:

   ```bash
   faultline prepare --selection held_out --raw data/raw \
     --output data/prepared-held-out-v1 --config configs/pilot.json
   ```

4. Verify all 60 receipts, source checksums, three condition views, perturbation
   effects and exclusion of labels/private metadata from model packets. Recompute
   each B1-compatible initial summary and compare its hash with Jim's corresponding
   B1 artifact for all 180 pairs. This is an input-equivalence check, not tuning
   against held-out answers. Stop and resolve provenance mismatches before calls.
5. Produce all 180 B2 input previews with no API key/calls. The downloader and
   `verify_handoff.py` now both accept `--selection held_out`. This selection
   preserves the manifest's existing split; no new split is generated.

## 4. Stage B: operational preflight and one B2 run (Ta-Chun)

Before paid inference, test the rate-limit stop, pending/not-run accounting and
restart rules on development fixtures. Freeze those rules with the run config.
Preserve unknown usage as unknown. Do not turn invalid replies into ordinary
abstentions, silently repair them, or retry until a correct/valid answer appears.
Any deliberate recovery attempt must have an immutable prior record, the same
frozen settings and explicit selection-independent eligibility. If unresolved
failures prevent strict scoring or B3 cache creation, report incompleteness and
unknown outcomes; do not shrink the cohort silently.

Retain the existing B2 model/settings and numerical budgets: Luna, effort none,
provider-default temperature, 24,000-byte summary, two records per source/service,
1,200 output tokens/request, eight model requests, 12 tool dispatches, 96,000-byte
per-request content and 384,000 cumulative input bytes, 8,000-byte tool results,
strict service/citation decoding and final-budget reservation. Archive prompts,
schemas, source/config hashes and actual provider model fields. A model alias is
not proof that its underlying snapshot stayed unchanged across dates.

After the data and runner gates pass, run one new B2 selection:

```bash
faultline b2 --selection held_out --prepared data/prepared-held-out-v1 \
  --model gpt-6-luna --reasoning-effort none --constrain-output \
  --max-summary-bytes 24000 --records-per-source 2 --max-output-tokens 1200 \
  --max-model-calls 8 --max-tool-calls 12 --max-context-bytes 96000 \
  --max-total-input-bytes 384000 --max-tool-result-bytes 8000 \
  --input-usd-per-million 0.10 --output-usd-per-million 0.50 \
  --execute --output outputs/b2-luna-held-out-v1
```

This diagnostic recipe now has a tested, versioned operational policy. A 429
stops the batch without automatic retries. After the saved cooldown expires,
repeat the identical command with `--resume` to continue untouched cases only.
The failed case remains an error, so a resumed batch can still be incomplete for
strict paired scoring. Preview and execute are different frozen configurations:
use a new output directory for the real run. The pilot shell script hardcodes
`--selection pilot`, so it cannot be used unchanged for this run. Recorded prices
are the project's existing simplified estimates, not verified current invoices.

Save all 180 attempts, original model replies, initial summaries, tool trajectories,
all evidence actually delivered, citations, decisions and usage. Successful cases
must emit same-view B2 caches. Save more than the final answer/cited subset, so
Siva can build both source settings without new B2 investigations. B2 is not rerun
separately for each verifier setting.

## 5. Stage C: freeze a fair source comparison (Siva, alongside stages A/B)

The experiment is **verification-stage metrics-only versus metrics/logs/traces,
conditioned on the same multimodal B2 candidate**. It is not a comparison of an
entire metrics-only diagnostic pipeline with an entire multimodal pipeline.

- Keep candidate, condition view, exact metric evidence/comparisons, model,
  sampling, common decision rules and resource caps fixed. A strict two-modality
  acceptance requirement cannot serve as the common policy: the metrics-only arm
  would be forced to abstain by construction. The intended metric-only positive
  path must be meaningful and covered by controls, while stronger cross-source
  support remains separately labeled.
- Build the common metric packet once. The full-source arm adds only bounded,
  already-delivered logs/traces. Do not give metrics-only extra metrics to fill
  unused space or evict its metrics to fit the other arm. Both can share the same
  cap while actual token counts differ.
- Current `b2_claim` can contain conclusions from logs/traces. Remove it from
  **both** judge packets, or use an identical candidate-only hypothesis, to avoid
  leaking non-metric evidence into the metrics-only judge. Keep the original
  B2 rationale privately for lineage. Filter ID enums, catalogs, original-citation
  lists and other model-facing fields consistently with each arm's visible data.
- Define any change to baseline eligibility/reassessment before held-out calls.
  Preserve the raw model assessment and record effective gate decisions separately.
  Validate on all 30 development views, not only the four review-supported cases;
  include the review-insufficient blocked case and negative controls.
- Run positive and negative controls for each setting and inspect source-leakage,
  candidate/abstention invariants, cap accounting and parser behavior. Freeze one
  policy commit plus arm-specific prompt/schema/input hashes before inference.
  No selection based on B1 held-out individual outcomes or later B2/B3 scores.

Main has no source-arm CLI today. Siva's reviewed interface must be integrated
and dry-run before issuing commands for these arms; `--diagnostic-support` alone
does not implement the requested two-setting experiment.

## 6. Stage D: execute two B3 arms and compare (proposed Siva ownership)

After B2 and stage C are ready, preflight both source packets for all 180 pairs.
Run each arm in a fresh directory against the same immutable B2 caches:
180 verifier assessments per arm, up to 360 new judge requests under the one-call
policy. Keep controls and development revisions outside held-out results. On 429,
stop new calls, preserve remaining pairs as not-run and respect the provider delay.

Use separate B2/B3 paired run directories/configs for the two arms. Each has 360
rows and can use the existing strict paired scorer when complete and valid.
The final table has four variants (B1, B2, B3 metrics-only, B3 full-source) with
180 observations each; the replayed B2 row is counted only once in that table.
Do not concatenate both arms' duplicate B3 labels or relabel B1 rejections as valid.

Report candidate accuracy, raw/validated completion, answered/all, wrong definitive
answers/all, answered precision, wrong B2 answers blocked and correct B2 answers
withheld, overall and per condition (60 observations each). Include remaining
wrong accepts and correct answers regained by adding logs/traces. Keep unsupported
reasoning, benchmark label errors and validation failures distinct. B1's contextual
raw audit is separate from strict B2/B3 scoring and retains all 180 denominators.

For the primary source effect, directly pair the two B3 arms by incident/condition
and immutable B2 lineage, and show every accept/abstain transition. Bootstrap the
direct arm difference over the 20 service-fault groups, retaining repeated
injections/conditions together; do not subtract confidence-interval endpoints
from separate B3-minus-B2 reports. Report costs incrementally and including B2;
the reused B2 deployment cost is not new API spending for every arm.

The proposed revision asks Siva to own B3 integration/execution, its provenance,
the final comparison table, grounding evaluation and failure analysis. Ta-Chun's
B2 execution/provenance and B1/B2 table are complete. Siva's agreement is still
pending; this document does not record teammate acceptance. The AI-assisted
14-case review remains development evidence;
independent human review status and selection bias must stay explicit.

## 7. Immediate priorities and deliverables

1. **Completed:** data preparation, 180 matching previews, tested B2 operational
   safeguards, and one complete held-out B2 experiment with validated caches.
2. **Completed:** B1/B2 descriptive comparison and local cache/prepared-data ZIP
   handoff. See `docs/b2_held_out_results.md`; no B1/B2 rerun is needed.
3. **Before B3 calls:** Siva's two-setting policy, common-rule fairness checks,
   development controls and 180-pair input preflight for both arms.
4. **Final outputs:** held-out B2 bundle, two immutable B3 result bundles, paired
   source-effect table, separate B1 raw/validated reference, and Siva's grounding
   and failure-analysis artifacts. Do not add models, datasets, UI or unrelated
   agent features to this scope.

Planning scale: the pilot averaged 5.2 B2 model requests per observation, suggesting
roughly 936 B2 requests plus 360 verifier requests. The B2 hard cap is 1,440
requests for 180 observations. These are workload estimates, not capacity or
wall-time guarantees; preflight access on development examples and reserve time
for data/provenance checks before committing the full held-out batch.

## 8. Preparation checkpoint (December 1, 2026)

The preparation branch starts at `0bc508d` plus planning commit `000bf9f`.
Implementation is split into `2627914` (data selection), `acf4d61` (request-level
checkpoints/safe HTTP metadata), `43be49a` (durable store), and `7ac573f` (CLI
integration and recovery scenarios). No dependency was added; the process lock
uses the POSIX standard-library `fcntl` available on this macOS environment.

Local private artifacts:

- Prepared data: `data/prepared-held-out-v1`; raw source: `data/raw`.
- Full replay: `outputs/held-out-data-validation-v1.json`, with 60 incidents and
  180 conditions passing source checksums, receipts, normalization, deterministic
  corruption replay, unchanged non-target data, evidence lookup and metadata checks.
- Input equivalence: `outputs/held-out-b1-input-match-v1.json`, 180/180 initial
  summary hashes identical to Jim's saved B1 packets.
- End-to-end preview: `outputs/b2-held-out-preview-readiness-v1/`, using the exact
  recipe above without `--execute`: 180/180 completed, zero failures and zero
  model calls. All summaries match Jim's B1. An actual `--resume` pass retained
  all 363 completed case/seal/config/plan/result files byte-for-byte. This is input
  validation, not B2 predictions.

The complete offline test suite passes 175 tests. The checkpoint callback preserves
the request messages, tool choices and decoding schema in the fixture comparison.

The aggregate readiness record is `docs/results/held_out_readiness.json`.
Raw telemetry, replies and transfer archives remain ignored by Git. Existing B1
and pilot outputs are preserved. The remaining scientific dependency is Siva's
common-policy source comparison and controls; operational readiness does not
establish its validity or guarantee provider capacity for the full run.
