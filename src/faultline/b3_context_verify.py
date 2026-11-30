"""Use unchanged v1 semantic/gate criteria with an explicit delivered-context input."""
from time import perf_counter

from .b3 import verify_diagnosis
from .b3_cache import load_cached_b2
from .b3_context_preview import build_context_preview, delivered_observations
from .contracts import Diagnosis
from .telemetry import TelemetryView
from .common import digest
from .b1 import serialize


RESPONSE_SCHEMA_VERSION = 'b3-review-schema-v1'


def review_response_format(evidence_ids):
    """Constrain representation, leaving every evidence role available to the LLM."""
    ids = sorted(evidence_ids)
    entry = {'type': 'object', 'properties': {
        'evidence_id': {'type': 'string', 'enum': ids},
        'role': {'type': 'string', 'enum': ['origin', 'corroborates', 'contradicts', 'context']},
        'reason': {'type': 'string', 'minLength': 1, 'maxLength': 600},
        'origin_id': {'type': ['string', 'null'], 'enum': ids + [None]}},
        'required': ['evidence_id', 'role', 'reason', 'origin_id'], 'additionalProperties': False}
    schema = {'type': 'object', 'properties': {
        'judgments': {'type': 'array', 'items': entry, 'minItems': len(ids), 'maxItems': len(ids)},
        'disagreement_ids': {'type': 'array', 'items': {'type': 'string', 'enum': ids}, 'maxItems': 2},
        'disagreement_reason': {'type': 'string', 'maxLength': 600}},
        'required': ['judgments', 'disagreement_ids', 'disagreement_reason'], 'additionalProperties': False}
    return {'type': 'json_schema', 'json_schema': {'name': 'b3_evidence_review', 'strict': True, 'schema': schema}}


class SelectedDeliveredView:
    """Expose only validated selected projections; never restore clipped text."""
    def __init__(self, descriptor, packet):
        self.descriptor = descriptor
        self.records = {row['evidence_id']: row for row in
                        packet['cited_observations'] + packet['additional_observations']}

    def describe(self):
        return self.descriptor

    def lookup_evidence(self, eid):
        return self.records.get(eid)


def verify_cached_b2_context(*, run_dir, run_id, prepared, manifest, client,
                             selection='pilot', expected_prompt_sha256=None,
                             strict_review_schema=False, expected_response_format_sha256=None):
    import json

    bound = load_cached_b2(run_dir=run_dir, run_id=run_id, prepared=prepared,
                           manifest=manifest, selection=selection)
    cache, config = bound['cache'], bound['config']
    for key in ('model', 'base_url', 'temperature', 'reasoning_effort'):
        expected = config['inference'][key]
        if key == 'base_url':
            expected = expected.rstrip('/')
        if getattr(client, key, expected) != expected:
            raise ValueError('Verifier client does not match B2 inference config')
    start = perf_counter()
    view = TelemetryView.open(bound['directory'], condition=cache['view_ref']['condition'])
    original = Diagnosis(**cache['diagnosis'])
    preview = build_context_preview(original, view, delivered_observations(bound['artifact']),
                                    bound['visible_ids'], metric_summaries=bound['summaries'])
    if not preview['ready_within_input_budget']:
        raise ValueError('Context input exceeds its frozen byte budget')
    if expected_prompt_sha256 is not None and preview['prompt_sha256'] != expected_prompt_sha256:
        raise ValueError('Context input changed after paired preflight')
    packet = json.loads(preview['messages'][1]['content'])
    selected_view = SelectedDeliveredView(view.describe(), packet)
    response_format = review_response_format(selected_view.records) if strict_review_schema else None
    if expected_response_format_sha256 is not None and digest(serialize(response_format)) != expected_response_format_sha256:
        raise ValueError('Response schema changed after paired preflight')
    expanded = Diagnosis(**(original.to_dict() | {'evidence_ids': list(selected_view.records)}))
    preparation_seconds = perf_counter() - start

    class ExactInputClient:
        calls = 0

        def complete(self, messages, **kwargs):
            if self.calls or messages != preview['messages']:
                raise ValueError('Verifier input differs from the context preview')
            self.calls += 1
            if response_format is not None:
                kwargs['response_format'] = response_format
            return client.complete(messages, **kwargs)

    guarded = ExactInputClient()
    result = verify_diagnosis(expanded, selected_view, bound['visible_ids'], guarded,
                              metric_summaries=bound['summaries'],
                              input_rate=bound['rates'][0], output_rate=bound['rates'][1],
                              additional_context_ids=packet['additional_context_ids'])
    extra = result['incremental_usage']
    extra['latency_seconds'] += preparation_seconds
    baseline = cache['usage']
    usage = {key: None if baseline.get(key) is None or value is None else baseline[key] + value
             for key, value in extra.items()}
    result.update(system='B3', incident_id=cache['view_ref']['incident_id'],
                  condition=cache['view_ref']['condition'], usage=usage,
                  context_version=preview['context_version'], context_prompt_sha256=preview['prompt_sha256'],
                  original_b2_citation_ids=preview['original_citation_ids'],
                  selected_context=preview['selected_context'], actual_request_attempts=guarded.calls,
                  manifest_sha256=cache['manifest_sha256'], b2_config_sha256=cache['config_sha256'],
                  b2_run_id=run_id, b2_diagnosis=original.to_dict(),
                  b2_source_artifact_sha256=cache['source_artifact_sha256'],
                  b2_transcript_sha256=cache['transcript_sha256'], view_ref=cache['view_ref'],
                  provenance_check_seconds=bound['provenance_check_seconds'])
    if strict_review_schema:
        result.update(response_schema_version=RESPONSE_SCHEMA_VERSION, judge_response_format=response_format)
    return result
