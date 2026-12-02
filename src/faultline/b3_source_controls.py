"""Production common-policy controls under both source settings, never benchmark data."""
import argparse
import json
import os
from pathlib import Path

from . import b3_source as policy
from .b3_controls import build_controls
from .common import sha256_file, write_json
from .contracts import Diagnosis
from .model import ChatClient


def model_settings(config):
    return {k: config['inference'][k] for k in ('model', 'base_url', 'temperature', 'reasoning_effort')}


def policy_hashes():
    return {name: sha256_file(Path(__file__).with_name(name)) for name in
            ('b3_source.py', 'b3_support.py', 'b3.py', 'b3_context_preview.py', 'b1.py', 'model.py')}


def run_controls(*, output, source_config, execute=False, client=None):
    if execute and client is None: raise ValueError('Live controls require a client')
    if execute:
        for k,v in model_settings(source_config).items():
            if getattr(client, k, v) != v: raise ValueError('Control client differs from B2 settings')
    output=Path(output); output.mkdir(parents=True, exist_ok=False)
    rates=[source_config['pricing_usd_per_million'][k] for k in ('input','output')]
    config=dict(kind='synthetic_controls_not_benchmark_results',policy_version=policy.POLICY_VERSION,
                policy_sha256=policy_hashes(),control_source_sha256=sha256_file(Path(__file__)),
                model_settings=model_settings(source_config),mode='execute' if execute else 'preview')
    write_json(output/'config.json',config)
    blocked=False; artifacts={}; results=[]
    for c in build_controls():
        pair=policy.source_pair(candidate='worker',onset=c['onset'],window=[-600,600],
                                records=c['records'],summaries=c['summaries'])
        for arm in policy.ARMS:
            name=c['name']+'_'+arm
            expected=(['insufficient'] if arm=='metrics_only' and c['name'] in
                      ('positive_cross_source','negative_dependency_counterevidence') else c['expected_verdicts'])
            expected_mode=c['expected_support_mode'] if expected==['supported'] else None
            result=dict(name=name,source_setting=arm,expected_verdicts=expected,expected_support_mode=expected_mode,
                        status='preview',actual_request_attempts=0,preview=pair[arm])
            if execute and blocked:
                result.update(status='not_run',blocked_by='prior_control_failure')
            elif execute:
                write_json(output/(name+'.json'),result|dict(status='pending',actual_request_attempts=1))
                actual=policy.assess(pair[arm],Diagnosis('worker',False),c['onset'],client,
                                      b2_usage={k:0 for k in ('input_tokens','output_tokens','tool_calls',
                                                             'estimated_cost_usd','latency_seconds')},rates=rates,
                                      progress_callback=lambda s:write_json(output/(name+'.json'),result|s))
                result.update(actual)
                passed=(result['status']=='ok' and result['verdict'] in expected
                        and result['review']['verdict'] in expected
                        and (expected_mode is None or result['support_mode']==expected_mode))
                result['passed']=passed;blocked=not passed
            path=output/(name+'.json');write_json(path,result);artifacts[path.name]=sha256_file(path)
            results.append(result)
            print(name,result['status'],result.get('passed'),flush=True)
    summary=dict(kind=config['kind'],mode=config['mode'],policy_version=policy.POLICY_VERSION,
                 controls=8,passed=sum(r.get('passed',False) for r in results),
                 actual_request_attempts=sum(r['actual_request_attempts'] for r in results),
                 errors=sum(r['status']=='error' for r in results),not_run=sum(r['status']=='not_run' for r in results),
                 all_passed=execute and all(r.get('passed') is True for r in results),
                 artifact_sha256=artifacts,note='Synthetic sanity checks, not benchmark accuracy or human grounding.')
    write_json(output/'summary.json',summary)
    return summary


def validate_controls(directory, source_config):
    directory=Path(directory)
    config=json.loads((directory/'config.json').read_text())
    summary=json.loads((directory/'summary.json').read_text())
    if (config['mode']!='execute' or config['policy_sha256']!=policy_hashes()
            or config['control_source_sha256']!=sha256_file(Path(__file__))
            or config['model_settings']!=model_settings(source_config)
            or summary.get('all_passed') is not True or summary.get('passed')!=8
            or summary.get('controls')!=8 or len(summary.get('artifact_sha256',{}))!=8):
        raise ValueError('Both source settings require a complete matching live control set')
    for name,expected in summary['artifact_sha256'].items():
        if Path(name).name!=name or sha256_file(directory/name)!=expected:
            raise ValueError('Control artifact changed')
    return sha256_file(directory/'summary.json')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--b2-run',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args();config=json.loads((a.b2_run/'config.json').read_text())
    client=ChatClient(api_key=os.environ.get('OPENAI_API_KEY'),**model_settings(config)) if a.execute else None
    summary=run_controls(output=a.output,source_config=config,execute=a.execute,client=client)
    print(json.dumps(summary))
    if a.execute and not summary['all_passed']:raise SystemExit(1)


if __name__=='__main__':main()
