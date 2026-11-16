import json
from pathlib import Path
import pandas as pd
import pytest
from faultline.perturb import perturb
from faultline.experiment import build_manifest, run_plan
from faultline.prepare import validate_config


def test_missing_exact_reproducible_and_isolated(case):
    first, audit = perturb(case, 'missing_logs', missing_fraction=.5)
    second, again = perturb(case, 'missing_logs', missing_fraction=.5)
    pd.testing.assert_frame_equal(first.logs, second.logs)
    assert audit == again and audit['removed_rows'] == 2
    assert first.logs.loc[first.logs.timestamp_us < case.incident_time_us, '_row'].tolist() == [0,1]
    pd.testing.assert_frame_equal(first.metrics, case.metrics)
    pd.testing.assert_frame_equal(first.traces, case.traces)
    assert len(case.logs) == 6  # no mutation


def test_stale_freezes_only_target_post_fault_and_preserves_nulls(case):
    result, audit = perturb(case, 'stale_metrics', target_service='checkoutservice')
    assert result.metrics.checkoutservice_cpu.tolist() == [1,2,2,2]
    pd.testing.assert_series_equal(result.metrics.frontend_cpu, case.metrics.frontend_cpu)
    pd.testing.assert_series_equal(result.metrics.timestamp_us, case.metrics.timestamp_us)
    pd.testing.assert_series_equal(result.metrics.checkoutservice_mem, case.metrics.checkoutservice_mem)
    pd.testing.assert_frame_equal(result.logs, case.logs)
    assert audit['skipped_no_pre_fault_value'] == ['checkoutservice_mem']
    assert audit['changed_cells'] == 2
    assert case.metrics.checkoutservice_cpu.tolist() == [1,2,20,30]


@pytest.mark.parametrize('fraction', [-1, 1.1, float('nan')])
def test_invalid_fraction(case, fraction):
    with pytest.raises(ValueError):
        perturb(case, 'missing_logs', missing_fraction=fraction)


def test_grouped_split_is_balanced_reproducible_and_paired():
    services = ['checkoutservice','currencyservice','emailservice','productcatalogservice','recommendationservice']
    faults = ['cpu','delay','disk','loss','mem','socket']
    index = pd.DataFrame([{'dataset':'RE2-OB','case':f're2ob_{s}_{f}_{r}',
                           'root_cause_service':s,'fault':f,'repetition':r}
                          for s in services for f in faults for r in (1,2,3)])
    result = build_manifest(index, 'revision')
    assert result == build_manifest(index.sample(frac=1, random_state=2), 'revision')
    rows = pd.DataFrame(result['cases'])
    assert rows.groupby('group_id').split.nunique().max() == 1
    assert rows.groupby('split').size().to_dict() == {'development':30,'held_out':60}
    assert rows[rows.split == 'development'].fault.nunique() == 6
    assert rows[rows.pilot].shape[0] == 10
    assert set(rows[rows.source_case.str.startswith('re2ob_checkoutservice_cpu')].split) == {'development'}
    config = json.loads(Path('configs/pilot.json').read_text())
    plan = run_plan(result, config)
    assert len(plan['runs']) == 90 and len({r['run_id'] for r in plan['runs']}) == 90
    assert pd.DataFrame(plan['runs']).groupby(['incident_id','condition']).system.nunique().eq(3).all()


def test_unsupported_config_is_rejected():
    c = json.loads(Path('configs/pilot.json').read_text())
    c['stale_metrics']['value'] = 'median'
    with pytest.raises(ValueError):
        validate_config(c)


def test_frozen_manifest_tampering_rejected():
    from faultline.experiment import select_cases
    manifest = json.loads(Path('manifests/cases.json').read_text())
    manifest['cases'][0]['split'] = 'held_out'
    with pytest.raises(ValueError, match='hash'):
        select_cases(manifest, 'pilot')


def test_missing_view_roundtrip_keeps_stable_row_identity(case, tmp_path):
    altered, _ = perturb(case, 'missing_logs', missing_fraction=.5)
    path = tmp_path/'logs.parquet'
    altered.logs.to_parquet(path, index=False)
    pd.testing.assert_frame_equal(altered.logs, pd.read_parquet(path))
    assert set(altered.logs._row).issubset(set(case.logs._row))
