"""Isolated-process quality/cost curves with calibration/evaluation separation.

Uses the existing deletion-aware controls. Timings include the Python wrapper and buffer merge;
they describe the measured implementation, not an optimized native buffer or a published system.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import numpy as np

import stream_controls as common
import stream_churn as churn
from collection_sustained import memory


def worker(plan_path, seed, order, name):
    from epzero import _core
    plan_path = Path(plan_path).resolve()
    plan = json.loads(plan_path.read_text())
    if common.digest(_core.__file__) != plan["native_sha256"] or common.digest(plan["data"]) != plan["input_sha256"]:
        raise ValueError("native extension or data changed")
    data = np.load(plan["data"])
    vectors, queries = data["vectors"], data["queries"]
    records = churn.schedule(len(vectors), fraction=plan["fraction"], workload_seed=plan["workload_seed"],
                             batch_ends=plan.get("batch_ends"))
    batches = churn.insertion_order(records, order, seed)
    path = plan_path.parent / f"{seed}-{order}-{name}"
    path.mkdir()
    rows = []
    started = time.perf_counter()
    arm = churn.Arm(vectors, plan["metric"], seed, name)
    allocation_seconds = time.perf_counter() - started
    for step, (record, batch) in enumerate(zip(records, batches), 1):
        costs = arm.update(batch, record["delete"], record["live"], step)
        costs["initial_allocation_seconds"] = allocation_seconds if step == 1 else 0
        costs["process_memory"] = memory()
        for ef in plan["efs"]:
            for query in queries:
                arm.search(query, plan["k"], ef)
            labels = np.empty((len(queries), plan["k"]), dtype=np.int64)
            seconds = np.empty((plan["repetitions"], len(queries)), dtype=np.float64)
            for repeat in range(plan["repetitions"]):
                for qi in np.random.default_rng(seed + 100 * step + repeat).permutation(len(queries)):
                    started = time.perf_counter()
                    found = arm.search(queries[qi], plan["k"], ef)
                    seconds[repeat, qi] = time.perf_counter() - started
                    if repeat and not np.array_equal(found, labels[qi]):
                        raise ValueError("read-only repeated query changed results")
                    labels[qi] = found
            filename = f"step{step}-ef{ef}.npz"
            np.savez_compressed(path / filename, labels=labels, seconds=seconds, live=record["live"])
            rows.append({"step": step, "ef": ef, "costs": costs, "evidence": filename,
                         "evidence_sha256": common.digest(path / filename)})
        common.dump(path / "rows.json", rows)
    common.dump(path / "complete.json", {"status": "passed", "rows": len(rows), "rows_sha256": common.digest(path / "rows.json")})


def run(data, output, *, metric="l2", fraction=.3, seeds=(17, 29, 43), orders=churn.ORDERS,
        efs=(10, 16, 32, 64, 128), k=10, repetitions=3, workload_seed=20261202, arms=None, batch_ends=None):
    import epzero
    from epzero import _core
    data, output = Path(data).resolve(), Path(output).resolve()
    sample = np.load(data)
    vectors, queries = sample["vectors"], sample["queries"]
    common.validate(vectors, queries, k)
    if len(queries) < 4 or repetitions < 2 or not efs or min(efs) < k:
        raise ValueError("need >=4 queries, >=2 repetitions and ef >= k")
    if metric not in ("l2", "ip", "cosine") or not 0 <= fraction < 1:
        raise ValueError("invalid metric or deletion fraction")
    records = churn.schedule(len(vectors), fraction=fraction, workload_seed=workload_seed, batch_ends=batch_ends)
    if any(len(record["live"]) < k for record in records):
        raise ValueError("each checkpoint must have at least k live vectors")
    arms = list(churn.ARMS) if arms is None else list(arms)
    if not arms or set(arms) - set(churn.ARMS) or set(orders) - set(churn.ORDERS):
        raise ValueError("unknown arms/orders")
    for values in (arms, orders, seeds, efs):
        if len(set(values)) != len(values) or not values:
            raise ValueError("empty or duplicate experiment dimension")
    split = len(queries) // 2
    if {q.tobytes() for q in queries[:split]} & {q.tobytes() for q in queries[split:]}:
        raise ValueError("calibration and evaluation query vectors overlap")
    output.mkdir(parents=True, exist_ok=False)
    plan = {"data": str(data), "input_sha256": common.digest(data), "metric": metric, "fraction": fraction,
        "seeds": list(seeds), "orders": list(orders), "arms": arms, "efs": list(efs), "k": k,
        "repetitions": repetitions, "warmup_passes": 1, "workload_seed": workload_seed,
        "calibration_query_ids": list(range(split)), "evaluation_query_ids": list(range(split, len(queries))),
        "targets": [.9, .95, .99], "count": len(vectors), "queries": len(queries), "dimensions": vectors.shape[1],
        "native_sha256": common.digest(_core.__file__), "version": epzero.__version__, "platform": platform.platform(),
        "sources": {p.name: common.digest(p) for p in (Path(__file__), Path(churn.__file__), Path(common.__file__))},
        "limits": ["Python-inclusive timings; exact buffer includes Python scan/merge", "warm local cache",
                   "one isolated worker per arm/seed/order; workers run sequentially", "RSS includes inputs and Python",
                   "repeated queries are not independent statistical replicates", "calibration chooses width; evaluation reports success/failure",
                   "existing development data are not an untouched confirmation dataset"]}
    if batch_ends is not None:
        plan["batch_ends"] = batch_ends
    common.dump(output / "plan.json", plan)
    for seed in seeds:
        for order in orders:
            for arm in arms:
                with (output / f"{seed}-{order}-{arm}.log").open("x") as log:
                    subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker", str(output / "plan.json"),
                                    str(seed), order, arm], check=True, stdout=log, stderr=subprocess.STDOUT,
                                   env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
                print(f"completed {seed}/{order}/{arm}", flush=True)
    common.dump(output / "complete.json", {"status": "passed", "plan_sha256": common.digest(output / "plan.json"),
        "cases": len(seeds) * len(orders) * len(arms)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("run")
    p.add_argument("data", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--metric", choices=["l2", "ip", "cosine"], default="l2")
    p.add_argument("--fraction", type=float, default=.3)
    p.add_argument("--seeds", nargs="+", type=int, default=[17, 29, 43])
    p.add_argument("--orders", nargs="+", choices=churn.ORDERS, default=list(churn.ORDERS))
    p.add_argument("--arms", nargs="+", choices=list(churn.ARMS))
    p.add_argument("--efs", nargs="+", type=int, default=[10, 16, 32, 64, 128])
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--repetitions", type=int, default=3)
    p.add_argument("--workload-seed", type=int, default=20261202)
    p.add_argument("--batch-ends", nargs="+", type=int)
    p = commands.add_parser("worker")
    p.add_argument("plan_path", type=Path)
    p.add_argument("seed", type=int)
    p.add_argument("order")
    p.add_argument("name")
    args = vars(parser.parse_args())
    command = args.pop("command")
    (run if command == "run" else worker)(**args)
