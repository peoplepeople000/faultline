# Validation report

**Outcome: Jim's data handoff passed the checks below. No blocking data-pipeline
failure remains in the tested scope. No LLM experiment or semantic verifier has
been run.** The accompanying JSON files contain the measured counts, incident IDs,
source/config/manifest hashes, and tested code revision.

## Completed checks

| Check | Observed result |
| --- | --- |
| Pinned upstream files | 361/361 content hashes verified; 922,514,305 bytes |
| Raw case structure, schema, units and nonempty sources | 90/90 passed |
| Index versus actual telemetry counts and injection timestamps | 90/90 matched |
| Prepared conditions | 90 incidents × 3 conditions = 270 views |
| Full real-case replay and saved-data equivalence | 90/90 passed |
| Perturbations have a nonzero effect | 180/180 corrupted views |
| Current-view evidence lookup | Passed for missing/stale views across all 90 incidents |
| Unit/regression tests | 25 passed |
| Separate source copy and fresh virtual environment | Installation succeeded; 25 tests passed |
| Fresh-environment real-data integration examples | Both examples and missing-view lookup passed |
| Dependency consistency | `pip check` passed in both environments |
| Held-out plan generation | 540 planned records; no inference executed |

Replay checks verify raw-to-normalized equality, repeatable perturbation selection
and values, unchanged non-target telemetry, prepared-file checksums and cited-record
lookup. Tests also cover invalid timestamps, invalid configs, unavailable citations,
metadata boundaries, grouped-split integrity, complete pairs, provenance mismatch,
zero-coverage precision and refusal to silently drop failed runs.

## Actual data volume and findings

- 128,742 metric time rows, with 69–77 metric columns per incident.
- 15,053,223 log records and 34,461,235 trace spans.
- 35,333 null metric cells after normalization; no filling/interpolation is applied.
- 5,367,772 null trace cells, including optional fields. Null is retained, not
  treated as an invented observation.
- 42,993 spans in 22 incidents fall outside the metric coverage window. They remain
  available; tools can enforce an explicit window. An out-of-window span alone does
  not establish that a root-cause hypothesis is false.
- Missing-log variants remove 1,785,746 post-injection log records in total.
- Stale-metric variants change 356,397 numeric cells in total.
- Eight targeted metric-column instances lack a finite pre-fault value and are
  skipped with an audit entry. Every stale case still has other changed cells.

Original telemetry and generated data occupy about 2.6 GB on this machine. They
are excluded from Git; teammates reproduce them with the downloader/preparer.

## Fixed split and denominators

| Split | Incidents | Service–fault groups | Purpose |
| --- | --- | --- | --- |
| Development | 30 | 10 | Prompt/verifier tuning and debugging |
| Pilot (subset of development) | 10 | 10 | First end-to-end integration and Milestone 3 preliminary results |
| Held out | 60 | 20 | Final frozen evaluation |

Held-out counts by fault: cpu 6, mem 9, delay 12, disk 12, loss 12, socket 9. They
are not all equal. Corruption variants do not increase the number of independent
original incidents; repeated injections also share service–fault groups. The
scorer preserves these groups when bootstrapping. Report subgroup counts.

## Issue found and corrected

A full replay check initially found that deleting logs retained non-contiguous
pandas index labels in memory, while writing Parquet without an index and reloading
produced a contiguous index. The log values and stable original `_row` identities
were unchanged. The perturbation function now resets only the dataframe index,
keeping `_row` for evidence identity. A roundtrip regression test was added; the
subsequent complete 90-case replay passed.

## Limits of this validation

- Verified on Python 3.10.10 / macOS arm64; other operating systems were not tested.
- The sandbox emitted PyArrow CPU-cache detection warnings, but parsing and checks
  completed successfully. These were runtime probing warnings, not corrupt files.
- Model-visible metadata is allowlisted by the API; this does not sandbox an agent
  that is independently given filesystem access. Teammates must maintain that boundary.
- No raw-log semantic redaction is performed. Natural telemetry messages remain
  evidence, while artificial benchmark labels and corruption audits are withheld.
- No LLM accuracy, corruption-detection performance, API cost, latency, causal
  support quality or verifier benefit has been established.
- The proposed model budgets must be finalized by the team; model/provider is unset.
- The first lookup builds a per-view in-memory evidence index; reuse the view and
  release it between incidents rather than retaining all cases at once.

## Reproduction and evidence

```bash
python -m pytest -q
python scripts/validate_data.py
faultline prepare --selection all
python scripts/verify_handoff.py --selection all
python -m pip check
```

- [Per-incident structural validation](validation/data_validation.json)
- [Full real-data replay checks](validation/handoff_validation.json)
- [Environment, code revision and measured counts](validation/environment_and_counts.json)

The test fixture diagnoses are synthetic and live only in tests. They must never
be copied into the Milestone 3 results table.
