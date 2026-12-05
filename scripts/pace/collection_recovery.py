"""Mixed-reader collection recovery probe with deterministic publication crashes.

Small local correctness/stress workload, not a service benchmark or power-loss test. Every
committed epoch couples vectors, keyword text, document IDs, and an alternating deletion.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

import stream_controls as common


BASE = 32


def api(source):
    import epzero
    if source is not None:
        epzero.__path__.insert(0, str(Path(source).resolve()))
    from epzero import ir, snapshots
    return ir, snapshots


def documents(epoch):
    ids = [f"base-{i}" for i in range(BASE)] + ["value", f"epoch-{epoch}"]
    vectors = [[100 + i, epoch, 0, 0] for i in range(BASE)] + [[epoch, 1, 0, 0], [epoch, 3, 0, 0]]
    if epoch % 2:
        ids.append("transient")
        vectors.append([epoch, 5, 0, 0])
    return ids, np.asarray(vectors, dtype=np.float32), [f"revision{epoch}"] * len(ids)


def verify(collection):
    markers = [doc for doc in collection._labels if doc.startswith("epoch-")]
    if len(markers) != 1:
        raise ValueError("snapshot has no unique epoch marker")
    epoch = int(markers[0].split("-")[1])
    ids, expected, _ = documents(epoch)
    if set(collection._labels) != set(ids) or len(collection.index) != len(ids) or len(collection.text) != len(ids):
        raise ValueError("mixed document epoch or count mismatch")
    if len(collection._ids) != len(ids):
        raise ValueError("live metadata contains historical slots")
    for doc, vector in zip(ids, expected):
        if not np.array_equal(collection.index.get_vector(collection._labels[doc]), vector):
            raise ValueError("mixed vector epoch")
    found = collection.retrieve(["q"], texts=[f"revision{epoch}"], mode="keyword", k=len(ids))["q"]
    if set(doc for doc, _ in found) != set(ids):
        raise ValueError("mixed keyword epoch")
    dense = collection.retrieve(["q"], vectors=np.array([[epoch, 1, 0, 0]], dtype=np.float32), k=1, ef=128)["q"]
    return {"epoch": epoch, "documents": len(ids), "native_tombstones": collection.index.deleted_count,
            "native_capacity": collection.index.capacity, "native_bytes": collection.index.memory_bytes,
            "historical_label_slots": collection._next_label, "live_label_entries": len(collection._ids),
            "dense_self_hit": bool(dense and dense[0][0] == "value")}


def writer(folder, epoch, crash, compact, source):
    ir, snapshots = api(source)
    started = time.perf_counter()
    with snapshots.folder_lock(folder, write=True):
        collection = ir.Collection._load_snapshot(folder)
        old = [doc for doc in collection._labels if doc.startswith("epoch-")]
        ids, vectors, texts = documents(epoch)
        collection.add(ids, vectors, texts=texts)
        collection.remove(old + ([] if epoch % 2 else ["transient"]))
        report = collection.compact() if compact else None
        replace = ir.os.replace
        def publication(source_path, destination):
            if crash == "before":
                os._exit(23)
            replace(source_path, destination)
            if crash == "after":
                os._exit(23)
        ir.os.replace = publication
        collection._save_snapshot(folder)
    print(json.dumps({"write_seconds": time.perf_counter() - started, "compaction": report}), flush=True)


def reader(folder, stop, evidence, source):
    ir, _ = api(source)
    with Path(evidence).open("x", encoding="utf-8") as log:
        print("ready", flush=True)
        while not Path(stop).exists():
            started = time.perf_counter()
            result = verify(ir.Collection.load(folder))
            result["load_and_check_seconds"] = time.perf_counter() - started
            log.write(json.dumps(result) + "\n")
            log.flush()
            time.sleep(.01)  # Avoid starving a waiting writer with an unbounded read loop.


def run(output, *, cycles=48, readers=2, compact_every=8, source=None):
    if cycles < 6 or readers < 1 or compact_every < 0:
        raise ValueError("need >=6 cycles, >=1 readers and nonnegative compaction interval")
    ir, _ = api(source)
    source = Path(ir.__file__).parent
    import epzero
    from epzero import _core
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    folder, stop = output / "collection", output / "stop"
    common.dump(output / "plan.json", {"cycles": cycles, "readers": readers, "compact_every": compact_every,
        "crashes": "cycle % 6 == 0 before publication; cycle % 6 == 3 after publication",
        "initial_documents": BASE + 2, "metric": "l2", "runner_sha256": common.digest(__file__),
        "epzero_version": epzero.__version__, "native_sha256": common.digest(_core.__file__),
        "python_sha256": {name: common.digest(source / name) for name in ("ir.py", "snapshots.py", "collection_ids.py")},
        "limits": ["abrupt process exit, not power loss", "local filesystem only; not PACE/network filesystem",
                   "one writer at a time, readers in separate processes", "process startup is included in parent wall times",
                   "native memory estimate excludes Python label maps and allocator/process overhead"]})
    ids, vectors, texts = documents(0)
    collection = ir.Collection.build(ids, vectors, texts=texts, metric="l2", M=8, ef_construction=100,
                                     quantization="none")
    collection.save(folder)
    del collection
    workers, observations, expected = [], [], 0
    command = [sys.executable, str(Path(__file__).resolve())]
    try:
        for i in range(readers):
            process = subprocess.Popen(command + ["reader", str(folder), str(stop), str(output / f"reader-{i}.jsonl"), str(source)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            workers.append(process)
            if process.stdout.readline().strip() != "ready":
                raise RuntimeError("reader failed to start: " + process.stderr.read())
        for cycle in range(1, cycles + 1):
            crash = "before" if cycle % 6 == 0 else ("after" if cycle % 6 == 3 else "none")
            compact = bool(compact_every and cycle % compact_every == 0)
            started = time.perf_counter()
            child = subprocess.run(command + ["writer", str(folder), str(cycle), crash, str(int(compact)), str(source)],
                                   capture_output=True, text=True, timeout=45)
            wall = time.perf_counter() - started
            if child.returncode != (0 if crash == "none" else 23):
                raise RuntimeError(f"writer cycle {cycle}: {child.returncode} {child.stderr} {child.stdout}")
            if crash != "before":
                expected = cycle
            loaded = ir.Collection.load(folder)
            state = verify(loaded)
            if state["epoch"] != expected:
                raise ValueError("publication boundary recovered the wrong epoch")
            del loaded
            ir.Collection.prune_snapshots(folder, keep=2, dry_run=False)
            inventory = ir.Collection.snapshot_inventory(folder)
            if len(inventory) > 2:
                raise ValueError("retention did not enforce the requested generation count")
            state.update(cycle=cycle, crash=crash, compact_requested=compact, wall_seconds=wall,
                         snapshot_bytes=sum(row["bytes"] for row in inventory), generations=len(inventory))
            if child.stdout.strip():
                state["writer"] = json.loads(child.stdout)
            observations.append(state)
            common.dump(output / "cycles.json", observations)
            if any(worker.poll() is not None for worker in workers):
                raise RuntimeError("reader exited before workload completed")
            if cycle % 8 == 0:
                print(f"validated cycle {cycle}/{cycles}, epoch={expected}, tombstones={state['native_tombstones']}", flush=True)
    finally:
        stop.touch()
        failures = []
        for worker in workers:
            try:
                stdout, stderr = worker.communicate(timeout=20)
                if worker.returncode != 0:
                    failures.append("reader failed: " + stdout + stderr)
            except subprocess.TimeoutExpired:
                failures.append("reader did not stop within 20 seconds")
            finally:
                if worker.poll() is None:
                    worker.kill()
                    worker.communicate()
        if failures:
            raise RuntimeError("; ".join(failures))
    reads = []
    for i in range(readers):
        records = [json.loads(line) for line in (output / f"reader-{i}.jsonl").read_text().splitlines()]
        if not records or any(a["epoch"] > b["epoch"] for a, b in zip(records, records[1:])):
            raise ValueError("reader made no progress or observed an epoch regression")
        reads.extend(records)
    summary = {"status": "passed", "cycles": cycles, "reader_checks": len(reads),
        "crashes_before": sum(row["crash"] == "before" for row in observations),
        "crashes_after": sum(row["crash"] == "after" for row in observations),
        "committed_compactions": sum(row["compact_requested"] and row["crash"] != "before" for row in observations),
        "final": observations[-1], "dense_self_recall": sum(r["dense_self_hit"] for r in reads) / len(reads),
        "reader_p95_ms": float(np.quantile([r["load_and_check_seconds"] for r in reads], .95) * 1000),
        "max_snapshot_bytes_after_cleanup": max(row["snapshot_bytes"] for row in observations),
        "max_native_bytes": max(row["native_bytes"] for row in observations),
        "max_native_tombstones": max(row["native_tombstones"] for row in observations),
        "evidence_sha256": {p.name: common.digest(p) for p in sorted(output.glob("*.json*"))}}
    common.dump(output / "complete.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("run")
    p.add_argument("output", type=Path)
    p.add_argument("--cycles", type=int, default=48)
    p.add_argument("--readers", type=int, default=2)
    p.add_argument("--compact-every", type=int, default=8)
    p.add_argument("--source", type=Path)
    p = commands.add_parser("reader")
    for name in ("folder", "stop", "evidence", "source"):
        p.add_argument(name)
    p = commands.add_parser("writer")
    p.add_argument("folder")
    p.add_argument("epoch", type=int)
    p.add_argument("crash", choices=["none", "before", "after"])
    p.add_argument("compact", type=int)
    p.add_argument("source")
    args = vars(parser.parse_args())
    command = args.pop("command")
    if command == "run":
        print(json.dumps(run(**args), indent=2))
    elif command == "writer":
        writer(**args)
    else:
        reader(**args)


if __name__ == "__main__":
    main()
