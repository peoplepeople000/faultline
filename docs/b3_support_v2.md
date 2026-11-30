# B3 v2: operational evidence support

Latest Ta-Chun diagnostic update (November 19): the formerly failing request now
succeeds unchanged, and a complete normal-client control set passed 4/4. No
production schema or policy workaround was required. See `b3_http500_diagnosis.md`
for evidence and uncertainty about the backend cause. The complete follow-up
pilot accepted seven correct answers, all through the weaker metric route;
positive cross-source accepts remained zero. See `b3_support_v2_pilot_report.md`.
Earlier incomplete rounds
remain in `b3_support_v2_execution_status.md`; the capacity checkpoint below records
Siva's earlier work.

## Problem diagnosed

The proposal asks whether available independent signals substantiate a root-service
hypothesis. It explicitly allows faults without corroboration in every modality.
V1 instead required affirmative proof of initiation and positive evidence from a
second modality. The LLM classified every original pilot observation as context;
adding a small amount of context did not establish useful selectivity. This is a
mismatch between a practical diagnostic task and an overly demanding proof target.

V2 is a separately versioned development candidate. It does not replace v1,
change B2's answer, use benchmark labels in decisions, or silently reinterpret
past outputs. It assesses a working diagnosis, not proof of the injected physical
mechanism. Improvements must be measured, not inferred from passing software tests.

## Evidence and competing explanations

The input includes original B2 citations, bounded delivered context, and compact
metric comparisons already supplied to B2. Three non-redundant candidate metric
families and three other-service comparisons are selected by relative change
within each series, with deterministic tie breaks. This numeric ranking selects
context only. It never chooses the verdict or candidate and has no service/fault
lookup or answer filter. Candidate CPU, memory or latency is not compared with
another service's raw magnitude as though their baselines were interchangeable.

All IDs resolve against the original incident/condition view. Previously clipped
text stays clipped. Metric summary anchors bind to actual visible observations.
Both baseline minima and maxima are retained, along with mean/count and the
post-maximum timestamp. The supplied window makes explicit that these are window
summaries; an extremum's timestamp is not an inferred anomaly onset. This avoids
losing baseline variation or silently aligning early traces with later peaks.
Private labels, filenames, perturbation receipts and condition names are excluded
from the model packet. B2's explanation is included only as an explicitly marked
claim to check, not independent evidence. No new unrestricted telemetry retrieval
or B2 resampling is performed.

The LLM evaluates localization, a cross-source check, the strongest supplied
alternative, and limitations. It can return supported, contradicted or
insufficient. It must cite supplied observations and give concrete reasons.
Strict JSON schema constrains representation, not which verdict is produced.
The raw reply is retained without filling missing fields or repairing judgments.

```mermaid
flowchart TD
    A[Cached B2 candidate and same-view evidence] --> B[Validate hashes, records, times and delivered IDs]
    B -->|Valid input| C[LLM assesses localization, other sources and alternatives]
    B -->|Invalid input| I[Reject invalid evidence]
    C -->|API or schema failure| E[Error: unverified]
    C --> D{Joint support judgment}
    D -->|Insufficient or contradicted| N[Abstain with cited reason]
    D -->|Supported| M{Declared evidence mode}
    M --> X[Cross-source: positive signals in two sources]
    M --> Y[Convergent metrics: two local families and another source checked]
    X --> G[Deterministic evidence and gate-only safeguards]
    Y --> G
    G -->|Passes and B2 answered| P[Accept the same candidate]
    G -->|Fails or B2 abstained| N
```

## Acceptance modes and deterministic safeguards

| Mode | Required interpretation | Mechanical checks |
| --- | --- | --- |
| `cross_source` | Two informative positive signals across sources support the candidate's diagnosis. Routine logs, matching service names and normal status alone do not qualify. | At least two usable post-onset supporting IDs, a candidate-local signal, at least two sources, and changed usable comparisons for positive metric signals. |
| `convergent_metrics` | Complementary candidate-local metric changes support a coherent localized diagnosis; logs/traces have been checked, but may not positively corroborate. Alternative workload, retries and propagation must be considered. | At least two changed local metric families and at least one usable post-onset non-metric ID explicitly checked. Repeated samples and latency quantiles are not different families. |
| `none` | Evidence remains ambiguous, missing, contradicted or has an equally plausible alternative. | Abstain. Missing evidence alone is not contradiction. |

The second route is weaker than positive cross-source corroboration and is
reported separately. It must never be called independently cross-source-supported.
It operationalizes checking independent support where available without making
it universally mandatory. Its semantic adequacy needs human audit and held-out
evaluation. Large ratios or two changed numbers do not automatically cause
acceptance: the LLM must first judge the joint case supported and explain why.

A stronger/comparable alternative or affirmative unresolved counterevidence
blocks acceptance. A contradicted verdict requires a cited usable post-onset
counter-observation. Invalid IDs, unusable metric baselines and inconsistent
schema produce rejection/error as appropriate. The structural gate cannot prove
the truth of the LLM's causal interpretation; that is a stated limitation.

Both routes preserve B2's candidate and any original abstention. Answer coverage
can change; candidate top-1 accuracy cannot improve in this gate-only design.
Uncertainty is not automatically labeled injected corruption.

## Runtime and evidence of correctness

### Reproducible live-control gate

Ta-Chun's `faultline.b3_controls` module runs four separately saved synthetic
controls: explicit local failure with positive cross-source support, convergent
local metrics with a non-corroborating source check, normal-only evidence, and
affirmative dependency counterevidence. It uses the unchanged production v2
prompt, schema, parser, structural gate and caps, with B2's original model settings.
Expected outcomes never enter model messages. These sanity checks do not measure
benchmark performance or replace independent grounding review.

```bash
python -m faultline.b3_controls --b2-run outputs/b2-luna-pilot-v2 \
  --output outputs/NEW_CONTROL_PREVIEW
python -m faultline.b3_controls --b2-run outputs/b2-luna-pilot-v2 --execute \
  --output outputs/NEW_LIVE_CONTROLS
```

The first model/schema/semantic failure stops remaining control calls and records
them as `not_run`. A full pilot is authorized by this workflow only when
`summary.json` has `proceed_to_pilot=true`. Control replies and usage are separate
from paired benchmark results. Provider cooldowns still apply to any later attempt.
`--control NAME` can check one independent case in a fresh directory. Partial
selections never authorize a pilot, and they do not replace any earlier result.

The policy uses one same-model call, a 14,000-byte joint messages/schema budget,
at most 24 supplied evidence IDs and 800 output tokens. A joint assessment replaces
the verbose per-record origin/corroboration inventory. Caps and source/config
hashes are frozen before inference. Model/provider, effort and temperature remain
the B2 settings. All usage and actual replies are logged.

Each assessment list contains at most four IDs and each explanation at most 240
characters. The schema reuses one closed evidence-ID definition instead of
repeating its enumeration. These representation limits bound completion length
without selecting an answer or weakening the minimum evidence checks.

The runner stops sending requests immediately after the first HTTP 429. Remaining
planned pairs are retained as `not_run`, with zero request attempts, not invented
abstentions. Any error/unrun record blocks strict complete-selection scoring.
Existing runs remain untouched. The provider's cooldown must be respected before
new inference; its earliest retry time is not a promise of capacity.

HTTP failures retain only allowlisted provider codes (`rate_limit_exceeded`,
`insufficient_quota`, `billing_hard_limit_reached`), a requests/tokens category and
a numeric Retry-After delay. Arbitrary provider error bodies, account IDs, URLs
and credentials are discarded. This removes the need for an extra diagnostic
request merely to distinguish a future quota error from a rate limit.

### Original Siva checkpoint before the later control and pilot follow-up

The offline suite passed **155 tests** after these changes. The complete
30-case preview is model-free, and an independent software audit checked 395
supplied observations against their original views. All baseline ranges and
maximum timestamps were preserved. The largest joint input was 10,500 bytes.

Four synthetic positive-control request attempts received HTTP 429 and produced
no model judgment; no v2 pilot inference was started. The third followed a full
provider-requested cooldown. It identified the remaining token limit and returned
Retry-After 23,665 seconds, with an indicated earliest retry at approximately
09:12 America/New_York on November 19, 2026. A minute of margin is appropriate;
capacity is not guaranteed by the timestamp. A fourth attempt with a locally
replaced credential still returned the token-limit error. Organization/project
limits can be shared by keys, so replacing a key does not necessarily restore
capacity; see the [official rate-limit guide](https://developers.openai.com/api/docs/guides/rate-limits).
All failed attempts remain separate
from performance data. No further model requests were sent in this window.
See `results/b3_support_v2_validation.json` for the exact audit and capacity facts.

Semantic-control and pilot success remain unestablished until actual model
responses are available. Update this status with saved outcomes rather than
treating software tests as accuracy. The local `b3_v2_eight_case_review.zip`
contains the revised eight inputs and blank independent-review templates; it
does not contain completed human judgments or v2 outcome labels.

Run a preview with no model key or calls:

```bash
python -m faultline.cli paired --b2-run /path/to/b2-run \
  --prepared /path/to/prepared --manifest /path/to/cases.json \
  --output /path/to/NEW_V2_PREVIEW --diagnostic-support
```

Add `--execute` only for a new real full-selection run. Preview files contain
inputs and private provenance, not judgments. Scripted unit fixtures test the
guard logic, baseline handling, parser, response preservation and circuit breaker;
they are not benchmark outputs or human grounding judgments.

The primary paired comparison remains the same cached B2 versus this complete B3
version. Show coverage, wrong definitive answers, answered precision, both support
modes, token/cost overhead and failures. Preserve zero-width/small-sample limitations
and do not count condition variants as independent incidents. Independent human
support adjudication and held-out evaluation remain pending. A development score
increase alone does not establish causal grounding or generalization.
