import copy
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cleanann_diagnostics", HERE / "cleanann_diagnostics.py")
diagnostics = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(HERE))
try:
    spec.loader.exec_module(diagnostics)
finally:
    sys.path.pop(0)


@pytest.fixture
def evidence(tmp_path):
    inputs = tmp_path / "inputs"
    diagnostics.readiness.prepare(inputs, n=128, nq=2)
    config_path = inputs / "bridges-off.json"
    config = json.loads(config_path.read_text())
    config["jobs"][0]["content"]["search_phase"]["reps"] = 2
    config_path.write_text(json.dumps(config))
    job = copy.deepcopy(config["jobs"][0])
    content = job["content"]
    for section, key in (("build", "data"), ("search_phase", "queries"), ("search_phase", "groundtruth"), ("runbook_params", "runbook_path")):
        content[section][key] = str(inputs / content[section][key])
    result = [{"input": job, "results": []}]
    events = []
    query_count = 0

    def event(kind, index):
        return "ORYX_DIAG ", dict(event=kind, index=index, counters={"query_read_only": query_count}, depth_histogram={})

    for step in range(1, 9):
        if step % 2 == 0:
            raw = (inputs / "gt" / f"step{step}.gt10").read_bytes()
            labels = np.frombuffer(raw[8:88], dtype="<u4").reshape(2, 10).tolist()
            for rep in range(2):
                for query in range(2):
                    query_count += 1
                    events.append(event("read_only_before", query))
                    events.append(event("read_only_after", query))
            for rep in range(2):
                for query in range(2):
                    events.append(("ORYX_IDS ", dict(batch=step // 2 - 1, repetition=rep, query=query, ids=labels[query])))
            result[0]["results"].append({"Search": [dict(search_l=128, search_n=10, num_tasks=1,
                recall=dict(average=1.0, minimum=10, maximum=10, num_queries=2, recall_k=10, recall_n=10))]})
        elif step == 5:
            result[0]["results"].append({"Delete": {"vectors": 32}})
        else:
            result[0]["results"].append({"Insert": {"vectors_inserted": 64 if step == 1 else 32}})
        events.append(event("stage_end", step))
    return inputs, tmp_path / "result.json", tmp_path / "trace.log", result, events


def write_evidence(evidence):
    inputs, result_path, trace_path, result, events = evidence
    result_path.write_text(json.dumps(result))
    trace_path.write_text("\n".join(prefix + json.dumps(event) for prefix, event in events) + "\n")
    return inputs, result_path, trace_path


def test_independent_recall_and_read_only_validation(evidence):
    report = diagnostics.analyze(*write_evidence(evidence), "read-only", "bridges-off")
    assert report["returned_id_records"] == 16
    assert report["read_only_queries_checked"] == 16
    assert report["recall_at_10_by_step_and_repetition"] == dict.fromkeys(["2", "4", "6", "8"], [1.0, 1.0])


@pytest.mark.parametrize("fault", ["missing-id", "duplicate-record", "deleted-id", "duplicate-id", "changed-repeat",
    "missing-stage", "missing-boundary", "mutation", "pending-repair", "unaccounted-task", "repair-failed",
    "wrong-recall", "wrong-input", "bridges-off-updates", "duplicate-traversal"])
def test_invalid_evidence_is_rejected(evidence, fault):
    inputs, result_path, trace_path, result, events = evidence
    ids = [e for p, e in events if p == "ORYX_IDS "]
    if fault == "missing-id":
        events.remove(next(pair for pair in events if pair[0] == "ORYX_IDS "))
    elif fault == "duplicate-record":
        events.append(("ORYX_IDS ", ids[0]))
    elif fault == "deleted-id":
        next(e for e in ids if e["batch"] == 2)["ids"][0] = 0
    elif fault == "duplicate-id":
        ids[0]["ids"][1] = ids[0]["ids"][0]
    elif fault == "changed-repeat":
        target = next(e for e in ids if e["repetition"] == 1)
        target["ids"] = target["ids"][::-1]
    elif fault == "missing-stage":
        events.pop()
    elif fault == "missing-boundary":
        events.remove(next(pair for pair in events if pair[1].get("event") == "read_only_after"))
    elif fault == "mutation":
        next(e for _, e in events if e.get("event") == "read_only_after")["counters"]["repair_adjacency_writes"] = 1
    elif fault == "pending-repair":
        next(e for _, e in events if e.get("event") == "read_only_before")["counters"].update(repair_pending=1, repair_scheduled=1)
    elif fault == "unaccounted-task":
        events[-1][1]["counters"]["repair_scheduled"] = 1
    elif fault == "repair-failed":
        events[-1][1]["counters"].update(repair_scheduled=1, repair_failed=1)
    elif fault == "wrong-recall":
        result[0]["results"][1]["Search"][0]["recall"]["average"] = .5
    elif fault == "wrong-input":
        result[0]["input"]["content"]["build"]["data"] = "/wrong/base.fbin"
    elif fault == "bridges-off-updates":
        events[-1][1]["counters"]["bridge_submitted_edges"] = 1
    elif fault == "duplicate-traversal":
        events[-1][1]["counters"]["bridge_duplicate_records"] = 1
    with pytest.raises(ValueError):
        diagnostics.analyze(*write_evidence(evidence), "read-only", "bridges-off")


def test_patch_refuses_missing_or_ambiguous_source_anchor():
    with pytest.raises(ValueError):
        diagnostics.replace_once("changed source", "expected source", "patch")
    with pytest.raises(ValueError):
        diagnostics.replace_once("same same", "same", "patch")


def test_incomplete_service_maintenance_is_reported_without_losing_recall(evidence):
    inputs, result_path, trace_path, result, events = evidence
    events[:] = [(p, e) for p, e in events if not e.get("event", "").startswith("read_only_")]
    for prefix, event in events:
        if prefix == "ORYX_DIAG ":
            counters = event["counters"]
            counters["query_repairs"] = counters.pop("query_read_only")
    events[-1][1]["counters"].update(repair_scheduled=1, repair_abandoned=1)
    report = diagnostics.analyze(*write_evidence(evidence), "service", "bridges-off")
    assert report["maintenance_complete"] is False
    assert report["recall_at_10_by_step_and_repetition"]["8"] == [1.0, 1.0]
    with pytest.raises(ValueError, match="cancellation"):
        diagnostics.analyze(*write_evidence(evidence), "service-drained", "bridges-off")


def test_resume_refuses_changed_binary_or_input(tmp_path):
    binary = tmp_path / "binary"
    binary.write_bytes(b"original")
    output = tmp_path / "output"
    (output / "inputs").mkdir(parents=True)
    item = output / "inputs" / "file"
    item.write_bytes(b"data")
    plan = {"binary_sha256": diagnostics.readiness.sha256(binary),
            "input_sha256": {"file": diagnostics.readiness.sha256(item)}, "modes": [], "arms": []}
    binary.write_bytes(b"changed")
    with pytest.raises(ValueError, match="binary changed"):
        diagnostics.execute(binary, output, plan)
    binary.write_bytes(b"original")
    item.write_bytes(b"changed")
    with pytest.raises(ValueError, match="input changed"):
        diagnostics.execute(binary, output, plan)


@pytest.fixture
def heldout_evidence(evidence):
    inputs, result_path, trace_path, result, old_events = evidence
    config_path = inputs / "bridges-off.json"
    config = json.loads(config_path.read_text())
    config["jobs"][0]["content"]["search_phase"]["reps"] = 1
    config_path.write_text(json.dumps(config))
    result[0]["input"]["content"]["search_phase"]["reps"] = 1
    events = []
    counts = {"query_repairs": 0, "query_read_only": 0}
    def add(kind, index):
        events.append(("ORYX_DIAG ", dict(event=kind, index=index, counters=dict(counts), depth_histogram={})))
    for step in range(1, 9):
        if step % 2 == 0:
            add("adaptation_before", 0)
            counts["query_repairs"] += 1
            add("adaptation_after", 0)
            counts["query_read_only"] += 1
            add("read_only_before", 1)
            add("read_only_after", 1)
            events.extend((p, e) for p, e in old_events if p == "ORYX_IDS " and e["batch"] == step // 2 - 1 and e["repetition"] == 0)
        add("stage_end", step)
    return inputs, result_path, trace_path, result, events


def test_heldout_protocol_reports_separate_populations(heldout_evidence):
    report = diagnostics.analyze(*write_evidence(heldout_evidence), "held-out", "bridges-off")
    assert report["read_only_queries_checked"] == 4
    assert report["group_recall_at_10"]["6"] == {"adaptation": 1.0, "held_out": 1.0}


@pytest.mark.parametrize("fault", ["missing-adaptation-end", "wrong-evaluation-id", "duplicate-query-vector", "repeat-adaptation"])
def test_heldout_protocol_rejects_leakage_and_bad_boundaries(heldout_evidence, fault):
    inputs, result_path, trace_path, result, events = heldout_evidence
    if fault == "missing-adaptation-end":
        events.remove(next(pair for pair in events if pair[1].get("event") == "adaptation_after"))
    elif fault == "wrong-evaluation-id":
        next(e for _, e in events if e.get("event") == "read_only_before")["index"] = 0
    elif fault == "duplicate-query-vector":
        path = inputs / "queries.fbin"
        raw = bytearray(path.read_bytes())
        width = (len(raw) - 8) // 2
        raw[8 + width:] = raw[8:8 + width]
        path.write_bytes(raw)
    else:
        events.insert(2, copy.deepcopy(next(pair for pair in events if pair[1].get("event") == "adaptation_before")))
    with pytest.raises(ValueError):
        diagnostics.analyze(*write_evidence(heldout_evidence), "held-out", "bridges-off")
