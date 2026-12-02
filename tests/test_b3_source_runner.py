import json
from datetime import datetime,timezone,timedelta
import pytest

from faultline.b3_source_runner import prepare_inputs,run_arm,validate_development
from faultline.b3_source_controls import run_controls
from faultline.common import sha256_file
from faultline.model import ModelError
from test_b3_source import ScriptedControls,review
from test_b3_runner import cached


class Insufficient:
    def __init__(self):self.calls=0
    def complete(self,*args,**kwargs):
        self.calls+=1
        return {'usage':{'prompt_tokens':100,'completion_tokens':30},'choices':[
            {'finish_reason':'stop','message':{'content':json.dumps(review(verdict='insufficient',support_mode='none',supporting_ids=[]))}}]}


@pytest.fixture
def ready(prepared,cached,tmp_path):
    inputs=tmp_path/'inputs';controls=tmp_path/'controls'
    prepare_inputs(b2_run_dir=cached,prepared=prepared['prepared'],manifest=prepared['manifest'],output=inputs)
    config=json.loads((cached/'config.json').read_text())
    run_controls(output=controls,source_config=config,execute=True,client=ScriptedControls())
    return dict(inputs=inputs,controls=controls)


def test_two_arm_execution_and_projection_preserve_originals_and_can_resume_without_calls(ready,cached,tmp_path):
    original={str(p.relative_to(cached)):sha256_file(p) for p in cached.rglob('*.json')}
    hashes=[]
    for arm in ('metrics_only','full_source'):
        out=tmp_path/arm;judge=Insufficient()
        summary=run_arm(**ready,arm=arm,output=out,execute=True,client=judge)
        assert judge.calls==3 and summary['successful']==3 and summary['scoring']=='complete'
        rows=[json.loads(s) for s in (out/'paired/results.jsonl').read_text().splitlines()]
        assert len(rows)==6 and {r['system'] for r in rows}=={'B2','B3'}
        assert len({r['config_sha256'] for r in rows})==1
        for a,b in zip(rows[::2],rows[1::2]):
            assert a['diagnosis']['top_service']==b['diagnosis']['top_service']
            assert b['diagnosis']['abstain'] is True
            assert b['usage']['input_tokens']==a['usage']['input_tokens']+100
        frozen={p.name:sha256_file(p) for p in out.glob('r_*.json')}
        retry=Insufficient();run_arm(**ready,arm=arm,output=out,execute=True,client=retry,resume=True)
        assert retry.calls==0 and frozen=={p.name:sha256_file(p) for p in out.glob('r_*.json')}
        hashes.append([r['common_metric_packet_sha256'] for r in rows if r['system']=='B3'])
    assert hashes[0]==hashes[1]
    assert original=={str(p.relative_to(cached)):sha256_file(p) for p in cached.rglob('*.json')}


def test_rate_limit_blocks_both_arms_and_resume_only_queries_untouched_cases(ready,tmp_path,monkeypatch):
    clock=[datetime.now(timezone.utc)]
    monkeypatch.setattr('faultline.b2_progress.utcnow',lambda:clock[0])
    monkeypatch.setattr('faultline.b3_source_runner.utcnow',lambda:clock[0])
    class Limited(Insufficient):
        def complete(self,*args,**kwargs):
            self.calls+=1
            raise ModelError('API HTTP status 429; no automatic retry',retry_after_seconds=120)
    out=tmp_path/'limited';judge=Limited()
    summary=run_arm(**ready,arm='metrics_only',output=out,execute=True,client=judge)
    assert judge.calls==1 and summary['status_counts']=={'error':1,'not_run':2}
    assert summary['scoring']=='blocked_without_exclusions'
    with pytest.raises(ValueError,match='cooldown'):
        run_arm(**ready,arm='full_source',output=tmp_path/'other',execute=True,client=Insufficient())
    clock[0]+=timedelta(seconds=121);next_client=Insufficient()
    result=run_arm(**ready,arm='metrics_only',output=out,execute=True,client=next_client,resume=True)
    assert next_client.calls==2 and result['successful']==2 and result['failures']==1
    assert result['scoring']=='blocked_without_exclusions'


def test_interrupted_judge_call_is_archived_and_never_resampled(ready,tmp_path):
    class Interrupted(Insufficient):
        def complete(self,*args,**kwargs):
            if self.calls==1:raise KeyboardInterrupt()
            return super().complete(*args,**kwargs)
    out=tmp_path/'interrupted'
    with pytest.raises(KeyboardInterrupt):
        run_arm(**ready,arm='metrics_only',output=out,execute=True,client=Interrupted())
    judge=Insufficient();summary=run_arm(**ready,arm='metrics_only',output=out,execute=True,client=judge,resume=True)
    assert judge.calls==1 and summary['successful']==2 and summary['failures']==1
    assert len(list((out/'interrupted').glob('*.json')))==1


def test_bad_later_source_packet_blocks_all_calls(ready,tmp_path):
    path=sorted((ready['inputs']/'inputs/full_source').glob('*.json'))[-1]
    path.write_text('{}');judge=Insufficient();out=tmp_path/'invalid'
    with pytest.raises(ValueError,match='packet changed'):
        run_arm(**ready,arm='metrics_only',output=out,execute=True,client=judge)
    assert judge.calls==0 and not out.exists()


def test_execution_requires_live_controls_and_preview_never_calls_model(ready,tmp_path):
    judge=Insufficient();out=tmp_path/'preview'
    result=run_arm(inputs=ready['inputs'],arm='metrics_only',output=out,client=judge)
    assert result['mode']=='preview' and result['actual_request_attempts']==judge.calls==0
    with pytest.raises(ValueError,match='controls'):
        run_arm(inputs=ready['inputs'],arm='metrics_only',output=tmp_path/'uncontrolled',execute=True,client=judge)


def test_held_out_development_gate_rejects_small_fixture_as_full_pilot(ready,tmp_path,cached):
    for arm in ('metrics_only','full_source'):
        run_arm(**ready,arm=arm,output=tmp_path/arm,execute=True,client=Insufficient())
    with pytest.raises(ValueError,match='30-view'):
        validate_development(tmp_path,json.loads((cached/'config.json').read_text()))


def test_audit_replays_both_arms_and_keeps_human_judgments_blank(ready,tmp_path):
    import csv
    from faultline.b3_source_audit import audit
    for arm in ('metrics_only','full_source'):
        run_arm(**ready,arm=arm,output=tmp_path/arm,execute=True,client=Insufficient())
    out=tmp_path/'audit'
    summary=audit(inputs=ready['inputs'],runs=tmp_path,output=out)
    assert summary['all_complete_valid'] and summary['records']==6 and summary['actual_judge_request_intents']==6
    assert summary['same_candidate_and_metric_inputs']
    with (out/'grounding_review.csv').open() as f:rows=list(csv.DictReader(f))
    assert len(rows)==6 and all(r['reviewer']==r['support_judgment']==r['failure_reason']=='' for r in rows)


def test_audit_rejects_modified_completed_response(ready,tmp_path):
    from faultline.b3_source_audit import audit
    for arm in ('metrics_only','full_source'):
        run_arm(**ready,arm=arm,output=tmp_path/arm,execute=True,client=Insufficient())
    path=next((tmp_path/'metrics_only').glob('r_*.json'));row=json.loads(path.read_text())
    row['judge_reply']['choices'][0]['message']['content']='changed';path.write_text(json.dumps(row))
    with pytest.raises(ValueError,match='immutable completion'):
        audit(inputs=ready['inputs'],runs=tmp_path,output=tmp_path/'bad-audit')
