"""Descriptive summaries of an already validated independent CPU run; no inferential claims."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import statistics

from intake_independent import checksums, digest, read, require


def distribution(values):
    values = list(values)
    if not values:
        return {"n": 0, "minimum": None, "median": None, "maximum": None}
    return {"n": len(values), "minimum": min(values), "median": statistics.median(values), "maximum": max(values)}


def budget_summary(budget):
    curves, selections = budget["curves"], budget["calibration_selected"]
    costs, lookup = {}, {}
    for row in curves:
        key = (row["seed"], row["order"], row["arm"], row["step"])
        full = (*key, row["ef"])
        require(full not in lookup, "duplicate curve")
        lookup[full] = row
        require(key not in costs or costs[key] == row["costs"], "inconsistent repeated costs")
        costs[key] = row["costs"]
    cases = {}
    for (seed, order, arm, step), cost in sorted(costs.items()):
        key = (seed, order, arm)
        case = cases.setdefault(key, {"seed": seed, "order": order, "arm": arm,
            "initial_allocation_seconds": 0, "update_seconds": 0, "insert_seconds": 0,
            "delete_seconds": 0, "maintenance_seconds": 0, "sampled_peak_rss_bytes": 0,
            "peak_native_bytes_lower_bound": 0, "checkpoints": 0})
        for field in ("initial_allocation_seconds", "update_seconds", "insert_seconds", "delete_seconds", "maintenance_seconds"):
            case[field] += cost[field]
        case["sampled_peak_rss_bytes"] = max(case["sampled_peak_rss_bytes"], cost["process_memory"]["peak_rss_bytes"])
        case["peak_native_bytes_lower_bound"] = max(case["peak_native_bytes_lower_bound"], cost["peak_native_bytes_lower_bound"])
        case["checkpoints"] += 1
    for case in cases.values():
        case["allocation_plus_updates_seconds"] = case["initial_allocation_seconds"] + case["update_seconds"]
    groups, seen = {}, set()
    for row in selections:
        key = (row["seed"], row["order"], row["arm"], row["step"], row["target"])
        require(key not in seen, "duplicate calibration decision")
        seen.add(key)
        group = groups.setdefault((row["arm"], row["step"], row["target"]), [])
        if row["selected_ef"] is not None:
            full = (*key[:4], row["selected_ef"])
            require(full in lookup, "selected width missing")
        group.append(row)
    calibration = []
    for (arm, step, target), rows in sorted(groups.items()):
        selected = [r for r in rows if r["selected_ef"] is not None]
        calibration.append({"arm": arm, "step": step, "target": target, "configurations": len(rows),
            "calibration_unreachable": len(rows)-len(selected),
            "evaluation_met": sum(r["evaluation_met_target"] is True for r in selected),
            "evaluation_missed": sum(r["evaluation_met_target"] is False for r in selected),
            "evaluation_recall": distribution(r["evaluation_recall"] for r in selected),
            "evaluation_median_ms": distribution(r["evaluation_median_ms"] for r in selected),
            "selected_efs": [r["selected_ef"] for r in rows]})
    return {"curves": len(curves), "calibration_decisions": len(selections), "unique_update_checkpoints": len(costs),
            "cost_cases": list(cases.values()), "calibration": calibration,
            "arm_costs": [{"arm": arm, **{field: distribution(c[field] for c in cases.values() if c["arm"] == arm)
                for field in ("allocation_plus_updates_seconds", "maintenance_seconds", "sampled_peak_rss_bytes")}}
                for arm in sorted({c["arm"] for c in cases.values()})]}


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def summarize(job, intake_report, output):
    job, intake_report, output = Path(job).resolve(), Path(intake_report).resolve(), Path(output).resolve()
    require(not output.is_relative_to(job), "output must be outside original evidence")
    intake = read(intake_report)
    require(intake.get("status") in ("passed", "passed_with_supplemental_validation"), "successful intake required")
    require(intake["evidence_manifest_sha256"] == digest(job / "SHA256SUMS"), "different evidence manifest")
    checksums(job, exact=True)
    budget = read(job / "budget-audit.json")
    require(budget["plan_sha256"] == intake["budget"]["plan_sha256"], "different budget plan")
    summary = budget_summary(budget)
    mechanism = read(job / "mechanism/results.json")
    groups = {}
    for row in mechanism:
        groups.setdefault((row["M"], row["order"], row["stage"]), []).append(row)
    summary["mechanism"] = [{"M": M, "order": order, "stage": stage,
        "recall": distribution(r["recall"] for r in rows),
        "conditional_gap": distribution(r["conditional_gap"]["mean_newest_minus_oldest_miss"]
            for r in rows if r["conditional_gap"]["mean_newest_minus_oldest_miss"] is not None),
        "eligible_queries": [r["conditional_gap"]["eligible_queries"] for r in rows]}
        for (M, order, stage), rows in sorted(groups.items())]
    summary.update(status=intake["status"], test_coverage=intake["tests"], intake_report_sha256=digest(intake_report),
        evidence_manifest_sha256=intake["evidence_manifest_sha256"],
        summarizer_sha256=digest(__file__), sustained=intake["sustained"], recovery=intake["recovery"],
        limits=["descriptive distributions across configurations on reused development data, not confidence intervals",
                "update phases are included in update_seconds; do not add them again",
                "RSS maxima are sampled before query sweeps, not certified total service peaks",
                "query latency includes Python; exact-buffer includes Python scan and merge",
                "no paper-scale efficacy or generalization claim"])
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output / "all-curves.csv", budget["curves"])
    write_csv(output / "all-calibration-decisions.csv", budget["calibration_selected"])
    write_csv(output / "update-cost-cases.csv", summary["cost_cases"])
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("intake_report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = summarize(args.job, args.intake_report, args.output)
    print(json.dumps({k: result[k] for k in ("status", "curves", "calibration_decisions", "unique_update_checkpoints")}))
