# HTTP 500 investigation: unchanged request now succeeds

## Finding

No deterministic malformed-input or schema defect was found in the previously
failing convergent-metrics control. On November 19 the same messages, schema,
model/sampling settings and 800-token cap returned HTTP 200 with a complete,
valid `supported / convergent_metrics` assessment. A subsequent four-case run
using the normal production client passed all controls, including this case.
No production prompt, schema, policy, API client or inference cap was changed.

The evidence is consistent with an intermittent API-side processing failure,
potentially involving request processing or schema handling. It does not identify
the provider's internal root cause. Provider logs would be needed for that;
successful requests now do not disprove a transient bug triggered by a valid
request. The earlier failures and incomplete control rounds remain unchanged.

## Checks performed

- Reconstructed the wire payload using the unchanged client constructor and
  original control. Failed request size was 5,638 bytes; successful cross-source
  control size was 5,675 bytes. Excessive input size is not supported by this comparison.
- JSON round-trip and finite-number checks passed. All required properties,
  closed-object settings, local `$ref` targets and unique enum values were checked.
  The failed schema has 11 properties and 15 enum values, far below documented
  structural limits. Metric counts/ranges, IDs, timestamps and catalog values
  were internally consistent.
- Successful and failing schemas are structurally identical except for the
  allowed evidence-ID enumeration. Definitions, references and array constraints
  are documented Structured Outputs features. See the
  [official schema guide](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat).
- The isolated replay preserved messages and schema as JSON values and the same
  completion cap/model settings. Original failed raw HTTP bytes were not saved,
  so this is not a forensic byte-for-byte comparison of historical network traffic.
- A diagnostic-only transport wrapper captured status and request metadata,
  without logging authorization headers. It was confined to the local process.
  The normal-client regression then passed without that wrapper, including the
  original cross-source-to-convergent call order.

## Measured follow-up

| Control | Normal-client result |
| --- | --- |
| Explicit positive cross-source support | Passed: supported / cross_source |
| Positive convergent metrics | Passed: supported / convergent_metrics |
| Normal-only evidence | Passed: insufficient |
| Affirmative dependency counterevidence | Passed: contradicted |

The new complete run made four requests, with no errors or unrun cases, and
`proceed_to_pilot=true`. The preceding isolated reproduction is a separate fifth
diagnostic request, not part of that control set or any benchmark score.
Passing these synthetic checks does not establish diagnostic accuracy or grounding.

OpenAI's [error guide](https://developers.openai.com/api/docs/guides/error-codes)
describes HTTP 500 as server-side processing failure; its
[debugging reference](https://developers.openai.com/api/reference/overview/)
recommends request-ID logging. The old records had only sanitized status fields,
so no historical exception detail or request ID can be recovered retroactively.
The successful diagnostic's metadata remains private for troubleshooting.

## Evidence and next step

Tracked measurements: `results/b3_http500_diagnosis.json`. Private artifacts:
`outputs/b3-http500-exact-reproduction-v1` and
`outputs/b3-support-v2-controls-after-http500-diagnosis-v1`. Offline audit and
request comparisons are saved separately under `outputs/`. Nothing was uploaded
to Drive; the user's local-only preference remains in force.

The full control gate has now passed without a schema workaround. The original
paired-pilot authorization can resume over the same cached B2 diagnoses in a new
directory, retaining all old control and pilot results. No model replacement or
policy relaxation is justified by this HTTP failure investigation.
The authorized follow-up subsequently completed all 30 pairs without API errors;
see `b3_support_v2_pilot_report.md` for measured outcomes and support-mode limits.

```bash
# Recreate the formerly failing input with the ordinary client, in a NEW directory.
python -m faultline.b3_controls --b2-run outputs/b2-luna-pilot-v2 \
  --control positive_convergent_metrics --execute --output outputs/NEW_REPRODUCTION
```
