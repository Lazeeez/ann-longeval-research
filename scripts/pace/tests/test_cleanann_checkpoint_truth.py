from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cleanann_checkpoint_truth as staged
import cleanann_groundtruth as original
from test_cleanann_groundtruth import fixture


def setup(tmp_path, workers=1):
    fixture(tmp_path)
    out=tmp_path/'staged'
    args=(tmp_path/'base.fbin',tmp_path/'queries.fbin',tmp_path/'runbook.yaml','fixture',out)
    staged.initialize(*args,k=7,chunk_rows=4,workers=workers,query_batch=2)
    return out,args


@pytest.mark.parametrize('workers',[1,2])
def test_sharded_and_original_truth_are_byte_identical(tmp_path,workers):
    out,args=setup(tmp_path,workers)
    original.prepare(*args[:4],tmp_path/'original',k=7,chunk_rows=4)
    for i in (2,0,1):staged.shard(out,i)
    result=staged.assemble(out)
    assert result['checkpoints']==2
    for p in (out/'gt').glob('*.gt7'):
        assert p.read_bytes()==(tmp_path/'original/gt'/p.name).read_bytes()
    assert staged.assemble(out)==result
    for name,digest in result['files_sha256'].items():assert staged.sha256(out/name)==digest


def test_interruption_reuses_completed_blocks(tmp_path,monkeypatch):
    out,_=setup(tmp_path);native=original.block_nearest
    calls=[]
    def fail(task):
        calls.append(task[2])
        if task[2]==1:raise RuntimeError('simulated interruption')
        return native(task)
    monkeypatch.setattr(original,'block_nearest',fail)
    with pytest.raises(RuntimeError):staged.shard(out,0)
    assert (out/'shard-0/block-0.json').exists()
    assert not (out/'shard-0/complete.json').exists()
    def resume(task):
        assert task[2]!=0
        return native(task)
    monkeypatch.setattr(original,'block_nearest',resume)
    staged.shard(out,0)
    assert (out/'shard-0/complete.json').exists()


@pytest.mark.parametrize('fault',['data','source','checkpoint','identity','shape','missing'])
def test_invalid_or_incomplete_checkpoint_cannot_be_consumed(tmp_path,fault):
    out,_=setup(tmp_path)
    for i in range(3):staged.shard(out,i)
    if fault=='data':
        with (tmp_path/'base.fbin').open('ab') as stream:stream.write(b'x')
    elif fault=='source':
        plan=staged.read(out/'plan.json');plan['generator_sha256']='0'*64;staged.atomic(out/'plan.json',plan)
    elif fault=='missing':(out/'shard-1/complete.json').unlink()
    elif fault=='identity':
        p=out/'shard-0/block-0.json';r=staged.read(p);r['query_start']=8;staged.atomic(p,r)
    elif fault=='checkpoint':(out/'shard-0/block-0.npz').write_bytes(b'broken')
    elif fault=='shape':
        p=out/'shard-0/block-0.npz';np.savez(p,ids=np.zeros((2,1),dtype='<u4'),distances=np.zeros((2,1),dtype='<f8'))
        r=staged.read(p.with_suffix('.json'));r['sha256']=staged.sha256(p);staged.atomic(p.with_suffix('.json'),r)
    with pytest.raises((ValueError,FileNotFoundError)):staged.assemble(out)
    assert not (out/'complete.json').exists()


def test_reinitialize_only_identical_plan_and_bad_shards(tmp_path):
    out,args=setup(tmp_path)
    staged.initialize(*args,k=7,chunk_rows=4,workers=1,query_batch=2)
    with pytest.raises(ValueError):staged.initialize(*args,k=7,chunk_rows=4,workers=2,query_batch=2)
    for n in (-1,3):
        with pytest.raises(ValueError):staged.shard(out,n)


def test_active_writer_is_not_overwritten(tmp_path):
    out,_=setup(tmp_path);folder=out/'shard-0';folder.mkdir()
    with staged.lock(folder/'writer.lock'):
        with pytest.raises(OSError):staged.shard(out,0)
