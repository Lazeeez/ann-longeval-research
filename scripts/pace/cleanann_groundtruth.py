"""Bounded-workspace squared-L2 ground truth for sequential, block-aligned runbooks.

This prepares reference labels; it neither executes CleanANN nor reproduces its results.
Requires NumPy and PyYAML. Never use these checkpoint labels for concurrent grouped runs.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time
from concurrent.futures import ProcessPoolExecutor
import multiprocessing

import numpy as np
import yaml

from cleanann_reproduction import sha256, write_groundtruth


class UniqueLoader(yaml.SafeLoader):
    pass


def _unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def read_fbin(path):
    """Validate exact byte size before mapping little-endian float32 data read-only."""
    path = Path(path)
    with path.open("rb") as stream:
        header = np.fromfile(stream, dtype="<u4", count=2)
    if len(header) != 2 or not all(header):
        raise ValueError("invalid fbin header")
    rows, dims = map(int, header)
    if path.stat().st_size != 8 + rows * dims * 4:
        raise ValueError("fbin size does not match header")
    return np.memmap(path, mode="r", offset=8, shape=(rows, dims), dtype="<f4")


def read_schedule(path, dataset, n, k):
    if type(n) is not int or type(k) is not int or not 1 <= k <= n:
        raise ValueError("invalid n or k")
    root = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=UniqueLoader)
    if not isinstance(root, dict) or dataset not in root or not isinstance(root[dataset], dict):
        raise ValueError("missing dataset mapping")
    book = root[dataset]
    if type(book.get("max_pts")) is not int or not 1 <= book["max_pts"] <= n:
        raise ValueError("invalid max_pts")
    keys = [key for key in book if key != "max_pts"]
    if any(type(key) is not int for key in keys) or sorted(keys) != list(range(1, len(keys) + 1)):
        raise ValueError("stage numbers must be consecutive integers starting at 1")
    stages, boundaries = [], [n]
    for step in sorted(keys):
        stage = book[step]
        if not isinstance(stage, dict):
            raise ValueError("invalid stage")
        op = stage.get("operation")
        fields = {"operation"} if op == "search" else {"operation", "start", "end"}
        if op not in {"insert", "delete", "search"} or set(stage) != fields:
            raise ValueError("only sequential insert/delete/search stages are supported")
        if op != "search":
            start, end = stage["start"], stage["end"]
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= n:
                raise ValueError("invalid update range")
            boundaries.extend([start, end])
        stages.append({"step": step, **stage})
    block = math.gcd(*boundaries)
    if n // block > 10_000:
        raise ValueError("more than 10000 aligned blocks; this reference preparer is not suitable")
    live, used = set(), set()
    checkpoints, peak = [], 0
    for stage in stages:
        op = stage["operation"]
        if op == "search":
            if len(live) * block < k:
                raise ValueError("search has fewer than k live points")
            checkpoints.append({"step": stage["step"], "blocks": sorted(live), "live": len(live) * block})
        else:
            change = set(range(stage["start"] // block, stage["end"] // block))
            if op == "insert":
                if change & used:
                    raise ValueError("reinsertion or overlapping insert is unsupported")
                used.update(change)
                live.update(change)
            else:
                if not change <= live:
                    raise ValueError("deleting non-live points")
                live.difference_update(change)
        peak = max(peak, len(live) * block)
    if not checkpoints or peak > book["max_pts"]:
        raise ValueError("missing search checkpoints or insufficient max_pts")
    return {"dataset": dataset, "block_rows": block, "block_count": n // block,
            "max_live": peak, "final_live": len(live) * block, "stages": stages, "checkpoints": checkpoints}


def inspect(base, queries, runbook, dataset, *, k=50, chunk_rows=4096):
    if type(chunk_rows) is not int or chunk_rows < 1:
        raise ValueError("chunk_rows must be positive")
    vectors, query_vectors = read_fbin(base), read_fbin(queries)
    n, dims = vectors.shape
    if query_vectors.shape[1] != dims:
        raise ValueError("base/query dimensions differ")
    schedule = read_schedule(runbook, dataset, n, k)
    retained = min(k, schedule["block_rows"])
    nq = len(query_vectors)
    # Payload estimates exclude .npy headers, JSON, filesystem overhead and OS page cache.
    return {"kind": "sequential squared-L2 reference preparation", "n": n, "dimensions": dims,
            "queries": nq, "k": k, "chunk_rows": chunk_rows, "schedule": schedule,
            "cache_payload_bytes": schedule["block_count"] * nq * retained * 12,
            "groundtruth_bytes": len(schedule["checkpoints"]) * (8 + nq * k * 8),
            "distance_evaluations": n * nq,
            "independent_checkpoint_distance_evaluations": sum(c["live"] for c in schedule["checkpoints"]) * nq,
            "largest_distance_tile_bytes": min(chunk_rows, schedule["block_rows"]) * dims * 8,
            "limits": ["squared L2 only; input row IDs are external labels",
                       "float64 direct-distance ranking; ID breaks exact ties; file distances are float32",
                       "no concurrent/grouped execution ground truth",
                       "memory-mapped payloads can populate OS page cache; tile size is not a peak RSS bound",
                       "single-process reference implementation; no paper-scale runtime measured",
                       "at most 10000 aligned blocks; inspect checks headers/schedule, prepare also checks values",
                       "input hashes record supplied files, not authenticated dataset identity"]}


def nearest(ids, distances, k):
    order = np.lexsort((ids, distances))[:k]
    return ids[order], distances[order]


def block_nearest(task):
    """Independent block computation; identical arithmetic in serial and spawned workers."""
    base, queries, block_id, block_rows, retained, chunk_rows = task
    vectors, query_vectors = read_fbin(base), read_fbin(queries)
    labels = np.empty((len(query_vectors), retained), dtype="<u4")
    distances = np.empty((len(query_vectors), retained), dtype="<f8")
    start, end = block_id * block_rows, (block_id + 1) * block_rows
    for qi, query in enumerate(query_vectors):
        best_ids, best_dist = np.empty(0, dtype="<u4"), np.empty(0, dtype="<f8")
        for left in range(start, end, chunk_rows):
            right = min(end, left + chunk_rows)
            delta = vectors[left:right].astype(np.float64) - query.astype(np.float64)
            np.square(delta, out=delta)
            ds = delta.sum(axis=1)
            ids = np.arange(left, right, dtype="<u4")
            best_ids, best_dist = nearest(np.concatenate((best_ids, ids)),
                                          np.concatenate((best_dist, ds)), retained)
        labels[qi], distances[qi] = best_ids, best_dist
    return block_id, labels, distances


def prepare(base, queries, runbook, dataset, output, *, k=50, chunk_rows=4096, workers=1):
    if type(workers) is not int or not 1 <= workers <= 256:
        raise ValueError("workers must be an integer in [1, 256]")
    plan = inspect(base, queries, runbook, dataset, k=k, chunk_rows=chunk_rows)
    plan["workers"] = workers
    plan["limits"] = [x for x in plan["limits"] if not x.startswith("single-process")]
    plan["limits"].append("independent blocks distributed across spawned processes; no measured paper-scale runtime")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    paths = {"base": Path(base).resolve(), "queries": Path(queries).resolve(), "runbook": Path(runbook).resolve()}
    inputs = {name: {"path": str(path), "sha256": sha256(path)} for name, path in paths.items()}
    plan["inputs"] = inputs
    plan["generator_sha256"] = sha256(__file__)
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    # Copy the exact runbook bytes, not a reconstructed or silently corrected schedule.
    (output / "runbook.yaml").write_bytes(paths["runbook"].read_bytes())
    vectors, query_vectors = read_fbin(base), read_fbin(queries)
    for matrix in (vectors, query_vectors):
        for start in range(0, len(matrix), chunk_rows):
            if not np.isfinite(matrix[start:start + chunk_rows]).all():
                raise ValueError("non-finite fbin input")
    schedule = plan["schedule"]
    block_rows, retained = schedule["block_rows"], min(k, schedule["block_rows"])
    shape = (schedule["block_count"], len(query_vectors), retained)
    labels = np.lib.format.open_memmap(output / "block-labels.npy", mode="w+", dtype="<u4", shape=shape)
    distances = np.lib.format.open_memmap(output / "block-distances.npy", mode="w+", dtype="<f8", shape=shape)
    tasks = [(str(paths["base"]), str(paths["queries"]), b, block_rows, retained, chunk_rows)
             for b in range(schedule["block_count"])]
    if workers == 1:
        for block_id, ids, ds in map(block_nearest, tasks):
            labels[block_id], distances[block_id] = ids, ds
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(tasks)),
                                 mp_context=multiprocessing.get_context("spawn")) as pool:
            for block_id, ids, ds in pool.map(block_nearest, tasks):
                labels[block_id], distances[block_id] = ids, ds
    labels.flush()
    distances.flush()
    (output / "gt").mkdir()
    for checkpoint in schedule["checkpoints"]:
        out_ids = np.empty((len(query_vectors), k), dtype="<u4")
        out_ds = np.empty((len(query_vectors), k), dtype="<f8")
        for qi in range(len(query_vectors)):
            ids = labels[checkpoint["blocks"], qi, :].reshape(-1)
            ds = distances[checkpoint["blocks"], qi, :].reshape(-1)
            out_ids[qi], out_ds[qi] = nearest(ids, ds, k)
        if not np.isfinite(out_ds).all() or np.any(out_ds > np.finfo(np.float32).max):
            raise ValueError("groundtruth distances are not representable as finite float32")
        write_groundtruth(output / "gt" / f"step{checkpoint['step']}.gt{k}", out_ids, out_ds)
    del labels, distances
    for name, path in paths.items():
        if sha256(path) != inputs[name]["sha256"]:
            raise ValueError("input changed during preparation")
    files = {p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob("*")) if p.is_file()}
    receipt = {"status": "complete", "elapsed_seconds": time.perf_counter() - started,
               "checkpoints": len(schedule["checkpoints"]), "files_sha256": files,
               "limits": plan["limits"]}
    # A failed or interrupted run has no completion receipt and must not be consumed.
    (output / "complete.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "prepare"])
    parser.add_argument("base", type=Path)
    parser.add_argument("queries", type=Path)
    parser.add_argument("runbook", type=Path)
    parser.add_argument("dataset")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--k", type=int, default=50)
    parser.add_argument("--chunk-rows", type=int, default=4096)
    parser.add_argument("--workers", type=int, default=1)
    args = vars(parser.parse_args())
    command, output = args.pop("command"), args.pop("output")
    if command == "prepare" and output is None:
        parser.error("prepare requires --output")
    if command == "inspect" and output is not None:
        parser.error("inspect prints JSON; --output is only for prepare")
    if command == "inspect":
        args.pop("workers")
    result = prepare(**args, output=output) if command == "prepare" else inspect(**args)
    print(json.dumps(result, indent=2))
