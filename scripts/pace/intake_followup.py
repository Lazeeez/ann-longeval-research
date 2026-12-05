"""Read-only intake of the frozen CleanANN and LongEval follow-up packages.

Transport consistency is not authenticated attestation. Without input vectors, recall
remains remotely computed; the successful status explicitly denotes structural validation.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np

from intake_independent import checksums, digest, read, require, member
from audit_stream_budget import check_costs, audit as exact_budget_audit
from audit_cleanann_artifacts import audit_jobs
from cleanann_groundtruth import read_schedule
from cleanann_sliding import check_configuration

CONTRACT = Path(__file__).with_name("contracts") / "followup-20261202.json"


def test_identity(classname, name):
    parts = classname.split(".")
    indices = [i for i, part in enumerate(parts) if part.startswith("test_")]
    require(len(indices) == 1 and bool(name), "unrecognized test identity")
    return (".".join(parts[indices[0]:]), name)


def validate_tests(path, expected):
    tree = ET.parse(path).getroot()
    cases = list(tree.iter("testcase"))
    identities = [test_identity(c.get("classname", ""), c.get("name", "")) for c in cases]
    reference = [test_identity(*item) for item in expected["identities"]]
    require(len(set(reference)) == len(reference) == expected["count"], "invalid reference test set")
    require(len(identities) == len(set(identities)) == expected["count"] and set(identities) == set(reference),
            "missing, duplicate or unexpected tests")
    require(not any(list(tree.iter(tag)) for tag in ("error", "failure", "skipped")), "failed or skipped tests")
    suites = list(tree.iter("testsuite"))
    require(bool(suites), "missing test suites")
    for suite in suites:
        require(all(int(suite.get(k, "0")) == 0 for k in ("failures", "errors", "skipped")), "failed suite")
        require(int(suite.get("tests", "-1")) == len(list(suite.iter("testcase"))), "inconsistent suite count")
    return {"tests": len(cases), "failures": 0, "errors": 0, "skipped": 0}


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None, "invalid SHA-256")
    return value


def same_number(a, b, label):
    require(type(a) in (int, float) and math.isfinite(a) and math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-12), label)


def validate_cost(job, package, settings, task, *, data=None):
    plan = read(job / "budget/plan.json")
    for key, value in {**settings, "seeds": [task["seed"]], "fraction": task["fraction"]}.items():
        require(plan.get(key) == value, "wrong cost configuration: " + key)
    require((job / "task.txt").read_text().strip() ==
            f"seed={task['seed']} deletion_fraction={task['fraction']:g}", "wrong array task")
    source = read(job / "input-provenance.json")
    sample = read(job / "sample.json")
    require(source["status"] == "prepared" and source["data_sha256"] == plan["input_sha256"], "input identity mismatch")
    sha(plan["native_sha256"])
    for key in ("count", "queries", "dimensions"):
        require(source[key] == plan[key], "input shape mismatch")
    require(sample["count"] == plan["count"] and sample["queries"] == plan["queries"], "sample shape mismatch")
    ends = np.cumsum([sample["cohort_sizes"][str(c)] for c in (1, 2, 3)]).tolist()
    require(all(type(sample["cohort_sizes"][str(c)]) is int and sample["cohort_sizes"][str(c)] > 0 for c in (1, 2, 3)), "invalid cohort sizes")
    require(ends[-1] == plan["count"] and ends == source["batch_ends"] == plan["batch_ends"], "wrong arrival boundaries")
    require(source["query_split_seed"] == 20261202 and source["query_permutation"] ==
            np.random.default_rng(20261202).permutation(plan["queries"]).tolist(), "wrong query permutation")
    sha(source["document_order_sha256"])
    require(set(source["source_sha256"]) == {"vectors.npy", "queries.npy", "cohort.npy", "lexical-rank.npy", "sample.json"},
            "missing source identity")
    for value in source["source_sha256"].values():
        sha(value)
    require(source["source_sha256"]["sample.json"] == digest(job / "sample.json"), "sample receipt mismatch")
    for name in ("stream_budget.py", "stream_churn.py", "stream_controls.py"):
        require(plan["sources"][name] == digest(package / "scripts/pace" / name), "wrong executed source")
    require(read(job / "preparation.json")["status"] == "completed" and
            read(job / "vector-audit.json")["fixed_vector_gate_passed"] is True, "failed dense preparation")
    split = plan["queries"] // 2
    require(plan["calibration_query_ids"] == list(range(split)) and
            plan["evaluation_query_ids"] == list(range(split, plan["queries"])), "wrong query split")
    complete = read(job / "budget/complete.json")
    require(complete["status"] == "passed" and complete["cases"] == len(plan["arms"]) and
            complete["plan_sha256"] == digest(job / "budget/plan.json"), "incomplete cost run")
    audit = read(job / "budget/audit.json")
    require(audit["status"] == "passed" and audit["plan_sha256"] == complete["plan_sha256"], "audit plan mismatch")
    curves = audit["curves"]
    expected_keys = set(itertools.product(plan["arms"], range(1, 4), plan["efs"]))
    lookup = {(r["arm"], r["step"], r["ef"]): r for r in curves}
    require(len(lookup) == len(curves) == audit["rows"] == len(expected_keys) and set(lookup) == expected_keys,
            "missing or duplicate curves")
    require(audit["query_records"] == len(curves) * plan["queries"], "wrong query count")
    rng = np.random.default_rng(plan["workload_seed"])
    live, populations, deletes = set(), {}, {}
    for step, (start, end) in enumerate(zip([0] + ends[:-1], ends), 1):
        live.update(range(start, end))
        removed = rng.choice(np.array(sorted(live)), int(len(live) * plan["fraction"]), replace=False)
        live.difference_update(removed.tolist())
        populations[step] = np.array(sorted(live))
        deletes[step] = len(removed)
    for arm in plan["arms"]:
        case = job / "budget" / f"{task['seed']}-chronological-{arm}"
        rows, receipt = read(case / "rows.json"), read(case / "complete.json")
        require(receipt["status"] == "passed" and receipt["rows_sha256"] == digest(case / "rows.json"), "bad case receipt")
        require(len(rows) == receipt["rows"] == 3*len(plan["efs"]) and
                {(r["step"], r["ef"]) for r in rows} == set(itertools.product(range(1, 4), plan["efs"])), "incomplete case")
        costs = {}
        for raw in rows:
            step, ef = raw["step"], raw["ef"]
            row = lookup[(arm, step, ef)]
            require(row["seed"] == task["seed"] and row["order"] == "chronological", "wrong curve identity")
            require(row["costs"] == raw["costs"], "altered cost summary")
            require(step not in costs or costs[step] == raw["costs"], "repeated costs disagree")
            costs[step] = raw["costs"]
            check_costs(raw["costs"], live=len(populations[step]), deleted=deletes[step], dimensions=plan["dimensions"], step=step, arm=arm)
            name = f"step{step}-ef{ef}.npz"
            require(raw["evidence"] == name and raw["evidence_sha256"] == digest(case / name), "wrong search evidence")
            with np.load(case / name, allow_pickle=False) as arrays:
                labels, seconds = arrays["labels"], arrays["seconds"]
                require(np.array_equal(arrays["live"], populations[step]), "wrong live population")
                require(labels.shape == (plan["queries"], plan["k"]) and labels.dtype.kind in "iu", "invalid labels")
                require(np.isin(labels, populations[step]).all() and
                        np.all(np.diff(np.sort(labels, axis=1), axis=1) != 0), "duplicate or inactive labels")
                require(seconds.shape == (plan["repetitions"], plan["queries"]) and np.isfinite(seconds).all()
                        and (seconds >= 0).all(), "invalid timings")
                for key, value in [("calibration_median_ms", np.median(seconds[:, :split])*1000),
                    ("evaluation_median_ms", np.median(seconds[:, split:])*1000),
                    ("evaluation_p95_ms", np.quantile(seconds[:, split:], .95)*1000)]:
                    same_number(row[key], value, "timing summary mismatch")
            for key, nq in [("calibration_recall", split), ("evaluation_recall", plan["queries"]-split)]:
                value = row[key]
                require(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1, "invalid recall")
                same_number(value*nq*plan["k"], round(value*nq*plan["k"]), "impossible recall granularity")
    selections = []
    for arm, step, target in itertools.product(plan["arms"], range(1, 4), plan["targets"]):
        eligible = [lookup[(arm, step, ef)] for ef in plan["efs"] if lookup[(arm, step, ef)]["calibration_recall"] >= target]
        chosen = min(eligible, key=lambda r: (r["calibration_median_ms"], r["ef"])) if eligible else None
        selections.append({"seed": task["seed"], "order": "chronological", "arm": arm, "step": step, "target": target,
            "selected_ef": None if chosen is None else chosen["ef"],
            "evaluation_recall": None if chosen is None else chosen["evaluation_recall"],
            "evaluation_met_target": None if chosen is None else chosen["evaluation_recall"] >= target,
            "evaluation_median_ms": None if chosen is None else chosen["evaluation_median_ms"]})
    require(audit["calibration_selected"] == selections, "selection used wrong queries or omitted failures")
    if data is not None:
        require(exact_budget_audit(data, job / "budget") == audit, "independent exact-result audit disagrees")
    return {"task": task["task"], "seed": task["seed"], "fraction": task["fraction"],
            "curves": curves, "calibration_selected": selections, "input_provenance": source,
            "native_sha256": plan["native_sha256"], "recall_independently_recomputed": data is not None}


def validate_cleanann(job, package, *, reference_workers=64, reference_generator=None):
    schedule = read_schedule(package / "msturing-10M_slidingwindow_runbook.yaml", "msturing-10M", 10_000_000, 50)
    config = read(package / "msturing-replay.json")
    provenance = read(job / "replay/provenance.json")
    require(provenance["commit"] == read(package / "manifest.json")["commit"], "wrong source commit")
    binary_hash = (job / "binary.sha256").read_text().split()[0]
    require(sha(binary_hash) == provenance["binary_sha256"], "binary identity mismatch")
    hashes = provenance["input_sha256"]
    for name in ("msturing-replay.json", "msturing-10M_slidingwindow_runbook.yaml"):
        require(hashes[name] == digest(package / name), "changed replay inputs")
    data, truth, proof = read(job / "data-provenance.json"), read(job / "groundtruth-complete.json"), read(job / "truth-audit.json")
    plan = read(job / "groundtruth-plan.json")
    require(data["status"] == truth["status"] == "complete" and proof["status"] == "passed", "incomplete reference preparation")
    require(proof["data_receipt_sha256"] == digest(job / "data-provenance.json") and
            proof["truth_receipt_sha256"] == digest(job / "groundtruth-complete.json") and
            hashes["truth-audit.json"] == digest(job / "truth-audit.json"), "reference receipt mismatch")
    require(plan["schedule"] == schedule and plan["n"] == 10_000_000 and plan["dimensions"] == 100
            and plan["queries"] == 10000 and plan["k"] == 50 and plan["workers"] == reference_workers, "wrong reference configuration")
    require(plan["generator_sha256"] == (reference_generator or digest(package / "cleanann_groundtruth.py")) and
            plan["inputs"]["runbook"]["sha256"] == hashes["msturing-10M_slidingwindow_runbook.yaml"], "wrong reference source")
    for name, rows, source_rows, original in [("base.fbin", 10_000_000, 1_000_000_000, "base1b.fbin"),
                                             ("queries.fbin", 10000, 10000, "testQuery10K.fbin")]:
        item = data["files"][name]
        require(item["rows"] == rows and item["source_rows"] == source_rows and item["dimensions"] == 100
                and item["bytes"] == 8+rows*400 and item["source_bytes"] == 8+source_rows*400
                and item["payload_source_range"] == [8, 7+rows*400]
                and item["url"] == "https://comp21storage.z5.web.core.windows.net/comp21/MSFT-TURING-ANNS/"+original,
                "wrong public dataset provenance")
        require(sha(item["sha256"]) == hashes[name] == proof["replay_inputs_sha256"][name]
                == plan["inputs"]["base" if name == "base.fbin" else "queries"]["sha256"], "dataset identity mismatch")
    require(proof["query_ids"] == np.random.default_rng(20261202).choice(10000, 8, replace=False).tolist()
            and proof["steps"] == [schedule["checkpoints"][i]["step"] for i in (0, 50, 99)]
            and proof["query_checkpoints"] == 24 and truth["checkpoints"] == 100, "incomplete truth spot check")
    for cp in schedule["checkpoints"]:
        name = f"gt/step{cp['step']}.gt50"
        require(sha(truth["files_sha256"][name]) == proof["replay_inputs_sha256"][name], "truth hashes disagree")
    jobs = read(job / "replay/results.json")
    require(len(jobs) == 3, "missing replay arm")
    for expected, actual in zip(config["jobs"], jobs):
        require(actual["input"]["type"] == expected["type"], "wrong replay type")
        actual_base = actual["input"]["content"]["build"]["data"]
        from pathlib import PurePosixPath
        roots = [str(PurePosixPath(actual_base).parent)]
        check_configuration(expected["content"], actual["input"]["content"], roots)
    arms = audit_jobs(jobs, schedule, queries=10000, dtype="float32", metric="squared_l2")
    completion = read(job / "replay/complete.json")
    require(completion["status"] == "passed" and completion["arms"] == arms and
            completion["results_sha256"] == digest(job / "replay/results.json"), "replay summary mismatch")
    return {"arms": arms, "search_rows": sum(len(a["recall"]) for a in arms), "recall_independently_recomputed": False}


def intake(kind, job, package, output, *, task=None, data=None):
    job, package, output = Path(job).resolve(), Path(package).resolve(), Path(output).resolve()
    require(not output.is_relative_to(job) and not output.is_relative_to(package), "output must be outside inputs")
    contract = read(CONTRACT)[kind]
    require(digest(package / "SHA256SUMS") == contract["package_manifest_sha256"], "wrong frozen package")
    checksums(package, exact=True)
    evidence = checksums(job, exact=True)
    require(set(contract["required"]) - {"SHA256SUMS"} <= set(evidence), "missing required evidence")
    require((job / "status.txt").read_text().strip() == "exit_code=0 phase=done", "job not successfully complete")
    require((job / "package-SHA256SUMS").read_bytes() == (package / "SHA256SUMS").read_bytes(), "package identity mismatch")
    tests = validate_tests(job / "tests.xml", contract["tests"])
    if kind == "realstream_cost":
        require(type(task) is int and 0 <= task <= 8, "cost task must be 0..8")
        require(read(job / "protocol.json") == read(package / "protocol.json"), "changed protocol")
        result = validate_cost(job, package, contract["settings"], contract["tasks"][task], data=data)
    else:
        require(task is None and data is None, "task/data only apply to realstream_cost")
        require(read(job / "manifest.json") == read(package / "manifest.json"), "changed source manifest")
        result = validate_cleanann(job, package)
    report = {"status": "passed_structural_validation", "kind": kind, "tests": tests,
              "job": str(job), "evidence_manifest_sha256": digest(job / "SHA256SUMS"),
              "package_manifest_sha256": contract["package_manifest_sha256"], "contract_sha256": digest(CONTRACT),
              "validator_sha256": digest(__file__), "result": result,
              "limits": ["checksums verify consistency, not authenticated remote provenance",
                         "reported recall is not independently recomputed without the input vectors",
                         "retained query timings are re-summarized; runtime and memory are not remeasured"]}
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["cleanann", "realstream_cost"])
    for name in ("job", "package", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--task", type=int)
    parser.add_argument("--data", type=Path, help="optional reconstructed cost NPZ for independent exact audit")
    args = vars(parser.parse_args())
    result = intake(**args)
    print(json.dumps({k: result[k] for k in ("status", "kind", "tests")}))
