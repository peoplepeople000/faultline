"""Prepare data views with a separate private audit trail and integrity receipts."""
import json
import shutil
import tempfile
from pathlib import Path
from .common import digest, sha256_file, write_json
from .data import load_raw, validate_case
from .download import verify
from .experiment import select_cases
from .perturb import perturb


def validate_config(config):
    if config['conditions'] != ['clean', 'missing_logs', 'stale_metrics']:
        raise ValueError('This version requires the three core conditions in canonical order')
    if config['missing_logs']['scope'] != 'all_services_post_fault':
        raise ValueError('Unsupported missing-log scope')
    expected = {'target_policy': 'offline_root_cause_service', 'scope': 'all_target_metrics_post_fault',
                'value': 'last_finite_pre_fault', 'preserve_nulls': True}
    if config['stale_metrics'] != expected:
        raise ValueError('Unsupported stale-metric configuration')
    fraction = config['missing_logs']['fraction']
    if not isinstance(fraction, (int, float)) or not 0 <= fraction <= 1:
        raise ValueError('Invalid missing-log fraction')
    if type(config['seed']) is not int:
        raise ValueError('seed must be an integer')


def prepare(raw, output, manifest, source_lock, config, selection='pilot'):
    validate_config(config)
    if manifest['source_revision'] != source_lock['revision']:
        raise ValueError('Source revision mismatch')
    config_hash = digest(json.dumps(config, sort_keys=True))
    reports = []
    for row in select_cases(manifest, selection):
        entries = [e for e in source_lock['files'] if e['path'].startswith(row['source_case'] + '/')]
        if len(entries) != 4 or not all(verify(raw/e['path'], e) for e in entries):
            raise ValueError(f"Missing or invalid source files for {row['incident_id']}; rerun download")
        target = output/'evidence'/row['incident_id']
        receipt_path = output/'private'/f"{row['incident_id']}.json"
        if target.exists():
            if not receipt_path.exists():
                raise ValueError('Incomplete preparation; remove the incomplete incident directory and rerun')
            receipt = json.loads(receipt_path.read_text())
            if receipt['config_sha256'] != config_hash or receipt['manifest_sha256'] != manifest['manifest_sha256']:
                raise ValueError('Existing preparation has different settings; use a new output directory')
            for name, sha in receipt['output_sha256'].items():
                if not (target/name).exists() or sha256_file(target/name) != sha:
                    raise ValueError('Prepared evidence changed; use a new output directory')
            reports.append(receipt)
            continue
        case = load_raw(raw, row['source_case'])
        if case.incident_id != row['incident_id']:
            raise ValueError('Incident ID mismatch')
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix='.preparing-', dir=target.parent))
        try:
            case.save(temporary/'clean')
            audits = []
            for condition in config['conditions']:
                variant, audit = perturb(case, condition, seed=config['seed'],
                                         missing_fraction=config['missing_logs']['fraction'],
                                         target_service=row['root_cause_service'])
                audits.append(audit)
                if condition != 'clean':
                    sub = temporary/condition
                    sub.mkdir()
                    source = 'logs' if condition == 'missing_logs' else 'metrics'
                    variant.frames()[source].to_parquet(sub/f'{source}.parquet', index=False)
            receipt = {'incident_id': row['incident_id'], 'config_sha256': config_hash,
                       'manifest_sha256': manifest['manifest_sha256'], 'source_revision': source_lock['revision'],
                       'validation': validate_case(case), 'perturbations': audits,
                       'output_sha256': {str(p.relative_to(temporary)): sha256_file(p)
                                         for p in sorted(temporary.rglob('*')) if p.is_file()}}
            temporary.rename(target)
            write_json(receipt_path, receipt)
            reports.append(receipt)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        print(f"Prepared {row['incident_id']}", flush=True)
    write_json(output/'private'/'preparation_summary.json', {
        'selection': selection, 'incidents': len(reports), 'config_sha256': config_hash,
        'manifest_sha256': manifest['manifest_sha256'],
        'no_effect_variants': [{'incident_id': r['incident_id'], 'condition': a['condition']}
                               for r in reports for a in r['perturbations']
                               if a['condition'] != 'clean' and not a['changed']]})
    return reports
