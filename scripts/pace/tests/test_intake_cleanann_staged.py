import copy
from pathlib import Path
import shutil
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import intake_cleanann_staged as intake
from test_intake_followup import clean_fixture,manifest,dump
from cleanann_reproduction import COMMIT
from audit_cleanann_artifacts import audit_jobs
from cleanann_groundtruth import read_schedule


def fixture(tmp_path,monkeypatch):
    job,package=clean_fixture(tmp_path)
    addon=tmp_path/'addon';addon.mkdir()
    (addon/'cleanann_checkpoint_truth.py').write_text('# fixture only\n')
    contract_path=addon/'contracts/cleanann-staged-20261203.json';contract_path.parent.mkdir()
    test={'count':1,'identities':[['test_fixture','test_ok']]}
    manifest(package)
    contract={'original_package_manifest_sha256':intake.digest(package/'SHA256SUMS'),'original_tests':test,'checkpoint_tests':test,
              'code_sha256':{'cleanann_checkpoint_truth.py':intake.digest(addon/'cleanann_checkpoint_truth.py')}}
    dump(contract_path,contract);monkeypatch.setattr(intake,'CONTRACT',contract_path)
    manifest(addon)
    shutil.copyfile(package/'SHA256SUMS',job/'package-SHA256SUMS');shutil.copyfile(addon/'SHA256SUMS',job/'addon-SHA256SUMS')
    for name in ('tests.xml','checkpoint-tests.xml'):
        (job/name).write_text('<testsuite tests="1"><testcase classname="test_fixture" name="test_ok"/></testsuite>')
    (job/'status.txt').write_text('exit_code=0 phase=done\n')
    plan=intake.read(job/'groundtruth-plan.json')
    plan.update(workers=16,query_batch=1000,generator_sha256=intake.digest(addon/'cleanann_checkpoint_truth.py'),block_generator_sha256=intake.digest(package/'cleanann_groundtruth.py'))
    dump(job/'groundtruth-plan.json',plan)
    truth=intake.read(job/'groundtruth-complete.json');truth['files_sha256']['plan.json']=intake.digest(job/'groundtruth-plan.json');dump(job/'groundtruth-complete.json',truth)
    proof=intake.read(job/'truth-audit.json');proof['truth_receipt_sha256']=intake.digest(job/'groundtruth-complete.json');dump(job/'truth-audit.json',proof)
    provenance=intake.read(job/'replay/provenance.json');provenance['input_sha256']['truth-audit.json']=intake.digest(job/'truth-audit.json');dump(job/'replay/provenance.json',provenance)
    dump(job/'prepared.json',{'status':'complete','binary_sha256':provenance['binary_sha256'],'plan_sha256':intake.digest(job/'groundtruth-plan.json')})
    jobs=intake.read(job/'replay/results.json')
    for arm,raw in enumerate(jobs):
        folder=job/f'raw-arms/{arm}';folder.mkdir(parents=True);dump(folder/'results.json',[raw])
        summary=audit_jobs([raw],plan['schedule'],queries=10000,dtype='float32',metric='squared_l2',expected_jobs=1)
        dump(folder/'complete.json',{'status':'passed','arm':arm,'results_sha256':intake.digest(folder/'results.json'),'input_root':'.',
                                    'binary_sha256':provenance['binary_sha256'],'input_sha256':provenance['input_sha256'],'summary':summary})
    manifest(job)
    return job,package,addon


def test_staged_intake_preserves_explicit_protocol(tmp_path,monkeypatch):
    job,package,addon=fixture(tmp_path,monkeypatch)
    report=intake.intake(job,package,addon,tmp_path/'report.json')
    assert report['protocol_revision']=='cleanann-staged-20261203'
    assert report['result']['search_rows']==600
    assert report['result']['recall_independently_recomputed'] is False


@pytest.mark.parametrize('fault',['workers','block_source','prepared','raw','test_skip'])
def test_staged_contract_rejects_changed_evidence(tmp_path,monkeypatch,fault):
    job,package,addon=fixture(tmp_path,monkeypatch)
    if fault in ('workers','block_source'):
        p=job/'groundtruth-plan.json';v=intake.read(p);v['workers' if fault=='workers' else 'block_generator_sha256']=64 if fault=='workers' else 'a'*64;dump(p,v)
    elif fault=='prepared':
        p=job/'prepared.json';v=intake.read(p);v['binary_sha256']='a'*64;dump(p,v)
    elif fault=='raw':
        p=job/'raw-arms/0/results.json';v=intake.read(p);v[0]['results'].pop();dump(p,v)
    else:(job/'checkpoint-tests.xml').write_text('<testsuite tests="1"><testcase classname="test_fixture" name="test_ok"><skipped/></testcase></testsuite>')
    manifest(job)
    with pytest.raises(ValueError):intake.intake(job,package,addon,tmp_path/'rejected.json')
    assert not (tmp_path/'rejected.json').exists()
