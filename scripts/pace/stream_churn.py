"""Deletion-aware comparison pilot with fixed live sets and an explicit search-effort grid.

Orders permute within arrival batches, preserving documents and deletion schedules at every
checkpoint. Results are exploratory; local Python timings are not publication performance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import time

import numpy as np

import stream_controls as common


ARMS = {
    "base": {"M": 16},
    "more-links": {"M": 32},
    "repair": {"M": 16, "extra_backlinks": 8, "refine_ef": 100},
    "compact": {"M": 16, "compact": True},
    "compact-repair": {"M": 16, "extra_backlinks": 8, "refine_ef": 100, "compact": True},
    "rebuild": {"M": 16, "rebuild": True},
    "exact-buffer": {"M": 16, "buffer": True},
}
ORDERS = ("chronological", "reverse-within-batch", "shuffle-within-batch")


def distances(vectors, query, metric):
    x, q = np.asarray(vectors, dtype=np.float64), np.asarray(query, dtype=np.float64)
    if metric == "l2":
        delta = x - q
        return np.einsum("ij,ij->i", delta, delta)
    if metric == "ip":
        return -(x @ q)
    if metric == "cosine":
        denominator = np.linalg.norm(x, axis=1) * np.linalg.norm(q)
        if np.any(denominator == 0):
            raise ValueError("cosine requires nonzero vectors")
        return 1 - (x @ q) / denominator
    raise ValueError("unknown metric")


def exact(vectors, queries, live, k, metric):
    live = np.asarray(live, dtype=np.int64)
    if len(set(live)) != len(live) or np.any(live < 0) or np.any(live >= len(vectors)):
        raise ValueError("invalid live IDs")
    result = np.empty((len(queries), min(k, len(live))), dtype=np.int64)
    for qi, query in enumerate(queries):
        costs = np.empty(len(live), dtype=np.float64)
        for start in range(0, len(live), 1024):
            ids = live[start:start + 1024]
            costs[start:start + len(ids)] = distances(vectors[ids], query, metric)
        result[qi] = live[np.lexsort((live, costs))[:k]]
    return result


def schedule(n, *, fraction, workload_seed, steps=4, batch_ends=None):
    if not 0 <= fraction < 1 or steps < 1:
        raise ValueError("invalid deletion fraction or step count")
    rng = np.random.default_rng(workload_seed)
    live, records = set(), []
    if batch_ends is None:
        batches = np.array_split(np.arange(n, dtype=np.int64), steps)
    else:
        if (not batch_ends or any(type(v) is not int for v in batch_ends)
                or batch_ends[-1] != n or any(a >= b for a, b in zip([0] + batch_ends, batch_ends))):
            raise ValueError("batch ends must be increasing positive integers ending at n")
        batches = np.split(np.arange(n, dtype=np.int64), batch_ends[:-1])
    for batch in batches:
        live.update(map(int, batch))
        deleted = np.sort(rng.choice(np.array(sorted(live)), int(len(live) * fraction), replace=False))
        live.difference_update(map(int, deleted))
        records.append({"insert": batch, "delete": deleted, "live": np.array(sorted(live), dtype=np.int64)})
    return records


def insertion_order(records, order, seed):
    rng = np.random.default_rng(seed)
    batches = []
    for record in records:
        batch = record["insert"].copy()
        if order == "reverse-within-batch":
            batch = batch[::-1].copy()
        elif order == "shuffle-within-batch":
            batch = rng.permutation(batch)
        elif order != "chronological":
            raise ValueError("unknown insertion order")
        batches.append(batch)
    return batches


def score(found, targets, live, arrival_rank, inserted, corpus_size):
    if found.shape != targets.shape:
        raise ValueError("result shape mismatch")
    k = targets.shape[1]
    allowed = set(map(int, live))
    recall = np.empty(len(found), dtype=np.float64)
    arrival = np.zeros((len(found), 3, 2, 2), dtype=np.int64)
    content = np.zeros_like(arrival)
    for qi, row in enumerate(found):
        returned = set(map(int, row))
        if len(returned) != k or not returned <= allowed:
            raise ValueError("duplicate or inactive returned ID")
        hits = 0
        for rank, doc in enumerate(targets[qi]):
            if int(doc) not in allowed or not 0 <= arrival_rank[doc] < inserted:
                raise ValueError("invalid target or arrival history")
            missed = int(doc) not in returned
            hits += not missed
            band = int(rank >= min(k, 3))
            age_group = int(arrival_rank[doc]) * 3 // inserted
            content_group = int(doc) * 3 // corpus_size
            arrival[qi, age_group, band] += (1, missed)
            content[qi, content_group, band] += (1, missed)
        recall[qi] = hits / k
    return recall, arrival, content


class Arm:
    """One graph and optional current-batch buffer; labels are immutable corpus row IDs."""
    def __init__(self, vectors, metric, seed, name):
        import epzero
        self.vectors, self.metric, self.seed, self.name = vectors, metric, seed, name
        self.config = ARMS[name]
        self.factory = lambda: epzero.Index(vectors.shape[1], metric=metric, max_elements=len(vectors),
            M=self.config["M"], ef_construction=100, seed=seed, quantization="none",
            extra_backlinks=self.config.get("extra_backlinks", 0))
        self.index = self.factory()
        self.graph_live = set()
        self.buffer = np.empty(0, dtype=np.int64)
        self.buffer_vectors = np.empty((0, vectors.shape[1]), dtype=np.float32)
        self.slots = 0

    def update(self, batch, deleted, live, step):
        started = time.perf_counter()
        peak = int(self.index.memory_bytes)
        insert_seconds = delete_seconds = maintenance_seconds = 0.0
        first = self.slots  # Native physical slots include tombstones, unlike len(index).
        refined = graph_deletes = buffer_deletes = 0
        if self.name == "rebuild":
            clock = time.perf_counter()
            replacement = self.factory()
            ids = np.random.default_rng(self.seed + 1009 * step).permutation(live)
            replacement.add(np.ascontiguousarray(self.vectors[ids]), labels=ids, threads=1)
            peak = int(self.index.memory_bytes + replacement.memory_bytes)
            self.index = replacement
            self.graph_live, self.slots = set(map(int, live)), len(live)
            maintenance_seconds = time.perf_counter() - clock
        else:
            clock = time.perf_counter()
            insert_ids = self.buffer if self.config.get("buffer") else batch
            if len(insert_ids):
                self.index.add(np.ascontiguousarray(self.vectors[insert_ids]), labels=insert_ids, threads=1)
                self.graph_live.update(map(int, insert_ids))
                self.slots += len(insert_ids)
            if self.config.get("buffer"):
                self.buffer = batch.copy()
            insert_seconds = time.perf_counter() - clock
            clock = time.perf_counter()
            deleted_set = set(map(int, deleted))
            for doc in deleted:
                if int(doc) in self.graph_live:
                    if not self.index.remove(int(doc)):
                        raise ValueError("native graph missed a scheduled deletion")
                    self.graph_live.remove(int(doc))
                    graph_deletes += 1
            if self.config.get("buffer"):
                retained = [int(doc) for doc in self.buffer if int(doc) not in deleted_set]
                buffer_deletes = len(self.buffer) - len(retained)
                self.buffer = np.array(retained, dtype=np.int64)
                self.buffer_vectors = np.ascontiguousarray(self.vectors[self.buffer])
            if graph_deletes + buffer_deletes != len(deleted):
                raise ValueError("scheduled deletion was not applied")
            delete_seconds = time.perf_counter() - clock
            clock = time.perf_counter()
            if self.config.get("compact"):
                replacement = self.index.compact(threads=1)
                peak = int(self.index.memory_bytes + replacement.memory_bytes)
                self.index, self.slots = replacement, len(live)
            if "refine_ef" in self.config and step > 1:
                # Compaction renumbers native slots; explicitly refine all survivors in that arm.
                refined = self.index.refine_links(threads=1, ef=self.config["refine_ef"],
                                                  first=0 if self.config.get("compact") else first)
            maintenance_seconds = time.perf_counter() - clock
        update_seconds = time.perf_counter() - started
        if self.graph_live & set(map(int, self.buffer)) or self.graph_live | set(map(int, self.buffer)) != set(map(int, live)):
            raise ValueError("graph/buffer partition does not equal live corpus")
        if len(self.index) != len(self.graph_live):
            raise ValueError("native live count mismatch")
        if self.index.deleted_count != self.slots - len(self.index):
            raise ValueError("native physical-slot accounting mismatch")
        return {"update_seconds": update_seconds, "insert_seconds": insert_seconds,
                "delete_seconds": delete_seconds, "maintenance_seconds": maintenance_seconds,
                "refined_nodes": int(refined), "refine_first_slot": 0 if self.config.get("compact") else first,
                "native_slots": self.slots, "native_live": len(self.index),
                "native_tombstones": int(self.index.deleted_count), "graph_deletes": graph_deletes,
                "buffer_deletes": buffer_deletes, "buffer_live": len(self.buffer),
                "buffer_bytes": int(self.buffer.nbytes + self.buffer_vectors.nbytes),
                "native_bytes": int(self.index.memory_bytes), "native_capacity": self.index.capacity,
                "peak_native_bytes_lower_bound": max(peak, int(self.index.memory_bytes))}

    def search(self, query, k, ef):
        graph = np.empty(0, dtype=np.int64)
        if len(self.index):
            labels, _ = self.index.search(query[None, :], k=k, ef=ef, rerank=0, rerank_z=0,
                                          patience=0, threads=1)
            graph = labels[0][labels[0] >= 0]
        if not self.config.get("buffer"):
            return graph
        recent = exact(self.buffer_vectors, query[None, :], np.arange(len(self.buffer)), k, self.metric)[0]
        candidates = np.concatenate([graph, self.buffer[recent]])
        return exact(self.vectors, query[None, :], candidates, k, self.metric)[0]


def run(data, output, *, metric="l2", fraction=.3, seeds=(17, 29, 43), orders=ORDERS,
        efs=(32, 128), k=10, workload_seed=20261202):
    import epzero
    from epzero import _core
    data, output = Path(data).resolve(), Path(output).resolve()
    with np.load(data, allow_pickle=False) as source:
        vectors, queries = source["vectors"], source["queries"]
    common.validate(vectors, queries, k)
    if metric not in ("l2", "ip", "cosine"):
        raise ValueError("unknown metric")
    if metric == "cosine" and (np.any(np.linalg.norm(vectors.astype(np.float64), axis=1) == 0) or
                                np.any(np.linalg.norm(queries.astype(np.float64), axis=1) == 0)):
        raise ValueError("cosine requires nonzero vectors")
    if not seeds or len(set(seeds)) != len(seeds) or any(s < 0 for s in seeds):
        raise ValueError("invalid seeds")
    if not orders or len(set(orders)) != len(orders) or not set(orders) <= set(ORDERS):
        raise ValueError("invalid orders")
    if not efs or len(set(efs)) != len(efs) or any(ef < k for ef in efs):
        raise ValueError("search widths must be distinct and >= k")
    records = schedule(len(vectors), fraction=fraction, workload_seed=workload_seed)
    if any(len(record["live"]) < k for record in records):
        raise ValueError("deletions leave fewer than k live documents")
    output.mkdir(parents=True, exist_ok=False)
    plan = {"schema": 1, "kind": "deletion-aware execution pilot", "metric": metric,
            "delete_fraction": fraction, "workload_seed": workload_seed, "seeds": list(seeds),
            "orders": list(orders), "efs": list(efs), "k": k, "arms": ARMS,
            "count": len(vectors), "dimension": vectors.shape[1], "queries": len(queries),
            "input_sha256": common.digest(data), "runner_sha256": common.digest(__file__),
            "helper_sha256": common.digest(common.__file__), "native_sha256": common.digest(_core.__file__),
            "epzero_version": epzero.__version__, "platform": platform.platform(), "numpy": np.__version__,
            "schedule": [{key: value.tolist() for key, value in record.items()} for record in records],
            "limits": ["within-batch permutations only, not reversal of the real stream",
                       "random deletions from the post-insert live set; no reinserted IDs",
                       "fixed content thirds; arrival thirds use all historical insertions at each checkpoint",
                       "compact-repair refines all survivors; repair refines only newly inserted physical slots",
                       "exact buffer is Python; latency includes scan/merge and no warmup",
                       "update costs are shared across ef rows; do not sum them across search widths",
                       "native memory excludes process overhead; compaction retains configured capacity",
                       "float64 exact metric can disagree at float32 boundary ties",
                       "bootstrap conditions on a corpus/seed; this is not a matched-cost efficacy result"]}
    common.dump(output / "plan.json", plan)
    targets = [exact(vectors, queries, r["live"], k, metric) for r in records]
    results = []
    for seed in seeds:
        for order in orders:
            batches = insertion_order(records, order, seed)
            rank = np.empty(len(vectors), dtype=np.int64)
            rank[np.concatenate(batches)] = np.arange(len(vectors))
            baseline = {}
            for name in ARMS:
                clock = time.perf_counter()
                arm = Arm(vectors, metric, seed, name)
                initial_seconds = time.perf_counter() - clock
                inserted = 0
                for step, (record, batch, target) in enumerate(zip(records, batches, targets), 1):
                    inserted += len(batch)
                    costs = arm.update(batch, record["delete"], record["live"], step)
                    for ef in efs:
                        found = np.empty((len(queries), k), dtype=np.int64)
                        seconds = np.empty(len(queries), dtype=np.float64)
                        for qi in np.random.default_rng(seed + step).permutation(len(queries)):
                            clock = time.perf_counter()
                            found[qi] = arm.search(queries[qi], k, ef)
                            seconds[qi] = time.perf_counter() - clock
                        recall, arrival, content = score(found, target, record["live"], rank, inserted, len(vectors))
                        if name == "base":
                            baseline[step, ef] = recall
                        filename = f"{seed}-{order}-{name}-{step}-ef{ef}.npz"
                        np.savez_compressed(output / filename, labels=found, exact=target, recall=recall,
                            query_seconds=seconds, arrival_rank_counts=arrival, content_rank_counts=content,
                            arrival_rank=rank, live_ids=record["live"], deleted_ids=record["delete"])
                        results.append({"seed": seed, "order": order, "arm": name, "step": step, "ef": ef,
                            "live": len(record["live"]), "inserted_total": inserted, "costs": costs,
                            "initial_allocation_seconds": initial_seconds if step == 1 else 0,
                            "recall": float(recall.mean()), "delta_vs_base": common.paired_interval(recall, baseline[step, ef]),
                            "query_median_ms": float(np.median(seconds) * 1000),
                            "query_p95_ms": float(np.quantile(seconds, .95) * 1000),
                            "evidence": filename, "evidence_sha256": common.digest(output / filename)})
                    common.dump(output / "results.json", results)
                print(f"completed seed={seed} order={order} arm={name}", flush=True)
    common.dump(output / "complete.json", {"rows": len(results), "plan_sha256": common.digest(output / "plan.json"),
                                         "results_sha256": common.digest(output / "results.json")})
    return {"rows": len(results), "output": str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--metric", choices=["l2", "ip", "cosine"], default="l2")
    parser.add_argument("--fraction", type=float, default=.3)
    parser.add_argument("--seeds", nargs="+", type=int, default=[17, 29, 43])
    parser.add_argument("--orders", nargs="+", choices=ORDERS, default=ORDERS)
    parser.add_argument("--efs", nargs="+", type=int, default=[32, 128])
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--workload-seed", type=int, default=20261202)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))


if __name__ == "__main__":
    main()
