from copy import deepcopy
import pytest
from faultline.evaluation import score_results
from faultline.common import digest
import json


def sample():
    manifest = {'cases':[
        {'incident_id':str(i),'group_id':str(i),'root_cause_service':'a','split':'development','pilot':True} for i in range(2)]}
    manifest['manifest_sha256'] = digest(json.dumps(manifest, sort_keys=True))
    rows = []
    for i in range(2):
        for system in ('B2','B3'):
            rows.append({'manifest_sha256':manifest['manifest_sha256'],'incident_id':str(i),'condition':'clean','system':system,'status':'ok',
                         'diagnosis':{'top_service':'a' if i==0 else 'b','abstain': system=='B3'},
                         'usage':{'input_tokens':10,'output_tokens':5,'tool_calls':1,'latency_seconds':1.,'estimated_cost_usd':.001}})
    return manifest, rows


def test_gate_only_top1_constant_and_coverage_reported():
    m,r = sample()
    out = score_results(r,m,conditions=['clean'],bootstrap_samples=100)
    x = out['by_condition']['clean']
    assert x['systems']['B2']['top1_accuracy'] == x['systems']['B3']['top1_accuracy'] == .5
    assert x['systems']['B3']['coverage'] == 0
    assert x['systems']['B3']['answered_case_precision'] is None
    assert x['paired_effects']['unsafe_diagnosis_rate']['B3_minus_B2'] == -.5
    assert x['paired_effects']['top1_accuracy']['cluster_bootstrap_percentile_95'] == [0,0]


@pytest.mark.parametrize('problem', ['missing','duplicate','failure','usage'])
def test_no_silent_exclusion_or_invalid_runs(problem):
    m,r=sample()
    if problem=='missing': r.pop()
    elif problem=='duplicate': r.append(deepcopy(r[0]))
    elif problem=='failure': r[0]['status']='error'
    else: r[0]['usage']['estimated_cost_usd']=float('nan')
    with pytest.raises(ValueError):
        score_results(r,m,conditions=['clean'],bootstrap_samples=100)


def test_result_provenance_must_match():
    m,r=sample()
    r[0]['manifest_sha256']='wrong'
    with pytest.raises(ValueError, match='manifest'):
        score_results(r,m,conditions=['clean'],bootstrap_samples=100)
    m,r=sample()
    with pytest.raises(ValueError, match='config'):
        score_results(r,m,conditions=['clean'],bootstrap_samples=100,expected_config_sha256='required')
