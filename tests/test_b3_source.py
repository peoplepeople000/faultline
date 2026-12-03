import copy
import json
import pytest

from faultline import b3_source as policy
from faultline.b3_cache import load_cached_b2
from faultline.b3_controls import build_controls
from faultline.b1 import serialize
from faultline.common import digest
from faultline.contracts import Diagnosis
from faultline.model import ModelError
from test_b3_runner import cached


def review(**changes):
    return dict(verdict='supported', support_mode='convergent_metrics', supporting_ids=['cpu', 'latency'],
                checked_ids=[], counter_ids=[], alternative_ids=[], alternative_strength='not_established',
                localization='Fixture localization.', cross_source_check='Only metrics supplied.',
                alternative_check='Compared peers.', limitations='Synthetic fixture.') | changes


def control_pair(name):
    c = next(c for c in build_controls() if c['name'] == name)
    return c, policy.source_pair(candidate=c['packet']['candidate'], onset=c['onset'], window=[-600, 600],
                                 records=c['records'], summaries=c['summaries'])


def test_metrics_only_has_meaningful_acceptance_under_identical_common_gate():
    c, pair = control_pair('positive_convergent_metrics')
    for arm in policy.ARMS:
        p = pair[arm]
        verdict, checks = policy.gate_assessment(review(), p['record_catalog'], p['summary_catalog'], 'worker', c['onset'])
        assert verdict == 'supported' and 'not_positive_cross_source' in checks[0]
    assert pair['metrics_only']['common_metric_packet_sha256'] == pair['full_source']['common_metric_packet_sha256']


def test_source_removal_removes_records_ids_enums_and_rationale(prepared, cached):
    manifest = prepared['manifest']
    run = next((cached / 'b2_cache').glob('*.json')).stem
    bound = load_cached_b2(run_dir=cached, run_id=run, prepared=prepared['prepared'], manifest=manifest)
    bound['cache']['diagnosis']['explanation'] = 'PRIVATE LOG/TRACE CLAIM MUST NEVER BE IN EITHER PROMPT'
    pair = policy.prepare_source_pair(bound)
    a, b = [pair[arm] for arm in policy.ARMS]
    assert a['messages'][0] == b['messages'][0]
    assert a['common_metric_packet_sha256'] == b['common_metric_packet_sha256']
    for p in pair.values():
        encoded = serialize({'messages': p['messages'], 'response_format': p['response_format']})
        assert 'PRIVATE LOG/TRACE CLAIM' not in encoded
        packet = json.loads(p['messages'][1]['content'])
        assert 'b2_claim' not in packet and 'original_citation_ids' not in packet and 'abstain' not in packet
        assert p['prompt_sha256'] == digest(serialize(p['messages']))
        assert p['ready_within_input_budget']
    hidden = {eid for eid, r in b['record_catalog'].items() if r['source'] != 'metrics'}
    encoded = serialize({'messages': a['messages'], 'response_format': a['response_format']})
    assert hidden and all(eid not in encoded for eid in hidden)
    assert all(r['source'] == 'metrics' for r in a['record_catalog'].values())


def test_missing_baseline_is_context_not_allowed_positive_evidence():
    c, _ = control_pair('positive_convergent_metrics')
    c['summaries']['cpu']['pre']['count'] = 0
    eligible = policy.eligible_support_ids(c['records'], c['summaries'], c['onset'])
    assert 'cpu' not in eligible and 'latency' in eligible
    with pytest.raises(ValueError, match='Positive citation'):
        policy.parse_assessment(json.dumps(review()), c['records'], eligible)
    assert policy.gate_assessment(review(), c['records'], c['summaries'], 'worker', c['onset'])[0] == 'insufficient'
    # A third context metric with no baseline cannot invalidate two qualified IDs.
    c, _ = control_pair('positive_convergent_metrics')
    c['records']['uncompared'] = c['records']['cpu'] | dict(evidence_id='uncompared', metric='memory')
    assert policy.gate_assessment(review(), c['records'], c['summaries'], 'worker', c['onset'])[0] == 'supported'


@pytest.mark.parametrize('problem', ['flat', 'same_family', 'preonset', 'alternative', 'counter', 'nonfinite'])
def test_structural_or_conflicting_evidence_blocks_acceptance(problem):
    c, _ = control_pair('positive_convergent_metrics'); r = review()
    if problem == 'flat': c['summaries']['cpu']['post'] = c['summaries']['cpu']['pre'].copy()
    if problem == 'same_family': c['records']['cpu']['metric'] = 'latency-50'
    if problem == 'preonset': c['records']['cpu']['timestamp_us'] = c['onset'] - 1
    if problem == 'alternative': r['alternative_strength'] = 'comparable'
    if problem == 'counter': r['counter_ids'] = ['early-span']
    if problem == 'nonfinite': c['summaries']['cpu']['pre']['min'] = float('nan')
    assert policy.gate_assessment(r, c['records'], c['summaries'], 'worker', c['onset'])[0] == 'insufficient'


def test_nonmetric_only_control_produces_valid_empty_metric_schema():
    c, pair = control_pair('positive_cross_source'); p = pair['metrics_only']
    assert not p['record_catalog'] and p['ready_within_input_budget']
    schema = p['response_format']['json_schema']['schema']
    assert schema['properties']['supporting_ids']['maxItems'] == 0
    assert 'enum' not in schema['$defs']['evidence_id']
    r = review(supporting_ids=[], verdict='insufficient', support_mode='none')
    assert policy.parse_assessment(json.dumps(r), {}, []) == r
    full = pair['full_source']
    r = review(support_mode='cross_source', supporting_ids=['log-local', 'span-local'])
    assert policy.gate_assessment(r, full['record_catalog'], {}, 'worker', c['onset'])[0] == 'supported'


def test_context_budget_never_evicts_common_metrics(monkeypatch):
    c, pair = control_pair('positive_convergent_metrics')
    metrics = pair['metrics_only']
    monkeypatch.setattr(policy, 'MAX_INPUT_BYTES', metrics['input_bytes'] + 1)
    altered = policy.source_pair(candidate='worker', onset=c['onset'], window=[-600,600],
                                  records=c['records'], summaries=c['summaries'])
    assert altered['full_source']['common_metric_packet_sha256'] == metrics['common_metric_packet_sha256']
    assert altered['full_source']['ready_within_input_budget']
    assert altered['full_source']['nonmetric_ids_omitted_for_budget'] == ['early-span']


def test_empty_original_citations_do_not_prevent_a_valid_abstained_candidate_packet(prepared, cached):
    run = next((cached / 'b2_cache').glob('*.json')).stem
    bound = load_cached_b2(run_dir=cached, run_id=run, prepared=prepared['prepared'], manifest=prepared['manifest'])
    bound = copy.deepcopy(bound)
    bound['cache']['diagnosis'].update(abstain=True, evidence_ids=[])
    pair = policy.prepare_source_pair(bound)
    assert all(p['ready_within_input_budget'] and p['original_b2_citation_ids'] == [] for p in pair.values())


@pytest.mark.parametrize('original_abstain', [False, True])
def test_assessment_preserves_reply_candidate_abstention_and_combined_usage(original_abstain):
    c, pair = control_pair('positive_convergent_metrics')
    class Judge:
        def complete(self, messages, **kwargs):
            assert kwargs['max_output_tokens'] == 800
            return {'usage': {'prompt_tokens': 100, 'completion_tokens': 20}, 'choices': [
                {'finish_reason': 'stop', 'message': {'content': json.dumps(review())}}]}
    snapshots=[]
    original = Diagnosis('worker', original_abstain, ['cpu'], 'Private earlier rationale.')
    base = dict(input_tokens=200, output_tokens=40, tool_calls=3, estimated_cost_usd=.001, latency_seconds=2.)
    result = policy.assess(pair['metrics_only'], original, c['onset'], Judge(), b2_usage=base,
                           rates=[1, 2], progress_callback=snapshots.append)
    assert result['status'] == 'ok' and result['verdict'] == 'supported'
    assert result['diagnosis']['top_service'] == 'worker' and result['diagnosis']['abstain'] is original_abstain
    assert result['usage']['input_tokens'] == 300 and result['usage']['tool_calls'] == 3
    assert result['usage']['estimated_cost_usd'] == pytest.approx(.00114)
    assert snapshots[0]['model_calls'] == 1 and snapshots[0]['incremental_usage']['input_tokens'] is None
    assert 'judge_reply' in snapshots[1] and snapshots[1]['incremental_usage']['input_tokens'] is None
    assert snapshots[2]['incremental_usage']['input_tokens'] == 100


def test_failed_assessment_keeps_unknown_usage_and_safe_rate_limit_metadata():
    c, pair = control_pair('positive_convergent_metrics')
    class Limited:
        def complete(self, *args, **kwargs):
            raise ModelError('API HTTP status 429; no automatic retry', retry_after_seconds=120,
                             provider_code='rate_limit_exceeded')
    result = policy.assess(pair['metrics_only'], Diagnosis('worker', False), c['onset'], Limited(),
                           b2_usage={}, rates=[1,2])
    assert result['status'] == 'error' and result['provider_http_status'] == 429
    assert result['provider_retry_after_seconds'] == 120 and result['judge_calls'] == 1
    assert result['incremental_usage']['input_tokens'] is None and result['verdict'] == 'unverified'


class ScriptedControls:
    """A deterministic software fixture, not live semantic evaluation."""
    def __init__(self):self.calls=0
    def complete(self,messages,**kwargs):
        self.calls+=1
        packet=json.loads(messages[1]['content'])
        assert 'expected_verdicts' not in packet and 'b2_claim' not in packet
        if self.calls==2:
            r=review(support_mode='cross_source',supporting_ids=['log-local','span-local'])
        elif self.calls in (3,4):r=review()
        else:r=review(verdict='insufficient',support_mode='none',supporting_ids=[])
        return {'usage':{'prompt_tokens':100,'completion_tokens':30},'choices':[
            {'finish_reason':'stop','message':{'content':json.dumps(r)}}]}


def test_both_control_arms_must_pass_and_records_cannot_be_changed(prepared,tmp_path):
    from faultline.b3_source_controls import run_controls,validate_controls
    out=tmp_path/'controls';client=ScriptedControls()
    result=run_controls(output=out,source_config={'inference':dict(model='fixture',base_url='http://localhost',
        temperature=None,reasoning_effort=None),'pricing_usd_per_million':dict(input=1,output=2)},execute=True,client=client)
    source=json.loads((out/'config.json').read_text())
    config={'inference':source['model_settings']}
    assert result['all_passed'] and result['passed']==8 and client.calls==8
    assert validate_controls(out,config)
    path=out/next(iter(result['artifact_sha256']));path.write_text('{}')
    with pytest.raises(ValueError,match='artifact changed'):validate_controls(out,config)


def test_control_failure_stops_later_source_calls(prepared,tmp_path):
    from faultline.b3_source_controls import run_controls
    class Broken:
        calls=0
        def complete(self,*args,**kwargs):self.calls+=1;raise ModelError('API HTTP status 429; no automatic retry')
    judge=Broken();source={'inference':dict(model='fixture',base_url='http://localhost',temperature=None,reasoning_effort=None),
                           'pricing_usd_per_million':dict(input=1,output=2)}
    result=run_controls(output=tmp_path/'blocked',source_config=source,execute=True,client=judge)
    assert judge.calls==1 and result['errors']==1 and result['not_run']==7 and not result['all_passed']


@pytest.mark.parametrize('length',[2,5])
def test_duplicate_support_cannot_create_two_signals_or_evade_raw_list_limit(length):
    c,_=control_pair('positive_convergent_metrics')
    r=review(supporting_ids=['cpu']*length)
    eligible=policy.eligible_support_ids(c['records'],c['summaries'],c['onset'])
    if length>4:
        with pytest.raises(ValueError,match='citation list'):
            policy.parse_assessment(json.dumps(r),c['records'],eligible)
    else:
        parsed=policy.parse_assessment(json.dumps(r),c['records'],eligible)
        assert parsed['supporting_ids']==['cpu']
        assert policy.gate_assessment(parsed,c['records'],c['summaries'],'worker',c['onset'])[0]=='insufficient'


def test_duplicate_context_ids_are_annotated_without_changing_raw_judgment():
    c,pair=control_pair('positive_convergent_metrics')
    raw=review(checked_ids=['other-cpu','other-latency','other-cpu'])
    class Judge:
        def complete(self,*args,**kwargs):
            return {'usage':{'prompt_tokens':100,'completion_tokens':20},'choices':[
                {'finish_reason':'stop','message':{'content':json.dumps(raw)}}]}
    result=policy.assess(pair['metrics_only'],Diagnosis('worker',False),c['onset'],Judge(),b2_usage={},rates=[1,2])
    assert result['status']=='ok' and result['verdict']=='supported'
    assert result['raw_review']==raw and result['review']['checked_ids']==['other-cpu','other-latency']
    assert result['review']['verdict']==raw['verdict']
    assert result['citation_normalization']=={'checked_ids':{'raw_count':3,'unique_count':2}}
