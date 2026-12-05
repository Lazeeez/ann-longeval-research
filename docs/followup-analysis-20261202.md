# Follow-up intake and analysis, 2 December 2026

The four independent deliverables are implemented: frozen-package intake, deterministic analysis, a methods/citation correction pass, and a draft product PR. Submitted PACE packages remain unchanged. This is preparation for results; no pending job is counted as successful.

## Intake

Use Python 3.11+ with NumPy and PyYAML. Figures additionally require Matplotlib. Run from the Oryx root. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.) Extract returned evidence into separate directories and keep the original archives. Do not execute returned scripts. Use the locally retained frozen package directories for package validation.

```powershell
python scripts/pace/intake_followup.py cleanann <returned-job-folder> build/cleanann-execution-package-02/cleanann-execution-20261202 <new-intake-report.json>
python scripts/pace/intake_followup.py realstream_cost <returned-task-folder> build/realstream-cost-package-01/realstream-cost-20261202 <new-task-report.json> --task 0
```

Run cost intake separately for tasks 0 through 8. Task 0 belongs to 7478692; tasks 1–8 belong to 7478693. The seed/deletion mapping is pinned in `scripts/pace/contracts/followup-20261202.json`. Output paths must be new, outside both evidence and package directories. To independently recompute cost recall, add `--data <verified-reconstructed-data.npz>`; the submitted result folder does not preserve those node-local vectors.

Intake verifies the pinned package manifest, every listed file, exact file coverage, successful completion marker, exact test identities and no skips/failures, configuration, raw output dimensions and labels, retained timing summaries, cost consistency, and calibration choices. CleanANN intake checks all three arms, both search widths, all 100 checkpoints, the full configuration and ground-truth/provenance receipt links.

`passed_structural_validation` is deliberately qualified. Hash consistency does not authenticate a remote execution. CleanANN returns aggregate recall, not per-query neighbor results or the full ground truth; its local intake cannot recompute recall. Cost recall is independently recomputed only when the verified NPZ is supplied. Timings are re-summarized, not remeasured.

## Analysis

```powershell
python scripts/pace/analyze_followup.py <new-output-directory> <task0-report.json> <task1-report.json> <task2-report.json> <task3-report.json> <task4-report.json> <task5-report.json> <task6-report.json> <task7-report.json> <task8-report.json> <cleanann-report.json>
```

CleanANN alone can be analyzed first. Cost analysis requires all nine distinct tasks; it rejects changed evidence, stale validator reports, inconsistent data and incorrect task mapping before creating output. Missing tasks must not silently become a selected subset.

Outputs include all 945 cost curves, all 567 target decisions (including calibration-unreachable and evaluation-missed targets), 63 cost cases, within-job cost ratios, all 600 CleanANN search rows when present, descriptive tables and SVG/PNG figures. Costs count allocation and each update once across repeated search widths. No pooled latency confidence intervals or cross-dataset head-to-head comparisons are generated. CleanANN widths share graph history. The query split is exploratory because the pool was used earlier.

`--fixture` visibly labels synthetic previews and records `fixture_only: true`; it is for pipeline verification. Fixture figures provide no efficacy evidence. `--no-figures` permits table-only operation. Completed output contains a hash receipt; a failure during rendering leaves no completion receipt.

## Review and remaining dependency

Product PR: https://github.com/Lazeeez/Epzero/pull/1 (draft, no merge or publication). Release wheel/sdist validation passed on the exact head `3ead98883826b4a03a5940e9fb9dc5c0b6a9d1cf`: https://github.com/Lazeeez/Epzero/actions/runs/46859406416 . All 10 PR-triggered checks also passed, including thread/address sanitizers, fuzzing and three-node failover/recovery.

The methods audit and versioned reference register are in the sibling research repository: `docs/followup-methods-audit-20261202.md` and `paper-a/references.md`. Final numerical tables, experimental conclusions and submission readiness still depend on returned results for 7458177, 7478691, 7478692 and 7478693. No latest scheduler state is inferred from their original submission receipts.

## Verification completed

The new intake/analysis tests passed 37/37 on Windows. The expanded Linux suite passed 70/70 with no skips, including shared intake, summary, real-stream and CleanANN execution checks. Matplotlib 3.11.2 rendered the SVG/PNG fixtures. A full nine-task synthetic preview exercised all 945 curves, 567 decisions and 63 cost cases; its titles and receipt explicitly mark it as synthetic. The four submitted archive hashes remained unchanged. Evidence is recorded in `build/followup-completion-20261202.json`; PR check details are in `build/followup-product-pr-20261202.json`.
