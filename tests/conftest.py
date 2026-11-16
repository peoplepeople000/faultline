from pathlib import Path
import pandas as pd
import pytest
from faultline.data import load_raw


@pytest.fixture
def raw_case(tmp_path):
    name = 're2ob_checkoutservice_cpu_1'
    p = tmp_path / name
    p.mkdir()
    t = 1700000000
    pd.DataFrame({'time': [t, t+1, t+2, t+3],
                  'checkoutservice_cpu': [1., 2., 20., 30.],
                  'frontend_cpu': [3., 4., 5., 6.],
                  'checkoutservice_mem': [None, None, 8., 9.]}).to_parquet(p/'metrics.parquet')
    pd.DataFrame({'timestamp': [t, t+1, t+2, t+2, t+3, t+3],
                  'container_name': ['frontendservice'] * 6,
                  'message': ['ok', 'ok', 'timeout', 'error', 'timeout', 'retry']}).to_parquet(p/'logs.parquet')
    pd.DataFrame({'startTime': [t*1000000+123, (t+2)*1000000+456],
                  'startTimeMillis': [t*1000, (t+2)*1000],
                  'serviceName': ['frontendservice', 'checkoutservice'],
                  'traceID': ['0001', '0001'], 'spanID': ['0002','0003'],
                  'parentSpanID': ['', '0002'], 'duration': [100, 200],
                  'statusCode': [0, 2], 'operationName': ['call','checkout'],
                  'methodName': ['call','checkout']}).to_parquet(p/'traces.parquet')
    (p/'inject_time.txt').write_text(str(t+2))
    return tmp_path, name


@pytest.fixture
def case(raw_case):
    return load_raw(*raw_case)
