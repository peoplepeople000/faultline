"""Post-hoc symmetric completion recovery; never modifies the primary study."""
import argparse
import copy
import fcntl
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import b3_source as policy
from .b2_progress import atomic_json
from .b3_cache import load_cached_b2
from .b3_source_controls import model_settings
from .b3_source_audit import audit_preview
from .b3_source_runner import read, verify_inputs, paired_projection
from .common import digest, sha256_file
from .contracts import Diagnosis
from .experiment import run_plan
from .model import ChatClient

VERSION='posthoc-symmetric-completion-recovery-v1'


def tree_hashes(root):
    return {str(p.relative_to(root)):sha256_file(p) for p in sorted(Path(root).rglob('*'))
            if p.is_file() and not p.name.startswith('.')}


def prepare(*, inputs, primary, output):
    inputs,primary,output=map(Path,(inputs,primary,output))
    if output.exists():raise FileExistsError('Use a new recovery directory')
    frozen,manifest,_,_=verify_inputs(inputs)
    failures=set();originals={};plans={}
    for arm in policy.ARMS:
        root=primary/arm;config=read(root/'config.json');plan=read(root/'plan.json')
        if plan!=run_plan(manifest,config,frozen['selection']):raise ValueError('Primary plan mismatch')
        if config['input_bundle_sha256']!=sha256_file(inputs/'config.json'):raise ValueError('Primary inputs mismatch')
        plans[arm]=plan
        for run in plan['runs']:
            path=root/(run['run_id']+'.json');row=read(path)
            seals=list((root/'completed'/run['run_id']).glob('*.json'))
            if len(seals)!=1 or seals[0].stem!=sha256_file(path) or sha256_file(seals[0])!=seals[0].stem:
                raise ValueError('Primary completion changed')
            key=(run['incident_id'],run['condition']);originals[(arm,*key)]=row
            if row['status']=='error':
                reply=row.get('judge_reply',{});choice=(reply.get('choices') or [{}])[0]
                if not (row.get('failure_stage')=='assessment_validation' and choice.get('finish_reason')=='length'
                        and reply.get('usage',{}).get('completion_tokens')==policy.MAX_OUTPUT_TOKENS
                        and row.get('provider_http_status') is None):
                    raise ValueError('Primary failure is outside this recovery protocol')
                failures.add(key)
            elif row['status']!='ok':raise ValueError('Primary run must have completed every planned attempt')
    if not failures:raise ValueError('No eligible incomplete completions')
    order=[(r['incident_id'],r['condition']) for r in frozen['runs'] if (r['incident_id'],r['condition']) in failures]
    attempts=[]
    for index,key in enumerate(order):
        arms=policy.ARMS if index%2==0 else tuple(reversed(policy.ARMS))
        for arm in arms:
            row=originals[(arm,*key)];rid=row['run_id'];b2id=row['b2_run_id']
            attempts.append(dict(source_setting=arm,incident_id=key[0],condition=key[1],run_id=rid,b2_run_id=b2id,
                b2_source_artifact_sha256=row['b2_source_artifact_sha256'],
                primary_status=row['status'],primary_artifact_sha256=sha256_file(primary/arm/(rid+'.json')),
                preview_sha256=sha256_file(inputs/'inputs'/arm/(b2id+'.json')),
                file_name=f'{len(attempts)+1:02d}_{arm}_{rid}.json'))
    plan=dict(version=VERSION,classification='posthoc_supplement_not_replacement_of_primary',
              created_at_utc=datetime.now(timezone.utc).isoformat(),source_policy=policy.POLICY_VERSION,
              recovery_code_sha256=sha256_file(Path(__file__)),input_bundle_sha256=sha256_file(inputs/'config.json'),
              model_settings=model_settings(frozen['source_b2_config']),max_output_tokens=policy.MAX_OUTPUT_TOKENS,
              source_tree_sha256=tree_hashes(primary),selected_pairs=[dict(incident_id=k[0],condition=k[1]) for k in order],
              selection='Union of mechanical length-limit failures only; no correctness or decision-based selection.',
              attempts=attempts,max_calls=len(attempts),resampling_limit='one_new_draw_per_selected_arm_no_retry',
              projection='Replace both arms of affected pairs, regardless of the new verdict; retain all other pairs.',
              source_paths=dict(inputs=str(inputs.resolve()),primary=str(primary.resolve())))
    output.mkdir(parents=True)
    atomic_json(output/'plan.json',plan)
    for a in attempts:
        atomic_json(output/'attempts'/a['file_name'],a|dict(status='not_run',model_calls=0,actual_request_attempts=0))
    return plan


def validate_plan(output):
    output=Path(output);plan=read(output/'plan.json')
    inputs=Path(plan['source_paths']['inputs']);primary=Path(plan['source_paths']['primary'])
    if plan['recovery_code_sha256']!=sha256_file(Path(__file__)):raise ValueError('Recovery implementation changed')
    if tree_hashes(primary)!=plan['source_tree_sha256']:raise ValueError('Primary experiment changed')
    if sha256_file(inputs/'config.json')!=plan['input_bundle_sha256']:raise ValueError('Frozen input bundle changed')
    frozen,manifest,b2,prepared=verify_inputs(inputs)
    if model_settings(frozen['source_b2_config'])!=plan['model_settings'] or plan['max_output_tokens']!=800:
        raise ValueError('Recovery settings differ from primary')
    return plan,inputs,primary,frozen,manifest,b2,prepared


def execute(output,client):
    output=Path(output)
    with (output/'.recovery.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Another process owns this recovery') from None
        return _execute_locked(output,client)


def _execute_locked(output,client):
    output=Path(output);plan,inputs,primary,frozen,manifest,b2,prepared=validate_plan(output)
    for a in plan['attempts']:
        old=read(output/'attempts'/a['file_name'])
        if old['status']!='not_run' or old.get('model_calls',0):raise ValueError('Recovery calls may not be repeated')
    for k,v in plan['model_settings'].items():
        if getattr(client,k,v)!=v:raise ValueError('Recovery client differs from primary')
    rates=[frozen['source_b2_config']['pricing_usd_per_million'][k] for k in ('input','output')]
    rows=[];blocked=False
    for a in plan['attempts']:
        path=output/'attempts'/a['file_name'];base=a|dict(system='B3',recovery_version=VERSION,
            recovery_plan_sha256=sha256_file(output/'plan.json'),experiment='posthoc_paired_completion_recovery')
        if blocked:
            row=base|dict(status='not_run',model_calls=0,actual_request_attempts=0,blocked_by='prior_provider_HTTP_429')
        else:
            if sha256_file(inputs/'inputs'/a['source_setting']/(a['b2_run_id']+'.json'))!=a['preview_sha256']:
                raise ValueError('Frozen source packet changed')
            bound=load_cached_b2(run_dir=b2,run_id=a['b2_run_id'],prepared=prepared,manifest=manifest,selection=frozen['selection'])
            if bound['cache']['source_artifact_sha256']!=a['b2_source_artifact_sha256']:
                raise ValueError('Original B2 source lineage changed')
            base.update(b2_source_artifact_sha256=bound['cache']['source_artifact_sha256'],
                        b2_config_sha256=bound['cache']['config_sha256'],view_ref=bound['cache']['view_ref'])
            preview=read(inputs/'inputs'/a['source_setting']/(a['b2_run_id']+'.json'))
            actual=policy.assess(preview,Diagnosis(**bound['cache']['diagnosis']),
                bound['artifact']['packet']['incident']['incident_time_us'],client,b2_usage=bound['cache']['usage'],rates=rates,
                progress_callback=lambda snapshot:atomic_json(path,base|snapshot))
            row=base|actual
            blocked=row.get('provider_http_status')==429
        atomic_json(path,row)
        seal=output/'completed'/a['file_name']/(sha256_file(path)+'.json')
        atomic_json(seal,row);rows.append(row)
        print(a['source_setting'],a['run_id'],row['status'],row.get('verdict'),flush=True)
    assert tree_hashes(primary)==plan['source_tree_sha256']
    summary=dict(version=VERSION,classification=plan['classification'],planned=len(rows),
        attempted=sum(r.get('model_calls',0) for r in rows),valid=sum(r['status']=='ok' for r in rows),
        all_valid=all(r['status']=='ok' for r in rows),primary_unchanged=True,
        primary_call_count=2*len(frozen['runs']),total_study_call_count=2*len(frozen['runs'])+sum(r.get('model_calls',0) for r in rows),
        attempt_sha256={a['file_name']:sha256_file(output/'attempts'/a['file_name']) for a in plan['attempts']},
        new_api_usage={k:sum(r['incremental_usage'][k] for r in rows)
                      if all(r.get('incremental_usage',{}).get(k) is not None for r in rows) else None
                      for k in ('input_tokens','output_tokens','estimated_cost_usd','latency_seconds')})
    atomic_json(output/'summary.json',summary)
    return summary


def project(output):
    output=Path(output);plan,inputs,primary,frozen,manifest,b2,_=validate_plan(output)
    summary=read(output/'summary.json')
    if not summary['all_valid'] or summary['valid']!=len(plan['attempts']):raise ValueError('Incomplete recovery cannot create complete scores')
    attempts={}
    for a in plan['attempts']:
        path=output/'attempts'/a['file_name']
        if sha256_file(path)!=summary['attempt_sha256'][a['file_name']]:raise ValueError('Recovery result changed')
        seals=list((output/'completed'/a['file_name']).glob('*.json'))
        if len(seals)!=1 or sha256_file(seals[0])!=sha256_file(path) or seals[0].stem!=sha256_file(path):
            raise ValueError('Recovery completion changed')
        row=read(path);preview=read(inputs/'inputs'/a['source_setting']/(a['b2_run_id']+'.json'))
        if (row['judge_reply']['choices'][0]['finish_reason']!='stop'
                or row['judge_messages']!=preview['messages'] or row['judge_response_format']!=preview['response_format']):
            raise ValueError('Recovered reply or judged inputs differ from the frozen request')
        parsed=policy.parse_assessment(row['judge_reply']['choices'][0]['message']['content'],
                                        preview['record_catalog'],preview['positive_support_eligible_ids'])
        if row['status']!='ok' or parsed!=row['review']:raise ValueError('Recovery assessment mismatch')
        old=read(primary/a['source_setting']/(a['run_id']+'.json'));_,onset=audit_preview(preview)
        verdict,checks=policy.gate_assessment(parsed,preview['record_catalog'],preview['summary_catalog'],
                                              old['b2_diagnosis']['top_service'],onset)
        accept=verdict=='supported' and not old['b2_diagnosis']['abstain']
        if (row['b2_diagnosis']!=old['b2_diagnosis'] or row['verdict']!=verdict or row['semantic_gate_checks']!=checks
                or row['diagnosis']['top_service']!=old['b2_diagnosis']['top_service']
                or row['diagnosis']['abstain'] is not (not accept)):
            raise ValueError('Recovery violates the unchanged candidate/gate policy')
        attempts[(a['source_setting'],a['incident_id'],a['condition'])]=(path,row)
    projection=output/'secondary';projection.mkdir(exist_ok=False);reports={}
    for arm in policy.ARMS:
        directory=projection/arm;directory.mkdir()
        config=read(primary/arm/'config.json')
        config=copy.deepcopy(config)|dict(completion_recovery=dict(version=VERSION,classification='posthoc_supplement',
            recovery_plan_sha256=sha256_file(output/'plan.json'),primary_config_sha256=digest(json.dumps(config,sort_keys=True)),
            selected_pairs=plan['selected_pairs'],max_new_calls_per_selected_arm=1,
            usage='B2 once plus original judge and selected recovery judge; not the primary one-call deployment cost.'))
        newplan=run_plan(manifest,config,frozen['selection']);rows=[];origins={}
        for run in newplan['runs']:
            oldpath=primary/arm/(run['run_id']+'.json');old=read(oldpath)
            selected=attempts.get((arm,run['incident_id'],run['condition']))
            if selected:
                selected_path,new=selected;row=copy.deepcopy(new)
                workflow={k:None if old['incremental_usage'].get(k) is None or v is None else old['incremental_usage'][k]+v
                          for k,v in new['incremental_usage'].items()}
                row['selected_judgment_usage']=copy.deepcopy(new['incremental_usage'])
                row['recovery_workflow_incremental_usage']=workflow
                row['usage']={k:None if old['b2_usage'].get(k) is None or v is None else old['b2_usage'][k]+v for k,v in workflow.items()}
                origin='paired_recovery'
            else:
                selected_path=oldpath;row=copy.deepcopy(old);origin='primary'
            row.update(run_id=run['run_id'],system='B3',config_sha256=newplan['config_sha256'],
                       manifest_sha256=newplan['manifest_sha256'],origin_stage=origin,
                       selected_source_artifact=str(selected_path.resolve()),selected_source_artifact_sha256=sha256_file(selected_path),
                       original_primary_artifact_sha256=sha256_file(oldpath),secondary_analysis=True)
            atomic_json(directory/(run['run_id']+'.json'),row);rows.append(row);origins[run['run_id']]=origin
        atomic_json(directory/'config.json',config);atomic_json(directory/'plan.json',newplan)
        scoring=paired_projection(directory,config,manifest,b2,rows)
        if scoring!='complete':raise ValueError('Secondary complete-cohort scoring failed')
        scores=read(directory/'paired/scores.json')
        scores['analysis_classification']='posthoc_completion_recovery_supplement_not_primary'
        scores['limitations'].append('Two failure-selected pairs use both new judgments; primary failures and original costs remain separately reported.')
        atomic_json(directory/'paired/scores.json',scores)
        reports[arm]=dict(records=len(rows),successful=sum(r['status']=='ok' for r in rows),scoring=scoring,
                          original_rows=sum(v=='primary' for v in origins.values()),
                          paired_recovery_rows=sum(v=='paired_recovery' for v in origins.values()),origins=origins)
        atomic_json(directory/'summary.json',reports[arm])
    assert tree_hashes(primary)==plan['source_tree_sha256']
    report=dict(classification='posthoc_completion_recovery_supplement',primary_unchanged=True,source_arms=reports,
                original_primary_errors=sum(a['primary_status']=='error' for a in plan['attempts']),
                primary_scoring_remains_blocked=True,new_calls=summary['attempted'],
                primary_plus_recovery_calls=summary['total_study_call_count'])
    atomic_json(output/'secondary_summary.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare');prep.add_argument('--inputs',type=Path,required=True)
    prep.add_argument('--primary',type=Path,required=True);prep.add_argument('--output',type=Path,required=True)
    for name in ('execute','project'):
        s=sub.add_parser(name);s.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.command=='prepare':r=prepare(inputs=a.inputs,primary=a.primary,output=a.output);print(json.dumps({'selected_pairs':r['selected_pairs'],'max_calls':r['max_calls']}))
    elif a.command=='execute':
        plan=read(a.output/'plan.json');client=ChatClient(api_key=os.environ.get('OPENAI_API_KEY'),**plan['model_settings'])
        r=execute(a.output,client);print(json.dumps(r))
        if not r['all_valid']:raise SystemExit(1)
    else:
        r=project(a.output);print(json.dumps({k:v for k,v in r.items() if k!='source_arms'}))


if __name__=='__main__':main()
