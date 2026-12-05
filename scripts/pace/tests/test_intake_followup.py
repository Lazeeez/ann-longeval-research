"""Synthetic evidence and genuine small native runs; never PACE efficacy results."""
import copy
import json
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import intake_followup as intake
import stream_budget
import realstream_cost
from audit_stream_budget import audit
from cleanann_groundtruth import read_schedule
from audit_cleanann_artifacts import audit_jobs
sys.path.pop(0)


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def manifest(path):
    files = sorted(p for p in path.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (path / "SHA256SUMS").write_text("".join(f"{intake.digest(p)}  {p.relative_to(path).as_posix()}\n" for p in files), encoding="utf-8")


def test_identities_ignore_only_checkout_prefix(tmp_path):
    xml = tmp_path / "tests.xml"
    xml.write_text('<testsuites><testsuite tests="1"><testcase classname="remote.checkout.tests.test_x.Case" name="test_ok"/></testsuite></testsuites>')
    expected = {"count": 1, "identities": [["local.tests.test_x.Case", "test_ok"]]}
    assert intake.validate_tests(xml, expected)["tests"] == 1
    xml.write_text(xml.read_text().replace('name="test_ok"', 'name="test_other"'))
    with pytest.raises(ValueError, match="unexpected"):
        intake.validate_tests(xml, expected)


@pytest.mark.parametrize("problem", ["skipped", "failure", "error", "duplicate", "false_count"])
def test_bad_xml_cannot_pass(tmp_path, problem):
    xml = tmp_path / "tests.xml"
    case = '<testcase classname="test_x" name="test_ok">'+(f'<{problem}/>' if problem in ('skipped','failure','error') else '')+'</testcase>'
    xml.write_text(f'<testsuite tests="{2 if problem=="false_count" else 1}">'+case*(2 if problem=="duplicate" else 1)+'</testsuite>')
    with pytest.raises(ValueError):
        intake.validate_tests(xml, {"count":1, "identities":[["test_x", "test_ok"]]})


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    root = tmp_path_factory.mktemp("native-followup")
    sample, package, job = root / "sample", root / "package", root / "job"
    sample.mkdir(); package.mkdir(); job.mkdir()
    rng = np.random.default_rng(182)
    np.save(sample / "vectors.npy", rng.normal(size=(120,8)).astype(np.float32))
    np.save(sample / "queries.npy", rng.normal(size=(8,8)).astype(np.float32))
    np.save(sample / "cohort.npy", [1]*60+[2]*30+[3]*30)
    np.save(sample / "lexical-rank.npy", np.arange(120))
    dump(sample / "sample.json", {"count":120,"queries":8,"cohort_sizes":{"1":60,"2":30,"3":30}})
    realstream_cost.prepare(sample, root / "inputs")
    shutil.copyfile(root / "inputs/complete.json", job / "input-provenance.json")
    shutil.copyfile(sample / "sample.json", job / "sample.json")
    for name in ["stream_budget.py","stream_churn.py","stream_controls.py"]:
        target=package / "scripts/pace" / name; target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(HERE / name,target)
    stream_budget.run(root / "inputs/data.npz", job / "budget", metric="ip", fraction=.1, seeds=[17],
                      orders=["chronological"], arms=["base","exact-buffer"], efs=[4,16], k=4,
                      repetitions=2, batch_ends=[60,90,120])
    dump(job / "budget/audit.json",audit(root / "inputs/data.npz",job / "budget"))
    dump(job / "preparation.json",{"status":"completed"})
    dump(job / "vector-audit.json",{"fixed_vector_gate_passed":True})
    (job / "task.txt").write_text('seed=17 deletion_fraction=0.1\n')
    plan=intake.read(job / "budget/plan.json")
    settings={k:plan[k] for k in ['count','dimensions','queries','k','metric','orders','efs','repetitions','warmup_passes','workload_seed','targets','arms','version']}
    return root,settings,{"task":1,"seed":17,"fraction":.1}


def test_cost_intake_recomputes_timings_and_optional_exact_targets(measured):
    root,settings,task=measured
    result=intake.validate_cost(root/'job',root/'package',settings,task,data=root/'inputs/data.npz')
    assert result['recall_independently_recomputed'] is True
    assert len(result['curves'])==12 and len(result['calibration_selected'])==18


@pytest.mark.parametrize('fault', ['seed','boundaries','query_split','source','curve_missing','curve_duplicate',
                                  'cost','timing','selection','label','incomplete','preparation'])
def test_semantic_cost_corruption_rejected_even_with_fresh_hashes(measured,tmp_path,fault):
    root,settings,task=measured
    job=tmp_path/'job';shutil.copytree(root/'job',job)
    if fault in ('seed','boundaries','query_split','source'):
        p=job/'budget/plan.json'; v=intake.read(p)
        if fault=='seed':v['seeds']=[29]
        if fault=='boundaries':v['batch_ends']=[61,90,120]
        if fault=='query_split':v['evaluation_query_ids']=[0,1,2,3]
        if fault=='source':v['sources']['stream_budget.py']='0'*64
        dump(p,v)
    elif fault=='incomplete':
        p=job/'budget/complete.json';v=intake.read(p);v['cases']=1;dump(p,v)
    elif fault=='preparation':dump(job/'preparation.json',{'status':'failed'})
    elif fault=='label':
        case=job/'budget/17-chronological-base'; p=case/'step1-ef4.npz'
        with np.load(p) as source:arrays={k:source[k] for k in source.files}
        arrays['labels'][0,0]=9999;np.savez_compressed(p,**arrays)
        rows=intake.read(case/'rows.json');rows[0]['evidence_sha256']=intake.digest(p);dump(case/'rows.json',rows)
        receipt=intake.read(case/'complete.json');receipt['rows_sha256']=intake.digest(case/'rows.json');dump(case/'complete.json',receipt)
    else:
        p=job/'budget/audit.json';v=intake.read(p)
        if fault=='curve_missing':v['curves'].pop()
        if fault=='curve_duplicate':v['curves'][-1]=copy.deepcopy(v['curves'][0])
        if fault=='cost':v['curves'][0]['costs']['update_seconds']=0
        if fault=='timing':v['curves'][0]['evaluation_median_ms']+=1
        if fault=='selection':v['calibration_selected'].pop()
        dump(p,v)
    manifest(job)
    with pytest.raises(ValueError):intake.validate_cost(job,root/'package',settings,task)


def test_transport_and_top_level_contract(measured,tmp_path,monkeypatch):
    root,settings,task=measured
    package=tmp_path/'package';shutil.copytree(root/'package',package)
    job=tmp_path/'job';shutil.copytree(root/'job',job)
    dump(package/'protocol.json',{'kind':'SYNTHETIC TEST ONLY'})
    shutil.copyfile(package/'protocol.json',job/'protocol.json')
    manifest(package)
    shutil.copyfile(package/'SHA256SUMS',job/'package-SHA256SUMS')
    (job/'status.txt').write_text('exit_code=0 phase=done\n')
    (job/'tests.xml').write_text('<testsuite tests="1"><testcase classname="test_x" name="test_ok"/></testsuite>')
    manifest(job)
    contract=tmp_path/'contract.json'
    dump(contract,{'realstream_cost':{'package_manifest_sha256':intake.digest(package/'SHA256SUMS'),
        'required':['status.txt','tests.xml'], 'tests':{'count':1,'identities':[['test_x','test_ok']]},
        'settings':settings,'tasks':[task,task]}})
    monkeypatch.setattr(intake,'CONTRACT',contract)
    out=tmp_path/'intake.json'
    assert intake.intake('realstream_cost',job,package,out,task=1)['status']=='passed_structural_validation'
    (job/'status.txt').write_text('exit_code=1 phase=measure\n')
    with pytest.raises(ValueError,match='checksum'):intake.intake('realstream_cost',job,package,tmp_path/'bad.json',task=1)
    manifest(job)
    with pytest.raises(ValueError,match='complete'):intake.intake('realstream_cost',job,package,tmp_path/'bad.json',task=1)
    assert not (tmp_path/'bad.json').exists()


def clean_fixture(root):
    package,job=root/'package',root/'job';package.mkdir();job.mkdir()
    for name in ['msturing-replay.json','msturing-10M_slidingwindow_runbook.yaml']:
        shutil.copyfile(Path(__file__).parent/'data/followup'/name,package/name)
    (package/'cleanann_groundtruth.py').write_text('# synthetic source identity fixture\n')
    dump(package/'manifest.json',{'commit':'pinned-fixture'})
    schedule=read_schedule(package/'msturing-10M_slidingwindow_runbook.yaml','msturing-10M',10_000_000,50)
    config=intake.read(package/'msturing-replay.json')
    files={}
    for name,n,source,remote in [('base.fbin',10000000,1000000000,'base1b.fbin'),('queries.fbin',10000,10000,'testQuery10K.fbin')]:
        files[name]={'rows':n,'source_rows':source,'dimensions':100,'bytes':8+n*400,'source_bytes':8+source*400,
                     'payload_source_range':[8,7+n*400],'url':'https://comp21storage.z5.web.core.windows.net/comp21/MSFT-TURING-ANNS/'+remote,'sha256':'1'*64}
    dump(job/'data-provenance.json',{'status':'complete','files':files})
    truth_files={f"gt/step{c['step']}.gt50":'2'*64 for c in schedule['checkpoints']}
    dump(job/'groundtruth-complete.json',{'status':'complete','checkpoints':100,'files_sha256':truth_files})
    plan={'schedule':schedule,'n':10000000,'dimensions':100,'queries':10000,'k':50,'workers':64,
          'generator_sha256':intake.digest(package/'cleanann_groundtruth.py'),'inputs':{'base':{'sha256':'1'*64},'queries':{'sha256':'1'*64},
          'runbook':{'sha256':intake.digest(package/'msturing-10M_slidingwindow_runbook.yaml')}}}
    dump(job/'groundtruth-plan.json',plan)
    dump(job/'truth-audit.json',{'status':'passed','data_receipt_sha256':intake.digest(job/'data-provenance.json'),
         'truth_receipt_sha256':intake.digest(job/'groundtruth-complete.json'),
         'query_ids':np.random.default_rng(20261202).choice(10000,8,replace=False).tolist(),
         'steps':[schedule['checkpoints'][i]['step'] for i in (0,50,99)],'query_checkpoints':24,
         'replay_inputs_sha256':{**truth_files,'base.fbin':'1'*64,'queries.fbin':'1'*64}})
    hashes={n:intake.digest(package/n) for n in ['msturing-replay.json','msturing-10M_slidingwindow_runbook.yaml']}
    hashes.update({'base.fbin':'1'*64,'queries.fbin':'1'*64,'truth-audit.json':intake.digest(job/'truth-audit.json')})
    dump(job/'replay/provenance.json',{'commit':'pinned-fixture','binary_sha256':'3'*64,'input_sha256':hashes})
    (job/'binary.sha256').write_text('3'*64+'  /node/binary\n')
    jobs=[]
    for declared in config['jobs']:
        results=[]
        for stage in schedule['stages']:
            kind=stage['operation'].title()
            payload=[{'search_l':width,'search_n':50,'num_tasks':64,'qps':[10000.0],'search_latencies':[1000000.0],
                'recall':{'num_queries':10000,'recall_k':50,'recall_n':50,'minimum':40,'maximum':50,'average':.9}} for width in [128,200]] if kind=='Search' else {
                'vectors_inserted' if kind=='Insert' else 'vectors':stage['end']-stage['start'],'total_time':1000}
            results.append({kind:payload,'manager_overhead':1})
        jobs.append({'input':declared,'results':results})
    dump(job/'replay/results.json',jobs)
    dump(job/'replay/complete.json',{'status':'passed','arms':audit_jobs(jobs,schedule,queries=10000,dtype='float32',metric='squared_l2'),
                                    'results_sha256':intake.digest(job/'replay/results.json')})
    return job,package


def test_complete_cleanann_fixture(tmp_path):
    job,package=clean_fixture(tmp_path)
    assert intake.validate_cleanann(job,package)['search_rows']==600


@pytest.mark.parametrize('fault',['binary','dataset','truth','width','arm','timing','summary'])
def test_cleanann_invalid_provenance_and_results_rejected(tmp_path,fault):
    job,package=clean_fixture(tmp_path)
    if fault=='binary':(job/'binary.sha256').write_text('4'*64+'  /node/binary\n')
    elif fault in ('dataset','truth'):
        p=job/('data-provenance.json' if fault=='dataset' else 'truth-audit.json');v=intake.read(p)
        if fault=='dataset':v['files']['base.fbin']['dimensions']=128
        else:v['query_checkpoints']=23
        dump(p,v)
    elif fault=='summary':
        p=job/'replay/complete.json';v=intake.read(p);v['arms'][0]['checkpoint_mean']=1;dump(p,v)
    else:
        p=job/'replay/results.json';v=intake.read(p)
        if fault=='arm':v.pop()
        if fault=='width':v[0]['input']['content']['search_phase']['runs'][0]['search_l']=[128,300]
        if fault=='timing':v[0]['results'][100]['Search'][0]['qps']=[1]
        dump(p,v)
    with pytest.raises(ValueError):intake.validate_cleanann(job,package)
