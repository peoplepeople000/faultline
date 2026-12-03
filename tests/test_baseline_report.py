import csv
import json
import pytest

from faultline.b1 import evidence_ids
from faultline.b1_runner import run_b1, run_b2
from faultline.baseline_report import generate_report
from faultline.model import ModelError


class Final:
    def complete(self, messages, **kwargs):
        packet = json.loads(messages[1]['content'])
        diagnosis = dict(top_service='checkoutservice', abstain=False,
                         evidence_ids=[sorted(evidence_ids(packet))[0]],
                         explanation='Synthetic fixture.', unreliable_evidence=False)
        return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'model': 'fixture',
                'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(diagnosis)}}]}


def runs(prepared, tmp_path, client=None):
    a, b = tmp_path / 'b1', tmp_path / 'b2'
    for runner, path, judge in ((run_b1, a, Final()), (run_b2, b, client or Final())):
        runner(**prepared, output=path, execute=True, model='fixture', client=judge,
               input_rate=1, output_rate=2)
    return dict(first=a, second=b, manifest=prepared['manifest'], selection='pilot')


def test_report_keeps_validated_counts_and_blank_human_review(prepared, tmp_path):
    inputs = runs(prepared, tmp_path); out = tmp_path / 'report'
    report = generate_report(**inputs, output=out)
    assert report['input_equivalence'] == {'matched': 3, 'unavailable': 0}
    assert report['strict_scoring'] == {'B1': 'complete', 'B2': 'complete'}
    assert report['provider_model_fields'] == {'B1': ['fixture'], 'B2': ['fixture']}
    assert report['baseline_metrics']['B2']['all_conditions']['accepted_answered'] == 3
    assert report['pending'] == ['B3 metrics-only', 'B3 full-source']
    with (out / 'b2_grounding_review.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3
    assert all(r['support_verdict'] == r['reviewer'] == r['review_reason'] == '' for r in rows)
    assert 'pending' in (out / 'comparison.md').read_text()


def test_stopped_batch_reports_unknowns_without_excluding_cases(prepared, tmp_path):
    class Limited:
        def complete(self, *args, **kwargs):
            raise ModelError('API HTTP status 429; no automatic retry')
    inputs = runs(prepared, tmp_path, Limited()); out = tmp_path / 'stopped'
    report = generate_report(**inputs, output=out)
    assert report['input_equivalence'] == {'matched': 1, 'unavailable': 2}
    metrics = report['baseline_metrics']['B2']['all_conditions']
    assert metrics['n'] == 3 and metrics['raw_top1_accuracy'] is None
    assert metrics['accepted_answered_precision'] is None
    assert report['strict_scoring']['B2'] == 'blocked_without_exclusions'
    assert len(report['b2_failures']) == 3
    assert not (out / 'b2_scores.json').exists()


@pytest.mark.parametrize('target', ['summary', 'compact', 'plan', 'diagnosis'])
def test_report_rejects_tampered_sources_before_writing(prepared, tmp_path, target):
    inputs = runs(prepared, tmp_path); b = inputs['second']
    if target == 'summary':
        path = next(b.glob('r_*.json')); row = json.loads(path.read_text())
        row['summary_sha256'] = 'changed'; path.write_text(json.dumps(row))
    elif target == 'compact':
        path = b / 'results.jsonl'; rows = [json.loads(s) for s in path.read_text().splitlines()]
        rows[0]['usage']['input_tokens'] += 1
        path.write_text('\n'.join(json.dumps(r) for r in rows))
    elif target == 'plan':
        path = b / 'plan.json'; row = json.loads(path.read_text())
        row['runs'].pop(); path.write_text(json.dumps(row))
    else:
        path = next(b.glob('r_*.json')); row = json.loads(path.read_text())
        row['diagnosis']['abstain'] = True; path.write_text(json.dumps(row))
        results = b / 'results.jsonl'; rows = [json.loads(s) for s in results.read_text().splitlines()]
        for r in rows:
            if r['run_id'] == row['run_id']: r['diagnosis'] = row['diagnosis']
        results.write_text('\n'.join(json.dumps(r) for r in rows))
    out = tmp_path / 'rejected'
    with pytest.raises(ValueError): generate_report(**inputs, output=out)
    assert not out.exists()
