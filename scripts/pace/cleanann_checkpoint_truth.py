"""Resumable reference preparation using the frozen preparer's exact block arithmetic.

Each query shard checkpoints independent block top-k arrays. A completed block is
reused only after its hash, input identity and shape have been verified. This does
not checkpoint the upstream CleanANN graph or change its 64-worker replay.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
import json
import multiprocessing
import os
from pathlib import Path
import tempfile

import numpy as np
import cleanann_groundtruth as frozen
from cleanann_reproduction import sha256, write_groundtruth, write_matrix


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def atomic(path, value):
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix=path.name+".", suffix=".part", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.flush(); os.fsync(stream.fileno())
    os.replace(name, path)


@contextmanager
def lock(path):
    with Path(path).open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0); stream.write(b"0"); stream.flush(); stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0); msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def initialize(base, queries, runbook, dataset, output, *, k=50, chunk_rows=4096, workers=16, query_batch=1000):
    if type(workers) is not int or not 1 <= workers <= 64 or type(query_batch) is not int or query_batch < 1:
        raise ValueError("invalid preparation parallelism")
    plan = frozen.inspect(base, queries, runbook, dataset, k=k, chunk_rows=chunk_rows)
    plan.update(workers=workers, query_batch=query_batch, generator_sha256=sha256(__file__),
                block_generator_sha256=sha256(frozen.__file__),
                inputs={name:{"path":str(Path(p).resolve()),"sha256":sha256(p)}
                        for name,p in [("base",base),("queries",queries),("runbook",runbook)]})
    plan["limits"] = [v for v in plan["limits"] if not v.startswith("single-process")]
    plan["limits"].append("query shards and independent block checkpoints; scheduling differs from the original monolithic preparation")
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    with lock(output/"init.lock"):
        if (output/"plan.json").exists():
            if read(output/"plan.json") != plan:
                raise ValueError("different preparation inputs, code or settings")
            return plan
        for spec in (plan["inputs"]["base"],plan["inputs"]["queries"]):
            matrix=frozen.read_fbin(spec["path"])
            for start in range(0,len(matrix),chunk_rows):
                if not np.isfinite(matrix[start:start+chunk_rows]).all():
                    raise ValueError("nonfinite input")
        (output/"runbook.yaml").write_bytes(Path(runbook).read_bytes())
        atomic(output/"plan.json",plan)
    return plan


def verify_plan(output):
    output=Path(output);plan=read(output/"plan.json")
    if plan["generator_sha256"] != sha256(__file__) or plan["block_generator_sha256"] != sha256(frozen.__file__):
        raise ValueError("preparation source changed")
    for spec in plan["inputs"].values():
        if sha256(spec["path"]) != spec["sha256"]:
            raise ValueError("preparation input changed")
    return plan


def load_block(folder, block, plan, start, stop, identity):
    receipt=read(folder/f"block-{block}.json")
    path=folder/f"block-{block}.npz"
    expected={"plan_sha256":identity,"block":block,"query_start":start,"query_stop":stop}
    if any(receipt.get(k)!=v for k,v in expected.items()) or sha256(path)!=receipt["sha256"]:
        raise ValueError("invalid checkpoint identity or checksum")
    with np.load(path,allow_pickle=False) as stored:
        ids,ds=stored["ids"],stored["distances"]
    width=plan["schedule"]["block_rows"]
    shape=(stop-start,min(plan["k"],width))
    if (ids.shape!=shape or ds.shape!=shape or ids.dtype!=np.dtype('<u4') or ds.dtype!=np.dtype('<f8')
            or np.any(ids<block*width) or np.any(ids>=(block+1)*width) or not np.isfinite(ds).all()
            or np.any(ds<0) or np.any(np.diff(ds,axis=1)<0)
            or any(len(set(row))!=len(row) for row in ids)):
        raise ValueError("invalid checkpoint arrays")
    return ids,ds


def save_block(folder, result, plan, start, stop, identity):
    block,ids,ds=result
    fd,name=tempfile.mkstemp(prefix=f"block-{block}.",suffix=".part",dir=folder)
    with os.fdopen(fd,"wb") as stream:
        np.savez(stream,ids=ids,distances=ds);stream.flush();os.fsync(stream.fileno())
    destination=folder/f"block-{block}.npz"
    os.replace(name,destination)
    atomic(folder/f"block-{block}.json",dict(plan_sha256=identity,block=block,query_start=start,query_stop=stop,sha256=sha256(destination)))
    load_block(folder,block,plan,start,stop,identity)


def shard(output, number):
    output=Path(output);plan=verify_plan(output)
    start=number*plan["query_batch"];stop=min(start+plan["query_batch"],plan["queries"])
    if type(number) is not int or not 0<=start<stop:
        raise ValueError("invalid query shard")
    folder=output/f"shard-{number}";folder.mkdir(exist_ok=True)
    identity=sha256(output/"plan.json")
    with lock(folder/"writer.lock"):
        # Query slice is deterministic and not used as an evaluation/training split.
        queries=frozen.read_fbin(plan["inputs"]["queries"]["path"])[start:stop]
        if (folder/"queries.fbin").exists():
            if not np.array_equal(frozen.read_fbin(folder/"queries.fbin"),queries):
                raise ValueError("query slice changed")
        else:
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                path=Path(temp)/"queries.fbin";write_matrix(path,queries)
                os.replace(path,folder/"queries.fbin")
        pending=[]
        for block in range(plan["schedule"]["block_count"]):
            if (folder/f"block-{block}.json").exists():
                load_block(folder,block,plan,start,stop,identity)
            else:
                pending.append((plan["inputs"]["base"]["path"],str(folder/"queries.fbin"),block,
                                plan["schedule"]["block_rows"],min(plan["k"],plan["schedule"]["block_rows"]),plan["chunk_rows"]))
        if plan["workers"]==1:
            for task in pending:
                save_block(folder,frozen.block_nearest(task),plan,start,stop,identity)
        elif pending:
            with ProcessPoolExecutor(max_workers=min(plan["workers"],len(pending)),mp_context=multiprocessing.get_context("spawn")) as pool:
                futures=[pool.submit(frozen.block_nearest,task) for task in pending]
                for future in as_completed(futures):
                    save_block(folder,future.result(),plan,start,stop,identity)
        verify_plan(output)
        receipt={"status":"complete","plan_sha256":identity,"blocks":plan["schedule"]["block_count"],"query_start":start,"query_stop":stop}
        atomic(folder/"complete.json",receipt)
    return receipt


def assemble(output):
    output=Path(output);plan=verify_plan(output);identity=sha256(output/"plan.json")
    with lock(output/"assemble.lock"):
        checkpoints=plan["schedule"]["checkpoints"];k=plan["k"];nq=plan["queries"]
        # All inputs must validate before any final ground truth is published.
        count=(nq+plan["query_batch"]-1)//plan["query_batch"]
        cache=[]
        for number in range(count):
            folder=output/f"shard-{number}"
            receipt=read(folder/"complete.json")
            start=number*plan["query_batch"];stop=min(start+plan["query_batch"],nq)
            if receipt!={"status":"complete","plan_sha256":identity,"blocks":plan["schedule"]["block_count"],"query_start":start,"query_stop":stop}:
                raise ValueError("incomplete or mismatched query shard")
            cache.append([load_block(folder,b,plan,start,stop,identity) for b in range(plan["schedule"]["block_count"])])
        gt=output/"gt";gt.mkdir(exist_ok=True)
        for cp in checkpoints:
            name=f"step{cp['step']}.gt{k}";receipt_path=gt/(name+".json")
            if receipt_path.exists():
                saved=read(receipt_path)
                if saved!={"plan_sha256":identity,"sha256":sha256(gt/name)}:
                    raise ValueError("invalid assembled ground truth")
                continue
            ids=np.empty((nq,k),dtype='<u4');ds=np.empty((nq,k),dtype='<f8')
            for number in range(count):
                start=number*plan["query_batch"];stop=min(start+plan["query_batch"],nq)
                blocks=[cache[number][b] for b in cp["blocks"]]
                for qi in range(stop-start):
                    ids[start+qi],ds[start+qi]=frozen.nearest(np.concatenate([b[0][qi] for b in blocks]),np.concatenate([b[1][qi] for b in blocks]),k)
            if np.any(ds>np.finfo(np.float32).max):raise ValueError("distance overflow")
            with tempfile.TemporaryDirectory(dir=gt) as temp:
                temporary=Path(temp)/name;write_groundtruth(temporary,ids,ds);os.replace(temporary,gt/name)
            atomic(receipt_path,{"plan_sha256":identity,"sha256":sha256(gt/name)})
        verify_plan(output)
        files={"plan.json":identity,"runbook.yaml":sha256(output/"runbook.yaml")}
        files.update({p.relative_to(output).as_posix():sha256(p) for p in sorted(gt.glob('*.gt*')) if p.suffix != '.json' and p.suffix != '.part'})
        if len(files)!=len(checkpoints)+2:raise ValueError("unexpected ground-truth files")
        receipt={"status":"complete","checkpoints":len(checkpoints),"files_sha256":files,"limits":plan["limits"]}
        atomic(output/"complete.json",receipt)
    return receipt


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("init")
    for name in ('base','queries','runbook','dataset','output'):p.add_argument(name)
    p.add_argument('--workers',type=int,default=16);p.add_argument('--query-batch',type=int,default=1000)
    p=sub.add_parser('shard');p.add_argument('output');p.add_argument('number',type=int)
    p=sub.add_parser('assemble');p.add_argument('output')
    args=vars(parser.parse_args());command=args.pop('command')
    print(json.dumps({'init':initialize,'shard':shard,'assemble':assemble}[command](**args),indent=2))
