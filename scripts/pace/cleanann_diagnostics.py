"""Disclosed instrumentation of the pinned CleanANN source for local mechanism checks.

This creates a separate source tree and a reviewable patch. It never edits the baseline.
Diagnostic timing is not suitable for performance comparisons.
"""
from __future__ import annotations

import argparse
import copy
import difflib
import json
import os
from pathlib import Path
import shutil
import subprocess

import cleanann_reproduction as readiness


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"source anchor must occur once: {old[:90]!r}")
    return text.replace(old, new, 1)


def instrument(package, destination):
    package, destination = Path(package).resolve(), Path(destination).resolve()
    readiness.verify_package(package)
    if destination.exists():
        raise FileExistsError(destination)
    changes = {}
    index_path = "diskann/src/graph/index.rs"
    original = (package / "upstream" / index_path).read_text()
    text = replace_once(original, "        let starts: Vec<_> = visited_with_hops_and_depth", """        if crate::diagnostics::enabled() {
            let unique: HashSet<_> = visited_with_hops_and_depth.iter().map(|(n, _, _)| n.id).collect();
            crate::diagnostics::add("bridge_duplicate_records", (visited_with_hops_and_depth.len() - unique.len()) as u64);
        }
        crate::diagnostics::bridge_depths(
            visited_with_hops_and_depth.iter().map(|(_, _, depth)| *depth),
            config.cousin_start_lb.max(config.cousin_end_lb),
            config.cousin_start_hb.min(config.cousin_end_hb),
        );
        let starts: Vec<_> = visited_with_hops_and_depth""")
    old = """        for (node_id, new_edges) in bulk_updates {
            self.add_edge_and_prune("""
    text = replace_once(text, old, """        for (node_id, new_edges) in bulk_updates {
            crate::diagnostics::add("bridge_submitted_edges", new_edges.len() as u64);
            crate::diagnostics::add("bridge_update_attempts", 1);
            self.add_edge_and_prune(""")
    old = """                working_set,
                None,
            )
            .await?;
        }

        Ok(())
    }

    /// If the repair count"""
    text = replace_once(text, old, old.replace(".await?;", '.await?;\n            crate::diagnostics::add("bridge_updates_completed", 1);'))
    old = '                .escalate("soft release during traversal")?;'
    text = replace_once(text, old, old + '\n            crate::diagnostics::add("soft_releases_completed", 1);')
    old = """                .set_neighbors(live_node, &final_neighbors)
                .await?;"""
    text = replace_once(text, old, old + '\n            crate::diagnostics::add("repair_adjacency_writes", 1);')
    old = """                tokio::spawn(context.wrap_spawn(async move {
                    let _ = self_clone
                        .repair_with_deleted_neighbors(&strategy_clone, &context_clone, node_id, threshold)
                        .await;
                }));"""
    text = replace_once(text, old, """                let diagnostic_task = crate::diagnostics::RepairTask::scheduled();
                tokio::spawn(context.wrap_spawn(async move {
                    let result = self_clone
                        .repair_with_deleted_neighbors(&strategy_clone, &context_clone, node_id, threshold)
                        .await;
                    diagnostic_task.finish(result.is_ok());
                }));""")
    changes[index_path] = (original, text)

    path = "diskann/src/lib.rs"
    original = (package / "upstream" / path).read_text()
    changes[path] = (original, replace_once(original, "pub mod error;", "pub mod diagnostics;\npub mod error;"))
    changes["diskann/src/diagnostics.rs"] = ("", Path(__file__).with_suffix(".rs").read_text())

    path = "diskann-benchmark-core/src/search/graph/knn.rs"
    original = (package / "upstream" / path).read_text()
    text = replace_once(original, "        let stats = if let Some(cfg) = self.index.config.experimental_streaming() {", """        if diskann::diagnostics::heldout_start().is_some_and(|start| index < start) {
            diskann::diagnostics::emit("adaptation_before", index);
        }
        let stats = if diskann::diagnostics::read_only_query(index) {
            if !diskann::diagnostics::enabled() {
                return Err(diskann::ANNError::message(diskann::ANNErrorKind::IndexError,
                    "diagnostic read-only evaluation requires task tracking"));
            }
            let wait_start = std::time::Instant::now();
            while diskann::diagnostics::get("repair_pending") != 0 {
                if wait_start.elapsed().as_secs() >= 30 {
                    return Err(diskann::ANNError::message(diskann::ANNErrorKind::IndexError,
                        "timed out waiting for background repairs"));
                }
                tokio::task::yield_now().await;
            }
            if diskann::diagnostics::get("repair_failed") != 0
                || diskann::diagnostics::get("repair_abandoned") != 0 {
                return Err(diskann::ANNError::message(diskann::ANNErrorKind::IndexError,
                    "background repair failed or was abandoned before evaluation"));
            }
            diskann::diagnostics::add("query_read_only", 1);
            diskann::diagnostics::emit("read_only_before", index);
            self.index.search(strategy, &context, self.queries.row(index), parameters, buffer).await?
        } else if let Some(cfg) = self.index.config.experimental_streaming() {""")
    old = "            if cfg.search_cousin_edges && rand::random::<f32>() < cfg.search_cousin_edges_probability {"
    text = replace_once(text, old, old + '\n                diskann::diagnostics::add("query_bridges", 1);')
    old = "            } else if cfg.enable_repairs || cfg.search_cousin_edges {"
    text = replace_once(text, old, old + '\n                diskann::diagnostics::add("query_repairs", 1);')
    old = "        Ok(Metrics {"
    text = replace_once(text, old, """        if diskann::diagnostics::read_only_query(index) {
            diskann::diagnostics::emit("read_only_after", index);
        } else if diskann::diagnostics::heldout_start().is_some() {
            diskann::diagnostics::emit("adaptation_after", index);
        }
        Ok(Metrics {""")
    old = "        // Compute the recall using just the first result."
    text = replace_once(text, old, """        if diskann::diagnostics::enabled() {
            static BATCH: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let batch = BATCH.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            for (repetition, result) in results.iter().enumerate() {
                let rows = result.ids().as_rows();
                for query in 0..rows.nrows() {
                    // The diagnostic runner restricts this to the numeric-ID full precision backend.
                    eprintln!("ORYX_IDS {{\\\"batch\\\":{},\\\"repetition\\\":{},\\\"query\\\":{},\\\"ids\\\":{:?}}}",
                              batch, repetition, query, rows.row(query));
                }
            }
        }
        // Compute the recall using just the first result.""")
    changes[path] = (original, text)

    path = "diskann-benchmark-core/src/search/api.rs"
    original = (package / "upstream" / path).read_text()
    old = "        output.push(aggregator.aggregate(run, raw)?);"
    text = replace_once(original, old, old + """
        if diskann::diagnostics::enabled() {
            diskann::diagnostics::emit("search_runtime_before_drop", output.len() - 1);
            if std::env::var("ORYX_CLEANANN_DRAIN_SEARCH").as_deref() == Ok("1") {
                let started = std::time::Instant::now();
                runtime.block_on(async {
                    while diskann::diagnostics::get("repair_pending") != 0 {
                        anyhow::ensure!(started.elapsed().as_secs() < 30, "repair drain timed out");
                        tokio::task::yield_now().await;
                    }
                    Ok::<(), anyhow::Error>(())
                })?;
                diskann::diagnostics::add("maintenance_wait_micros", started.elapsed().as_micros() as u64);
                diskann::diagnostics::emit("search_runtime_drained", output.len() - 1);
            }
            drop(runtime);
            diskann::diagnostics::emit("search_runtime_after_drop", output.len() - 1);
        }
""")
    changes[path] = (original, text)

    path = "diskann-benchmark/src/backend/index/benchmarks.rs"
    original = (package / "upstream" / path).read_text()
    old = '                            i += 1;'
    text = replace_once(original, old, '                            diskann::diagnostics::emit("stage_end", i);\n' + old)
    changes[path] = (original, text)

    destination.mkdir(parents=True)
    shutil.copytree(package / "upstream", destination / "source")
    patch = []
    for path, (original, updated) in changes.items():
        (destination / "source" / path).write_text(updated, encoding="utf-8", newline="\n")
        patch.extend(difflib.unified_diff(original.splitlines(True), updated.splitlines(True),
                                         fromfile="a/" + path if original else "/dev/null", tofile="b/" + path))
    (destination / "diagnostics.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
    report = {"commit": readiness.COMMIT, "kind": "instrumented diagnostic fork; not a published baseline",
              "patch_sha256": readiness.sha256(destination / "diagnostics.patch"),
              "changed_files": sorted(changes),
              "semantics": ["completed bridge updates are not counts of retained or novel edges",
                            "service mode preserves detached repair scheduling; counters may perturb scheduling",
                            "read-only mode drains tracked repair tasks then bypasses query bridges and repairs",
                            "service-drained additionally waits for tracked repairs before each search runtime is dropped; this changes maintenance completion and cost",
                            "one process, one runbook, one search thread, one repetition; not concurrency evidence"]}
    (destination / "provenance.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


MUTATIONS = ("bridge_submitted_edges", "bridge_update_attempts", "bridge_updates_completed",
             "repair_scheduled", "repair_completed", "repair_failed", "repair_abandoned",
             "repair_adjacency_writes", "soft_releases_completed")


def analyze(inputs, result, trace, mode, arm):
    """Recompute recall from exported numeric IDs and audit read-only query boundaries."""
    import numpy as np
    inputs, result, trace = Path(inputs), Path(result), Path(trace)
    report = json.loads((inputs / "readiness.json").read_text())
    nq, n = report["queries"], report["n"]
    expected = json.loads((inputs / f"{arm}.json").read_text())["jobs"][0]
    reps = expected["content"]["search_phase"]["reps"]
    split = nq // 2 if mode == "held-out" else None
    rows, stages, pairs, runtime_events = {}, {}, [], []
    before = None
    adaptation_active = None
    phases = []

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    for line in trace.read_text().splitlines():
        if line.startswith("ORYX_IDS "):
            event = json.loads(line[len("ORYX_IDS "):])
            key = (event["batch"], event["repetition"], event["query"])
            require(key not in rows, "duplicate query record")
            rows[key] = event["ids"]
        elif line.startswith("ORYX_DIAG "):
            event = json.loads(line[len("ORYX_DIAG "):])
            counters = event["counters"]
            require(all(type(v) is int and v >= 0 for v in counters.values()), "invalid counter")
            scheduled = counters.get("repair_scheduled", 0)
            accounted = sum(counters.get(k, 0) for k in ("repair_completed", "repair_failed", "repair_abandoned", "repair_pending"))
            require(scheduled == accounted, "inconsistent repair task accounting")
            if event["event"] == "stage_end":
                require(event["index"] not in stages, "duplicate stage")
                stages[event["index"]] = event
            elif event["event"] == "read_only_before":
                require(before is None, "overlapping read-only queries")
                require(adaptation_active is None, "adaptation overlaps evaluation")
                before = event
                phases.append(("evaluation", event["index"]))
                require(counters.get("repair_pending", 0) == 0, "pending repair at evaluation start")
            elif event["event"] == "read_only_after":
                require(before is not None and before["index"] == event["index"], "unmatched query boundary")
                require(counters.get("repair_pending", 0) == 0, "pending repair at evaluation end")
                for name in MUTATIONS:
                    require(before["counters"].get(name, 0) == counters.get(name, 0), f"mutation during read-only evaluation: {name}")
                pairs.append(event["index"])
                before = None
            elif event["event"] in ("search_runtime_before_drop", "search_runtime_drained", "search_runtime_after_drop"):
                runtime_events.append(event)
            elif event["event"] == "adaptation_before":
                require(before is None and adaptation_active is None, "adaptation overlaps another query")
                adaptation_active = event["index"]
                phases.append(("adaptation", event["index"]))
            elif event["event"] == "adaptation_after":
                require(adaptation_active == event["index"], "unmatched adaptation boundary")
                adaptation_active = None
            else:
                raise ValueError("unknown diagnostic event")
    require(before is None, "unterminated query boundary")
    require(adaptation_active is None, "unterminated adaptation boundary")
    require(list(stages) == list(range(1, 9)), "missing or unordered stream stages")
    expected_keys = {(batch, rep, q) for batch in range(4) for rep in range(reps) for q in range(nq)}
    require(set(rows) == expected_keys, "incomplete query ID export")
    if mode in ("read-only", "held-out"):
        require(pairs == list(range(split or 0, nq)) * (4 * reps), "incomplete read-only boundaries")
        if mode == "held-out":
            require(reps == 1 and nq % 2 == 0, "held-out protocol requires one repetition and two equal query sets")
            expected_phases = [("adaptation", q) for q in range(split)] + [("evaluation", q) for q in range(split, nq)]
            require(phases == expected_phases * 4, "adaptation/evaluation query order violated")
            matrix = np.fromfile(inputs / "queries.fbin", dtype="<f4", offset=8).reshape(nq, -1)
            require(len({row.tobytes() for row in matrix}) == nq, "adaptation/evaluation queries overlap")
    else:
        require(not pairs, "unexpected read-only mode")

    native = json.loads(result.read_text())
    require(len(native) == 1 and len(native[0]["results"]) == 8, "incomplete native results")
    actual = native[0]["input"]
    def compare_settings(actual, expected):
        for key, value in expected.items():
            observed = actual[key]
            if isinstance(value, dict):
                compare_settings(observed, value)
            elif key in ("data", "queries", "groundtruth", "runbook_path"):
                require(observed == str(inputs.resolve() / value), f"incorrect input path: {key}")
            elif isinstance(value, float):
                require(np.isfinite(observed) and np.isclose(observed, value, rtol=1e-6), f"incorrect setting: {key}")
            else:
                require(observed == value, f"incorrect setting: {key}")
    compare_settings(actual, expected)
    for step, kind, count in ((1, "Insert", n // 2), (3, "Insert", n // 4),
                              (5, "Delete", n // 4), (7, "Insert", n // 4)):
        payload = native[0]["results"][step - 1][kind]
        require(payload["vectors" if kind == "Delete" else "vectors_inserted"] == count, "incorrect operation count")
    live = [set(range(n // 2)), set(range(3 * n // 4)), set(range(n // 4, 3 * n // 4)), set(range(n // 4, n))]
    recalls = {}
    group_recalls = {}
    for batch, step in enumerate((2, 4, 6, 8)):
        raw = (inputs / "gt" / f"step{step}.gt10").read_bytes()
        require(np.frombuffer(raw[:8], dtype="<u4").tolist() == [nq, 10], "incorrect ground-truth shape")
        truth = np.frombuffer(raw[8:8 + nq * 10 * 4], dtype="<u4").reshape(nq, 10)
        repetitions = []
        for rep in range(reps):
            hits = []
            for q in range(nq):
                ids = rows[(batch, rep, q)]
                require(len(ids) <= 10 and all(type(i) is int for i in ids), "invalid returned IDs")
                require(len(set(ids)) == len(ids), "duplicate returned ID")
                require(set(ids) <= live[batch], "deleted or uninserted ID returned")
                hits.append(len(set(ids) & set(truth[q].tolist())))
                if mode == "read-only":
                    require(ids == rows[(batch, 0, q)], "read-only repeated search changed returned IDs")
            repetitions.append(sum(hits) / (nq * 10))
            if split is not None:
                group_recalls[str(step)] = {"adaptation": sum(hits[:split]) / (split * 10),
                                           "held_out": sum(hits[split:]) / ((nq - split) * 10)}
            if rep == 0:
                searches = native[0]["results"][step - 1]["Search"]
                require(len(searches) == 1, "incorrect search run count")
                stats = searches[0]
                require(stats["search_l"] == 128 and stats["search_n"] == 10 and stats["num_tasks"] == 1,
                        "incorrect search settings")
                reported = stats["recall"]
                require(reported["num_queries"] == nq and reported["recall_k"] == reported["recall_n"] == 10,
                        "incorrect recall settings")
                require(abs(repetitions[0] - reported["average"]) < 1e-7, "native recall disagrees with exported IDs")
                require(min(hits) == reported["minimum"] and max(hits) == reported["maximum"], "incorrect recall extrema")
        recalls[str(step)] = repetitions
    final = stages[8]["counters"]
    require(final.get("bridge_duplicate_records", 0) == 0, "duplicate traversal records invalidate pair accounting")
    if arm in ("bridges-off", "disjoint-window"):
        require(final.get("bridge_submitted_edges", 0) == 0, "negative bridge control submitted edges")
    if arm == "disjoint-window":
        require(final.get("bridge_calls", 0) > 0 and final.get("bridge_eligible_pairs", 0) == 0, "disjoint window control did not execute correctly")
    if arm in ("wide-window-control", "query-bridges-always"):
        require(final.get("bridge_updates_completed", 0) > 0, "positive bridge control never completed an update")
    if mode == "read-only":
        require(final.get("query_read_only", 0) == nq * 4 * reps, "wrong read-only query count")
        require(final.get("query_bridges", 0) == final.get("query_repairs", 0) == final.get("repair_pending", 0) == 0,
                "read-only evaluation used a mutating route or left repairs pending")
    elif arm == "query-bridges-always":
        require(final.get("query_bridges", 0) == (split or nq) * 4 * reps, "forced query bridge route not exercised")
    if mode != "read-only":
        require(final.get("query_bridges", 0) + final.get("query_repairs", 0) == (split or nq) * 4 * reps, "incorrect service query route count")
    if mode == "held-out":
        require(final.get("query_read_only", 0) == (nq - split) * 4, "wrong held-out query count")
    maintenance_ok = final.get("repair_failed", 0) == final.get("repair_abandoned", 0) == final.get("repair_pending", 0) == 0
    if mode in ("read-only", "service-drained", "held-out"):
        require(maintenance_ok, "repair failure, cancellation, or unfinished work observed")
    if mode == "service-drained":
        require([e["event"] for e in runtime_events] == ["search_runtime_before_drop", "search_runtime_drained", "search_runtime_after_drop"] * 4,
                "missing runtime drain boundaries")
        require(all(e["counters"].get("repair_pending", 0) == 0 for e in runtime_events if e["event"] != "search_runtime_before_drop"),
                "runtime drain left pending repairs")
    return {"mode": mode, "arm": arm, "recall_at_10_by_step_and_repetition": recalls,
            "group_recall_at_10": group_recalls,
            "maintenance_complete": maintenance_ok, "runtime_boundaries": runtime_events,
            "counters_by_step": {str(k): v["counters"] for k, v in stages.items()},
            "depth_histogram": stages[8]["depth_histogram"], "returned_id_records": len(rows),
            "read_only_queries_checked": len(pairs), "trace_sha256": readiness.sha256(trace),
            "result_sha256": readiness.sha256(result)}


def run(binary, output, modes=None, selected_arms=None):
    binary, output = Path(binary).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    inputs = output / "inputs"
    heldout = modes == ["held-out"]
    if modes and "held-out" in modes and not heldout:
        raise ValueError("run held-out protocol separately from repeated-query diagnostics")
    readiness.prepare(inputs, nq=128 if heldout else 64)
    if heldout:
        import numpy as np
        raw = np.fromfile(inputs / "queries.fbin", dtype="<f4", offset=8).reshape(128, -1)
        if len({row.tobytes() for row in raw}) != len(raw):
            raise ValueError("adaptation and evaluation queries must be distinct")
    original = json.loads((inputs / "insert-bridges.json").read_text())
    for arm in ("disjoint-window", "query-bridges-always"):
        config = copy.deepcopy(original)
        settings = config["jobs"][0]["content"]["build"]["streaming"]
        if arm == "disjoint-window":
            settings.update(cousin_start_lb=0, cousin_start_hb=3, cousin_end_lb=9, cousin_end_hb=12)
        else:
            settings.update(cousin_start_lb=0, cousin_start_hb=64, cousin_end_lb=0, cousin_end_hb=64,
                            search_cousin_edges=True, search_cousin_edges_probability=1.0)
        (inputs / f"{arm}.json").write_text(json.dumps(config, indent=2) + "\n")
    arms = ("bridges-off", "insert-bridges", "service-bridges", "wide-window-control",
            "disjoint-window", "query-bridges-always")
    for arm in arms:
        path = inputs / f"{arm}.json"
        config = json.loads(path.read_text())
        config["jobs"][0]["content"]["search_phase"]["reps"] = 1 if heldout else 2
        path.write_text(json.dumps(config, indent=2) + "\n")
    plan = {"kind": "diagnostic execution, not paper effectiveness or performance",
            "commit": readiness.COMMIT, "binary_sha256": readiness.sha256(binary),
            "modes": modes or ["service", "read-only"], "arms": selected_arms or arms,
            "repetitions": 1 if heldout else 2, "heldout_start": 64 if heldout else None,
            "input_sha256": {str(p.relative_to(inputs)): readiness.sha256(p) for p in sorted(inputs.rglob("*")) if p.is_file()}}
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    return execute(binary, output, plan)


def execute(binary, output, plan):
    binary, output = Path(binary).resolve(), Path(output).resolve()
    inputs = output / "inputs"
    if readiness.sha256(binary) != plan["binary_sha256"]:
        raise ValueError("binary changed since the recorded plan")
    for name, expected in plan["input_sha256"].items():
        if readiness.sha256(inputs / name) != expected:
            raise ValueError(f"input changed since the recorded plan: {name}")
    summaries = []
    for mode in plan["modes"]:
        for arm in plan["arms"]:
            directory = output / mode / arm
            env = {**os.environ, "ORYX_CLEANANN_DIAGNOSTICS": "1", "ORYX_CLEANANN_READ_ONLY": "1" if mode == "read-only" else "0",
                   "ORYX_CLEANANN_DRAIN_SEARCH": "1" if mode == "service-drained" else "0",
                   "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
            env.pop("ORYX_CLEANANN_HELDOUT_START", None)
            if mode == "held-out":
                env["ORYX_CLEANANN_HELDOUT_START"] = str(plan["heldout_start"])
            try:
                # Existing raw results are revalidated, never rerun or replaced on resume.
                if not directory.exists():
                    directory.mkdir(parents=True)
                    with (directory / "stdout.log").open("w") as stdout, (directory / "trace.log").open("w") as stderr:
                        subprocess.run([str(binary), "run", "--input-file", str(inputs / f"{arm}.json"),
                                        "--output-file", str(directory / "result.json")], cwd=inputs,
                                       env=env, stdout=stdout, stderr=stderr, check=True, timeout=180)
                summary = analyze(inputs, directory / "result.json", directory / "trace.log", mode, arm)
                summary["status"] = "passed" if summary["maintenance_complete"] else "incomplete-maintenance"
            except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
                summary = {"mode": mode, "arm": arm, "status": "failed", "error": str(error)}
            (directory / "analysis.json").write_text(json.dumps(summary, indent=2) + "\n")
            summaries.append(summary)
            print(f"{summary['status'].upper()} {mode}/{arm}", flush=True)
    (output / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n")
    failed = sum(s["status"] != "passed" for s in summaries)
    return {"validated_runs": len(summaries) - failed, "failed_runs": failed, "summary": str(output / "summary.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("instrument")
    p.add_argument("package", type=Path)
    p.add_argument("destination", type=Path)
    p = commands.add_parser("run")
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--modes", nargs="+", choices=["service", "read-only", "service-drained", "held-out"])
    p.add_argument("--arms", nargs="+", choices=["bridges-off", "insert-bridges", "service-bridges", "wide-window-control", "disjoint-window", "query-bridges-always"])
    p = commands.add_parser("resume")
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "instrument":
        result = instrument(args.package, args.destination)
    elif args.command == "run":
        result = run(args.binary, args.output, args.modes, args.arms)
    else:
        result = execute(args.binary, args.output, json.loads((args.output / "plan.json").read_text()))
    print(json.dumps(result, indent=2))
    if result.get("failed_runs", 0):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
