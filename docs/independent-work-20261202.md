# Work independent of arXiv job 7458177

This checklist tracks the user's requested independent work. A prepared remote experiment is not
a completed experiment. Existing measurements and earlier checkpoints remain unchanged.

| Workstream | Completion condition | Status |
| --- | --- | --- |
| Memory reclamation | Investigate capacity/vocabulary retention; implement reclamation; test score/identity/recovery invariants; measure churn | Complete locally: text rebuild and opt-in graph shrinking |
| Sustained workload | Mixed reads/updates, restarts, memory and latency observations on a larger local workload, with reproducible plan | Complete: 12,800 replacements; additional 72 recovery cycles across two platforms |
| CleanANN | Audit final-paper configuration; run defensible reproduction checks; clearly record unresolved paper-result requirements | Local checks complete; positive published-regime reproduction remains open |
| Cost comparisons | Freeze common data/query populations, complete maintenance accounting, memory/latency measurement and matched-budget analysis; validate runner | PACE job 7473644 and independent 1,260-row audit complete with disclosed supplemental test validation; descriptive cost/quality report saved; real-stream matched-budget claims remain open |
| Mechanism | Existing-data controls that separate order/cohorts, deletion and graph parameters; retain null results | 54-row development matrix audited; untouched real-stream confirmation remains open |
| Consumer workflow | Local ingestion and embedding integration, query workflow, actionable input errors, executable example | Complete, including real offline backend adapter check; semantic model quality not claimed |
| Concurrency decision | Document supported local deployment and boundaries; decide whether a new service/WAL is justified | Complete: embedded library and coordinated CLI; service/WAL deferred explicitly |
| Release readiness | Migration and installation documentation, source-built wheel and appropriate regression checks; no publishing without instruction | Complete: all five platform targets passed; 20 wheels built; installed source distribution passed 260 tests without skips; publishing skipped |
| Research synthesis | Reconcile new evidence and literature into the sibling research plan/manuscript without overstating novelty | Complete: dated report, evidence aggregate, plan and manuscript corrected |

No changes to job 7458177 are needed. Larger runs requiring PACE will be delivered with commands
and marked awaiting execution if this environment has no authenticated cluster connection.

See [results and limitations](independent-results-20261202.md),
[deployment guidance](collection-deployment.md) and
[PACE commands](../scripts/pace/README.md#independent-cpu-validation-and-cost-measurement).
The unresolved remote gates are independent of 7458177 too; they are not marked completed.

Post-submission follow-up: the original archive remains unchanged. Complete CleanANN configuration
checks and stricter cost/storage accounting passed re-audits of the existing eight cases and
1,260 rows. The research tests now pass 114 on Linux and 113 with one symlink-permission skip on
Windows. A result-intake tool and [analysis contract](research-analysis-contract-20261202.md)
are ready for returned evidence. The latest user-supplied queue snapshot identifies CPU job
7473644 as running (10 seconds elapsed) and arXiv job 7458177 as pending for Priority.
Completion evidence for either job has not yet been supplied; no live queue access is assumed.

The [source-release follow-up](release-validation-20261202.md) closes the local packaging and
full-adapter validation gap: license included in source/wheel artifacts, 260 packaged Python tests
without skips, and 11 archive-verifier tests on each tested OS. CI now includes source-artifact
testing and release-tag identity checks; the changed workflow has not been run remotely.

The [CleanANN preparation follow-up](cleanann-preparation-20261202.md) adds exact block-reused
reference generation for the released sequential schedule. A scaled 100-checkpoint audit matched
80,000 ordered labels and distances against brute force. It also records a pinned sequential
maintenance-path mismatch requiring resolution before paper-level cost comparisons. Paper-data
execution remains open; neither submitted job nor either original package was changed.

The [author-artifact follow-up](cleanann-author-artifacts-20261202.md) traces that maintenance
change to upstream's rebuttal-fix commit and audits 1,812 released aggregate search rows.
It provides a configuration derived from recorded MSTuring inputs, with only paths changed.
This resolves the origin of the source discrepancy; it is secondary evidence, not our rerun,
and the precise final-paper execution provenance is still open.

The [PACE readiness follow-up](pace-readiness-20261202.md) corrects the paper-derived MSTuring
dimension assumption using public file headers and provides a tested read-only remote snapshot
script. Progress on actual experiment intake/data preparation now needs that remote output;
another local toy run would not resolve those missing inputs.

Latest user-supplied snapshot, 2026-12-02 07:21:29 UTC: CPU job **7473644 completed** with
Slurm exit `0:0`, elapsed `00:09:48`, and workload status `exit_code=0 phase=done`. All expected
evidence-file presence checks passed. The exclusive-node run has therefore finished; full result
transfer and independent numerical intake remain pending. Job 7458177 was still pending for
Priority in that snapshot. The bounded filename scan found no MSTuring candidates; this does
not establish their absence elsewhere. Receipt: `build/pace-7473644-status-20261202.json`.

Intake is now complete with an explicit test-coverage qualification: all 1,557 returned files
passed transport checks; 250 remote tests passed and the one missing optional TREC check passed
separately on the original Python source under Linux. The 1,260-row budget and 54-row mechanism
audits passed independent recomputation. See [the full PACE results](pace-independent-results-7473644.md)
and the post-intake qualification in the analysis contract. The development cost rerun is no
longer awaiting results; paper-scale and untouched real-stream claims remain open.


## Execution follow-up — 2 December 2026

The full five-platform CI matrix is now complete, with 20 wheels and 260 passing source-package
tests (zero source-test skips). Two independent PACE packages are prepared and tested after
Linux extraction: CleanANN public-prefix replay (112 tests) and LongEval cost follow-up
(35 tests). The latter preserves the three actual arrival cohorts and discloses reuse of the
381-query development pool. Its nine-task grid is scheduled so the other eight tasks depend
on successful completion of task 0. A simulated Slurm test covers successful submission,
preflight rejection, partial submission and duplicate-retry rejection.

These packages have not run on PACE; full runtime and scheduler acceptance remain unknown.
The arXiv job is unchanged. Final scientific claims and manuscript completion require actual
returned results. Noninteractive SSH was denied; [the handoff](execution-handoff-20261202.md)
contains the authenticated transfer/submission commands. Original submitted archives are unchanged.
