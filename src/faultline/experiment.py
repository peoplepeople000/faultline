"""Fixed grouped split and paired run plan, separate from model-visible evidence."""
import json
from pathlib import Path
import pandas as pd
from .common import digest, incident_id, write_json
from .perturb import CONDITIONS


def build_manifest(index: pd.DataFrame, revision: str, seed=20261115):
    rows = index.loc[index.dataset == 'RE2-OB'].copy()
    if len(rows) != 90 or rows.case.duplicated().any():
        raise ValueError('Expected 90 unique RE2-OB cases')
    groups = sorted(set(zip(rows.root_cause_service, rows.fault)))
    if len(groups) != 30 or set(rows.groupby(['root_cause_service','fault']).size()) != {3}:
        raise ValueError('Unexpected service-fault repetition grid')
    services = sorted(rows.root_cause_service.unique())
    # Reserve two service-fault groups per service for development; require fault coverage.
    # Also reserve the previously inspected checkout/cpu group for development.
    selected = None
    for attempt in range(10000):
        candidate = set()
        for service in services:
            options = [g for g in groups if g[0] == service]
            options.sort(key=lambda g: digest(f'{seed}:{attempt}:{g[0]}:{g[1]}'))
            candidate.update(options[:2])
        if len({g[1] for g in candidate}) == 6 and ('checkoutservice','cpu') in candidate:
            selected = candidate
            break
    if selected is None:
        raise ValueError('Cannot satisfy split constraints')
    records = []
    for row in rows.sort_values('case').to_dict('records'):
        group = (row['root_cause_service'], row['fault'])
        records.append({'incident_id': incident_id(row['case']), 'source_case': row['case'],
                        'root_cause_service': row['root_cause_service'], 'fault': row['fault'],
                        'repetition': int(row['repetition']), 'group_id': '|'.join(group),
                        'split': 'development' if group in selected else 'held_out',
                        'pilot': group in selected and row['repetition'] == 1})
    manifest = {'schema_version': 1, 'source_revision': revision, 'seed': seed,
                'status': 'fixed_before_agent_experiments', 'cases': records}
    manifest['manifest_sha256'] = digest(json.dumps(manifest, sort_keys=True))
    return manifest


def validate_manifest(manifest):
    payload = {k: v for k, v in manifest.items() if k != 'manifest_sha256'}
    if digest(json.dumps(payload, sort_keys=True)) != manifest['manifest_sha256']:
        raise ValueError('Case manifest content does not match its frozen hash')
    rows = manifest['cases']
    if len({r['incident_id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate incident IDs')
    groups = {}
    for row in rows:
        if row['split'] not in ('development', 'held_out'):
            raise ValueError('Unknown case split')
        if row['pilot'] and row['split'] != 'development':
            raise ValueError('Pilot must be development-only')
        previous = groups.setdefault(row['group_id'], row['split'])
        if previous != row['split']:
            raise ValueError('Repeated service-fault group crosses splits')


def select_cases(manifest, selection):
    validate_manifest(manifest)
    if selection not in ('pilot', 'development', 'held_out', 'all'):
        raise ValueError('Unknown selection')
    return [r for r in manifest['cases'] if selection == 'all' or
            (r['pilot'] if selection == 'pilot' else r['split'] == selection)]


def run_plan(manifest, config, selection='pilot'):
    runs = []
    for row in select_cases(manifest, selection):
        for condition in config['conditions']:
            if condition not in CONDITIONS:
                raise ValueError('Unknown condition')
            for variant in config['systems']:
                runs.append({'run_id': 'r_' + digest(f"{row['incident_id']}:{condition}:{variant}:{config['seed']}")[:20],
                             'incident_id': row['incident_id'], 'split': row['split'],
                             'condition': condition, 'system': variant, 'seed': config['seed']})
    return {'manifest_sha256': manifest['manifest_sha256'],
            'config_sha256': digest(json.dumps(config, sort_keys=True)),
            'selection': selection, 'runs': runs}
