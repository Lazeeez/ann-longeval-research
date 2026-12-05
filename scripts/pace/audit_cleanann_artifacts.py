"""Audit released author results as secondary evidence, never as our reproduction.

Reads pinned Git blobs without checking out or executing upstream code. NumPy/PyYAML
are needed by the shared runbook validator. Writes to a new evidence directory only.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess

from cleanann_reproduction import COMMIT
from cleanann_groundtruth import read_schedule
from cleanann_sliding import check_configuration

SPECS = {
    "msturing": ("msturing-10M", 10000, "float32", "squared_l2"),
    "spacev": ("spacev-30m", 29316, "int8", "squared_l2"),
    "redcaps": ("redcaps", 800, "float32", "cosine"),
}
ARMS = {(True, True): "insert-and-search-bridges", (True, False): "insert-bridges",
        (False, False): "bridges-off"}


def finite(value, name, *, positive=False):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError("invalid " + name)


def flags(content):
    settings = content["build"]["streaming"]
    pair = (settings["insert_cousin_edges"], settings["search_cousin_edges"])
    if any(type(x) is not bool for x in pair) or pair not in ARMS:
        raise ValueError("unsupported bridge settings")
    return pair


def audit_jobs(jobs, schedule, *, queries, dtype, metric, expected_jobs=3):
    if expected_jobs not in (1, 3) or not isinstance(jobs, list) or len(jobs) != expected_jobs:
        raise ValueError("expected three released ablation jobs")
    summaries, seen, reference = [], set(), None
    for job in jobs:
        if job["input"]["type"] != "async-dynamic-index-run":
            raise ValueError("only sequential results have checkpoint recall")
        content = job["input"]["content"]
        pair = flags(content)
        if pair in seen:
            raise ValueError("duplicate arm")
        seen.add(pair)
        common = copy.deepcopy(content)
        common["build"]["streaming"].pop("insert_cousin_edges")
        common["build"]["streaming"].pop("search_cousin_edges")
        if reference is None:
            reference = common
        elif common != reference:
            raise ValueError("ablation changes fields beyond bridge flags")
        build, search = content["build"], content["search_phase"]
        if build["data_type"] != dtype or build["distance"] != metric:
            raise ValueError("dataset type or metric mismatch")
        if content["runbook_params"]["dataset_name"] != schedule["dataset"]:
            raise ValueError("runbook dataset mismatch")
        if (search["search-type"] != "topk" or search["reps"] != 1
                or len(search["runs"]) != 1 or len(search["num_threads"]) != 1):
            raise ValueError("unsupported search shape")
        spec = search["runs"][0]
        k, widths, workers = spec["recall_k"], spec["search_l"], search["num_threads"][0]
        if k != 50 or spec["search_n"] != k or widths != [128, 200] or workers != 64 or build["num_threads"] != 64:
            raise ValueError("unexpected released search parameters")
        if len(job["results"]) != len(schedule["stages"]):
            raise ValueError("incomplete stages")
        values = {width: [] for width in widths}
        steps = []
        for expected, actual in zip(schedule["stages"], job["results"]):
            kind = expected["operation"].title()
            if set(actual) != {kind, "manager_overhead"}:
                raise ValueError("wrong stage kind")
            finite(actual["manager_overhead"], "manager overhead")
            payload = actual[kind]
            if kind != "Search":
                key = "vectors_inserted" if kind == "Insert" else "vectors"
                if payload[key] != expected["end"] - expected["start"]:
                    raise ValueError("update count mismatch")
                finite(payload["total_time"], "update time")
                continue
            if len(payload) != len(widths):
                raise ValueError("missing search widths")
            steps.append(expected["step"])
            for width, row in zip(widths, payload):
                if (row["search_l"], row["search_n"], row["num_tasks"]) != (width, k, workers):
                    raise ValueError("reported search settings mismatch")
                recall = row["recall"]
                if (recall["num_queries"], recall["recall_k"], recall["recall_n"]) != (queries, k, k):
                    raise ValueError("query population mismatch")
                lo, hi, avg = recall["minimum"], recall["maximum"], recall["average"]
                if (type(lo) is not int or type(hi) is not int or not 0 <= lo <= hi <= k
                        or type(avg) not in (int, float) or not math.isfinite(avg)
                        or not lo/k - 1e-8 <= avg <= hi/k + 1e-8):
                    raise ValueError("invalid recall")
                for key in ("qps", "search_latencies"):
                    if len(row[key]) != 1:
                        raise ValueError("wrong timing repetitions")
                    finite(row[key][0], key, positive=True)
                # Upstream wall time is microseconds, not sum of per-query latencies.
                if not math.isclose(row["qps"][0] * row["search_latencies"][0], queries * 1e6, rel_tol=1e-6):
                    raise ValueError("qps and search wall time disagree")
                values[width].append(avg)
        for width, recalls in values.items():
            summaries.append({"arm": ARMS[pair], "search_l": width, "search_steps": steps,
                "recall": recalls, "first": recalls[0], "last": recalls[-1],
                "minimum": min(recalls), "checkpoint_mean": sum(recalls)/len(recalls),
                "input": copy.deepcopy(job["input"])})
    return summaries


def audit(repository, output):
    repository, output = Path(repository).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    sources = output / "sources"
    sources.mkdir()
    hashes, summaries, fixture_matches = {}, {}, {}

    def blob(path):
        data = subprocess.check_output(["git", "--git-dir=" + str(repository), "show", COMMIT + ":" + path])
        target = sources / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        hashes[path] = hashlib.sha256(data).hexdigest()
        return data

    for name, (dataset, nq, dtype, metric) in SPECS.items():
        runbook = dataset + "_slidingwindow_runbook.yaml"
        blob(runbook)
        schedule = read_schedule(sources / runbook, dataset, 10_000_000, 50)
        result_path = f"rebuttal_results/{name}-cleanann-k50.json"
        jobs = json.loads(blob(result_path))
        summaries[name] = audit_jobs(jobs, schedule, queries=nq, dtype=dtype, metric=metric)
        fixture_path = f"diskann-benchmark/example/async-dynamic-streaming-{name}-scan-l-k50.json"
        fixture = json.loads(blob(fixture_path))
        matched, width_differences = [], []
        for declared in fixture["jobs"]:
            candidates = [job for job in jobs if flags(job["input"]["content"]) == flags(declared["content"])]
            if len(candidates) != 1 or declared["type"] != candidates[0]["input"]["type"]:
                raise ValueError("fixture arm mismatch")
            expected = copy.deepcopy(declared["content"])
            actual = candidates[0]["input"]["content"]
            expected_widths = expected["search_phase"]["runs"][0]["search_l"]
            actual_widths = actual["search_phase"]["runs"][0]["search_l"]
            arm = ARMS[flags(declared["content"])]
            if expected_widths != actual_widths:
                width_differences.append({"arm": arm, "fixture": expected_widths, "result": actual_widths})
                # Check all OTHER fields while explicitly retaining this discrepancy.
                expected["search_phase"]["runs"][0]["search_l"] = actual_widths
            check_configuration(expected, actual, fixture["search_directories"])
            matched.append(arm)
        fixture_matches[name] = {"arms_compared": matched,
            "search_width_differences": width_differences,
            "result_arms_without_fixture": sorted(set(ARMS.values()) - set(matched))}
        if name == "msturing":
            # Preserve all three arms and both widths, including their shared graph history.
            replay = {"search_directories": ["."], "jobs": [copy.deepcopy(j["input"]) for j in jobs]}
            for job in replay["jobs"]:
                content = job["content"]
                content["build"]["data"] = "base.fbin"
                content["search_phase"]["queries"] = "queries.fbin"
                content["search_phase"]["groundtruth"] = "gt/step101.gt50"
                content["runbook_params"]["runbook_path"] = "msturing-10M_slidingwindow_runbook.yaml"
                content["runbook_params"]["gt_directory"] = "gt"
            (output / "msturing-replay.json").write_text(json.dumps(replay, indent=2) + "\n")
    report = {"status": "passed", "kind": "audit of upstream author-supplied artifacts; not independent reproduction",
        "commit": COMMIT, "source_files_sha256": hashes, "fixture_matches": fixture_matches,
        "auditor_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "replay": {"file": "msturing-replay.json", "sha256": hashlib.sha256((output / "msturing-replay.json").read_bytes()).hexdigest(),
                   "path_changes_only": True, "required_data": "unclustered public MSTuring 10M x 100 float32; 10000 x 100 queries; verify actual headers and provenance",
                   "requires": "verified data identity, exact live-set ground truth, pinned binary and 64-worker allocation",
                   "execution_status": "not executed"},
        "datasets": summaries,
        "limits": ["artifact upload commit does not prove which executable produced the results",
                   "inputs lack dataset content hashes and per-query neighbor outputs",
                   "search widths share a mutating graph in the released jobs",
                   "checkpoint averages are repeated measurements, not independent replicates",
                   "no Oryx comparison, confidence interval, or reproduced throughput claim"]}
    (output / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path, help="bare Git repository containing the pinned commit")
    parser.add_argument("output", type=Path, help="new evidence directory")
    args = parser.parse_args()
    result = audit(args.repository, args.output)
    print(json.dumps({"status": result["status"], "datasets": list(result["datasets"]),
                      "fixture_matches": result["fixture_matches"]}, indent=2))
