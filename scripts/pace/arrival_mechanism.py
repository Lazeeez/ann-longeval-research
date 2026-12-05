"""Fixed-corpus order interventions and observed link exposure, separate from timestamp claims."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import stream_controls as common
import stream_churn as churn


def exposure_expectation(choices):
    choices = np.asarray(choices, dtype=np.float64)
    rates = np.zeros_like(choices)
    rates[1:] = choices[1:] / np.arange(1, len(choices))
    return np.cumsum(rates[::-1])[::-1] - rates


def conditional_gap(found, exact, position, density_band):
    """Newest minus oldest miss fraction, within query/rank-band/density-band matched cells."""
    n = len(position)
    per_query = []
    matched = 0
    for returned, target in zip(found, exact):
        hits = set(returned.tolist())
        table = np.zeros((2, 2, 3, 2), dtype=np.int64)
        for rank, doc in enumerate(target):
            age = int(position[doc]) * 3 // n
            if age == 1:
                continue
            table[age // 2, int(rank >= 3), density_band[doc]] += (1, int(doc not in hits))
        differences = []
        for rank_band in range(2):
            for density in range(3):
                older, newer = table[:, rank_band, density]
                if older[0] and newer[0]:
                    differences.append(newer[1] / newer[0] - older[1] / older[0])
                    matched += 1
        if differences:
            per_query.append(float(np.mean(differences)))
    return {"mean_newest_minus_oldest_miss": None if not per_query else float(np.mean(per_query)),
            "eligible_queries": len(per_query), "matched_cells": matched,
            "per_query": per_query}


def run(data, output, *, seeds=(17, 29, 43), degrees=(8, 16, 32), ef=16, k=10):
    import epzero
    from epzero import _core
    data, output = Path(data).resolve(), Path(output).resolve()
    with np.load(data) as source:
        vectors, queries = source["vectors"], source["queries"]
    common.validate(vectors, queries, k)
    if ef < k or min(degrees) < 2:
        raise ValueError("ef must be >= k and degrees >=2")
    output.mkdir(parents=True, exist_ok=False)
    n = len(vectors)
    removed = np.sort(np.random.default_rng(20261202).choice(n, int(n * .3), replace=False))
    live_after = np.setdiff1d(np.arange(n), removed)
    common.dump(output / "plan.json", {"input_sha256": common.digest(data), "native_sha256": common.digest(_core.__file__),
        "runner_sha256": common.digest(__file__), "count": n, "queries": len(queries), "seeds": list(seeds),
        "degrees": list(degrees), "orders": ["forward", "reverse", "shuffle"], "ef": ef, "k": k,
        "metric": "l2", "deleted_ids": removed.tolist(), "predictions": [
            "Under shuffled insertion, cumulative choice exposure is approximately exchangeable; measure residuals rather than assume equality.",
            "Order reversal should move arrival-related deficits with position if content alone does not explain them; null or contradictory outcomes are retained.",
            "Greater M may improve recall without uniformly reducing a conditional cohort gap."],
        "limits": ["static development corpus has no timestamps", "M changes multiple graph properties; it does not isolate pruning alone",
                   "density proxy is exact tenth-neighbor squared L2 in the full corpus", "matched cells discard queries lacking both age groups",
                   "post-delete tombstones remain; no new insertion follows deletion", "one implementation; not proof of universality"]})
    x = vectors.astype(np.float64)
    norms = np.sum(x * x, axis=1)
    density = np.empty(n)
    for start in range(0, n, 64):
        distances = np.maximum(norms[start:start+64, None] + norms[None, :] - 2 * x[start:start+64] @ x.T, 0)
        for offset, row in enumerate(distances):
            row[start + offset] = np.inf
        density[start:start+len(distances)] = np.partition(distances, min(9, n-2), axis=1)[:, min(9, n-2)]
    # Stable quantile ranks handle repeated distances deterministically.
    density_order = np.lexsort((np.arange(n), density))
    density_band = np.empty(n, dtype=np.int64)
    density_band[density_order] = np.arange(n) * 3 // n
    np.savez_compressed(output / "density.npz", distance=density, band=density_band)
    targets = {"grown": churn.exact(vectors, queries, np.arange(n), k, "l2"),
               "deleted": churn.exact(vectors, queries, live_after, k, "l2")}
    results = []
    for seed in seeds:
        for degree in degrees:
            for order in ("forward", "reverse", "shuffle"):
                sequence = np.arange(n) if order == "forward" else np.arange(n)[::-1] if order == "reverse" else np.random.default_rng(seed).permutation(n)
                position = np.empty(n, dtype=np.int64)
                position[sequence] = np.arange(n)
                index = epzero.Index(vectors.shape[1], metric="l2", max_elements=n, M=degree,
                                     ef_construction=100, seed=seed, quantization="none")
                choices, chosen = np.zeros(n, dtype=np.int64), np.zeros(n, dtype=np.int64)
                for rank, doc in enumerate(sequence):
                    index.add(vectors[doc:doc+1], labels=np.array([doc]), threads=1)
                    neighbors = np.asarray(index.neighbors(int(doc)), dtype=np.int64)
                    if np.any(position[neighbors] >= rank):
                        raise ValueError("insertion choice points to a non-earlier node")
                    choices[rank] = len(neighbors)
                    np.add.at(chosen, neighbors, 1)
                expected = exposure_expectation(choices)
                tenths = np.array_split(np.arange(n), 10)
                exposure = {"observed_by_tenth": [float(chosen[sequence[t]].mean()) for t in tenths],
                            "exchangeable_expected_by_tenth": [float(expected[t].mean()) for t in tenths]}
                for stage in ("grown", "deleted"):
                    if stage == "deleted":
                        for doc in removed:
                            index.remove(int(doc))
                    live = np.arange(n) if stage == "grown" else live_after
                    edges = [(int(src), int(dst)) for src in live for dst in index.neighbors(int(src)) if int(dst) in index]
                    pairs = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
                    indegree = np.bincount(pairs[:, 1], minlength=n)
                    later = np.bincount(pairs[position[pairs[:, 0]] > position[pairs[:, 1]], 1], minlength=n)
                    earlier = indegree - later
                    found, _ = index.search(queries, k=k, ef=ef, threads=1, rerank=0, rerank_z=0, patience=0)
                    exact = targets[stage]
                    recall = [len(set(a) & set(b)) / k for a, b in zip(found, exact)]
                    filename = f"{seed}-M{degree}-{order}-{stage}.npz"
                    np.savez_compressed(output / filename, sequence=sequence, position=position, choices=choices,
                        chosen=chosen, edges=pairs, indegree=indegree, later=later, earlier=earlier,
                        live=live, labels=found, exact=exact)
                    results.append({"seed": seed, "M": degree, "order": order, "stage": stage,
                        "recall": float(np.mean(recall)), "conditional_gap": conditional_gap(found, exact, position, density_band),
                        "exposure": exposure, "evidence": filename, "evidence_sha256": common.digest(output / filename)})
                common.dump(output / "results.json", results)
                print(f"completed {seed}/M{degree}/{order}", flush=True)
    common.dump(output / "complete.json", {"status": "passed", "rows": len(results),
        "plan_sha256": common.digest(output / "plan.json"), "results_sha256": common.digest(output / "results.json"),
        "density_sha256": common.digest(output / "density.npz")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[17, 29, 43])
    parser.add_argument("--degrees", type=int, nargs="+", default=[8, 16, 32])
    parser.add_argument("--ef", type=int, default=16)
    parser.add_argument("--k", type=int, default=10)
    run(**vars(parser.parse_args()))
