# Data and integration contract (v1)

This is the interface Ta-Chun and Siva should build against. Data work is complete;
LLM tool adapters, prompts, diagnosis policy, semantic verification, and inference
logging remain their implementation tasks.

## Trust boundary

The experiment runner may read `manifests/`, `configs/`, raw source paths, and
`data/prepared/private/`. The LLM must receive ONLY values returned by the
`TelemetryView` public methods. Do not give an agent filesystem access to the
repository, manifests, raw data, audit receipts, or other conditions' views.
This is an application boundary, not a sandbox/security mechanism.

Never serialize the view's `_case` or `__dict__`. Never return exception paths to
the model. The runner chooses one incident and condition and binds tools to that
view. Both B2 and B3 use that SAME view, including evidence lookup. An error should
be logged privately and exposed as a generic tool error.

Source paths encode the answer. `root_cause_service`, `fault`, `source_case`,
`group_id`, `split`, corruption target, seed, removed-row metadata and condition
names are runner-only. Opaque incident and evidence IDs avoid directly exposing
these fields; they are not cryptographic anonymization.

## Loading a prepared view

```python
from pathlib import Path
from faultline.telemetry import TelemetryView

view = TelemetryView.open(
    Path('data/prepared/evidence') / incident_id,
    condition=condition,  # runner-only, never a model-selected tool argument
)
context = view.describe()
```

`describe()` returns `schema_version`, `incident_id`, `incident_time_us`,
`window_start_us`, `window_end_us`, `time_unit`, and `services`.
Times are integer UNIX microseconds in UTC. `incident_time_us` is the benchmark's
supplied injection time: this is an oracle onset hint shared by B1/B2/B3, not an
onset detector. The descriptor window is metric coverage; traces outside that
window remain queryable. Use explicit query windows for consistent comparisons.

The observed entity list includes metric infrastructure names (for example Istio
and passthrough clusters). Presence in this list is not evidence of a root cause.
`frontendservice` is normalized to `frontend`; `frontend-external` and
`frontend-check` remain distinct. No fuzzy service-name matching is applied.

## Query interface

```python
view.query('metrics', service='checkoutservice', metric='cpu',
           start_us=start, end_us=end, offset=0, limit=50)
view.query('logs', service='frontend', text='timeout',
           start_us=start, end_us=end, offset=0, limit=50)
view.query('traces', service='checkoutservice', trace_id=trace_id,
           start_us=start, end_us=end, offset=0, limit=50)
view.summarize_metrics(service='checkoutservice')
view.lookup_evidence(evidence_id)
```

- Time endpoints are inclusive; filters combine with AND.
- Log search is case-sensitive literal substring matching, not regex.
- Query limit is 1–100; the proposed runner budget is 50. Offset is nonnegative.
- Results contain `records`, `total_matching`, and nullable `next_offset`.
- Ordering is chronological, breaking ties by original row order. Metrics use
  sorted columns within a timestamp. First-page results are not representative
  sampling: agents should use time/service filters and summaries.
- `summarize_metrics` reports pre/post count, missing count, mean, min, max, and a
  cited maximum observation for each series. It computes on the CURRENT view.
  A summary is derived data, not itself a raw evidence ID. Keep its cited record.
- Missing metric values stay null. No interpolation, forward fill, backward fill,
  or zero imputation is used. Nonfinite metric values normalize to null.
- Bounded record count does not impose a token bound. Ta-Chun must enforce a
  shared context budget and log any text truncation in the actual tool adapter.
  Prefer requiring a service for metric summaries to bound output size.

## Observation schemas

All observations contain `evidence_id`, `source`, `timestamp_us`, and `service`.

| Source | Additional fields |
| --- | --- |
| metrics | `metric`, `value` (number or null) |
| logs | `raw_service`, `message` |
| traces | `raw_service`, `traceID`, `spanID`, `parentSpanID`, `duration_us`, `statusCode`, `operationName`, `methodName` |

Trace IDs stay strings, preserving leading zeros. Original seconds (metrics/logs)
convert to microseconds; traces use `startTime` microseconds, cross-checked against
`startTimeMillis`. The display-only trace `time` column is not used. Original
within-source row identity is retained internally; duplicate log messages are
not deduplicated. Null optional trace fields remain null.

Evidence IDs identify source observations and are stable across conditions. A
stale metric keeps its ID but returns the modified value; a removed log ID returns
`None`. Therefore a citation is scoped to an incident AND its bound view/run.
Do not resolve B3 citations against a clean view when evaluating corrupted data.
Lookup builds an in-memory index on first use; create one view per active case,
reuse it within a run, and release it before the next case.

## Diagnosis contract

```python
from faultline.contracts import Diagnosis
output = Diagnosis(
    top_service='checkoutservice',  # illustrative, not an experiment result
    abstain=True,
    evidence_ids=[],
    explanation='Insufficient independent support.',
    unreliable_evidence=False,
)
```

The top-ranked service is mandatory even when abstaining, as specified in
Milestone 2. `abstain` and `unreliable_evidence` are separate booleans: abstention
is not automatically corruption detection. Use canonical service names. Ta-Chun
should reject malformed tool/model output with a bounded retry policy and record
failures, not silently omit incidents.

## Mechanical grounding versus support

An existing ID with an appropriate timestamp proves record validity only. It does
not prove that a service caused the incident. Semantic/causal support, dependency
relationships, contradiction, insufficient evidence, and the final acceptance
policy belong to Siva's verifier. An absent corroborating source is not by itself
a contradiction. Timestamp checks cannot detect this project's silent stale-value
injection, because current observation timestamps are deliberately preserved.
