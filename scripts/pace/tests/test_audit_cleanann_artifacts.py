import copy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import audit_cleanann_artifacts as audit
finally:
    sys.path.pop(0)


def evidence():
    schedule = {"dataset": "fixture", "stages": [
        {"step": 1, "operation": "insert", "start": 0, "end": 100},
        {"step": 2, "operation": "search"},
        {"step": 3, "operation": "delete", "start": 0, "end": 50},
        {"step": 4, "operation": "insert", "start": 100, "end": 150},
        {"step": 5, "operation": "search"}]}
    jobs = []
    for pair in audit.ARMS:
        content = {"build": {"data_type": "float32", "distance": "squared_l2", "num_threads": 64,
            "streaming": {"insert_cousin_edges": pair[0], "search_cousin_edges": pair[1], "release_after_repairs": 7}},
            "runbook_params": {"dataset_name": "fixture"},
            "search_phase": {"search-type": "topk", "reps": 1, "num_threads": [64],
                "runs": [{"search_n": 50, "recall_k": 50, "search_l": [128, 200]}]}}
        results = []
        for stage in schedule["stages"]:
            kind = stage["operation"].title()
            if kind == "Search":
                payload = [{"search_l": width, "search_n": 50, "num_tasks": 64,
                    "qps": [1000], "search_latencies": [2000],
                    "recall": {"num_queries": 2, "recall_k": 50, "recall_n": 50,
                               "minimum": 40, "maximum": 50, "average": .8 if stage["step"] == 2 else .9}}
                    for width in [128, 200]]
            else:
                payload = {"vectors_inserted" if kind == "Insert" else "vectors": stage["end"]-stage["start"],
                           "total_time": 500}
            results.append({kind: payload, "manager_overhead": 1})
        jobs.append({"input": {"type": "async-dynamic-index-run", "content": content}, "results": results})
    return jobs, schedule


def run(jobs, schedule):
    return audit.audit_jobs(jobs, schedule, queries=2, dtype="float32", metric="squared_l2")


def test_means_and_checkpoints_keep_arms_and_widths_separate():
    jobs, schedule = evidence()
    before = copy.deepcopy(jobs)
    rows = run(jobs, schedule)
    assert len(rows) == 6
    assert {r["arm"] for r in rows} == set(audit.ARMS.values())
    for row in rows:
        assert row["checkpoint_mean"] == pytest.approx(.85)
        assert row["first"] == .8 and row["last"] == .9
        assert row["search_steps"] == [2, 5]
    assert jobs == before


@pytest.mark.parametrize("field,value,match", [
    ("search_l", 256, "settings"), ("search_n", 10, "settings"),
    ("num_tasks", 1, "settings"), ("qps", [float("nan")], "qps"),
    ("qps", [-1], "qps"), ("search_latencies", [0], "latencies"),
    ("search_latencies", [2], "disagree"), ("qps", [1000, 1000], "repetitions"),
])
def test_search_and_timing_corruption_is_rejected(field, value, match):
    jobs, schedule = evidence()
    jobs[0]["results"][1]["Search"][0][field] = value
    with pytest.raises(ValueError, match=match):
        run(jobs, schedule)


@pytest.mark.parametrize("field,value", [("num_queries", 3), ("recall_k", 10), ("recall_n", 10),
    ("average", float("nan")), ("average", .5), ("minimum", -1), ("maximum", 51)])
def test_recall_population_and_range_corruption_is_rejected(field, value):
    jobs, schedule = evidence()
    jobs[0]["results"][1]["Search"][0]["recall"][field] = value
    with pytest.raises(ValueError):
        run(jobs, schedule)


def test_mixed_execution_is_rejected():
    jobs, schedule = evidence()
    jobs[0]["input"]["type"] = "async-dynamic-index-run-grouped"
    with pytest.raises(ValueError, match="sequential"):
        run(jobs, schedule)


def test_ablation_cannot_silently_change_other_settings():
    jobs, schedule = evidence()
    jobs[1]["input"]["content"]["build"]["streaming"]["release_after_repairs"] = 3
    with pytest.raises(ValueError, match="beyond bridge"):
        run(jobs, schedule)


@pytest.mark.parametrize("mutation,match", [
    (lambda j: j[0]["results"].pop(), "incomplete"),
    (lambda j: j[0]["results"][1]["Search"].pop(), "missing search"),
    (lambda j: j[0]["results"][0]["Insert"].update(vectors_inserted=99), "count"),
    (lambda j: j[0]["results"][2].update(manager_overhead=-1), "overhead"),
    (lambda j: j.__setitem__(1, copy.deepcopy(j[0])), "duplicate"),
])
def test_missing_stages_and_invalid_arms_fail(mutation, match):
    jobs, schedule = evidence()
    mutation(jobs)
    with pytest.raises(ValueError, match=match):
        run(jobs, schedule)
