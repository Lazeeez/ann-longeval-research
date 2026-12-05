"""Independent exact-result audit and calibration-only width selection for stream_budget.

Does not import the runner or its oracle. Timings/RSS are checked structurally, not remeasured.
"""
import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np

from audit_stream_churn import digest, require


def check_costs(costs, *, live, deleted, dimensions, step, arm):
    durations = ('update_seconds', 'insert_seconds', 'delete_seconds', 'maintenance_seconds', 'initial_allocation_seconds')
    for key in durations:
        value = costs[key]
        require(type(value) in (int, float) and math.isfinite(value) and value >= 0, 'invalid cost duration: ' + key)
    require(sum(costs[k] for k in durations[1:4]) <= costs['update_seconds'] + 1e-9, 'update cost excludes measured phases')
    require(step == 1 or costs['initial_allocation_seconds'] == 0, 'allocation cost counted more than once')
    counts = ('refined_nodes', 'refine_first_slot', 'native_slots', 'native_live', 'native_tombstones',
              'graph_deletes', 'buffer_deletes', 'buffer_live', 'buffer_bytes', 'native_bytes',
              'native_capacity', 'peak_native_bytes_lower_bound')
    for key in counts:
        require(type(costs[key]) is int and costs[key] >= 0, 'invalid storage count: ' + key)
    require(costs['native_live'] + costs['buffer_live'] == live, 'graph/buffer live count mismatch')
    require(costs['native_slots'] == costs['native_live'] + costs['native_tombstones'], 'native slot accounting mismatch')
    require(costs['native_capacity'] >= costs['native_slots'], 'native capacity below physical slots')
    require(costs['buffer_bytes'] == costs['buffer_live'] * (8 + 4 * dimensions), 'buffer memory accounting mismatch')
    require(costs['peak_native_bytes_lower_bound'] >= costs['native_bytes'], 'peak native memory below current')
    require(arm == 'exact-buffer' or costs['buffer_live'] == 0, 'unexpected buffer')
    require(costs['graph_deletes'] + costs['buffer_deletes'] == (0 if arm == 'rebuild' else deleted), 'deletion accounting mismatch')
    require(arm not in ('rebuild', 'compact', 'compact-repair') or costs['native_tombstones'] == 0, 'rebuild retained tombstones')
    memory = costs['process_memory']
    values = [memory['rss_bytes'], memory['peak_rss_bytes']]
    require(all(v is None for v in values) or
            all(type(v) is int and v > 0 for v in values) and values[1] >= values[0], 'invalid process memory')


def audit(data, folder):
    data, folder = Path(data), Path(folder)
    plan = json.loads((folder / "plan.json").read_text())
    complete = json.loads((folder / "complete.json").read_text())
    require(complete["status"] == "passed" and complete["plan_sha256"] == digest(folder / "plan.json"), "plan mismatch")
    require(plan["input_sha256"] == digest(data), "input mismatch")
    with np.load(data) as source:
        x, queries = source["vectors"].astype(np.float64), source["queries"].astype(np.float64)
    require(x.shape == (plan["count"], plan["dimensions"]) and len(queries) == plan["queries"], "shape mismatch")
    calibration, evaluation = plan["calibration_query_ids"], plan["evaluation_query_ids"]
    require(calibration == list(range(len(queries) // 2)) and evaluation == list(range(len(queries) // 2, len(queries))), "query split mismatch")
    require(not ({q.tobytes() for q in queries[calibration]} & {q.tobytes() for q in queries[evaluation]}), "query split overlap")
    rng = np.random.default_rng(plan["workload_seed"])
    ends = plan.get("batch_ends")
    if ends is None:
        batches = np.array_split(np.arange(len(x)), 4)
    else:
        require(isinstance(ends, list) and len(ends) > 0 and all(type(e) is int for e in ends)
                and ends[-1] == len(x) and all(a < b for a, b in zip([0] + ends, ends)), "invalid arrival boundaries")
        batches = [np.arange(a, b) for a, b in zip([0] + ends[:-1], ends)]
    live, targets, live_sets, deleted_counts = set(), {}, {}, {}
    for step, batch in enumerate(batches, 1):
        live.update(batch.tolist())
        deleted = rng.choice(np.array(sorted(live)), int(len(live) * plan["fraction"]), replace=False)
        live.difference_update(deleted.tolist())
        deleted_counts[step] = len(deleted)
        ids = np.array(sorted(live))
        live_sets[step] = ids
        nearest = []
        vectors = x[ids]
        for q in queries:
            if plan["metric"] == "l2":
                distances = np.square(vectors - q).sum(axis=1)
            elif plan["metric"] == "ip":
                distances = -(vectors @ q)
            elif plan["metric"] == "cosine":
                norms = np.linalg.norm(vectors, axis=1) * np.linalg.norm(q)
                require(np.all(norms > 0), "zero cosine vector")
                distances = 1 - (vectors @ q) / norms
            else:
                raise ValueError("unknown metric")
            nearest.append(ids[np.lexsort((ids, distances))[:plan["k"]]])
        targets[step] = nearest
    all_rows, selections = [], []
    cases = list(itertools.product(plan["seeds"], plan["orders"], plan["arms"]))
    require(complete["cases"] == len(cases), "case count mismatch")
    for seed, order, arm in cases:
        case = folder / f"{seed}-{order}-{arm}"
        receipt = json.loads((case / "complete.json").read_text())
        require(receipt["status"] == "passed" and receipt["rows_sha256"] == digest(case / "rows.json"), "case receipt mismatch")
        rows = json.loads((case / "rows.json").read_text())
        keys = [(row["step"], row["ef"]) for row in rows]
        require(len(keys) == len(set(keys)) == receipt["rows"] and set(keys) == set(itertools.product(range(1, len(batches)+1), plan["efs"])), "missing or duplicate cells")
        costs = {}
        case_rows = []
        for row in rows:
            step, ef = row["step"], row["ef"]
            check_costs(row['costs'], live=len(live_sets[step]), deleted=deleted_counts[step],
                        dimensions=plan['dimensions'], step=step, arm=arm)
            if step in costs:
                require(costs[step] == row["costs"], "duplicated update costs disagree")
            costs[step] = row["costs"]
            filename = f"step{step}-ef{ef}.npz"
            require(row["evidence"] == filename and digest(case / filename) == row["evidence_sha256"], "evidence mismatch")
            with np.load(case / filename) as raw:
                labels, seconds = raw["labels"], raw["seconds"]
                require(np.array_equal(raw["live"], live_sets[step]), "live set mismatch")
                require(labels.shape == (len(queries), plan["k"]), "returned shape mismatch")
                require(seconds.shape == (plan["repetitions"], len(queries)) and np.isfinite(seconds).all() and np.all(seconds >= 0), "invalid timings")
                recall = []
                allowed = set(live_sets[step].tolist())
                for qi, returned in enumerate(labels):
                    returned = set(returned.tolist())
                    require(len(returned) == plan["k"] and returned <= allowed, "duplicate/inactive returned label")
                    recall.append(len(returned & set(targets[step][qi])) / plan["k"])
                recall = np.asarray(recall)
                summary = {"seed": seed, "order": order, "arm": arm, "step": step, "ef": ef,
                    "calibration_recall": float(recall[calibration].mean()), "evaluation_recall": float(recall[evaluation].mean()),
                    "calibration_median_ms": float(np.median(seconds[:, calibration]) * 1000),
                    "evaluation_median_ms": float(np.median(seconds[:, evaluation]) * 1000),
                    "evaluation_p95_ms": float(np.quantile(seconds[:, evaluation], .95) * 1000), "costs": row["costs"]}
                case_rows.append(summary)
        all_rows.extend(case_rows)
        for step, target in itertools.product(range(1, len(batches)+1), plan["targets"]):
            eligible = [r for r in case_rows if r["step"] == step and r["calibration_recall"] >= target]
            chosen = min(eligible, key=lambda r: (r["calibration_median_ms"], r["ef"])) if eligible else None
            selections.append({"seed": seed, "order": order, "arm": arm, "step": step, "target": target,
                "selected_ef": None if chosen is None else chosen["ef"],
                "evaluation_recall": None if chosen is None else chosen["evaluation_recall"],
                "evaluation_met_target": None if chosen is None else chosen["evaluation_recall"] >= target,
                "evaluation_median_ms": None if chosen is None else chosen["evaluation_median_ms"]})
    return {"status": "passed", "rows": len(all_rows), "query_records": len(all_rows) * len(queries),
        "plan_sha256": digest(folder / "plan.json"), "curves": all_rows, "calibration_selected": selections,
        "limits": ["selection uses calibration queries only; evaluation can fail the target",
                   "timing and RSS were not independently remeasured", "update costs repeat across ef rows; count once per case/step",
                   "local development comparison; no universal method ranking"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.folder)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({key: result[key] for key in ("status", "rows", "query_records")}))
