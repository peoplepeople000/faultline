"""Full real-data invariants, including replay and stored-view equivalence.

This is data-pipeline validation, not an LLM evaluation. It does not inspect any
model answer or tune on held-out outcomes.
"""
import argparse
import json
from pathlib import Path
import pandas as pd
from faultline.common import write_json, sha256_file, digest
from faultline.data import load_raw, NormalizedCase
from faultline.download import verify
from faultline.experiment import select_cases
from faultline.perturb import perturb
from faultline.telemetry import TelemetryView

p=argparse.ArgumentParser()
p.add_argument('--selection', choices=['pilot','development','held_out','all'], default='all')
p.add_argument('--raw', type=Path, default=Path('data/raw'))
p.add_argument('--prepared', type=Path, default=Path('data/prepared'))
p.add_argument('--output', type=Path, default=Path('outputs/handoff_validation.json'))
a=p.parse_args()
manifest=json.loads(Path('manifests/cases.json').read_text())
lock=json.loads(Path('manifests/source_lock.json').read_text())
config=json.loads(Path('configs/pilot.json').read_text())
index_entry=next(e for e in lock['files'] if e['path']=='cases.parquet')
assert verify(a.raw/'cases.parquet',index_entry), 'Index checksum mismatch'
index=pd.read_parquet(a.raw/'cases.parquet').set_index('case')
passed=[]
for row in select_cases(manifest,a.selection):
    name=row['source_case']
    for entry in lock['files']:
        if entry['path'].startswith(name+'/'):
            assert verify(a.raw/entry['path'],entry), entry['path']
    raw=load_raw(a.raw,name)
    expected=index.loc[name]
    assert raw.incident_time_us == int(expected.inject_time)*1000000
    assert len(raw.metrics)==int(expected.n_timesteps)
    assert len(raw.logs)==int(expected.n_logs)
    assert len(raw.traces)==int(expected.n_traces)
    assert len(raw.metrics.columns)-2==int(expected.n_metrics)
    directory=a.prepared/'evidence'/row['incident_id']
    stored=NormalizedCase.open(directory/'clean')
    for source in ('metrics','logs','traces'):
        pd.testing.assert_frame_equal(raw.frames()[source],stored.frames()[source])
    receipt=json.loads((a.prepared/'private'/f"{row['incident_id']}.json").read_text())
    assert receipt['manifest_sha256']==manifest['manifest_sha256']
    assert receipt['config_sha256']==digest(json.dumps(config,sort_keys=True))
    for file,sha in receipt['output_sha256'].items():
        assert sha256_file(directory/file)==sha
    for condition in ('missing_logs','stale_metrics'):
        one,audit=perturb(raw,condition,seed=config['seed'],missing_fraction=config['missing_logs']['fraction'],target_service=row['root_cause_service'])
        two,audit2=perturb(raw,condition,seed=config['seed'],missing_fraction=config['missing_logs']['fraction'],target_service=row['root_cause_service'])
        assert audit==audit2 and audit['changed']
        assert audit==next(x for x in receipt['perturbations'] if x['condition']==condition)
        source='logs' if condition=='missing_logs' else 'metrics'
        pd.testing.assert_frame_equal(one.frames()[source],two.frames()[source])
        pd.testing.assert_frame_equal(one.frames()[source],pd.read_parquet(directory/condition/f'{source}.parquet'))
        for unchanged in set(('metrics','logs','traces'))-{source}:
            pd.testing.assert_frame_equal(one.frames()[unchanged],raw.frames()[unchanged])
        view=TelemetryView(one)
        record=view.query(source,start_us=raw.incident_time_us,limit=1)['records'][0]
        assert view.lookup_evidence(record['evidence_id'])==record
        text=json.dumps([view.describe(),record],allow_nan=False)
        assert all(key not in text for key in ('source_case','root_cause_service','condition','target_policy','re2ob_'))
        del view,one,two
    passed.append(row['incident_id'])
    print(f'Passed {len(passed)} real-case replay checks',flush=True)
    del raw,stored
write_json(a.output, {'validation_kind':'data_pipeline_only_no_LLM_results',
    'source_revision':lock['revision'],'manifest_sha256':manifest['manifest_sha256'],
    'config_sha256':digest(json.dumps(config,sort_keys=True)), 'selection':a.selection,
    'passed_incidents':len(passed),'passed_conditions':3*len(passed),
    'checks':['source_checksums','index_row_counts','injection_timestamps','normalization_roundtrip',
              'prepared_file_checksums','deterministic_perturbation_replay','non_target_data_unchanged',
              'all_corruptions_have_effect','current_view_evidence_lookup','model_metadata_allowlist'],
    'incident_ids':passed})
