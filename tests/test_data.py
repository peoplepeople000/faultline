import pandas as pd
import pytest
from faultline.data import load_raw, NormalizedCase
from faultline.download import verify
from faultline.contracts import Diagnosis


def test_units_aliases_nulls_and_ids(case, tmp_path):
    assert case.traces.iloc[0].timestamp_us == 1700000000000123
    assert case.logs.service.unique().tolist() == ['frontend']
    assert case.traces.iloc[0].traceID == '0001'
    assert case.metrics.checkoutservice_mem.isna().sum() == 2
    assert 'root_cause' not in str(case.descriptor())
    case.save(tmp_path/'normalized')
    reopened = NormalizedCase.open(tmp_path/'normalized')
    for name, frame in case.frames().items():
        pd.testing.assert_frame_equal(frame, reopened.frames()[name])


def test_reject_mixed_units(raw_case):
    root, name = raw_case
    path = root/name/'logs.parquet'
    df = pd.read_parquet(path)
    df.loc[0, 'timestamp'] *= 1000
    df.to_parquet(path)
    with pytest.raises(ValueError, match='unit'):
        load_raw(root, name)


def test_reject_trace_disagreement(raw_case):
    root, name = raw_case
    path = root/name/'traces.parquet'
    df = pd.read_parquet(path)
    df.loc[0, 'startTimeMillis'] += 1
    df.to_parquet(path)
    with pytest.raises(ValueError, match='disagree'):
        load_raw(root, name)


def test_checksum_detects_tampering(tmp_path):
    import hashlib
    p = tmp_path/'file'
    p.write_bytes(b'abc')
    entry = {'size': 3, 'sha256': hashlib.sha256(b'abc').hexdigest()}
    assert verify(p, entry)
    p.write_bytes(b'abd')
    assert not verify(p, entry)


def test_diagnosis_requires_candidate_on_abstention():
    with pytest.raises(ValueError):
        Diagnosis('', True)
    with pytest.raises(ValueError):
        Diagnosis('frontend', 'false')
    assert Diagnosis('frontend', True).to_dict()['abstain'] is True
