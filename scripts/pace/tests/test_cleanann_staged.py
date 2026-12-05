from pathlib import Path
import copy
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cleanann_staged as staged
from cleanann_checkpoint_truth import atomic
from test_intake_followup import clean_fixture


def stage_fixture(tmp_path):
    job,package=clean_fixture(tmp_path)
    config,schedule=staged.paths(package)
    jobs=staged.read(job/'replay/results.json')
    run=tmp_path/'run';run.mkdir();(run/'jobs').mkdir();(run/'data').mkdir();(run/'truth').mkdir()
    for name in ('prepared.json','package-SHA256SUMS','addon-SHA256SUMS','tests.xml','checkpoint-tests.xml','hardware.txt'):
        (run/name).write_text('fixture')
    for source,target in [('data-provenance.json','data/complete.json'),('groundtruth-plan.json','truth/plan.json'),
                          ('groundtruth-complete.json','truth/complete.json'),('truth-audit.json','data/truth-audit.json')]:
        (run/target).write_bytes((job/source).read_bytes())
    for i,result in enumerate(jobs):
        folder=run/f'arms/{i}';folder.mkdir(parents=True)
        atomic(folder/'results.json',[result])
        summary=staged.audit_jobs([result],schedule,queries=10000,dtype='float32',metric='squared_l2',expected_jobs=1)
        atomic(folder/'complete.json',{'status':'passed','arm':i,'results_sha256':staged.sha256(folder/'results.json'),
            'input_root':'.','summary':summary,'binary_sha256':'a'*64,'input_sha256':{'fixture':'b'*64}})
    return run,package


def test_all_arms_collect_without_changing_measurements(tmp_path):
    run,package=stage_fixture(tmp_path)
    output=tmp_path/'collected'
    result=staged.collect(package,run,output)
    assert result['search_rows']==600
    combined=staged.read(output/'replay/results.json')
    for i,job in enumerate(combined):
        raw=staged.read(output/f'raw-arms/{i}/results.json')[0]
        assert job['results']==raw['results']
    assert (output/'SHA256SUMS').exists()


@pytest.mark.parametrize('fault',['missing','binary','inputs','arm','summary'])
def test_invalid_arms_cannot_be_collected(tmp_path,fault):
    run,package=stage_fixture(tmp_path)
    file=run/'arms/1/complete.json';record=staged.read(file)
    if fault=='missing':file.unlink()
    else:
        if fault=='binary':record['binary_sha256']='c'*64
        if fault=='inputs':record['input_sha256']['fixture']='c'*64
        if fault=='arm':record['arm']=2
        if fault=='summary':record['summary'][0]['first']=.1
        atomic(file,record)
    with pytest.raises((ValueError,FileNotFoundError)):staged.collect(package,run,tmp_path/'rejected')
    assert not (tmp_path/'rejected').exists()


def test_default_audit_still_requires_three_arms(tmp_path):
    run,package=stage_fixture(tmp_path);_,schedule=staged.paths(package)
    with pytest.raises(ValueError):
        staged.audit_jobs(staged.read(run/'arms/0/results.json'),schedule,queries=10000,dtype='float32',metric='squared_l2')
