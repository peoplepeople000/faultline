"""Freeze paired source inputs and execute durable one-call B3 arms."""
import argparse
import copy
import json
import os
from collections import Counter
from pathlib import Path
from datetime import datetime

from . import b3_source as policy
from .b1 import serialize
from .b2_progress import Progress, atomic_json, atomic_text, utcnow
from .b3_cache import load_cached_b2
from .b3_source_controls import model_settings, policy_hashes, validate_controls
from .common import digest, sha256_file
from .contracts import Diagnosis
from .evaluation import score_results
from .experiment import run_plan
from .model import ChatClient

RUNNER_VERSION='b3-durable-source-arms-v1'
HEAVY={'judge_messages','judge_reply','judge_response_format'}


def read(path):return json.loads(Path(path).read_text())


def implementations():
    return policy_hashes() | {n:sha256_file(Path(__file__).with_name(n)) for n in
                              ('b3_source_runner.py','b3_source_controls.py','b2_progress.py',
                               'b3_cache.py','telemetry.py','tools.py','contracts.py','common.py','experiment.py','evaluation.py')}


def prepare_inputs(*, b2_run_dir, prepared, manifest, output, selection='pilot'):
    b2_run_dir,prepared,output=map(Path,(b2_run_dir,prepared,output))
    if output.exists():raise FileExistsError('Use a fresh input directory')
    source=read(b2_run_dir/'config.json');plan=run_plan(manifest,source,selection)
    if source['systems']!=['B2'] or source['inference']['mode']!='execute' or plan!=read(b2_run_dir/'plan.json'):
        raise ValueError('Expected the original complete B2 selection')
    previews=[];runs=[]
    for run in plan['runs']:
        rid=run['run_id']
        bound=load_cached_b2(run_dir=b2_run_dir,run_id=rid,prepared=prepared,manifest=manifest,selection=selection)
        if bound['config']!=source:raise ValueError('B2 config changed during preflight')
        pair=policy.prepare_source_pair(bound)
        if not all(p['ready_within_input_budget'] for p in pair.values()):raise ValueError('Source input exceeds cap')
        if pair['metrics_only']['common_metric_packet_sha256']!=pair['full_source']['common_metric_packet_sha256']:
            raise ValueError('Common metrics differ')
        frozen=dict(b2_run_id=rid,incident_id=run['incident_id'],condition=run['condition'],
                    b2_cache_sha256=sha256_file(b2_run_dir/'b2_cache'/(rid+'.json')),
                    b2_source_artifact_sha256=bound['cache']['source_artifact_sha256'],
                    common_metric_packet_sha256=pair['metrics_only']['common_metric_packet_sha256'],
                    preview_sha256={arm:digest(json.dumps(p,indent=2,sort_keys=True,allow_nan=False)+'\n') for arm,p in pair.items()})
        runs.append(frozen);previews.append((rid,pair))
        print('preflight:',rid,flush=True)
    config=dict(kind='frozen_B3_source_inputs_no_verdicts',version=RUNNER_VERSION,selection=selection,
                policy_version=policy.POLICY_VERSION,source_b2_config=source,
                source_b2_config_file_sha256=sha256_file(b2_run_dir/'config.json'),
                manifest_sha256=manifest['manifest_sha256'],implementation_sha256=implementations(),runs=runs)
    output.mkdir(parents=True)
    atomic_json(output/'config.json',config)
    atomic_json(output/'private_manifest.json',manifest)
    atomic_json(output/'source.json',dict(b2_run_dir=str(b2_run_dir.resolve()),prepared=str(prepared.resolve())))
    for rid,pair in previews:
        for arm,preview in pair.items():atomic_json(output/'inputs'/arm/(rid+'.json'),preview)
    summary=dict(mode='preview',selection=selection,pairs=len(runs),source_packets=2*len(runs),model_calls=0,
                 same_metric_packet_for_every_pair=True,all_within_budget=True,
                 max_input_bytes={arm:max(p[arm]['input_bytes'] for _,p in previews) for arm in policy.ARMS},
                 policy_version=policy.POLICY_VERSION,config_sha256=sha256_file(output/'config.json'))
    atomic_json(output/'summary.json',summary)
    return summary


def verify_inputs(directory):
    directory=Path(directory);frozen=read(directory/'config.json');manifest=read(directory/'private_manifest.json')
    source=read(directory/'source.json');b2=Path(source['b2_run_dir']);prepared=Path(source['prepared'])
    if (frozen['implementation_sha256']!=implementations() or frozen['manifest_sha256']!=manifest['manifest_sha256']
            or frozen['source_b2_config_file_sha256']!=sha256_file(b2/'config.json')
            or frozen['source_b2_config']!=read(b2/'config.json')):
        raise ValueError('Frozen source inputs, code or B2 config changed')
    expected=run_plan(manifest,frozen['source_b2_config'],frozen['selection'])['runs']
    if len(expected)!=len(frozen['runs']):raise ValueError('Incomplete frozen source selection')
    for run,record in zip(expected,frozen['runs']):
        rid=run['run_id']
        if any(record[k]!=run[k] for k in ('incident_id','condition')) or record['b2_run_id']!=rid:
            raise ValueError('Source run differs from manifest selection')
        if (sha256_file(b2/'b2_cache'/(rid+'.json'))!=record['b2_cache_sha256']
                or sha256_file(b2/(rid+'.json'))!=record['b2_source_artifact_sha256']):
            raise ValueError('Original B2 cache/artifact changed')
        for arm in policy.ARMS:
            path=directory/'inputs'/arm/(rid+'.json')
            if sha256_file(path)!=record['preview_sha256'][arm]:raise ValueError('Frozen source packet changed')
    return frozen,manifest,b2,prepared


def validate_development(directory, source_config):
    directory=Path(directory);hashes={};bundles=set()
    for arm in policy.ARMS:
        root=directory/arm;config=read(root/'config.json');summary=read(root/'summary.json')
        if (summary['mode']!='execute' or summary['selection']!='pilot' or summary['records']!=30
                or summary['failures']!=0 or summary['successful']!=30
                or config['implementation_sha256']!=implementations()
                or config['source_setting']!=arm or model_settings(config)!=model_settings(source_config)):
            raise ValueError('Held-out requires both complete matching 30-view development arms')
        hashes[arm]=sha256_file(root/'summary.json')
        bundles.add(config['input_bundle_sha256'])
    if len(bundles)!=1:raise ValueError('Development arms do not share frozen inputs')
    return hashes


class SourceProgress(Progress):
    def base(self,run):
        record=next(r for r in self.config['b2_replay'] if r['incident_id']==run['incident_id'] and r['condition']==run['condition'])
        return super().base(run) | dict(system='B3',source_setting=self.config['source_setting'],
                                        b2_run_id=record['b2_run_id'],
                                        b2_source_artifact_sha256=record['b2_source_artifact_sha256'],
                                        common_metric_packet_sha256=record['common_metric_packet_sha256'])

    def fresh(self,run):
        row=super().fresh(run)
        return row | dict(judge_calls=0,verdict='unverified',incremental_usage=dict(row['usage']),
                          usage={k:None for k in row['usage']})

    def flush(self,state,*,current=None,results=True):
        super().flush(state,current=current,results=False)
        if results:
            rows=[{k:v for k,v in self.artifacts[r['run_id']].items() if k not in HEAVY} for r in self.plan['runs']]
            atomic_text(self.output/'results.jsonl',''.join(serialize(r)+'\n' for r in rows))


def paired_projection(output,config,manifest,b2,artifacts):
    """Derived scorer-compatible replay; original source records remain sealed."""
    output=Path(output);paired=output/'paired';paired.mkdir(exist_ok=True)
    shared=copy.deepcopy(config);shared['systems']=['B2','B3']
    shared['paired_execution']=dict(b2_is_cached=True,diagnostic_api_calls=0,source_b3_config_sha256=digest(json.dumps(config,sort_keys=True)))
    plan=run_plan(manifest,shared,config['selection']);by_key={(r['incident_id'],r['condition']):r for r in artifacts}
    rows=[]
    for run in plan['runs']:
        base=by_key[(run['incident_id'],run['condition'])]
        cache=read(b2/'b2_cache'/(base['b2_run_id']+'.json'))
        lineage=dict(b2_run_id=base['b2_run_id'],b2_config_sha256=cache['config_sha256'],
                     b2_source_artifact_sha256=cache['source_artifact_sha256'],
                     source_b3_artifact_sha256=sha256_file(output/(base['run_id']+'.json')))
        row=(dict(status='ok',diagnosis=cache['diagnosis'],usage=cache['usage'],replayed=True)
             if run['system']=='B2' else {k:v for k,v in base.items() if k not in HEAVY})
        row.update(run_id=run['run_id'],incident_id=run['incident_id'],condition=run['condition'],system=run['system'],
                   manifest_sha256=plan['manifest_sha256'],config_sha256=plan['config_sha256'],**lineage)
        rows.append(row)
    previous=paired/'results.jsonl'
    if previous.exists():atomic_text(paired/'snapshots'/(sha256_file(previous)+'.jsonl'),previous.read_text())
    atomic_json(paired/'config.json',shared);atomic_json(paired/'plan.json',plan)
    atomic_text(previous,''.join(serialize(r)+'\n' for r in rows))
    try:
        scores=score_results(rows,manifest,selection=config['selection'],conditions=config['conditions'],
                              seed=config['seed'],expected_config_sha256=plan['config_sha256'])
    except ValueError:
        return 'blocked_without_exclusions'
    atomic_json(paired/'scores.json',scores)
    return 'complete'


def run_arm(*, inputs, arm, output, execute=False, client=None,resume=False,controls=None,development=None):
    if arm not in policy.ARMS:raise ValueError('Unknown source setting')
    inputs,output=Path(inputs),Path(output)
    frozen,manifest,b2,prepared=verify_inputs(inputs);source=frozen['source_b2_config']
    if execute and client is None:raise ValueError('Execution requires a client')
    control_hash=None;development_hashes=None
    if execute:
        cooldown=inputs/'provider_cooldown.json'
        if cooldown.exists() and utcnow()<datetime.fromisoformat(read(cooldown)['blocked_until_utc']):
            raise ValueError('Provider cooldown applies to both source settings')
        if controls is None:raise ValueError('Matching live controls are required before execution')
        control_hash=validate_controls(controls,source)
        if frozen['selection']=='held_out':
            if development is None:raise ValueError('Both development arms are required before held-out')
            development_hashes=validate_development(development,source)
        for k,v in model_settings(source).items():
            if getattr(client,k,v)!=v:raise ValueError('Judge client differs from B2 settings')
    config=copy.deepcopy(source)
    config.update(systems=['B3'],selection=frozen['selection'],source_setting=arm,
                  policy_version=policy.POLICY_VERSION,implementation_sha256=implementations(),
                  b3_verifier=dict(prompt_sha256=digest(policy.SYSTEM_PROMPT),policy_version=policy.POLICY_VERSION,
                                   packet_version=policy.PACKET_VERSION,max_input_bytes=policy.MAX_INPUT_BYTES,
                                   max_evidence_records=policy.MAX_EVIDENCE_RECORDS,max_output_tokens=800,max_judge_calls=1),
                  input_bundle_sha256=sha256_file(inputs/'config.json'),b2_replay=frozen['runs'],
                  source_controls_summary_sha256=control_hash,development_summary_sha256=development_hashes,
                  source_execution=dict(version=RUNNER_VERSION,mode='execute' if execute else 'preview',
                                         automatic_retries=0,max_judge_calls=1,max_output_tokens=800,
                                         resume='never_resample_started_cases',stop_on_http_429=True))
    plan=run_plan(manifest,config,frozen['selection'])
    rates=[source['pricing_usd_per_million'][k] for k in ('input','output')]
    with SourceProgress(output,config,plan,resume=resume) as store:
        for run in plan['runs']:
            if store.artifacts[run['run_id']]['status'] in ('ok','error','preview'):continue
            base=store.base(run)
            bound=load_cached_b2(run_dir=b2,run_id=base['b2_run_id'],prepared=prepared,manifest=manifest,selection=frozen['selection'])
            preview_path=inputs/'inputs'/arm/(base['b2_run_id']+'.json')
            expected=next(r for r in frozen['runs'] if r['b2_run_id']==base['b2_run_id'])['preview_sha256'][arm]
            if (sha256_file(preview_path)!=expected
                    or sha256_file(inputs/'config.json')!=config['input_bundle_sha256']):
                raise ValueError('Frozen input changed after preflight')
            preview=read(preview_path)
            artifact=base|dict(status='preview',model_calls=0,judge_calls=0,actual_request_attempts=0)
            if execute:
                artifact.update(policy.assess(preview,Diagnosis(**bound['cache']['diagnosis']),
                    bound['artifact']['packet']['incident']['incident_time_us'],client,b2_usage=bound['cache']['usage'],rates=rates,
                    progress_callback=lambda row:store.save(base|row)))
            else:
                artifact.update(judge_prompt_sha256=preview['prompt_sha256'],judge_response_format_sha256=preview['response_format_sha256'])
            store.save(artifact,terminal=True)
            print(arm,artifact['status'],run['run_id'],artifact.get('verdict','preview'),flush=True)
            if artifact.get('provider_http_status')==429:
                store.pause_for_rate_limit(artifact)
                atomic_json(inputs/'provider_cooldown.json',dict(blocked_until_utc=store.blocked_until,
                            source_setting=arm,source_run_id=run['run_id']))
                break
        rows=list(store.artifacts.values());counts=Counter(r['status'] for r in rows)
        state='paused_rate_limit' if store.blocked_until else 'complete_with_errors' if counts['error'] else 'complete'
        store.flush(state)
        summary=dict(mode='execute' if execute else 'preview',selection=frozen['selection'],source_setting=arm,
                     state=state,records=len(rows),successful=counts['ok'],status_counts=dict(counts),
                     failures=sum(counts[s] for s in ('error','not_run','pending')),
                     actual_request_attempts=sum(r.get('model_calls',0) for r in rows),
                     blocked_until_utc=store.blocked_until,policy_version=policy.POLICY_VERSION,
                     diagnostic_api_calls=0,performance_results=execute,
                     incremental_usage_totals={k:sum(r.get('incremental_usage',{}).get(k) for r in rows)
                         if all(r.get('incremental_usage',{}).get(k) is not None for r in rows) else None
                         for k in ('input_tokens','output_tokens','tool_calls','estimated_cost_usd','latency_seconds')})
        summary['scoring']=paired_projection(output,config,manifest,b2,rows) if execute else 'preview'
        atomic_json(output/'summary.json',summary)
        return summary


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare');prep.add_argument('--b2-run',type=Path,required=True)
    prep.add_argument('--prepared',type=Path,required=True);prep.add_argument('--manifest',type=Path,default=Path('manifests/cases.json'))
    prep.add_argument('--selection',choices=['pilot','held_out'],default='pilot');prep.add_argument('--output',type=Path,required=True)
    run=sub.add_parser('run');run.add_argument('--inputs',type=Path,required=True)
    run.add_argument('--arm',choices=policy.ARMS,required=True);run.add_argument('--output',type=Path,required=True)
    run.add_argument('--execute',action='store_true');run.add_argument('--resume',action='store_true')
    run.add_argument('--controls',type=Path);run.add_argument('--development',type=Path)
    a=p.parse_args()
    if a.command=='prepare':
        result=prepare_inputs(b2_run_dir=a.b2_run,prepared=a.prepared,manifest=read(a.manifest),output=a.output,selection=a.selection)
    else:
        source=read(a.inputs/'config.json')['source_b2_config']
        client=ChatClient(api_key=os.environ.get('OPENAI_API_KEY'),**model_settings(source)) if a.execute else None
        result=run_arm(inputs=a.inputs,arm=a.arm,output=a.output,execute=a.execute,client=client,resume=a.resume,
                       controls=a.controls,development=a.development)
    print(json.dumps(result))
    if result.get('failures',0):raise SystemExit(1)


if __name__=='__main__':main()
