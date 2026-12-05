"""Local sustained mixed workload; explicit counts and observed memory, not a service SLA."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import threading
import time

import numpy as np

import stream_controls as common


def memory():
    path = Path("/proc/self/status")
    if not path.exists():
        return {"rss_bytes": None, "peak_rss_bytes": None}
    fields = {line.split(":")[0]: line.split(":")[1].strip() for line in path.read_text().splitlines() if ":" in line}
    return {name: int(fields[key].split()[0]) * 1024 for name, key in (("rss_bytes", "VmRSS"), ("peak_rss_bytes", "VmHWM"))}


def run(output, *, documents=2048, cycles=200, batch=64, readers=2, compact_every=10):
    if min(documents, cycles, batch, readers, compact_every) < 1 or batch > documents:
        raise ValueError("positive parameters and batch <= documents required")
    from epzero import ir, _core
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(20261202)
    base = rng.normal(size=(documents, 32)).astype(np.float32)
    ids = [f"doc-{i}" for i in range(documents)]
    versions = np.zeros(documents, dtype=np.int64)
    common.dump(output / "plan.json", {"documents": documents, "cycles": cycles, "batch": batch,
        "readers": readers, "compact_every": compact_every, "seed": 20261202,
        "runner_sha256": common.digest(__file__), "native_sha256": common.digest(_core.__file__),
        "python_sha256": common.digest(ir.__file__), "dimensions": 32,
        "limits": ["one local process with serialized Collection methods", "RSS includes Python and workload arrays",
                   "latencies include lock contention; not remote service latency", "native and text reclamation is explicit",
                   "process-failure recovery is tested separately", "Linux /proc memory only; null elsewhere"]})
    texts = [f"document{i} revision0 token{i}v0" for i in range(documents)]
    collection = ir.Collection.build(ids, base, texts=texts, metric="l2", M=8, ef_construction=64,
                                     quantization="none", threads=1)
    stop = threading.Event()
    query_latencies, rows = [], []
    def read(worker):
        local_rng = np.random.default_rng(91 + worker)
        observations = []
        while not stop.is_set():
            i = int(local_rng.integers(documents))
            started = time.perf_counter()
            # Keyword result remains an invariant across replacement generations.
            found = collection.retrieve(["q"], texts=[f"document{i}"], mode="keyword", k=1)["q"]
            if not found or found[0][0] != ids[i]:
                raise ValueError("mixed reader lost a live keyword document")
            collection.retrieve(["q"], vectors=base[i:i+1], k=10, ef=64)
            observations.append(time.perf_counter() - started)
            stop.wait(.002)
        return observations
    folder = output / "collection"
    with ThreadPoolExecutor(max_workers=readers) as pool:
        workers = [pool.submit(read, worker) for worker in range(readers)]
        try:
            for cycle in range(1, cycles + 1):
                selected = np.arange((cycle - 1) * batch, cycle * batch) % documents
                versions[selected] += 1
                update_vectors = base[selected] + versions[selected, None] * np.float32(.001)
                update_texts = [f"document{i} revision{versions[i]} token{i}v{versions[i]}" for i in selected]
                started = time.perf_counter()
                collection.add([ids[i] for i in selected], update_vectors, texts=update_texts)
                update_seconds = time.perf_counter() - started
                row = {"cycle": cycle, "update_seconds": update_seconds,
                       "native_bytes": collection.index.memory_bytes, "capacity": collection.index.capacity,
                       "tombstones": collection.index.deleted_count, "text": collection.text.storage_stats, **memory()}
                if cycle % compact_every == 0 or cycle == cycles:
                    started = time.perf_counter()
                    row["compaction"] = collection.compact(shrink_capacity=True)
                    row["compact_seconds"] = time.perf_counter() - started
                    collection.save(folder)
                    loaded = ir.Collection.load(folder)
                    for i in np.linspace(0, documents - 1, min(documents, 32), dtype=int):
                        expected = base[i] + np.float32(versions[i] * .001)
                        np.testing.assert_allclose(loaded.index.get_vector(loaded._labels[ids[i]]), expected, atol=1e-6)
                        result = loaded.retrieve(["q"], texts=[f"token{i}v{versions[i]}"], mode="keyword", k=1)["q"]
                        if not result or result[0][0] != ids[i]:
                            raise ValueError("restart lost current text revision")
                    if loaded.index.capacity != documents or loaded.text.storage_stats["terms"] != loaded.text.storage_stats["live_terms"]:
                        raise ValueError("reclamation left reserved graph slots or retired vocabulary")
                    del loaded
                    collection.prune_snapshots(folder, keep=2, dry_run=False)
                    row["disk_bytes"] = sum(entry["bytes"] for entry in collection.snapshot_inventory(folder))
                    row["after"] = memory()
                    print(f"validated {cycle}/{cycles}, capacity={collection.index.capacity}", flush=True)
                rows.append(row)
                common.dump(output / "observations.json", rows)
                for worker in workers:
                    if worker.done():
                        worker.result()  # Propagate reader errors immediately.
                        raise RuntimeError("reader terminated early")
        finally:
            stop.set()
        for worker in workers:
            query_latencies.extend(worker.result())
    if not query_latencies:
        raise ValueError("no mixed reader observations")
    np.save(output / "reader_seconds.npy", np.asarray(query_latencies))
    result = {"status": "passed", "cycles": cycles, "replacements": cycles * batch,
        "reader_checks": len(query_latencies), "reader_pair_p50_ms": float(np.quantile(query_latencies, .5) * 1000),
        "reader_pair_p95_ms": float(np.quantile(query_latencies, .95) * 1000),
        "reader_pair_p99_ms": float(np.quantile(query_latencies, .99) * 1000),
        "final_text": collection.text.storage_stats, "final_capacity": collection.index.capacity,
        "final_native_bytes": collection.index.memory_bytes, "final_memory": memory(),
        "evidence_sha256": {name: common.digest(output / name) for name in ("plan.json", "observations.json", "reader_seconds.npy")}}
    common.dump(output / "complete.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--documents", type=int, default=2048)
    parser.add_argument("--cycles", type=int, default=200)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--readers", type=int, default=2)
    parser.add_argument("--compact-every", type=int, default=10)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
