"""Validate the new staged protocol explicitly; never relabel it as the original job."""
import argparse
import copy
import json
from pathlib import Path
from intake_independent import checksums,digest,read,require
from intake_followup import validate_tests,validate_cleanann
from cleanann_staged import validate_arm,paths

CONTRACT=Path(__file__).with_name('contracts')/'cleanann-staged-20261203.json'


def intake(job,package,addon,output):
    job,package,addon,output=map(lambda p:Path(p).resolve(),(job,package,addon,output))
    require(all(not output.is_relative_to(p) for p in (job,package,addon)),'output must be outside evidence')
    contract=read(CONTRACT)
    require(digest(addon/'contracts/cleanann-staged-20261203.json')==digest(CONTRACT),'different staged contract')
    require(digest(package/'SHA256SUMS')==contract['original_package_manifest_sha256'],'wrong original package')
    for root in (job,package,addon):checksums(root,exact=True)
    for name,sha in contract['code_sha256'].items():require(digest(addon/name)==sha,'wrong staged source')
    require((job/'package-SHA256SUMS').read_bytes()==(package/'SHA256SUMS').read_bytes(),'different frozen source')
    require((job/'addon-SHA256SUMS').read_bytes()==(addon/'SHA256SUMS').read_bytes(),'different add-on source')
    require((job/'status.txt').read_text().strip()=='exit_code=0 phase=done','incomplete collection')
    tests=validate_tests(job/'tests.xml',contract['original_tests'])
    extra=validate_tests(job/'checkpoint-tests.xml',contract['checkpoint_tests'])
    plan=read(job/'groundtruth-plan.json')
    truth=read(job/'groundtruth-complete.json')
    require(truth['files_sha256'].get('plan.json')==digest(job/'groundtruth-plan.json'),'truth plan receipt mismatch')
    require(plan['query_batch']==1000 and plan['block_generator_sha256']==digest(package/'cleanann_groundtruth.py'),'wrong checkpoint arithmetic')
    prepared=read(job/'prepared.json')
    require(prepared['status']=='complete' and prepared['plan_sha256']==digest(job/'groundtruth-plan.json'),'preparation mismatch')
    result=validate_cleanann(job,package,reference_workers=16,reference_generator=digest(addon/'cleanann_checkpoint_truth.py'))
    combined=read(job/'replay/results.json');config,_=paths(package)
    provenance=read(job/'replay/provenance.json')
    require(prepared['binary_sha256']==provenance['binary_sha256'],'prepared binary mismatch')
    for arm in range(3):
        raw,receipt=validate_arm(package,job/f'raw-arms/{arm}',arm)
        require(receipt['binary_sha256']==provenance['binary_sha256'] and receipt['input_sha256']==provenance['input_sha256'],'arm provenance differs')
        canonical=copy.deepcopy(raw);canonical['input']=config['jobs'][arm]
        require(canonical==combined[arm],'combined result differs from raw arm')
    report={'status':'passed_structural_validation','kind':'cleanann','protocol_revision':'cleanann-staged-20261203',
            'job':str(job),'contract_sha256':digest(CONTRACT),'validator_sha256':digest(__file__),
            'evidence_manifest_sha256':digest(job/'SHA256SUMS'),'tests':tests,'checkpoint_tests':extra,'result':result,
            'limits':['64-worker replay preserved; preparation uses 16 workers with checkpointed query shards',
                      'separate nonexclusive allocations; no comparative timing claim',
                      'checksums establish consistency, not authenticated execution',
                      'native aggregate recall is not independently recomputed locally']}
    with output.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2,allow_nan=False)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('job','package','addon','output'):parser.add_argument(name)
    report=intake(**vars(parser.parse_args()))
    print(json.dumps({k:report[k] for k in ('status','kind','protocol_revision')}))
