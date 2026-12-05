"""Audit saved graph counts, exact targets and matched-cell gaps without importing the runner."""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np

from audit_stream_churn import digest, require


def audit(data, folder):
    data, folder = Path(data), Path(folder)
    plan = json.loads((folder / "plan.json").read_text())
    completion = json.loads((folder / "complete.json").read_text())
    require(completion["status"] == "passed" and digest(data) == plan["input_sha256"], "input/completion mismatch")
    for name in ("plan", "results"):
        require(digest(folder / f"{name}.json") == completion[f"{name}_sha256"], "metadata hash mismatch")
    require(digest(folder / "density.npz") == completion["density_sha256"], "density hash mismatch")
    rows = json.loads((folder / "results.json").read_text())
    keys = [(r["seed"], r["M"], r["order"], r["stage"]) for r in rows]
    expected = set(itertools.product(plan["seeds"], plan["degrees"], plan["orders"], ("grown", "deleted")))
    require(len(keys) == len(set(keys)) == completion["rows"] and set(keys) == expected, "incomplete grid")
    with np.load(data) as arrays:
        x, q = arrays["vectors"].astype(np.float64), arrays["queries"].astype(np.float64)
    n, k = len(x), plan["k"]
    with np.load(folder / "density.npz") as saved:
        density, bands = saved["distance"], saved["band"]
    # Independent squared-difference density calculation, without the runner's dot-product identity.
    checked_density = np.empty(n)
    for i, vector in enumerate(x):
        distances = np.square(x - vector).sum(axis=1)
        distances[i] = np.inf
        checked_density[i] = np.sort(distances)[min(9, n-2)]
    require(np.allclose(density, checked_density, rtol=1e-10, atol=1e-8), "density distance mismatch")
    expected_bands = np.empty(n, dtype=np.int64)
    expected_bands[np.lexsort((np.arange(n), checked_density))] = np.arange(n) * 3 // n
    require(np.array_equal(bands, expected_bands), "density band mismatch")
    removed = np.sort(np.random.default_rng(20261202).choice(n, int(n*.3), replace=False))
    require(np.array_equal(removed, plan["deleted_ids"]), "deletion schedule mismatch")
    live_sets = {"grown": np.arange(n), "deleted": np.setdiff1d(np.arange(n), removed)}
    targets = {}
    for stage, ids in live_sets.items():
        targets[stage] = np.array([ids[np.lexsort((ids, np.square(x[ids]-query).sum(axis=1)))[:k]] for query in q])
    for row in rows:
        filename = f"{row['seed']}-M{row['M']}-{row['order']}-{row['stage']}.npz"
        require(row["evidence"] == filename and digest(folder / filename) == row["evidence_sha256"], "evidence mismatch")
        with np.load(folder / filename) as saved:
            sequence = np.arange(n) if row["order"] == "forward" else np.arange(n)[::-1] if row["order"] == "reverse" else np.random.default_rng(row["seed"]).permutation(n)
            rank = np.empty(n, dtype=int)
            rank[sequence] = np.arange(n)
            require(np.array_equal(sequence, saved["sequence"]) and np.array_equal(rank, saved["position"]), "order mismatch")
            live = live_sets[row["stage"]]
            require(np.array_equal(live, saved["live"]), "live mismatch")
            edges = saved["edges"]
            require(edges.ndim == 2 and edges.shape[1] == 2 and np.isin(edges, live).all(), "invalid edges")
            require(len(set(map(tuple, edges.tolist()))) == len(edges) and np.all(edges[:, 0] != edges[:, 1]), "duplicate/self edge")
            counts = np.zeros((n, 2), dtype=int)
            for src, dst in edges:
                counts[dst, int(rank[src] > rank[dst])] += 1
            require(np.array_equal(counts[:, 0], saved["earlier"]) and np.array_equal(counts[:, 1], saved["later"])
                    and np.array_equal(counts.sum(axis=1), saved["indegree"]), "edge accounting mismatch")
            require(saved["choices"].sum() == saved["chosen"].sum(), "exposure total mismatch")
            target = targets[row["stage"]]
            require(np.array_equal(target, saved["exact"]), "exact target mismatch")
            labels = saved["labels"]
            require(labels.shape == target.shape and np.isin(labels, live).all(), "invalid query labels")
            recalls, gaps, matched = [], [], 0
            for returned, truth in zip(labels, target):
                found = set(returned.tolist())
                require(len(found) == k, "duplicate query labels")
                recalls.append(len(found & set(truth.tolist()))/k)
                cells = {}
                for j, doc in enumerate(truth):
                    age = rank[doc]*3//n
                    if age == 1: continue
                    key = (j >= 3, int(bands[doc]))
                    cells.setdefault(key, {0: [], 2: []})[age].append(int(doc not in found))
                differences = [np.mean(v[2])-np.mean(v[0]) for v in cells.values() if v[0] and v[2]]
                if differences:
                    gaps.append(float(np.mean(differences)))
                    matched += len(differences)
            require(np.isclose(np.mean(recalls), row["recall"], atol=1e-12), "recall mismatch")
            report = row["conditional_gap"]
            require(report["eligible_queries"] == len(gaps) and report["matched_cells"] == matched and
                    np.allclose(report["per_query"], gaps, atol=1e-12), "conditional gap mismatch")
            require(report["mean_newest_minus_oldest_miss"] is None if not gaps else
                    np.isclose(report["mean_newest_minus_oldest_miss"], np.mean(gaps), atol=1e-12), "mean gap mismatch")
    return {"status": "passed", "rows": len(rows), "query_records": len(rows)*len(q),
            "plan_sha256": digest(folder / "plan.json"), "limits": ["saved adjacency consistency, not an independent graph rebuild",
            "exposure per-node history is not independently replayed", "no causal conclusion follows from this audit"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.folder)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result))
