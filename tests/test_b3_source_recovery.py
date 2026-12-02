import json
from pathlib import Path
import pytest

from faultline.b3_source_recovery import prepare,execute,project,tree_hashes
from faultline.b3_source_runner import run_arm
from faultline.model import ModelError
from test_b3_source_runner import ready,Insufficient
from test_b3_runner import cached


@pytest.fixture
def failed_primary(ready,tmp_path):
    class LengthLimited(Insufficient):
        def __init__(self,fail):super().__init__();self.fail=fail
        def complete(self,*args,**kwargs):
            if self.calls==self.fail:
                self.calls+=1
                return {'usage':{'prompt_tokens':100,'completion_tokens':800},'choices':[
                    {'finish_reason':'length','message':{'content':'{"partial":'}}]}
            return super().complete(*args,**kwargs)
    root=tmp_path/'primary'
    for arm,index in (('metrics_only',0),('full_source',1)):
        result=run_arm(**ready,arm=arm,output=root/arm,execute=True,client=LengthLimited(index))
        assert result['successful']==2 and result['failures']==1
    return root


def test_symmetric_recovery_creates_complete_secondary_and_keeps_primary_immutable(ready,failed_primary,tmp_path):
    before=tree_hashes(failed_primary);out=tmp_path/'recovery'
    plan=prepare(inputs=ready['inputs'],primary=failed_primary,output=out)
    assert len(plan['selected_pairs'])==2 and len(plan['attempts'])==4
    assert sorted(a['primary_status'] for a in plan['attempts'])==['error','error','ok','ok']
    judge=Insufficient();result=execute(out,judge)
    assert result['all_valid'] and judge.calls==4 and result['total_study_call_count']==10
    projected=project(out)
    for arm,s in projected['source_arms'].items():
        assert s['successful']==3 and s['paired_recovery_rows']==2 and s['original_rows']==1
        assert s['scoring']=='complete'
        config=json.loads((out/'secondary'/arm/'config.json').read_text())
        assert config['completion_recovery']['classification']=='posthoc_supplement'
        scores=json.loads((out/'secondary'/arm/'paired/scores.json').read_text())
        assert 'not_primary' in scores['analysis_classification']
        for p in (out/'secondary'/arm).glob('r_*.json'):
            row=json.loads(p.read_text())
            old=json.loads((failed_primary/arm/p.name).read_text())
            if row['origin_stage']=='paired_recovery':
                assert row['usage']['input_tokens']==old['usage']['input_tokens']+100
                assert row['recovery_workflow_incremental_usage']['input_tokens']==200
                assert row['incremental_usage']['input_tokens']==100
    assert tree_hashes(failed_primary)==before
    with pytest.raises(ValueError,match='may not be repeated'):execute(out,Insufficient())


def test_recovery_failure_is_not_retried_or_projected(ready,failed_primary,tmp_path):
    class Limited:
        def __init__(self):self.calls=0
        def complete(self,*args,**kwargs):
            self.calls+=1
            raise ModelError('API HTTP status 429; no automatic retry')
    out=tmp_path/'blocked';prepare(inputs=ready['inputs'],primary=failed_primary,output=out)
    judge=Limited();summary=execute(out,judge)
    assert judge.calls==summary['attempted']==1 and not summary['all_valid']
    with pytest.raises(ValueError,match='Incomplete recovery'):project(out)
    assert not (out/'secondary').exists()


def test_recovery_rejects_primary_change_before_any_call(ready,failed_primary,tmp_path):
    out=tmp_path/'changed';prepare(inputs=ready['inputs'],primary=failed_primary,output=out)
    p=failed_primary/'metrics_only/summary.json';p.write_text('{}')
    judge=Insufficient()
    with pytest.raises(ValueError,match='Primary experiment changed'):execute(out,judge)
    assert judge.calls==0


def test_second_executor_cannot_duplicate_recovery_calls(ready,failed_primary,tmp_path):
    import fcntl
    out=tmp_path/'locked';prepare(inputs=ready['inputs'],primary=failed_primary,output=out)
    judge=Insufficient()
    with (out/'.recovery.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with pytest.raises(ValueError,match='Another process'):
            execute(out,judge)
    assert judge.calls==0
