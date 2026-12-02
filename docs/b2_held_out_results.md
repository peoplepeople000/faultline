# B2 held-out results and B1 reference

Completed December 1, 2026. Frozen selection: 60 incidents, 20 service-fault groups, and 180 paired condition observations.
B1 is contextual. No B3 result or verification-stage source effect is inferred here.

| System | Condition | N | Raw readable | Raw correct candidate | Valid outputs | Valid answers | Wrong valid answers | Answer precision |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B1 | clean | 60 | 60 | 51 | 55 | 53 | 8 | 84.9% |
| B1 | missing_logs | 60 | 60 | 54 | 58 | 54 | 6 | 88.9% |
| B1 | stale_metrics | 60 | 60 | 3 | 58 | 48 | 48 | 0.0% |
| B1 | all_conditions | 180 | 180 | 108 | 171 | 155 | 62 | 60.0% |
| B2 | clean | 60 | 60 | 52 | 60 | 59 | 8 | 86.4% |
| B2 | missing_logs | 60 | 60 | 50 | 60 | 58 | 9 | 84.5% |
| B2 | stale_metrics | 60 | 60 | 11 | 60 | 57 | 46 | 19.3% |
| B2 | all_conditions | 180 | 180 | 113 | 180 | 174 | 63 | 63.8% |
| B3 metrics-only | all_conditions | pending | pending | pending | pending | pending | pending | pending |
| B3 full-source | all_conditions | pending | pending | pending | pending | pending | pending | pending |

Raw correct candidates include abstained candidates. If replies are unreadable, this is a known count, not complete accuracy.
Valid answers are outputs passing application checks with abstain=false. Wrong valid answers use the benchmark root-service label.
Precision = correct valid answers / valid answers. Coverage and wrong-answer rates use all expected observations as denominator.
Citation validity does not establish causal grounding. Blank review fields require Siva’s review.

Initial summaries: 180 matched; 0 unavailable. No mismatch is accepted.
Strict scoring: B1 blocked_without_exclusions; B2 complete.
An error/not-run row stays in the cohort and is not counted as an abstention. No failed output is repaired or retried.
Provider model fields and original file hashes are saved in comparison.json; a shared alias is not proof of an identical backend snapshot.
B1 uses direct JSON output; B2 can use strict service/citation decoding and multiple tool turns. This compares workflows and does not isolate a tool-only effect.
Costs are the project’s configured token-rate estimates, not invoices; full usage is in the audit JSONs.

B3 source settings and controls must be frozen by Siva before the two-arm comparison. Both arms must reuse these same B2 candidates.

## What the results show

B2 produced 180 valid outputs and 180 reusable caches on its first held-out run.
It made 882 model requests and 702 tool dispatches, with no HTTP errors, rate-limit
stops, automatic retries or resampled cases. There were three non-fatal
`invalid_tool_arguments` tool responses and 36 forced-final investigations. The
separate development connectivity smoke (four model requests) is excluded.

B2's candidate accuracy was 113/180 (62.8%), compared with B1's raw 108/180
(60.0%). Across matched observations, B2 corrected 19 B1 candidates and harmed
14. The per-condition changes were +1 correct clean candidate, -4 with missing
logs, and +8 with stale metrics. This is a descriptive workflow difference, not
a statistically established improvement or a verification effect.

Raw wrong definitive answers fell from 65 to 63, but **validated** wrong answers
increased from 62 to 63 while validated coverage rose from 155/180 to 174/180.
B1 has nine citation-validation failures; these remain failures. The differing
raw and validated counts must not be mixed. B2 still gave 46 wrong definitive
answers among the 60 stale-metric observations. Tools and valid citation IDs
therefore did not solve the reliability problem. Human grounding review and
failure-mechanism analysis remain Siva's work.

| Workflow | Model requests | Tool dispatches | Input tokens | Output tokens | Estimated cost | Mean latency/observation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B1 | 180 | 0 | 1,394,243 | 37,690 | $0.1583 | 3.38 s |
| B2 | 882 | 702 | 12,018,981 | 72,490 | $1.2381 | 8.10 s |

Costs use the project's existing $0.10/$0.50 per-million input/output estimates,
not current invoices. Latency includes local view/agent/checkpoint work; execution
dates, API behavior, schema and workflow differ. Do not present it as an isolated
measurement of tool overhead.

## Reproduce and inspect

```bash
.venv/bin/python scripts/report_baseline_comparison.py \
  --b1 outputs/jim-handoff-2026-12-01/b1-held-out-jim-v1 \
  --b2 outputs/b2-luna-held-out-v1 --selection held_out \
  --output outputs/held-out-baseline-comparison-replay
```

Use a fresh report directory. This command makes no model calls and does not
modify the originals. Aggregate evidence is in `docs/results/b2_held_out_execution.json`.
Full audits, strict B2 scores, original-file hashes, and the blank 180-row
grounding sheet are in `outputs/held-out-baseline-comparison-v1/`.

## Siva handoff and remaining dependency

The code is on `feat/held-out-b2-readiness`, based on Jim's `main` at `0bc508d`.
Each successful candidate has its original conversation, tool results, delivered
evidence IDs, diagnosis, usage, sealed artifact and matching cache. All 180
caches passed the existing B3 loader's provenance checks. Three first-per-condition
input smokes also passed the existing support-v2 adapter's size/schema/hash checks.
These are offline compatibility checks, **not B3 verdicts or two-arm controls**.

Two ZIPs are prepared locally. Extract both at the repository root:

- `outputs/faultline-b2-held-out-v1-handoff.zip`: original B2 run, caches, immutable
  records, cache-validation inventory, blank review sheet, and three adapter input
  smokes. Comparison scores and ground-truth answer tables are excluded.
- `outputs/faultline-held-out-prepared-v1.zip`: matching 60-incident prepared
  evidence and private receipts. Private receipts/perturbation metadata are for
  the runner, never model inputs.

The B2 archive is 10,363,491 bytes (about 9.9 MiB); the data archive is
849,038,470 bytes (about 810 MiB). All 551 B2-handoff files and 420 data files
passed archive readback/hash checks. Exact ZIP hashes are recorded in
`docs/results/b2_held_out_execution.json` as well as the local transfer record.

Each ZIP includes `TRANSFER_MANIFEST.json`; source hashes and readback validation
are recorded in `outputs/held-out-transfer-validation-v1.json`. Raw artifacts
remain Git-ignored. The verified handoff is now in the existing
[Final Project Drive folder](https://drive.google.com/drive/folders/1cIfQMaMdZGxmyU2kPX-HIxpHnSLSDXIv):

- [B2 handoff ZIP](https://drive.google.com/file/d/1smWWEEtplWgX06P6Rn2U8oJzcGqDggWj/view?usp=drivesdk)
- [Complete prepared-data ZIP](https://drive.google.com/file/d/1CdaS3WiMDUtUch_jzIJAwf3Jq1Ih5Ch3/view?usp=drivesdk)
- [Start-here README](https://drive.google.com/file/d/138mevfyc2lMjGQEoNGyIQxO8xhMn5CnA/view?usp=drivesdk)

Max uploaded the complete data ZIP directly after the connector's size limit
blocked it. The unused split uploads/restore helper were moved to recoverable
Trash. Use the two complete ZIPs above; no restore script is needed. Folder
membership, names and byte sizes were checked against local files. Local archive
hash verification and cloud metadata readback are recorded separately in
`docs/results/siva_held_out_drive_handoff.json`; no remote checksum claim is made.

Exclude the root-level `TRANSFER_MANIFEST.json` when extracting each ZIP to avoid
a same-name prompt; the inventory can still be inspected inside each archive:

```bash
unzip -n /path/to/faultline-b2-held-out-v1-handoff.zip -x TRANSFER_MANIFEST.json
unzip -n /path/to/faultline-held-out-prepared-v1.zip -x TRANSFER_MANIFEST.json
```

The teammate chat message is a draft for Max to send; no message was sent automatically.

**Proposed responsibility revision (December 1; awaiting Siva's agreement):**
Max has completed B2, saved evidence/caches, the B1/B2 comparison and the verified
data handoff. Siva is asked to own the remaining B3 work end to end: verifier
implementation, integration, development controls, both held-out arms, completion
of the final comparison table, grounding review and failure analysis. This replaces
the earlier proposal to return B3 execution to Max after verifier development.

Siva should freeze the common decision policy, metrics-only/full-source filtering
and positive/negative controls before held-out inference. Both settings must
reuse these exact B2 candidates and shared metric evidence. Remove or neutralize
the log/trace-bearing B2 rationale in both judge prompts to avoid source leakage.
The old v2 non-metric-source requirement cannot be used unchanged for metrics-only.
See `docs/held_out_execution_plan.md` for the comparison constraints.

Under this proposed handoff, Siva would integrate and run the two B3 arms and fill
the remaining table rows, then review grounding, source effects and failures.
No further B1 or B2 inference is needed for that comparison. The source
effect and its group-bootstrap uncertainty must wait for those actual outputs.
