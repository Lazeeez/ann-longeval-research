"""Prepare and execute a declared LongEval cost follow-up using actual arrival cohorts.

The 381-query pool has already been used in development. A fresh split prevents width
selection on the evaluation half; it does not make this an untouched confirmation study.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from stream_controls import digest
import stream_budget
from audit_stream_budget import audit


def prepare(sample, output):
    sample, output = Path(sample), Path(output)
    names = ["vectors.npy", "queries.npy", "cohort.npy", "lexical-rank.npy", "sample.json"]
    hashes = {name: digest(sample / name) for name in names}
    x = np.load(sample / "vectors.npy", mmap_mode="r")
    q = np.load(sample / "queries.npy")
    cohorts = np.load(sample / "cohort.npy")
    lexical = np.load(sample / "lexical-rank.npy")
    if (x.ndim != 2 or q.ndim != 2 or x.shape[1] != q.shape[1] or len(q) < 4
            or cohorts.shape != (len(x),) or lexical.shape != (len(x),)
            or cohorts.dtype.kind not in "iu" or lexical.dtype.kind not in "iu"
            or set(cohorts.tolist()) != {1, 2, 3}
            or not np.array_equal(np.sort(lexical), np.arange(len(x)))
            or not np.isfinite(x).all() or not np.isfinite(q).all()):
        raise ValueError("invalid real-stream sample")
    # Cohort identity is fixed; chronological order uses the original lexical ID tie-break.
    order = np.lexsort((lexical, cohorts))
    query_order = np.random.default_rng(20261202).permutation(len(q))
    ends = np.cumsum([np.count_nonzero(cohorts == c) for c in (1, 2, 3)]).tolist()
    output.mkdir(parents=True, exist_ok=False)
    np.savez(output / "data.npz", vectors=x[order], queries=q[query_order])
    report = {"status": "prepared", "source_sha256": hashes, "data_sha256": digest(output / "data.npz"),
        "batch_ends": ends, "count": len(x), "dimensions": x.shape[1], "queries": len(q),
        "query_permutation": query_order.tolist(), "query_split_seed": 20261202,
        "document_order_sha256": __import__('hashlib').sha256(order.astype('<i8').tobytes()).hexdigest(),
        "limits": ["previously analyzed LongEval sample/query pool; exploratory cost follow-up",
                   "query split applies only to width calibration/evaluation, not first-use confirmation",
                   "random deletion is an intervention, not observed document removal",
                   "Python-inclusive query costs; exact buffer is a reference implementation"]}
    if any(digest(sample / name) != h for name, h in hashes.items()):
        raise ValueError("sample changed during preparation")
    (output / "complete.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def run(inputs, output, seed, fraction):
    inputs, output = Path(inputs), Path(output)
    plan = json.loads((inputs / "complete.json").read_text())
    if plan["status"] != "prepared" or digest(inputs / "data.npz") != plan["data_sha256"]:
        raise ValueError("changed prepared inputs")
    if seed not in (17, 29, 43) or fraction not in (0, .1, .3):
        raise ValueError("outside declared seed/deletion grid")
    stream_budget.run(inputs / "data.npz", output, metric="ip", fraction=fraction, seeds=[seed],
        orders=["chronological"], efs=[100, 200, 400, 800, 1200], k=100, repetitions=5,
        batch_ends=plan["batch_ends"])
    report = audit(inputs / "data.npz", output)
    (output / "audit.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return {"status": report["status"], "rows": report["rows"], "query_records": report["query_records"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("sample", type=Path)
    p.add_argument("output", type=Path)
    p = commands.add_parser("run")
    p.add_argument("inputs", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--fraction", type=float, required=True)
    args = vars(parser.parse_args())
    command = args.pop("command")
    print(json.dumps((prepare if command == "prepare" else run)(**args), indent=2))
