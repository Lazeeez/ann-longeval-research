import copy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import summarize_independent as summary
finally:
    sys.path.pop(0)


def budget():
    curves = []
    for step in (1, 2):
        cost = {"initial_allocation_seconds": 2 if step == 1 else 0, "update_seconds": 10,
                "insert_seconds": 3, "delete_seconds": 2, "maintenance_seconds": 4,
                "process_memory": {"peak_rss_bytes": 100 * step}, "peak_native_bytes_lower_bound": 50 * step}
        for ef in (10, 16, 32):
            curves.append({"seed": 17, "order": "chronological", "arm": "base", "step": step,
                           "ef": ef, "costs": copy.deepcopy(cost)})
    decisions = []
    for target, ef, recall, met in ((.9, 10, .8, False), (.95, 32, 1., True), (.99, None, None, None)):
        decisions.append({"seed": 17, "order": "chronological", "arm": "base", "step": 2,
                          "target": target, "selected_ef": ef, "evaluation_recall": recall,
                          "evaluation_met_target": met, "evaluation_median_ms": 3 if ef else None})
    return {"curves": curves, "calibration_selected": decisions}


def test_costs_count_once_per_checkpoint_and_allocation_once():
    result = summary.budget_summary(budget())
    assert result["unique_update_checkpoints"] == 2
    case = result["cost_cases"][0]
    assert case["allocation_plus_updates_seconds"] == 22
    assert case["maintenance_seconds"] == 8
    assert case["sampled_peak_rss_bytes"] == 200
    assert case["peak_native_bytes_lower_bound"] == 100


def test_failed_calibration_and_failed_evaluation_are_distinct_and_retained():
    rows = {r["target"]: r for r in summary.budget_summary(budget())["calibration"]}
    assert rows[.9]["evaluation_missed"] == 1
    assert rows[.9]["calibration_unreachable"] == 0
    assert rows[.95]["evaluation_met"] == 1
    assert rows[.99]["calibration_unreachable"] == 1
    assert rows[.99]["evaluation_recall"]["n"] == 0
    assert rows[.99]["evaluation_recall"]["median"] is None


@pytest.mark.parametrize("mutation,match", [
    (lambda b: b["curves"].append(copy.deepcopy(b["curves"][0])), "duplicate curve"),
    (lambda b: b["curves"][0]["costs"].update(update_seconds=999), "inconsistent"),
    (lambda b: b["calibration_selected"].append(copy.deepcopy(b["calibration_selected"][0])), "duplicate calibration"),
    (lambda b: b["calibration_selected"][0].update(selected_ef=999), "width missing"),
])
def test_invalid_summaries_are_rejected(mutation, match):
    evidence = budget()
    mutation(evidence)
    with pytest.raises(ValueError, match=match):
        summary.budget_summary(evidence)


def test_cannot_summarize_before_intake(tmp_path):
    report = tmp_path / "intake.json"
    report.write_text('{"status": "pending"}')
    output = tmp_path / "summary"
    with pytest.raises(ValueError, match="successful intake"):
        summary.summarize(tmp_path / "job", report, output)
    assert not output.exists()
