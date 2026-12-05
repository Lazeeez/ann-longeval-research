"""Deterministic CSV/tables and scientific plots from validated follow-up evidence.

Nine cost tasks are required together. Curves remain separated by job/deletion regime;
no pooled timing confidence intervals or cross-system dataset comparisons are produced.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from intake_independent import checksums, digest, read, require
import intake_followup
from summarize_independent import budget_summary, write_csv


def load_reports(paths, *, fixture=False):
    reports = []
    for path in paths:
        report = read(path)
        require(report["status"] == "passed_structural_validation", "successful intake required")
        if not fixture:
            validator = intake_followup
            if report.get('protocol_revision') == 'cleanann-staged-20261203':
                import intake_cleanann_staged
                validator = intake_cleanann_staged
            else:
                require('protocol_revision' not in report, 'unknown protocol revision')
            require(report["contract_sha256"] == digest(validator.CONTRACT) and
                    report["validator_sha256"] == digest(validator.__file__), "stale or different intake; rerun validation")
        job = Path(report["job"])
        require(report["evidence_manifest_sha256"] == digest(job / "SHA256SUMS"), "evidence changed after intake")
        checksums(job, exact=True)
        if report["kind"] == "realstream_cost":
            raw = read(job / "budget/audit.json")
            require(report["result"]["curves"] == raw["curves"] and
                    report["result"]["calibration_selected"] == raw["calibration_selected"], "edited intake values")
        elif report["kind"] == "cleanann":
            require(report["result"]["arms"] == read(job / "replay/complete.json")["arms"], "edited intake values")
        else:
            raise ValueError("unknown experiment")
        reports.append(report)
    costs = [r for r in reports if r["kind"] == "realstream_cost"]
    cleans = [r for r in reports if r["kind"] == "cleanann"]
    require(len(cleans) <= 1, "duplicate CleanANN report")
    if costs:
        require(len(costs) == 9 and {r["result"]["task"] for r in costs} == set(range(9)), "all nine distinct cost tasks required")
        expected = read(intake_followup.CONTRACT)["realstream_cost"]["tasks"]
        for report in costs:
            result = report["result"]
            spec = expected[result["task"]]
            require((result["seed"], result["fraction"]) == (spec["seed"], spec["fraction"]), "wrong seed/deletion task mapping")
        provenance = costs[0]["result"]["input_provenance"]
        for report in costs[1:]:
            for key in ("source_sha256", "document_order_sha256", "query_permutation", "batch_ends"):
                require(report["result"]["input_provenance"][key] == provenance[key], "different data across cost tasks")
    require(bool(costs or cleans), "no validated evidence")
    return costs, cleans


def cost_tables(reports):
    curves, decisions, costs, ratios = [], [], [], []
    for report in sorted(reports, key=lambda r: r["result"]["task"]):
        result = report["result"]
        context = {"task": result["task"], "fraction": result["fraction"]}
        summary = budget_summary(result)
        curves.extend({**context, **row} for row in result["curves"])
        for row in result["calibration_selected"]:
            category = "calibration_unreachable" if row["selected_ef"] is None else (
                "evaluation_met" if row["evaluation_met_target"] else "evaluation_missed")
            decisions.append({**context, **row, "outcome": category})
        cases = summary["cost_cases"]
        baseline = next(c for c in cases if c["arm"] == "base")
        for case in cases:
            costs.append({**context, **case})
            ratios.append({**context, "seed": result["seed"], "arm": case["arm"],
                "allocation_plus_updates_ratio_to_base": None if baseline["allocation_plus_updates_seconds"] == 0 else
                    case["allocation_plus_updates_seconds"] / baseline["allocation_plus_updates_seconds"],
                "sampled_peak_rss_ratio_to_base": case["sampled_peak_rss_bytes"] / baseline["sampled_peak_rss_bytes"]})
    return curves, decisions, costs, ratios


def save_figure(fig, path):
    fig.savefig(path.with_suffix(".svg"), metadata={"Date": None})
    fig.savefig(path.with_suffix(".png"), dpi=160)


def plots(cost_reports, clean_reports, output, *, fixture=False):
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["svg.hashsalt"] = "oryx-followup-20261202"
    import matplotlib.pyplot as plt
    prefix = "SYNTHETIC FIXTURE — NOT RESEARCH RESULTS\n" if fixture else ""
    for report in sorted(cost_reports, key=lambda r: r["result"]["task"]):
        result = report["result"]
        curves, _, costs, _ = cost_tables([report])
        fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), layout="constrained")
        for step, axis in enumerate(axes, 1):
            for arm in sorted({r["arm"] for r in curves}):
                rows = sorted((r for r in curves if r["arm"] == arm and r["step"] == step), key=lambda r:r["ef"])
                axis.plot([r["evaluation_median_ms"] for r in rows], [r["evaluation_recall"] for r in rows], marker="o", label=arm)
                for row in rows:
                    axis.annotate(str(row["ef"]), (row["evaluation_median_ms"], row["evaluation_recall"]), fontsize=6)
            axis.set(xlabel="Median query latency (ms; Python included)", ylabel="Reported evaluation recall",
                     title=f"Arrival checkpoint {step}", ylim=(0,1.02))
            axis.grid(alpha=.2)
        axes[-1].legend(fontsize=7)
        fig.suptitle(prefix+f"Cost task {result['task']}: seed {result['seed']}, deletion {result['fraction']:g}\nAll declared widths; no pooled timing inference")
        save_figure(fig, output/f"cost-task-{result['task']}-quality-latency");plt.close(fig)
        fig, axes = plt.subplots(1,2,figsize=(12,5),layout="constrained")
        for axis, field, label in [(axes[0],"allocation_plus_updates_seconds","Allocation + all updates (s)"),
                                    (axes[1],"sampled_peak_rss_bytes","Sampled process peak RSS (MiB)")]:
            axis.barh([r["arm"] for r in costs],[r[field]/(2**20 if field.endswith("bytes") else 1) for r in costs])
            axis.set_xlabel(label)
        fig.suptitle(prefix+f"Cost task {result['task']}: costs counted once; RSS is not a certified service peak")
        save_figure(fig, output/f"cost-task-{result['task']}-update-memory");plt.close(fig)
    for report in clean_reports:
        fig, axes = plt.subplots(1,2,figsize=(12,4.5),layout="constrained")
        for width, axis in zip((128,200),axes):
            for arm in report["result"]["arms"]:
                if arm["search_l"] == width:
                    axis.plot(arm["search_steps"],arm["recall"],label=arm["arm"])
            axis.set(xlabel="Runbook stage",ylabel="Reported recall@50",title=f"Search width {width}",ylim=(0,1.02))
            axis.legend(fontsize=7);axis.grid(alpha=.2)
        fig.suptitle(prefix+"CleanANN public-prefix replay; widths share an evolving graph")
        save_figure(fig,output/"cleanann-recall-by-checkpoint");plt.close(fig)


def analyze(paths, output, *, fixture=False, figures=True):
    output = Path(output).resolve()
    cost_reports, clean_reports = load_reports(paths, fixture=fixture)
    for report in cost_reports+clean_reports:
        require(not output.is_relative_to(Path(report["job"]).resolve()), "output must be outside original evidence")
    output.mkdir(parents=True, exist_ok=False)
    curves, decisions, costs, ratios = cost_tables(cost_reports)
    for name, rows in [("all-cost-curves.csv",curves),("all-calibration-decisions.csv",decisions),
                       ("update-memory-costs.csv",costs),("within-job-cost-ratios.csv",ratios)]:
        if rows:
            write_csv(output/name,rows)
    clean_rows = [{"arm":arm["arm"],"search_l":arm["search_l"],"stage":step,"reported_recall":recall}
                  for report in clean_reports for arm in report["result"]["arms"]
                  for step,recall in zip(arm["search_steps"],arm["recall"])]
    if clean_rows:
        write_csv(output/"cleanann-all-checkpoints.csv",clean_rows)
    title = "SYNTHETIC FIXTURE — NOT RESEARCH RESULTS" if fixture else "Validated follow-up evidence"
    lines = ["# "+title,"", "Descriptive results only. Recall is remotely reported unless intake explicitly records independent recomputation.", "",
             "| Task | Seed | Deletion | Arm | Allocation + updates (s) | Sampled peak RSS (MiB) |",
             "| --- | --- | --- | --- | ---: | ---: |"]
    lines.extend(f"| {r['task']} | {r['seed']} | {r['fraction']:g} | {r['arm']} | {r['allocation_plus_updates_seconds']:.6f} | {r['sampled_peak_rss_bytes']/2**20:.3f} |" for r in costs)
    lines += ["", "| Task | Target | Calibration unreachable | Evaluation missed | Evaluation met |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for task in sorted({r["task"] for r in decisions}):
        for target in sorted({r["target"] for r in decisions}):
            rows = [r for r in decisions if r["task"] == task and r["target"] == target]
            counts = [sum(r["outcome"]==category for r in rows) for category in ("calibration_unreachable","evaluation_missed","evaluation_met")]
            lines.append(f"| {task} | {target} | {counts[0]} | {counts[1]} | {counts[2]} |")
    (output/"tables.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    if figures:
        plots(cost_reports,clean_reports,output,fixture=fixture)
    receipt = {"status":"complete", "fixture_only":fixture, "cost_tasks":len(cost_reports), "cost_curves":len(curves),
        "calibration_decisions":len(decisions), "unique_cost_cases":len(costs), "cleanann_search_rows":len(clean_rows),
        "inputs":{str(Path(p).resolve()):digest(p) for p in paths},"analyzer_sha256":digest(__file__),
        "files_sha256":{p.name:digest(p) for p in sorted(output.iterdir()) if p.is_file()},
        "limits":["all calibration failures retained; failed targets are not dropped",
                  "update subphases are included in update_seconds; do not add them again",
                  "timings are compared within a job; no across-node pooled confidence intervals",
                  "CleanANN and LongEval are different workloads and are not a head-to-head comparison",
                  "source intake reports specify whether exact recall was independently recomputed"]}
    (output/"complete.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return receipt


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("reports",nargs="+",type=Path)
    parser.add_argument("--fixture",action="store_true",help="explicitly label all outputs as synthetic tests")
    parser.add_argument("--no-figures",action="store_true")
    args=parser.parse_args()
    result=analyze(args.reports,args.output,fixture=args.fixture,figures=not args.no_figures)
    print(json.dumps({k:result[k] for k in ('status','fixture_only','cost_tasks','cost_curves','cleanann_search_rows')}))
