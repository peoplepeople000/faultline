import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('analysis', Path(__file__).parents[1]/'scripts/analyze_held_out_sources.py')
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def row(incident='i', condition='clean', correct=True, decision='accept', status='ok', upstream=False):
    return dict(incident_id=incident, condition=condition, status=status, decision=decision,
                support_mode='convergent_metrics', b2_diagnosis=dict(top_service='root' if correct else 'other', abstain=upstream))


CASES = {'i': {'root_cause_service': 'root', 'group_id': 'group1'}}


def test_error_is_not_an_abstention():
    result = analysis.measures([row(correct=False, decision='abstain', status='error')], CASES)
    assert result['invalid'] == 1
    assert result.get('wrong_blocked', 0) == 0
    assert result['unknown_wrong_candidate'] == 1
    assert result['answer_precision'] is None


def test_missing_wrong_decision_bounds():
    result = analysis.missing_decision_bounds([row(), row(correct=False, status='error')], CASES)
    assert result['wrong_answers'] == [0, 1]
    assert result['wrong_blocked'] == [0, 1]
    assert result['answer_precision'] == [0.5, 1.0]


def test_upstream_abstention_is_not_new_withholding():
    result = analysis.measures([row(decision='abstain', upstream=True)], CASES)
    assert result['correct_withheld'] == 0
    assert result['retained_b2_abstentions'] == 1
    with pytest.raises(ValueError):
        analysis.measures([row(upstream=True)], CASES)


def test_duplicate_pairs_rejected():
    with pytest.raises(ValueError):
        analysis.index_rows([row(), row()])


def test_cluster_bootstrap_retains_conditions_and_pairing():
    cases = CASES | {'j': {'root_cause_service': 'root', 'group_id': 'group2'}}
    metrics = analysis.index_rows(row(i, c, correct=False) for i in cases for c in analysis.CONDITIONS)
    full = {k: r | {'decision': 'abstain'} for k, r in metrics.items()}
    result = analysis.paired_bootstrap({'metrics_only': metrics, 'full_source': full}, cases, draws=20)
    assert result['groups'] == 2 and result['observations'] == 6
    assert result['differences']['wrong_answer_rate']['percentile_95'] == [-1, -1]
    assert result['differences']['answer_precision']['undefined_replicates'] == 20
