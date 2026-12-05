"""Append-only ANN comparison controls, with independent exact targets and per-query evidence.

This is an L2 protocol/execution pilot, not a paper benchmark. No settings are selected from
evaluation queries. Each arm has a separate index; all comparisons use the same live documents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import time

import numpy as np


ARMS = {
    "base": {"M": 16, "ef": 32},
    "wide-search": {"M": 16, "ef": 128},
    "more-links": {"M": 32, "ef": 32},
    "repair": {"M": 16, "ef": 32, "extra_backlinks": 8, "refine_ef": 100},
    "rebuild": {"M": 16, "ef": 32, "rebuild": "each checkpoint, shuffled live IDs"},
    "exact-buffer": {"M": 16, "ef": 32, "buffer": "current batch, previous buffer flushed before insertion"},
}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def validate(vectors, queries, k):
    if (vectors.dtype != np.float32 or queries.dtype != np.float32 or vectors.ndim != 2 or
            queries.ndim != 2 or vectors.shape[1] < 1 or queries.shape[1] != vectors.shape[1] or
            len(queries) < 2 or k < 1 or len(vectors) // 4 < k or
            not np.isfinite(vectors).all() or not np.isfinite(queries).all()):
        raise ValueError("need finite float32 vector/query matrices, matching dimensions and >=4*k documents")
    corpus_rows = {row.tobytes() for row in vectors}
    query_rows = [row.tobytes() for row in queries]
    if len(set(query_rows)) != len(query_rows) or any(row in corpus_rows for row in query_rows):
        raise ValueError("evaluation queries must be distinct and not copied corpus vectors")


def exact(vectors, queries, live, k):
    """Exhaustive squared L2 in float64, bounded document blocks, deterministic ties by ID."""
    live = np.asarray(live, dtype=np.int64)
    if len(np.unique(live)) != len(live) or np.any(live < 0) or np.any(live >= len(vectors)):
        raise ValueError("invalid live IDs")
    result = np.empty((len(queries), min(k, len(live))), dtype=np.int64)
    for qi, query in enumerate(queries):
        distances = np.empty(len(live), dtype=np.float64)
        for start in range(0, len(live), 1024):
            delta = vectors[live[start:start + 1024]].astype(np.float64) - query.astype(np.float64)
            distances[start:start + len(delta)] = np.einsum("ij,ij->i", delta, delta)
        result[qi] = live[np.lexsort((live, distances))[:k]]
    return result


def merge(vectors, query, graph_ids, buffer_ids, k):
    """Re-score the union in float64: duplicate candidates cannot consume result slots."""
    ids = np.unique(np.concatenate([np.asarray(graph_ids, dtype=np.int64), buffer_ids]))
    ids = ids[ids >= 0]  # Native padding is -1 when the graph holds fewer than k documents.
    if np.any(ids >= len(vectors)):
        raise ValueError("candidate ID outside corpus")
    return exact(vectors, np.asarray([query]), ids, k)[0]


def score(found, targets, live, arrival_rank, k):
    if found.shape != targets.shape or found.shape[1] != k:
        raise ValueError("result shape mismatch")
    allowed = set(map(int, live))
    per_query = np.zeros(len(found), dtype=np.float64)
    # [query, arrival third, exact-rank band (1..min(3,k), remainder), (targets, misses)]
    counts = np.zeros((len(found), 3, 2, 2), dtype=np.int64)
    for qi, row in enumerate(found):
        returned = set(map(int, row))
        if len(returned) != k or not returned <= allowed:
            raise ValueError("duplicate or inactive returned ID")
        hits = 0
        for rank, doc in enumerate(targets[qi]):
            hit = int(doc) in returned
            hits += hit
            cohort = min(2, int(arrival_rank[doc]) * 3 // len(live))
            counts[qi, cohort, int(rank >= min(3, k)), 0] += 1
            counts[qi, cohort, int(rank >= min(3, k)), 1] += not hit
        per_query[qi] = hits / k
    return per_query, counts


def paired_interval(candidate, baseline, seed=9107, repeats=2000):
    delta = np.asarray(candidate) - np.asarray(baseline)
    if delta.ndim != 1 or not len(delta) or not np.isfinite(delta).all():
        raise ValueError("invalid paired query scores")
    rng = np.random.default_rng(seed)
    means = np.array([delta[rng.integers(len(delta), size=len(delta))].mean() for _ in range(repeats)])
    return {"mean": float(delta.mean()), "query_bootstrap_95_percent": np.quantile(means, [.025, .975]).tolist()}


def prepare(output, n=2048, dim=32, nq=64, seed=20261202):
    if n < 40 or dim < 2 or nq < 2:
        raise ValueError("pilot dimensions too small")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(8, dim)).astype(np.float32)
    # Sorted topic blocks deliberately stress chronology; this is not evidence about real streams.
    topics = np.arange(n) * 8 // n
    vectors = (centers[topics] + rng.normal(scale=.8, size=(n, dim))).astype(np.float32)
    queries = (centers[rng.integers(8, size=nq)] + rng.normal(scale=.8, size=(nq, dim))).astype(np.float32)
    with output.open("xb") as stream:
        np.savez(stream, vectors=vectors, queries=queries)
    return {"path": str(output), "sha256": digest(output), "seed": seed, "synthetic": True}


def run(data, output, *, seeds=(17, 29, 43), orders=("appended", "reversed", "shuffled"), k=10):
    import epzero
    from epzero import _core

    data, output = Path(data).resolve(), Path(output).resolve()
    with np.load(data, allow_pickle=False) as source:
        vectors, queries = source["vectors"], source["queries"]
    validate(vectors, queries, k)
    if not seeds or len(set(seeds)) != len(seeds) or any(s < 0 for s in seeds):
        raise ValueError("need distinct nonnegative seeds")
    if not orders or len(set(orders)) != len(orders) or not set(orders) <= {"appended", "reversed", "shuffled"}:
        raise ValueError("invalid orders")
    output.mkdir(parents=True, exist_ok=False)
    n, dim = vectors.shape
    plan = {"schema": 1, "scope": "append-only L2 execution pilot; no deletions or query adaptation",
            "input_sha256": digest(data), "runner_sha256": digest(__file__), "arms": ARMS,
            "seeds": list(seeds), "orders": list(orders), "k": k, "checkpoints": 4,
            "n": n, "dim": dim, "queries": len(queries), "ef_construction": 100, "threads": 1,
            "epzero_version": epzero.__version__, "native_sha256": digest(_core.__file__),
            "platform": platform.platform(), "numpy": np.__version__,
            "limits": ["local Python-inclusive latency, no warmup, not publication performance",
                       "native memory_bytes plus buffer arrays, excludes process and allocator overhead",
                       "query bootstrap conditional on this corpus/seed, not across-seed uncertainty",
                       "exact targets use ID tie-breaking; native tie order can differ",
                       "all settings fixed; no held-out selection, no published competitor included"]}
    dump(output / "plan.json", plan)  # Record design before any index construction/evaluation.
    rows = []
    for seed in seeds:
        for order in orders:
            ids = np.arange(n, dtype=np.int64)
            if order == "reversed":
                ids = ids[::-1].copy()
            elif order == "shuffled":
                ids = np.random.default_rng(seed).permutation(ids)
            arrival_rank = np.empty(n, dtype=np.int64)
            arrival_rank[ids] = np.arange(n)
            batches = np.array_split(ids, 4)
            live_sets = [np.concatenate(batches[:i + 1]) for i in range(4)]
            targets = [exact(vectors, queries, live, k) for live in live_sets]
            controls = {}
            for arm, config in ARMS.items():
                def make_index():
                    return epzero.Index(dim, metric="l2", max_elements=n, M=config["M"],
                                        ef_construction=100, seed=seed, quantization="none",
                                        extra_backlinks=config.get("extra_backlinks", 0))
                started = time.perf_counter()
                index = make_index()
                allocation_seconds = time.perf_counter() - started
                previous_buffer = np.empty(0, dtype=np.int64)
                for step, (batch, live, target) in enumerate(zip(batches, live_sets, targets), 1):
                    insert_seconds = maintenance_seconds = 0.0
                    peak_native_bytes = int(index.memory_bytes)
                    buffer_ids = np.empty(0, dtype=np.int64)
                    refined = 0
                    if arm == "rebuild":
                        started = time.perf_counter()
                        replacement = make_index()
                        rebuild_ids = np.random.default_rng(seed + step * 1009).permutation(live)
                        replacement.add(np.ascontiguousarray(vectors[rebuild_ids]), labels=rebuild_ids, threads=1)
                        peak_native_bytes = int(index.memory_bytes + replacement.memory_bytes)
                        index = replacement
                        maintenance_seconds = time.perf_counter() - started
                    else:
                        insert_ids = previous_buffer if arm == "exact-buffer" else batch
                        started = time.perf_counter()
                        if len(insert_ids):
                            index.add(np.ascontiguousarray(vectors[insert_ids]), labels=insert_ids, threads=1)
                        if arm == "exact-buffer":
                            buffer_ids = batch.copy()
                            buffer_vectors = np.ascontiguousarray(vectors[buffer_ids])
                            previous_buffer = buffer_ids
                        insert_seconds = time.perf_counter() - started
                        if arm == "repair" and step > 1:
                            started = time.perf_counter()
                            refined = index.refine_links(threads=1, ef=config["refine_ef"], first=len(live) - len(batch))
                            maintenance_seconds = time.perf_counter() - started
                    found = np.empty((len(queries), k), dtype=np.int64)
                    seconds = np.empty(len(queries), dtype=np.float64)
                    for qi in np.random.default_rng(seed + step).permutation(len(queries)):
                        started = time.perf_counter()
                        graph_ids = np.empty(0, dtype=np.int64)
                        if len(index):
                            labels, _ = index.search(queries[qi:qi + 1], k=k, ef=config["ef"],
                                                     rerank=0, rerank_z=0, patience=0, threads=1)
                            graph_ids = labels[0]
                        if arm == "exact-buffer":
                            # Scan the separately stored recent vectors, then rank the candidate union.
                            nearest = exact(buffer_vectors, queries[qi:qi + 1], np.arange(len(buffer_ids)), k)[0]
                            found[qi] = merge(vectors, queries[qi], graph_ids, buffer_ids[nearest], k)
                        else:
                            found[qi] = graph_ids
                        seconds[qi] = time.perf_counter() - started
                    recall, counts = score(found, target, live, arrival_rank, k)
                    if arm == "base":
                        controls[step] = recall.copy()
                    name = f"{seed}-{order}-{arm}-{step}.npz"
                    np.savez_compressed(output / name, labels=found, exact=target, recall=recall,
                                        query_seconds=seconds, cohort_rank_counts=counts, live_ids=live,
                                        arrival_rank=arrival_rank)
                    native_bytes = int(index.memory_bytes)
                    row = {"seed": seed, "order": order, "arm": arm, "step": step, "live": len(live),
                           "recall": float(recall.mean()), "delta_vs_base": paired_interval(recall, controls[step]),
                           "insert_seconds": insert_seconds, "maintenance_seconds": maintenance_seconds,
                           "initial_allocation_seconds": allocation_seconds if step == 1 else 0.0,
                           "refined_nodes": int(refined), "native_bytes": native_bytes,
                           "peak_native_bytes_lower_bound": max(peak_native_bytes, native_bytes),
                           "buffer_bytes": int(buffer_ids.nbytes + buffer_vectors.nbytes) if arm == "exact-buffer" else 0,
                           "query_median_ms": float(np.median(seconds) * 1000),
                           "query_p95_ms": float(np.quantile(seconds, .95) * 1000),
                           "evidence": name, "evidence_sha256": digest(output / name)}
                    rows.append(row)
                    dump(output / "results.json", rows)
                print(f"completed seed={seed} order={order} arm={arm}", flush=True)
    dump(output / "complete.json", {"rows": len(rows), "results_sha256": digest(output / "results.json"),
                                    "plan_sha256": digest(output / "plan.json")})
    return {"rows": len(rows), "output": str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("output", type=Path)
    for name, default in (("n", 2048), ("dim", 32), ("nq", 64)):
        p.add_argument("--" + name, type=int, default=default)
    p = commands.add_parser("run")
    p.add_argument("data", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seeds", nargs="+", type=int, default=[17, 29, 43])
    p.add_argument("--orders", nargs="+", choices=["appended", "reversed", "shuffled"], default=["appended", "reversed", "shuffled"])
    p.add_argument("--k", type=int, default=10)
    args = vars(parser.parse_args())
    command = args.pop("command")
    print(json.dumps(prepare(**args) if command == "prepare" else run(**args), indent=2))


if __name__ == "__main__":
    main()
