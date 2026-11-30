"""Audit completed real context pairs against original caches and saved inputs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

from faultline.b1 import serialize
from faultline.common import digest, sha256_file, write_json
from faultline.evaluation import score_results


def read(path):
    return json.loads(path.read_text())


def audit(directory, source, manifest, source_commit=None):
    config, plan = read(directory / 'config.json'), read(directory / 'plan.json')
    assert digest(json.dumps(config, sort_keys=True)) == plan['config_sha256']
    for name, expected in config['paired_implementation_sha256'].items():
        if source_commit is None:
            actual = sha256_file(Path(__file__).resolve().parents[1] / 'src/faultline' / name)
        else:
            if not re.fullmatch(r'[0-9a-f]{7,40}', source_commit):
                raise ValueError('Source commit must be a hexadecimal commit ID')
            content = subprocess.check_output(['git', 'show', f'{source_commit}:src/faultline/{name}'],
                                               cwd=Path(__file__).resolve().parents[1])
            actual = hashlib.sha256(content).hexdigest()
        assert actual == expected
    rows = [json.loads(line) for line in (directory / 'results.jsonl').read_text().splitlines()]
    assert len(rows) == len(plan['runs'])
    by_key = {(r['incident_id'], r['condition'], r['system']): r for r in rows}
    assert len(by_key) == len(rows)
    roles, effective, statuses, verdicts, models = (Counter() for _ in range(5))
    requests = 0
    checked_prompts = 0
    demotions = 0
    for replay in config['b2_replay']['runs']:
        source_id = replay['b2_run_id']
        original_path = source / (source_id + '.json')
        original = read(original_path)
        assert sha256_file(original_path) == replay['source_artifact_sha256']
        assert sha256_file(source / 'b2_cache' / (source_id + '.json')) == replay['cache_sha256']
        key = (original['incident_id'], original['condition'])
        b2, b3 = by_key[(*key, 'B2')], by_key[(*key, 'B3')]
        assert b2['diagnosis'] == original['diagnosis'] and b2['usage'] == original['usage']
        assert b2['config_sha256'] == b3['config_sha256'] == plan['config_sha256']
        artifact = read(directory / (b3['run_id'] + '.json'))
        statuses[artifact['status']] += 1
        verdicts[artifact.get('verdict', 'missing')] += 1
        requests += artifact.get('actual_request_attempts', 0)
        if 'b2_diagnosis' in artifact:
            assert artifact['b2_diagnosis'] == original['diagnosis']
            assert artifact['diagnosis']['top_service'] == original['diagnosis']['top_service']
            assert not original['diagnosis']['abstain'] or artifact['diagnosis']['abstain']
        if 'judge_messages' not in artifact:
            assert artifact['status'] in ('error', 'not_run')
            if artifact['status'] == 'not_run':
                assert artifact['actual_request_attempts'] == artifact['judge_calls'] == 0
            continue
        preview = read(directory / 'input_previews' / (source_id + '.json'))
        assert artifact['judge_messages'] == preview['messages']
        assert artifact['judge_prompt_sha256'] == digest(serialize(preview['messages']))
        assert artifact['judge_prompt_sha256'] == replay['context_prompt_sha256']
        if 'context_response_format_sha256' in replay:
            assert artifact['judge_response_format'] == preview['response_format']
            assert digest(serialize(artifact['judge_response_format'])) == replay['context_response_format_sha256']
        packet = json.loads(artifact['judge_messages'][1]['content'])
        joint = artifact.get('policy_version') == 'b3-operational-support-v2'
        if joint:
            original_ids = packet['original_citation_ids']
            extras = [eid for eid in preview['record_catalog'] if eid not in original_ids]
        else:
            original_ids, extras = packet['original_b2_citation_ids'], packet['additional_context_ids']
        assert original_ids == original['diagnosis']['evidence_ids']
        assert not set(original_ids) & set(extras)
        assert set(original_ids + extras) <= set(original['visible_evidence_ids'])
        assert len(original_ids + extras) <= (24 if joint else 12)
        assert len(serialize(artifact['judge_messages']).encode('utf-8')) <= 16000
        checked_prompts += 1
        if artifact['status'] == 'error':
            continue
        assert artifact['actual_request_attempts'] == artifact['judge_calls'] == 1
        reply = artifact['judge_reply']
        models[reply['model']] += 1
        assert reply['choices'][0]['finish_reason'] == 'stop'
        review = json.loads(reply['choices'][0]['message']['content'])
        assert review == artifact['review']
        if joint:
            from faultline.b3_support import gate_assessment, parse_assessment
            assert parse_assessment(reply['choices'][0]['message']['content'], preview['record_catalog']) == review
            actual, checks = gate_assessment(review, preview['record_catalog'], preview['summary_catalog'],
                                             original['diagnosis']['top_service'],
                                             original['packet']['incident']['incident_time_us'])
            assert actual == artifact['verdict'] and checks == artifact['semantic_gate_checks']
            roles.update([review['support_mode']])
            effective.update([artifact['support_mode']])
        else:
            assert {j['evidence_id'] for j in review['judgments']} == set(original_ids + extras)
            roles.update(j['role'] for j in review['judgments'])
            effective.update(artifact['effective_roles'].values())
            demotions += sum(j['role'] != artifact['effective_roles'][j['evidence_id']] for j in review['judgments'])
        for reported, provider in [('input_tokens', 'prompt_tokens'), ('output_tokens', 'completion_tokens')]:
            assert artifact['incremental_usage'][reported] == reply['usage'][provider]
        for field, value in artifact['incremental_usage'].items():
            assert abs(artifact['usage'][field] - original['usage'][field] - value) < 1e-8
    summary = read(directory / 'summary.json')
    assert requests == summary['judge_calls']
    assert summary['records'] == len(rows) and summary['pairs'] == len(config['b2_replay']['runs'])
    replayed_scores = None
    if summary['failures'] == 0:
        replayed_scores = score_results(rows, manifest, selection=summary['selection'],
                                        conditions=config['conditions'], seed=config['seed'],
                                        expected_config_sha256=plan['config_sha256'])
        assert replayed_scores == read(directory / 'scores.json')
    joint_policy = config['b3_verifier']['policy_version'] == 'b3-operational-support-v2'
    return {'kind': 'completed_context_run_audit', 'pairs': summary['pairs'], 'records': len(rows),
            'source_hashes_match': True, 'original_b2_preserved': True,
            'exact_prompts_checked': checked_prompts, 'actual_request_attempts': requests,
            'statuses': dict(statuses), 'verdicts': dict(verdicts),
            'reported_models': dict(models), 'raw_roles': {} if joint_policy else dict(roles),
            'effective_roles': {} if joint_policy else dict(effective),
            'raw_support_modes': dict(roles) if joint_policy else {},
            'role_demotions': demotions, 'strict_scores_reproduced': replayed_scores is not None,
            'all_conditions_scores': replayed_scores['by_condition']['all_conditions'] if replayed_scores else None,
            'note': 'Real saved replies audited. No new model requests; not human semantic adjudication.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--b2-run', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-commit', help='Audit frozen Git source when the checkout has since advanced')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a new audit output file.')
    result = audit(args.run, args.b2_run, read(args.manifest), args.source_commit)
    write_json(args.output, result)
    print(json.dumps({k: v for k, v in result.items() if k != 'all_conditions_scores'}, indent=2))


if __name__ == '__main__':
    main()
