"""Audit source-arm integrity and export analysis inputs without judging grounding."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from . import b3_source as policy
from .b1 import serialize
from .b3_source_runner import read, verify_inputs
from .common import digest, sha256_file
from .contracts import Diagnosis
from .experiment import run_plan
from .b2_progress import atomic_json


def audit_preview(preview):
    packet=json.loads(preview['messages'][1]['content']);records=preview['record_catalog']
    allowed={'candidate','window','available_sources','observations','metric_comparisons','positive_support_eligible_ids'}
    if set(packet)!=allowed or preview['messages'][0]['content']!=policy.SYSTEM_PROMPT:
        raise ValueError('Unexpected model-facing fields or prompt')
    if preview['source_setting']=='metrics_only' and any(r['source']!='metrics' for r in records.values()):
        raise ValueError('Non-metric record leaked into metrics-only')
    onset=None
    for row in packet['observations']:
        record=records[row['id']]
        # t is rounded to six decimals, matching integer-microsecond timestamps.
        derived=record['timestamp_us']-round(row['t']*1e6)
        if onset is None:onset=derived
        if derived!=onset or policy._compact(record,onset)!=row:raise ValueError('Observation differs from bound catalog')
    seen={r['id'] for r in packet['observations']}
    for row in packet['metric_comparisons']:
        eid=row['id'];record=records[eid];summary=preview['summary_catalog'][eid]
        derived=record['timestamp_us']-round(row['post_t']*1e6)
        if onset is None:onset=derived
        expected=dict(id=eid,service=record['service'],metric=record['metric'],post_t=row['post_t'],
                      **{p:[summary[p][k] for k in ('count','min','mean','max')] for p in ('pre','post')})
        if derived!=onset or row!=expected:raise ValueError('Metric comparison differs from bound catalog')
        if eid in seen:raise ValueError('Metric anchor duplicated as an observation')
        seen.add(eid)
    if seen!=set(records):raise ValueError('Model-facing evidence inventory mismatch')
    if packet['available_sources']!=sorted({r['source'] for r in records.values()}):
        raise ValueError('Source availability mismatch')
    eligible=policy.eligible_support_ids(records,preview['summary_catalog'],onset or 0)
    if eligible!=packet['positive_support_eligible_ids'] or eligible!=preview['positive_support_eligible_ids']:
        raise ValueError('Support eligibility differs from supplied evidence')
    if policy.response_format(records,eligible)!=preview['response_format']:raise ValueError('Citation schema mismatch')
    if digest(serialize(preview['messages']))!=preview['prompt_sha256']:raise ValueError('Prompt hash mismatch')
    if digest(serialize(preview['response_format']))!=preview['response_format_sha256']:raise ValueError('Schema hash mismatch')
    common=dict(candidate=packet['candidate'],window=packet['window'],metric_comparisons=packet['metric_comparisons'],
                observations=[r for r in packet['observations'] if r['source']=='metrics'],
                positive_support_eligible_ids=[eid for eid in eligible if records[eid]['source']=='metrics'])
    if digest(serialize(common))!=preview['common_metric_packet_sha256']:raise ValueError('Metric packet hash mismatch')
    return common,onset


def audit(*, inputs, runs, output):
    inputs,runs,output=map(Path,(inputs,runs,output))
    if output.exists():raise FileExistsError('Use a fresh audit directory')
    frozen,manifest,b2,_=verify_inputs(inputs);rows=[];status={};models=set();common_by_arm={};hashes={}
    for arm in policy.ARMS:
        root=runs/arm;config=read(root/'config.json');plan=run_plan(manifest,config,frozen['selection'])
        if (read(root/'plan.json')!=plan or config['source_setting']!=arm
                or config['input_bundle_sha256']!=sha256_file(inputs/'config.json')):
            raise ValueError('Arm plan/configuration mismatch')
        states=Counter();metrics={};source_hashes={}
        for run in plan['runs']:
            path=root/(run['run_id']+'.json');a=read(path);states[a['status']]+=1
            if any(a[k]!=run[k] for k in ('run_id','incident_id','condition','system')):
                raise ValueError('Result differs from frozen selection')
            if a['config_sha256']!=plan['config_sha256'] or a['manifest_sha256']!=plan['manifest_sha256']:
                raise ValueError('Result provenance mismatch')
            sha=sha256_file(path);source_hashes[path.name]=sha
            if a['status'] in ('ok','error','preview'):
                seals=list((root/'completed'/run['run_id']).glob('*.json'))
                if len(seals)!=1 or sha256_file(seals[0])!=seals[0].stem or seals[0].stem!=sha:
                    raise ValueError('Result differs from immutable completion')
            preview=read(inputs/'inputs'/arm/(a['b2_run_id']+'.json'))
            common,onset=audit_preview(preview);key=(run['incident_id'],run['condition'])
            metrics[key]=common
            cache=read(b2/'b2_cache'/(a['b2_run_id']+'.json'));original=Diagnosis(**cache['diagnosis'])
            record={k:a.get(k) for k in ('run_id','incident_id','condition','source_setting','status','b2_run_id',
                       'decision','verdict','support_mode','model_calls','actual_request_attempts',
                       'error_type','failure_stage','provider_http_status','common_metric_packet_sha256',
                       'incremental_usage','usage','semantic_gate_checks','citation_normalization')}
            record.update(candidate=original.top_service,b2_abstain=original.abstain,source_artifact_sha256=sha)
            if a['status']=='ok':
                if (a['judge_messages']!=preview['messages'] or a['judge_response_format']!=preview['response_format']
                        or a['b2_source_artifact_sha256']!=cache['source_artifact_sha256']):
                    raise ValueError('Judged inputs or original B2 lineage differ')
                reply=a['judge_reply'];choice=reply['choices'][0]
                if choice['finish_reason']!='stop':raise ValueError('Incomplete result marked valid')
                review=policy.parse_assessment(choice['message']['content'],preview['record_catalog'],
                                                 preview['positive_support_eligible_ids'])
                if a['raw_review']!=json.loads(choice['message']['content']) or review!=a['review']:
                    raise ValueError('Saved assessment differs from actual response')
                normalization={k:dict(raw_count=len(a['raw_review'][k]),unique_count=len(review[k]))
                    for k in ('supporting_ids','checked_ids','counter_ids','alternative_ids')
                    if a['raw_review'][k]!=review[k]}
                if a.get('citation_normalization')!=normalization:raise ValueError('Unlogged citation normalization')
                verdict,checks=policy.gate_assessment(review,preview['record_catalog'],preview['summary_catalog'],original.top_service,onset or 0)
                accept=verdict=='supported' and not original.abstain
                if (a['verdict']!=verdict or a['semantic_gate_checks']!=checks
                        or a['decision']!=('accept' if accept else 'abstain')
                        or a['diagnosis']['top_service']!=original.top_service
                        or a['diagnosis']['abstain'] is not (not accept)):
                    raise ValueError('Saved gate decision violates the common policy')
                ids=list(dict.fromkeys(review['supporting_ids']+review['checked_ids'])) if accept else original.evidence_ids
                if a['diagnosis']['evidence_ids']!=ids:raise ValueError('Final citation provenance mismatch')
                for provider,field in (('prompt_tokens','input_tokens'),('completion_tokens','output_tokens')):
                    if a['incremental_usage'][field]!=reply['usage'][provider]:raise ValueError('Usage mismatch')
                for field,value in a['incremental_usage'].items():
                    expected=None if value is None or cache['usage'].get(field) is None else value+cache['usage'][field]
                    if a['usage'][field]!=expected:raise ValueError('Reused B2 usage mismatch')
                if isinstance(reply.get('model'),str):models.add(reply['model'])
                record.update(raw_review=a['raw_review'],review=review,diagnosis=a['diagnosis'])
            rows.append(record)
        common_by_arm[arm]=metrics;status[arm]=dict(states);hashes[arm]=source_hashes
    if common_by_arm['metrics_only']!=common_by_arm['full_source']:
        raise ValueError('Source arms did not receive identical common metrics')
    output.mkdir(parents=True)
    summary=dict(kind='source_comparison_integrity_not_human_grounding',selection=frozen['selection'],
                 policy_version=policy.POLICY_VERSION,expected_pairs=len(frozen['runs']),records=len(rows),
                 status_counts=status,all_complete_valid=all(r['status']=='ok' for r in rows),
                 same_candidate_and_metric_inputs=True,model_fields=sorted(models),
                 actual_judge_request_intents=sum(r.get('model_calls') or 0 for r in rows),diagnostic_api_calls=0,
                 normalization_observations=sum(bool(r.get('citation_normalization')) for r in rows),
                 source_artifact_sha256=hashes,
                 note='Evidence/gate/provenance replay only; Siva owns comparison, grounding and failure interpretation.')
    atomic_json(output/'integrity.json',summary)
    atomic_json(output/'analysis_records.json',dict(summary=summary,records=rows))
    fields=['incident_id','condition','source_setting','status','candidate','b2_abstain','decision','verdict','support_mode',
            'source_artifact_sha256','reviewer','support_judgment','failure_reason']
    with (output/'grounding_review.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        for row in rows:writer.writerow({k:row.get(k,'') for k in fields})
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path,required=True);p.add_argument('--runs',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(inputs=a.inputs,runs=a.runs,output=a.output)
    print(json.dumps({k:v for k,v in result.items() if k!='source_artifact_sha256'}))


if __name__=='__main__':main()
