"""Validate and run the released three-arm MSTuring configuration on verified inputs.

This is an author-artifact replay, not a claim of exact paper-result reproduction.
No dataset-hash mapping to the paper's private inputs is available.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import subprocess
import time

import numpy as np

from audit_cleanann_artifacts import audit_jobs
from cleanann_groundtruth import read_fbin, read_schedule
from cleanann_reproduction import COMMIT, sha256
from cleanann_sliding import check_configuration


def check_files(root, files):
    root = Path(root).resolve()
    if not isinstance(files, dict) or not files:
        raise ValueError("empty evidence manifest")
    for name, digest in files.items():
        rel = PurePosixPath(name)
        path = root / name
        if rel.is_absolute() or ".." in rel.parts or "\\" in name or not path.resolve().is_relative_to(root):
            raise ValueError("unsafe evidence path")
        if path.is_symlink() or sha256(path) != digest:
            raise ValueError(f"checksum mismatch: {name}")


def verify_package(root):
    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["commit"] != COMMIT or manifest["kind"] != "cleanann-public-prefix-replay":
        raise ValueError("wrong package identity")
    check_files(root, manifest["files"])
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual != set(manifest["files"]) | {"manifest.json", "SHA256SUMS"}:
        raise ValueError("unlisted package files")
    return {"status": "verified", "files": len(manifest["files"]), "commit": COMMIT}


def audit_truth(data, truth, output):
    data, truth, output = Path(data), Path(truth), Path(output)
    downloaded = json.loads((data / "complete.json").read_text())
    completed = json.loads((truth / "complete.json").read_text())
    if downloaded["status"] != "complete" or completed["status"] != "complete":
        raise ValueError("incomplete data or truth")
    check_files(data, {name: spec["sha256"] for name, spec in downloaded["files"].items()})
    check_files(truth, completed["files_sha256"])
    plan = json.loads((truth / "plan.json").read_text())
    for name, filename in [("base", "base.fbin"), ("queries", "queries.fbin")]:
        if plan["inputs"][name]["sha256"] != downloaded["files"][filename]["sha256"]:
            raise ValueError("truth/data identity mismatch")
    if plan["inputs"]["runbook"]["sha256"] != sha256(truth / "runbook.yaml"):
        raise ValueError("runbook identity mismatch")
    vectors, queries = read_fbin(data / "base.fbin"), read_fbin(data / "queries.fbin")
    # Sample selection is fixed before observing benchmark results. This independent full-live
    # scan does not use the preparer's cached block top-k or its checkpoint merging routine.
    qids = np.random.default_rng(20261202).choice(len(queries), min(8, len(queries)), replace=False)
    checkpoints = plan["schedule"]["checkpoints"]
    selected = sorted({0, len(checkpoints)//2, len(checkpoints)-1})
    checked = 0
    for index in selected:
        checkpoint = checkpoints[index]
        live = set()
        for stage in plan["schedule"]["stages"]:
            if stage["step"] == checkpoint["step"]:
                break
            if stage["operation"] == "insert":
                live.update(range(stage["start"], stage["end"]))
            elif stage["operation"] == "delete":
                live.difference_update(range(stage["start"], stage["end"]))
        live_ids = np.array(sorted(live), dtype=np.uint32)
        del live
        k = plan["k"]
        path = truth / "gt" / f"step{checkpoint['step']}.gt{k}"
        with path.open("rb") as stream:
            header = np.fromfile(stream, dtype="<u4", count=2)
            if header.tolist() != [len(queries), k] or path.stat().st_size != 8+len(queries)*k*8:
                raise ValueError("invalid groundtruth shape")
            ids = np.fromfile(stream, dtype="<u4", count=len(queries)*k).reshape(len(queries), k)
            distances = np.fromfile(stream, dtype="<f4").reshape(len(queries), k)
        for qi in qids:
            all_distances = np.empty(len(live_ids), dtype=np.float64)
            for start in range(0, len(live_ids), 8191):
                rows = live_ids[start:start+8191]
                delta = vectors[rows].astype(np.float64) - queries[qi].astype(np.float64)
                all_distances[start:start+len(rows)] = np.sum(delta*delta, axis=1)
            order = np.lexsort((live_ids, all_distances))[:k]
            if (not np.array_equal(ids[qi], live_ids[order]) or
                    not np.array_equal(distances[qi], all_distances[order].astype(np.float32))):
                raise ValueError("independent full-live truth mismatch")
            checked += 1
    report = {"status": "passed", "query_ids": qids.tolist(),
              "steps": [checkpoints[i]["step"] for i in selected], "query_checkpoints": checked,
              "truth_receipt_sha256": sha256(truth / "complete.json"),
              "data_receipt_sha256": sha256(data / "complete.json"),
              "replay_inputs_sha256": {
                  "base.fbin": downloaded["files"]["base.fbin"]["sha256"],
                  "queries.fbin": downloaded["files"]["queries.fbin"]["sha256"],
                  "msturing-10M_slidingwindow_runbook.yaml": sha256(truth / "runbook.yaml"),
                  **{name: digest for name, digest in completed["files_sha256"].items() if name.startswith("gt/")}},
              "limits": ["sampled numerical verification; all supplied artifact hashes verified"]}
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    return report


def run(binary, inputs, output):
    binary, inputs, output = Path(binary).resolve(), Path(inputs).resolve(), Path(output).resolve()
    config = json.loads((inputs / "msturing-replay.json").read_text())
    schedule = read_schedule(inputs / "msturing-10M_slidingwindow_runbook.yaml", "msturing-10M", 10_000_000, 50)
    if read_fbin(inputs / "base.fbin").shape != (10_000_000, 100):
        raise ValueError("expected public 10M x 100 prefix")
    if read_fbin(inputs / "queries.fbin").shape != (10_000, 100):
        raise ValueError("expected 10K x 100 queries")
    proof = json.loads((inputs / "truth-audit.json").read_text())
    if proof["status"] != "passed":
        raise ValueError("missing independent truth check")
    check_files(inputs, proof["replay_inputs_sha256"])
    hashes = {name: sha256(inputs / name) for name in ["base.fbin", "queries.fbin", "msturing-replay.json",
              "msturing-10M_slidingwindow_runbook.yaml", "truth-audit.json"]}
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    provenance = {"commit": COMMIT, "binary_sha256": sha256(binary), "input_sha256": hashes}
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2))
    with (output / "benchmark.log").open("x") as log:
        subprocess.run([str(binary), "run", "--input-file", str(inputs / "msturing-replay.json"),
                        "--output-file", str(output / "results.json")], cwd=inputs, check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    jobs = json.loads((output / "results.json").read_text())
    if len(jobs) != len(config["jobs"]):
        raise ValueError("missing replay jobs")
    for declared, actual in zip(config["jobs"], jobs):
        if declared["type"] != actual["input"]["type"]:
            raise ValueError("wrong execution mode")
        check_configuration(declared["content"], actual["input"]["content"], [str(inputs)])
    summary = audit_jobs(jobs, schedule, queries=10000, dtype="float32", metric="squared_l2")
    for name, digest in hashes.items():
        if sha256(inputs / name) != digest:
            raise ValueError("inputs changed during execution")
    check_files(inputs, proof["replay_inputs_sha256"])
    result = {"status": "passed", "elapsed_seconds": time.perf_counter()-started, "arms": summary,
              "results_sha256": sha256(output / "results.json"),
              "limits": ["public-prefix artifact replay; exact author input hashes unavailable",
                         "aggregate output validated; executable does not export per-query neighbor IDs",
                         "ordered widths share a graph with query-triggered maintenance",
                         "single run per arm; no independent seed replication or Oryx cost comparison"]}
    (output / "complete.json").write_text(json.dumps(result, indent=2))
    return {"status": result["status"], "search_rows": sum(len(arm["recall"]) for arm in summary)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("verify-package")
    p.add_argument("root", type=Path)
    p = commands.add_parser("audit-truth")
    for name in ["data", "truth", "output"]:
        p.add_argument(name, type=Path)
    p = commands.add_parser("run")
    for name in ["binary", "inputs", "output"]:
        p.add_argument(name, type=Path)
    args = vars(parser.parse_args())
    command = args.pop("command")
    result = {"verify-package": verify_package, "audit-truth": audit_truth, "run": run}[command](**args)
    print(json.dumps(result, indent=2))
