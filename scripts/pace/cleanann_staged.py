"""Run and collect separately scheduled CleanANN arms; original graph settings unchanged."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from cleanann_checkpoint_truth import read, atomic, lock
from cleanann_reproduction import sha256, COMMIT
from cleanann_groundtruth import read_schedule, read_fbin
from cleanann_execution import check_files, audit_truth
from cleanann_sliding import check_configuration
from audit_cleanann_artifacts import audit_jobs


def paths(package):
    package=Path(package)
    config=read(package/'msturing-replay.json')
    schedule=read_schedule(package/'msturing-10M_slidingwindow_runbook.yaml','msturing-10M',10_000_000,50)
    return config,schedule


def publish_inputs(package, run):
    package,run=Path(package),Path(run)
    data,truth=run/'data',run/'truth'
    with tempfile.TemporaryDirectory(dir=run) as temporary:
        proof=Path(temporary)/'truth-audit.json'
        audit_truth(data,truth,proof)
        shutil.copyfile(proof,data/'truth-audit.json')
    for name in ('msturing-replay.json','msturing-10M_slidingwindow_runbook.yaml'):
        shutil.copyfile(package/name,data/name)
    (data/'gt').mkdir(exist_ok=True)
    receipt=read(truth/'complete.json')
    for name,digest in receipt['files_sha256'].items():
        if name.startswith('gt/'):
            shutil.copyfile(truth/name,data/name)
            if sha256(data/name)!=digest:raise ValueError('truth copy changed')
    check_files(data,read(data/'truth-audit.json')['replay_inputs_sha256'])


def validate_arm(package, folder, arm):
    config,schedule=paths(package);folder=Path(folder)
    receipt=read(folder/'complete.json')
    if receipt['status']!='passed' or receipt['arm']!=arm or receipt['results_sha256']!=sha256(folder/'results.json'):
        raise ValueError('invalid arm receipt')
    jobs=read(folder/'results.json')
    if len(jobs)!=1 or jobs[0]['input']['type']!=config['jobs'][arm]['type']:
        raise ValueError('wrong arm result')
    check_configuration(config['jobs'][arm]['content'],jobs[0]['input']['content'],[receipt['input_root']])
    summary=audit_jobs(jobs,schedule,queries=10000,dtype='float32',metric='squared_l2',expected_jobs=1)
    if receipt['summary']!=summary:raise ValueError('arm summary mismatch')
    return jobs[0],receipt


def arm(package, run, number, work):
    package,run,work=Path(package).resolve(),Path(run).resolve(),Path(work).resolve()
    if type(number) is not int or number not in range(3):raise ValueError('arm must be 0..2')
    config,_=paths(package);folder=run/f'arms/{number}';folder.mkdir(parents=True,exist_ok=True)
    with lock(folder/'writer.lock'):
        if (folder/'complete.json').exists():
            return validate_arm(package,folder,number)[1]
        data=run/'data';proof=read(data/'truth-audit.json')
        if read_fbin(data/'base.fbin').shape!=(10_000_000,100) or read_fbin(data/'queries.fbin').shape!=(10000,100):
            raise ValueError('wrong public-prefix dimensions')
        check_files(data,proof['replay_inputs_sha256'])
        expected=read(run/'prepared.json')
        if sha256(run/'diskann-benchmark')!=expected['binary_sha256']:
            raise ValueError('binary changed')
        inputs=work/'inputs';shutil.copytree(data,inputs)
        check_files(inputs,proof['replay_inputs_sha256'])
        hashes={name:sha256(inputs/name) for name in ('base.fbin','queries.fbin','msturing-replay.json','msturing-10M_slidingwindow_runbook.yaml','truth-audit.json')}
        one=copy.deepcopy(config);one['jobs']=[one['jobs'][number]]
        atomic(inputs/'one-arm.json',one)
        # Preserve interrupted attempts rather than replacing their log or partial output.
        attempt=Path(tempfile.mkdtemp(prefix='attempt-',dir=folder))
        with (attempt/'benchmark.log').open('x') as log:
            subprocess.run([str(run/'diskann-benchmark'),'run','--input-file',str(inputs/'one-arm.json'),
                            '--output-file',str(attempt/'results.json')],cwd=inputs,stdout=log,stderr=subprocess.STDOUT,check=True)
        if any(sha256(inputs/name)!=value for name,value in hashes.items()):raise ValueError('inputs changed during replay')
        check_files(inputs,proof['replay_inputs_sha256'])
        jobs=read(attempt/'results.json')
        if len(jobs)!=1:raise ValueError('missing arm')
        check_configuration(config['jobs'][number]['content'],jobs[0]['input']['content'],[str(inputs)])
        _,schedule=paths(package)
        summary=audit_jobs(jobs,schedule,queries=10000,dtype='float32',metric='squared_l2',expected_jobs=1)
        shutil.copyfile(attempt/'results.json',folder/'results.json')
        receipt={'status':'passed','arm':number,'binary_sha256':expected['binary_sha256'],'input_sha256':hashes,
                 'input_root':str(inputs),'results_sha256':sha256(folder/'results.json'),'summary':summary,
                 'limits':['separate allocation per arm; 64 requested CPUs; node not exclusive',
                           'no cross-arm timing comparison; no within-arm graph restart']}
        atomic(folder/'complete.json',receipt)
        return receipt


def collect(package, run, output):
    package,run,output=Path(package).resolve(),Path(run).resolve(),Path(output).resolve()
    config,schedule=paths(package);combined=[];receipts=[]
    for number in range(3):
        job,receipt=validate_arm(package,run/f'arms/{number}',number)
        if receipts and (receipt['input_sha256']!=receipts[0]['input_sha256'] or receipt['binary_sha256']!=receipts[0]['binary_sha256']):
            raise ValueError('arms used different inputs or binaries')
        # Keep original native files below; canonicalize only verified path prefixes here.
        canonical=copy.deepcopy(job);canonical['input']=config['jobs'][number]
        combined.append(canonical);receipts.append(receipt)
    summary=audit_jobs(combined,schedule,queries=10000,dtype='float32',metric='squared_l2')
    output.mkdir(parents=True,exist_ok=False)
    for name in ('prepared.json','package-SHA256SUMS','addon-SHA256SUMS','tests.xml','checkpoint-tests.xml','hardware.txt'):
        shutil.copyfile(run/name,output/name)
    shutil.copytree(run/'jobs',output/'jobs')
    for number in range(3):
        target=output/f'raw-arms/{number}';target.mkdir(parents=True)
        for name in ('results.json','complete.json'):shutil.copyfile(run/f'arms/{number}'/name,target/name)
    for source,name in [(run/'data/complete.json','data-provenance.json'),(run/'truth/plan.json','groundtruth-plan.json'),
                        (run/'truth/complete.json','groundtruth-complete.json'),(run/'data/truth-audit.json','truth-audit.json')]:
        shutil.copyfile(source,output/name)
    (output/'replay').mkdir()
    atomic(output/'replay/results.json',combined)
    atomic(output/'replay/provenance.json',{'commit':COMMIT,'binary_sha256':receipts[0]['binary_sha256'],'input_sha256':receipts[0]['input_sha256']})
    atomic(output/'replay/complete.json',{'status':'passed','arms':summary,'results_sha256':sha256(output/'replay/results.json'),
        'protocol':'cleanann-staged-20261203','limits':['input path prefixes canonicalized after exact config checks; raw native files retained',
        'query checkpoints resumable; each native replay arm restarts from its beginning after failure',
        '64-worker replay unchanged; allocations are not exclusive; no comparative timing claim']})
    (output/'binary.sha256').write_text(receipts[0]['binary_sha256']+'  diskann-benchmark\n')
    (output/'status.txt').write_text('exit_code=0 phase=done\n')
    files=sorted(p for p in output.rglob('*') if p.is_file())
    (output/'SHA256SUMS').write_text(''.join(f'{sha256(p)}  {p.relative_to(output).as_posix()}\n' for p in files),encoding='utf-8')
    return {'status':'passed','search_rows':sum(len(a['recall']) for a in summary),'output':str(output)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    for command in ('publish-inputs','arm','collect'):
        p=sub.add_parser(command);p.add_argument('package');p.add_argument('run')
        if command=='arm':p.add_argument('number',type=int);p.add_argument('work')
        if command=='collect':p.add_argument('output')
    args=vars(parser.parse_args());command=args.pop('command')
    print(json.dumps({'publish-inputs':publish_inputs,'arm':arm,'collect':collect}[command](**args),indent=2))
