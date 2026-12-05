"""Disclosed sliding-window execution check of pinned CleanANN, not paper-scale reproduction."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import subprocess

import numpy as np

import cleanann_reproduction as baseline


def prepare(data, output, *, rounds=100, k=10, efs=(32, 128)):
    data, output = Path(data).resolve(), Path(output).resolve()
    with np.load(data) as source:
        vectors, queries = source["vectors"], source["queries"]
    n = len(vectors)
    if n < 200 or n % 200 or not 1 <= rounds <= 100 or len(queries) < 1 or k < 1 or k > n // 2:
        raise ValueError("need N divisible by 200, 1..100 rounds, queries and k <= N/2")
    if not efs or min(efs) < k or len(set(efs)) != len(efs):
        raise ValueError("unique ef values >= k required")
    output.mkdir(parents=True, exist_ok=False)
    baseline.write_matrix(output / "base.fbin", vectors)
    baseline.write_matrix(output / "queries.fbin", queries)
    (output / "gt").mkdir()
    half, batch = n // 2, n // 200
    stages = [{"operation": "insert", "start": 0, "end": half}, {"operation": "search"}]
    for round_id in range(rounds):
        stages.extend([{"operation": "insert", "start": half + round_id * batch, "end": half + (round_id + 1) * batch},
                       {"operation": "delete", "start": round_id * batch, "end": (round_id + 1) * batch},
                       {"operation": "search"}])
    runbook, live, exact_steps = ["sliding:", f"  max_pts: {n}"], set(), []
    for step, stage in enumerate(stages, 1):
        runbook.append(f"  {step}:")
        runbook.extend(f"    {key}: {value}" for key, value in stage.items())
        if stage["operation"] == "insert":
            live.update(range(stage["start"], stage["end"]))
        elif stage["operation"] == "delete":
            live.difference_update(range(stage["start"], stage["end"]))
        else:
            labels, distances = baseline.exact_neighbors(vectors, queries, sorted(live), k)
            baseline.write_groundtruth(output / "gt" / f"step{step}.gt{k}", labels, distances)
            exact_steps.append({"step": step, "live": len(live)})
    (output / "runbook.yaml").write_text("\n".join(runbook) + "\n", encoding="utf-8")
    windows = {"full-floor": baseline.paper_window(n), "live-floor": baseline.paper_window(half), "example-19-22": (19, 22)}
    cases = {}
    for variant in ("bridges-off", *windows):
        lower, upper = windows.get(variant, windows["full-floor"])
        streaming = dict(insert_cousin_edges=variant != "bridges-off", search_cousin_edges=variant != "bridges-off",
            search_cousin_edges_probability=.05, enable_repairs=True, cousin_start_lb=lower, cousin_start_hb=upper,
            cousin_end_lb=lower, cousin_end_hb=upper, cousin_prob=.2, max_cousin_edges_per_node=10,
            delete_mode="mark_only", release_after_repairs=7)
        for ef in efs:
            name = f"{variant}-L{ef}"
            content = {"build": dict(data_type="float32", data="base.fbin", distance="squared_l2", max_degree=64,
                start_point_strategy="medoid", l_build=128, alpha=1.2, backedge_ratio=1.0, num_threads=1, streaming=streaming),
                "search_phase": {"search-type": "topk", "queries": "queries.fbin", "groundtruth": f"gt/step2.gt{k}",
                    "reps": 1, "num_threads": [1], "runs": [dict(search_n=k, search_l=[ef], recall_k=k)]},
                "runbook_params": dict(runbook_path="runbook.yaml", dataset_name="sliding", gt_directory="gt",
                    ip_delete_method={"method": "visited_and_top_k", "params": {"k_value": 50, "l_value": 128}},
                    ip_delete_num_to_replace=3, consolidate_threshold=.2)}
            config = {"search_directories": [str(output)], "jobs": [{"type": "async-dynamic-index-run", "content": content}]}
            (output / f"{name}.json").write_text(json.dumps(config, indent=2) + "\n")
            cases[name] = {"ef": ef, "streaming": streaming}
    plan = {"kind": "scaled execution/configuration check, not published-result reproduction", "commit": baseline.COMMIT,
        "paper_sha256": baseline.PAPER_SHA256, "input_sha256": baseline.sha256(data), "n": n, "queries": len(queries),
        "dimensions": vectors.shape[1], "rounds": rounds, "k": k, "stages": stages, "search_steps": exact_steps, "cases": cases,
        "limits": ["static development images, not paper datasets or a timestamped stream", "one initial insertion batch",
            "single worker and local debug build; no throughput comparison", "query-time adaptation remains active",
            "upstream background repair completion is not guaranteed by stage return", "no author-confirmed rounding or N convention",
            "example depth values and bridge cap are sensitivity controls, not asserted paper configuration",
            "search widths run in separate processes; no selection based on the resulting recall"]}
    plan["input_files_sha256"] = {str(p.relative_to(output)): baseline.sha256(p) for p in output.rglob("*") if p.is_file()}
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    return plan


def checked_plan(inputs):
    inputs = Path(inputs)
    plan = json.loads((inputs / "plan.json").read_text())
    for name, digest in plan["input_files_sha256"].items():
        relative = PurePosixPath(name.replace("\\", "/"))
        if relative.is_absolute() or ".." in relative.parts or ":" in name:
            raise ValueError("unsafe input path")
        if baseline.sha256(inputs / name) != digest:
            raise ValueError("changed input: " + name)
    return plan


def check_configuration(expected, actual, roots, field=()):
    """Compare the reported job with the frozen config, including upstream path expansion."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            raise ValueError("configuration mismatch: " + ".".join(field))
        extra = set(actual) - set(expected)
        defaults = {"insert_retry", "multi_insert", "save_path"} if field == ("build",) else set()
        if extra - defaults or any(actual[key] is not None for key in extra):
            raise ValueError("unexpected configuration fields: " + ".".join(field))
        for key, value in expected.items():
            if key not in actual:
                raise ValueError("missing configuration field: " + key)
            check_configuration(value, actual[key], roots, (*field, key))
        return
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            raise ValueError("configuration list mismatch: " + ".".join(field))
        for index, (left, right) in enumerate(zip(expected, actual)):
            check_configuration(left, right, roots, (*field, str(index)))
        return
    paths = {("build", "data"), ("search_phase", "queries"), ("search_phase", "groundtruth"),
             ("runbook_params", "runbook_path"), ("runbook_params", "gt_directory")}
    if field in paths:
        candidates = {expected, *(str(PurePosixPath(root.replace("\\", "/")) / expected) for root in roots)}
        valid = isinstance(actual, str) and actual.replace("\\", "/") in candidates
    elif isinstance(expected, float):
        valid = type(actual) in (int, float) and math.isfinite(actual) and math.isclose(actual, expected, rel_tol=1e-6)
    else:
        valid = type(actual) is type(expected) and actual == expected
    if not valid:
        raise ValueError("configuration mismatch: " + ".".join(field))


def analyze(inputs, results):
    inputs, results = Path(inputs), Path(results)
    plan = checked_plan(inputs)
    rows = []
    for name, settings in plan["cases"].items():
        raw = json.loads((results / f"{name}.json").read_text())
        if len(raw) != 1 or raw[0]["input"]["type"] != "async-dynamic-index-run":
            raise ValueError("wrong benchmark job")
        job = raw[0]
        config = json.loads((inputs / f"{name}.json").read_text())
        check_configuration(config["jobs"][0]["content"], job["input"]["content"], config["search_directories"])
        for key, value in settings["streaming"].items():
            actual = job["input"]["content"]["build"]["streaming"][key]
            if isinstance(value, float):
                valid = math.isclose(actual, value, rel_tol=1e-6)
            else:
                valid = actual == value
            if not valid:
                raise ValueError("streaming setting mismatch: " + key)
        if len(job["results"]) != len(plan["stages"]):
            raise ValueError("incomplete stages")
        recalls = []
        for expected, actual in zip(plan["stages"], job["results"]):
            kind = expected["operation"].title()
            if set(actual) - {"manager_overhead"} != {kind}:
                raise ValueError("unexpected stage")
            payload = actual[kind]
            if kind != "Search":
                count = payload["vectors_inserted" if kind == "Insert" else "vectors"]
                if count != expected["end"] - expected["start"]:
                    raise ValueError("update count mismatch")
            else:
                if len(payload) != 1:
                    raise ValueError("unexpected search configurations")
                search = payload[0]
                recall = search["recall"]
                if search["search_l"] != settings["ef"] or search["search_n"] != plan["k"] or search["num_tasks"] != 1:
                    raise ValueError("search settings mismatch")
                if (recall["num_queries"], recall["recall_k"], recall["recall_n"]) != (plan["queries"], plan["k"], plan["k"]):
                    raise ValueError("query count mismatch")
                if not 0 <= recall["minimum"] <= recall["maximum"] <= plan["k"] or not math.isfinite(recall["average"]) or not recall["minimum"] / plan["k"] - 1e-7 <= recall["average"] <= recall["maximum"] / plan["k"] + 1e-7:
                    raise ValueError("invalid recall")
                recalls.append(recall["average"])
        rows.append({"case": name, "recall": recalls, "result_sha256": baseline.sha256(results / f"{name}.json")})
    return {"status": "passed", "cases": rows, "plan_sha256": baseline.sha256(inputs / "plan.json"), "limits": plan["limits"]}


def execute(binary, inputs, output):
    binary, inputs, output = Path(binary).resolve(), Path(inputs).resolve(), Path(output).resolve()
    # Reject changed inputs before creating output or starting a potentially expensive process.
    plan = checked_plan(inputs)
    output.mkdir(parents=True, exist_ok=False)
    (output / "binary.json").write_text(json.dumps({"sha256": baseline.sha256(binary), "path": str(binary)}, indent=2))
    for name in plan["cases"]:
        env = {key: value for key, value in os.environ.items() if not key.startswith("ORYX_CLEANANN_")}
        with (output / f"{name}.log").open("x") as log:
            subprocess.run([str(binary), "run", "--input-file", str(inputs / f"{name}.json"),
                            "--output-file", str(output / f"{name}.json")], cwd=inputs, env=env,
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=900)
        print(f"completed {name}", flush=True)
    report = analyze(inputs, output)
    (output / "complete.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("data", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=100)
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--efs", type=int, nargs="+", default=[32, 128])
    p = commands.add_parser("run")
    p.add_argument("binary", type=Path)
    p.add_argument("inputs", type=Path)
    p.add_argument("output", type=Path)
    args = vars(parser.parse_args())
    command = args.pop("command")
    (prepare if command == "prepare" else execute)(**args)
