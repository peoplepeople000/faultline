"""Bounded model-facing adapters over one runner-selected TelemetryView."""
import re
from .b1 import serialize


TOOLS_VERSION = 'telemetry-tools-v1'


def _schema(name, description, properties, required):
    return {'type': 'function', 'function': {'name': name, 'description': description,
            'parameters': {'type': 'object', 'properties': properties,
                           'required': required, 'additionalProperties': False}}}


TOOL_SCHEMAS = [
    _schema('query_telemetry', 'Read chronologically ordered records from the current incident. '
            'Times are inclusive UNIX microseconds within the supplied window. Paginate with offset.', {
        'source': {'type': 'string', 'enum': ['metrics', 'logs', 'traces']},
        'service': {'type': 'string'}, 'start_us': {'type': 'integer'}, 'end_us': {'type': 'integer'},
        'limit': {'type': 'integer', 'minimum': 1, 'maximum': 50},
        'offset': {'type': 'integer', 'minimum': 0},
        'text': {'type': 'string', 'description': 'Case-sensitive literal log substring only.'},
        'metric': {'type': 'string', 'description': 'Metrics only, exact metric name.'},
        'trace_id': {'type': 'string', 'description': 'Traces only, exact string ID.'},
    }, ['source', 'service']),
    _schema('summarize_metrics', 'Pre/post summaries on the current full metric window. '
            'Statistics are derived; cite their maximum-observation evidence IDs.',
            {'service': {'type': 'string'}}, ['service']),
    _schema('lookup_evidence', 'Resolve an evidence ID against the current view only. '
            'Existence is not proof of causal support.',
            {'evidence_id': {'type': 'string'}}, ['evidence_id']),
]


def collect_evidence_ids(value):
    if isinstance(value, dict):
        ids = {value['evidence_id']} if isinstance(value.get('evidence_id'), str) else set()
        return ids.union(*(collect_evidence_ids(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(collect_evidence_ids(v) for v in value))
    return set()


def _clip(value, changes, path=''):
    if isinstance(value, list):
        return [_clip(v, changes, f'{path}/{i}') for i, v in enumerate(value)]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            location = f'{path}/{key}'
            if key in ('message', 'operationName', 'methodName') and isinstance(item, str) and len(item) > 500:
                result[key] = item[:500]
                changes.append(location)
            else:
                result[key] = _clip(item, changes, location)
        return result
    return value


class TelemetryTools:
    def __init__(self, view, *, max_calls=12, max_result_bytes=8000):
        if type(max_calls) is not int or max_calls < 0:
            raise ValueError('Tool call budget must be a nonnegative integer')
        if type(max_result_bytes) is not int or max_result_bytes < 512:
            raise ValueError('Tool result budget must be at least 512 bytes')
        self.view, self.max_calls, self.max_result_bytes = view, max_calls, max_result_bytes
        self.descriptor = view.describe()
        self.calls = 0
        self.seen_ids = set()

    def call(self, name, arguments):
        if self.calls >= self.max_calls:
            return {'error': 'tool_budget_exhausted'}
        self.calls += 1  # Invalid requests also consume the dispatch budget.
        try:
            allowed = {
                'query_telemetry': {'source', 'service', 'start_us', 'end_us', 'limit', 'offset', 'text', 'metric', 'trace_id'},
                'summarize_metrics': {'service'}, 'lookup_evidence': {'evidence_id'},
            }
            if name not in allowed or not isinstance(arguments, dict) or set(arguments)-allowed[name]:
                return {'error': 'invalid_tool_arguments'}
            args = dict(arguments)
            if name == 'lookup_evidence':
                eid = args.get('evidence_id')
                if not isinstance(eid, str) or not re.fullmatch(r'e_[0-9a-f]{24}', eid):
                    return {'error': 'invalid_tool_arguments'}
                record = self.view.lookup_evidence(eid)
                result = {'records': [record] if record else [], 'total_matching': int(record is not None)}
            else:
                if args.get('service') not in self.descriptor['services']:
                    return {'error': 'invalid_tool_arguments'}
                if name == 'summarize_metrics':
                    if set(args) != {'service'}:
                        return {'error': 'invalid_tool_arguments'}
                    result = {'records': self.view.summarize_metrics(**args)}
                    result['total_matching'] = len(result['records'])
                else:
                    if args.get('source') not in ('metrics', 'logs', 'traces'):
                        return {'error': 'invalid_tool_arguments'}
                    args.setdefault('start_us', self.descriptor['window_start_us'])
                    args.setdefault('end_us', self.descriptor['window_end_us'])
                    for field in ('start_us', 'end_us'):
                        if type(args[field]) is not int or not self.descriptor['window_start_us'] <= args[field] <= self.descriptor['window_end_us']:
                            return {'error': 'invalid_tool_arguments'}
                    args.setdefault('limit', 50)
                    if type(args['limit']) is not int or not 1 <= args['limit'] <= 50:
                        return {'error': 'invalid_tool_arguments'}
                    for field in ('text', 'metric', 'trace_id'):
                        if field in args and (not isinstance(args[field], str) or len(args[field]) > 500):
                            return {'error': 'invalid_tool_arguments'}
                    result = self.view.query(**args)
            changes = []
            result['omitted_due_to_record_limit'] = max(0, len(result['records'])-50)
            result['records'] = result['records'][:50]
            result = _clip(result, changes)
            result['truncated_string_fields'] = changes
            result['omitted_due_to_budget'] = 0
            while len(serialize(result).encode()) > self.max_result_bytes and result['records']:
                result['records'].pop()
                result['omitted_due_to_budget'] += 1
                if name == 'query_telemetry':
                    result['next_offset'] = args.get('offset', 0)+len(result['records'])
            # Truncation paths can themselves be large; bound them as well.
            if len(serialize(result).encode()) > self.max_result_bytes:
                result = {'error': 'tool_result_budget_exhausted'}
            self.seen_ids.update(collect_evidence_ids(result))
            return result
        except (TypeError, ValueError):
            return {'error': 'invalid_tool_arguments'}
        except Exception:
            # Never expose source paths or view internals through exception text.
            return {'error': 'tool_execution_failed'}
