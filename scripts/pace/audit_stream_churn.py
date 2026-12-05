"""Independent replay of a completed churn pilot's targets, query results and cohort accounting.

Does not import the runner's oracle/scoring functions. Timing and native memory estimates are
not independently measured here. Input and completion hashes must match before results are read.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(data, folder):
    data, folder = Path(data), Path(folder)
    plan = json.loads((folder / "plan.json").read_text())
    completion = json.loads((folder / "complete.json").read_text())
    require(digest(data) == plan["input_sha256"], "input hash mismatch")
    for key in ("plan", "results"):
        require(digest(folder / (key + ".json")) == completion[key + "_sha256"], key + " hash mismatch")
    rows = json.loads((folder / "results.json").read_text())
    expected_keys = set(itertools.product(plan["seeds"], plan["orders"], plan["arms"],
                                         range(1, len(plan["schedule"]) + 1), plan["efs"]))
    keys = [(r["seed"], r["order"], r["arm"], r["step"], r["ef"]) for r in rows]
    require(len(keys) == len(set(keys)) and set(keys) == expected_keys and completion["rows"] == len(keys),
            "missing, duplicate or unexpected result cells")
    with np.load(data, allow_pickle=False) as source:
        x, queries = source["vectors"].astype(np.float64), source["queries"].astype(np.float64)
    require((len(x), x.shape[1], len(queries)) == (plan["count"], plan["dimension"], plan["queries"]),
            "input shape mismatch")
    expected_targets, history = {}, {}
    live, seen = set(), set()
    rng = np.random.default_rng(plan["workload_seed"])
    for step, record in enumerate(plan["schedule"], 1):
        inserted = record["insert"]
        require(len(set(inserted)) == len(inserted) and not set(inserted) & seen and
                all(0 <= doc < len(x) for doc in inserted), "invalid insertion schedule")
        seen.update(inserted)
        live.update(inserted)
        deleted = sorted(rng.choice(np.array(sorted(live)), int(len(live) * plan["delete_fraction"]), replace=False).tolist())
        require(record["delete"] == deleted, "deletion schedule differs from frozen RNG/fraction")
        live.difference_update(deleted)
        require(record["live"] == sorted(live), "live schedule mismatch")
        ids = np.array(sorted(live), dtype=np.int64)
        # Straight per-query full-live-set calculation differs from the runner's blocked oracle.
        costs = []
        vectors = x[ids]
        if plan["metric"] == "cosine":
            vectors = vectors / np.linalg.norm(vectors, axis=1)[:, None]
        for query in queries:
            if plan["metric"] == "l2":
                distance = np.square(vectors - query).sum(axis=1)
            elif plan["metric"] == "ip":
                distance = -(vectors @ query)
            elif plan["metric"] == "cosine":
                distance = 1 - vectors @ (query / np.linalg.norm(query))
            else:
                raise ValueError("unknown metric")
            costs.append(ids[np.lexsort((ids, distance))[:plan["k"]]])
        expected_targets[step], history[step] = np.asarray(costs), len(seen)
    require(seen == set(range(len(x))), "schedule does not insert the whole declared corpus")
    ranks = {}
    for seed, order in itertools.product(plan["seeds"], plan["orders"]):
        rng = np.random.default_rng(seed)
        sequence = []
        for record in plan["schedule"]:
            batch = np.array(record["insert"])
            if order == "reverse-within-batch":
                batch = batch[::-1]
            elif order == "shuffle-within-batch":
                batch = rng.permutation(batch)
            else:
                require(order == "chronological", "unknown order")
            sequence.extend(batch)
        rank = np.empty(len(x), dtype=np.int64)
        rank[np.asarray(sequence)] = np.arange(len(x))
        ranks[seed, order] = rank
    measured = {}
    for row in rows:
        seed, order, arm, step, ef = (row[k] for k in ("seed", "order", "arm", "step", "ef"))
        filename = f"{seed}-{order}-{arm}-{step}-ef{ef}.npz"
        require(row["evidence"] == filename and Path(filename).name == filename, "unexpected evidence path")
        path = folder / filename
        require(digest(path) == row["evidence_sha256"], "evidence hash mismatch")
        record = plan["schedule"][step - 1]
        require(row["live"] == len(record["live"]) and row["inserted_total"] == history[step], "population count mismatch")
        with np.load(path, allow_pickle=False) as saved:
            for key, expected in (("live_ids", record["live"]), ("deleted_ids", record["delete"]),
                                  ("exact", expected_targets[step]), ("arrival_rank", ranks[seed, order])):
                require(np.array_equal(saved[key], expected), key + " mismatch")
            require(saved["labels"].shape == expected_targets[step].shape, "returned shape mismatch")
            recall = []
            age = np.zeros((len(queries), 3, 2, 2), dtype=np.int64)
            content = np.zeros_like(age)
            for qi, found in enumerate(saved["labels"]):
                require(len(set(found)) == plan["k"] and set(found) <= set(record["live"]), "duplicate/inactive returned IDs")
                target = expected_targets[step][qi]
                recall.append(len(set(found) & set(target)) / plan["k"])
                for position, doc in enumerate(target):
                    band = int(position >= min(plan["k"], 3))
                    age[qi, ranks[seed, order][doc] * 3 // history[step], band] += (1, doc not in found)
                    content[qi, doc * 3 // len(x), band] += (1, doc not in found)
            for key, expected in (("recall", recall), ("arrival_rank_counts", age), ("content_rank_counts", content)):
                require(np.array_equal(saved[key], expected), key + " mismatch")
            require(row["recall"] == np.mean(recall), "mean recall mismatch")
            measured[seed, order, arm, step, ef] = np.asarray(recall)
        counts = row["costs"]
        require(counts["native_live"] + counts["buffer_live"] == row["live"] and
                counts["native_slots"] == counts["native_live"] + counts["native_tombstones"], "native/buffer count mismatch")
        if arm != "rebuild":
            require(counts["graph_deletes"] + counts["buffer_deletes"] == len(record["delete"]), "unaccounted deletion")
        if arm in ("compact", "compact-repair", "rebuild"):
            require(counts["native_tombstones"] == 0, "rebuild/compaction retained tombstones")
    for row in rows:
        seed, order, arm, step, ef = (row[k] for k in ("seed", "order", "arm", "step", "ef"))
        delta = (measured[seed, order, arm, step, ef] - measured[seed, order, "base", step, ef]).mean()
        require(np.isclose(delta, row["delta_vs_base"]["mean"], rtol=0, atol=1e-15), "paired delta mismatch")
    return {"status": "passed", "rows": len(rows), "query_records": len(rows) * len(queries),
            "independent_live_sets": len(expected_targets), "all_orders_share_live_sets": True,
            "audit_sha256": digest(__file__), "plan_sha256": digest(folder / "plan.json"),
            "results_sha256": digest(folder / "results.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.folder)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
