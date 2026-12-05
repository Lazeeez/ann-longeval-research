"""Exercise submission/dependency wiring with a fake scheduler; no real jobs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

pytestmark=pytest.mark.skipif(os.name=='nt',reason='POSIX scheduler wrapper is tested on Linux')


@pytest.mark.parametrize('fail_at',[None,'preflight','third_submit'])
def test_budget_checks_and_dependency_chain(tmp_path,fail_at):
    scripts=Path(__file__).resolve().parents[1]
    addon=tmp_path/'cleanann-staged-20261203';addon.mkdir()
    frozen=tmp_path/'cleanann-execution-20261202';frozen.mkdir()
    for target in (addon,frozen):
        (target/'fixture').write_text('fixture')
        import hashlib
        (target/'SHA256SUMS').write_text(hashlib.sha256(b'fixture').hexdigest()+'  fixture\n')
    shutil.copyfile(scripts/'submit-cleanann-staged.sh',addon/'submit-cleanann-staged.sh')
    fake=tmp_path/'bin';fake.mkdir()
    script=f'''#!{sys.executable}
import json,os,pathlib,sys
log=pathlib.Path(os.environ['CALL_LOG'])
rows=json.loads(log.read_text()) if log.exists() else []
args=sys.argv[1:];rows.append(args);log.write_text(json.dumps(rows))
if '--test-only' in args:
    sys.exit(1 if os.environ.get('FAIL_AT')=='preflight' else 0)
n=sum('--test-only' not in x for x in rows)
if n==3 and os.environ.get('FAIL_AT')=='third_submit':sys.exit(1)
print(str(9000+n)+';fixture-cluster')
'''
    (fake/'sbatch').write_text(script);(fake/'sbatch').chmod(0o755)
    (fake/'squeue').write_text('#!/bin/sh\nexit 0\n');(fake/'squeue').chmod(0o755)
    env={**os.environ,'PATH':str(fake)+os.pathsep+os.environ['PATH'],'CALL_LOG':str(tmp_path/'calls.json'),'FAIL_AT':fail_at or ''}
    result=subprocess.run(['bash',str(addon/'submit-cleanann-staged.sh')],cwd=tmp_path,env=env,capture_output=True,text=True)
    calls=json.loads((tmp_path/'calls.json').read_text())
    submits=[c for c in calls if '--test-only' not in c]
    if fail_at:
        assert result.returncode!=0
        assert len(submits)==(0 if fail_at=='preflight' else 3)
        assert 'All replacement jobs accepted' not in result.stdout
        return
    assert result.returncode==0,result.stderr
    assert len(calls)==10 and len(submits)==5
    assert '--dependency=afterok:9001' in submits[1]
    assert '--dependency=afterok:9002' in submits[2]
    assert '--dependency=afterok:9003' in submits[3]
    assert '--dependency=afterok:9004' in submits[4]
    assert '--array=0-9%1' in submits[1] and '--array=0-2%1' in submits[3]
    assert '--cpus-per-task=64' in submits[3] and '--time=07:50:00' in submits[3]
    assert all('--exclusive' not in c for c in calls)
    assert 'NOT cancelled' in result.stdout
