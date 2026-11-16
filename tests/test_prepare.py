import json
from pathlib import Path
import pytest
from faultline.common import digest, incident_id, sha256_file
from faultline.prepare import prepare


def test_prepare_resume_checks_integrity_and_configuration(raw_case, tmp_path):
    root, name = raw_case
    manifest = {'source_revision':'fixture','cases':[{'incident_id':incident_id(name),
        'source_case':name,'root_cause_service':'checkoutservice','fault':'cpu','repetition':1,
        'group_id':'checkoutservice|cpu','split':'development','pilot':True}]}
    manifest['manifest_sha256']=digest(json.dumps(manifest,sort_keys=True))
    lock={'revision':'fixture','files':[{'path':str(p.relative_to(root)), 'size':p.stat().st_size,
                                       'sha256':sha256_file(p)} for p in (root/name).iterdir()]}
    config=json.loads(Path('configs/pilot.json').read_text())
    out=tmp_path/'prepared'
    first=prepare(root,out,manifest,lock,config)
    assert first == prepare(root,out,manifest,lock,config)
    config['missing_logs']['fraction']=.5
    with pytest.raises(ValueError,match='different settings'):
        prepare(root,out,manifest,lock,config)
    config['missing_logs']['fraction']=.25
    path=out/'evidence'/incident_id(name)/'clean'/'incident.json'
    path.write_text('{}')
    with pytest.raises(ValueError,match='evidence changed'):
        prepare(root,out,manifest,lock,config)
