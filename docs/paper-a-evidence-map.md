# Paper A: claims and the evidence behind each

Working map for the draft (`plan-paper-a.md`). Started on 28 November 2026; each row names the record that holds
the numbers. Epzero is named as one HNSW implementation among others. Rows marked *pending* wait for runs.

Scope update, 2 December 2026: claims are conditional on the measured workloads and configurations.
The older C++ CleANN screen is not evidence against final SPAA CleanANN. The local six-arm pilot
and held-out Rust diagnostics validate execution only; neither establishes real-data superiority.
See `plan-paper-a.md` for current decision gates and `screen-a2-cleanann.md` for evidence and limits.

## C1. Incremental graph insertion can disadvantage its newest vectors

| Evidence | Numbers | Record |
| --- | --- | --- |
| LongEval-Sci, real arrival order, two HNSW implementations (frozen order rerun) | newest cohort's within-query excess +2-3 points as arrived | `research/longeval/HELDOUT_EXPLORATORY.md` §13-14, §19 |
| Big-ANN stream, `msturing-10M-clustered` runbook | within-query position effect, both implementations | `scripts/pace/BIGANN_STREAM.md` |
| Public data with random arrival cohorts (SIFT, GloVe) | position alone produces the gradient | `HELDOUT_EXPLORATORY.md` §14 |
| A third HNSW implementation (hnswlib) | as the other two | `docs/screen-x1-hnswlib.md` |
| Independent FreshDiskANN-style Vamana | as arrived 1.32 (LongEval), 1.99 (SIFT) | `docs/screen-m3-vamana.md` |
| DiskANN's library | 1.43 on SIFT, 0.99 on LongEval | `docs/screen-m3-vamana.md` |
| arXiv in submission order, 3,259,971 abstracts (job 7458177) | newest third's excess over the oldest, Mantel–Haenszel risk difference in points: Epzero +1.58 [1.37, 1.78], FAISS +1.26 [1.07, 1.45] (new-content queries); +1.29 / +0.97 (uniform). Prediction 1 missed in one cell (FAISS, uniform: below +1 point). Reversal −1.63 to −2.59 in all four cells. Per-query tables not retained: intervals as reported, not reproduced | `docs/arxiv-results-7458177.md` |

Units: the LongEval, SIFT and Vamana rows report Mantel–Haenszel *ratios* (newest against oldest); the arXiv row
reports Mantel–Haenszel *risk differences* in points, as its frozen protocol specifies. Do not compare the two
directly; the manuscript states which measure each number is.

## C2. The bias follows insertion position, not content

| Evidence | Numbers | Record |
| --- | --- | --- |
| Reversing the same cohorts reverses who loses | change −3.4 to −4.3 points, two engines | `HELDOUT_EXPLORATORY.md` §19 |
| Shuffled builds: last insertion tenth against first | positive at every scale tested | `HELDOUT_EXPLORATORY.md` §14, `BIGANN_STREAM.md` |
| Fixed-effects logistic model (per-query) | odds ratios as arrived / shuffled / reversed 1.77 / 1.02 / 0.77 | `docs/analysis-r1-reanalyses.md` |

## C3. The mechanism: exposure minus pruning

| Evidence | Numbers | Record |
| --- | --- | --- |
| Choices by later arrivals equal exposure Σ k_j/(j−1), no preferential term | within 1% per tenth, M 16 and M 32 | `docs/screen-m1-accumulation-model.md`, `docs/a3-mechanism-derivation.md` §5 |
| Pruning is bulk and mainly by length | lists cut from 33 to about 21; farthest fifth removed 2.6× the closest | `docs/a3-mechanism-derivation.md` §7 |
| Measured-rate model, nothing fitted to the scored build | M 16: S within 0.3 links, R within 1.4 | `docs/a3-mechanism-derivation.md` §9 |
| List-process model | R within 0.7 (M 16) and 1.8 (M 32) links | `docs/a3-mechanism-derivation.md` §11 |

## C4. The tested repair reduces the gap at the reported settings and costs

| Evidence | Numbers | Record |
| --- | --- | --- |
| Extra back-links plus batch refine, LongEval full scale | gap removed, about 9% more insertion work | `research/longeval/paper/manuscript-long.md` §13 |
| Big-ANN stream | gap removed | `BIGANN_STREAM.md` |
| Sparse deletions (LongEval, 10% per step) | −1.93 [−2.36, −1.52] points, all of it | `docs/screen-m2-deletions.md` Part B |
| Historical C++ CleANN fork, selected deep window (not final SPAA CleanANN) | bridges barely fire; as arrived 1.47 / 1.50 (SIFT, off / on), 1.01 / 1.01 (LongEval): DiskANN's behaviour | `docs/screen-a2-cleanann.md` |
| Historical C++ CleANN fork, shallow window (not final SPAA CleanANN) | as arrived 1.53 / 1.00 (SIFT / LongEval) against 1.47 / 1.01 off; recall within 0.06 points | same, amendment 2 |
| Final SPAA CleanANN Rust candidate | pinned source and held-out protocol checked; comparative efficacy pending | `docs/screen-a2-cleanann.md` |
| NGFix by arrival (authors' code, query-fitted) | removes 3% (GloVe) and 10% (LongEval) of the as-arrived excess; recall +0.15 to +0.18 points | `docs/screen-a2b-ngfix.md` |

## C5. Deletion and other graph designs

| Evidence | Numbers | Record |
| --- | --- | --- |
| Heavy deletion with tombstones doubles the gap | +8.37 grown against +4.22 rebuilt | `docs/screen-m2-deletions.md` Part A |
| The repair alone closes a quarter of it | +6.20 | same |
| Compaction with the repair | +1.23 [+0.87, +1.60] points (85% of the grown excess removed), recall 0.797 | `docs/screen-a5-deletion-repair.md` |
| DiskANN's list slack protects late arrivals | slack: as arrived 1.29 SIFT, 1.04 LongEval; newest tenth's in-degree 25.0 and 27.4 (driver 1.99 / 1.32, 18.6 / 17.4; DiskANN 1.43 / 0.99, 26.4 / 28.1) | `docs/screen-a4-diskann-choices.md` |
| DiskANN's frozen start does not | a copy of the first vector: 1.98 / 1.31, newest tenth 18.6 / 17.4 (as the driver). A frozen node at the mean broke the graph on unit vectors | same, amendment |

## C6. Why benchmarks miss it

Streaming benchmarks (Big-ANN, CANDOR-Bench) average recall over the collection; Ada-ef and MERIT report overall
recall per batch. Prior work and its limits: `docs/arrival-bias-research.md` §7.

## C7. Independent development checks and claim boundaries — 2 December 2026

| Evidence | Result | Claim boundary |
| --- | --- | --- |
| Seven-arm cost development matrix | 1,260 rows / 80,640 query records audited | Saturated static sample; overlapping local diagnostics invalidate comparative timings |
| Order/M/deletion/density mechanism controls | 54 rows / 3,456 queries audited | Small mixed-sign conditional gaps; no universal mechanism or causal identification |
| Unmodified pinned Rust sliding execution | Eight cases, all 808 checkpoints recall 1.0 | Not a positive-regime reproduction or evidence against CleanANN |
| Product sustained workload | 12,800 replacements / 4,710 reader checks | Local correctness/storage observation, not ANN novelty or service guarantees |
| Additional recovery | 72 cycles / 24 deliberate exits across Windows/Linux | Process-exit consistency, not power-loss or network-storage certification |

Raw provenance and hashes: `research/longeval/independent-work-20261202.json`.
Literature update and research decisions: [independent results](independent-results-20261202.md).
The exposure expectation in C3 is conditional on exchangeable selection; random ordering alone
does not establish that assumption. Historic empirical fits remain measurements of their settings.

## Post-submission analysis safeguards — 2 December 2026

The user reports submitting the independent CPU package; its ID and results have not yet been
provided. Both submitted jobs and the original package are unchanged. The strengthened CleanANN
audit checks the complete declared configuration; all eight saved cases pass. Stricter cost/storage
accounting passes all 1,260 existing development rows without changing the prior audit output.
Research tests pass 114 on Linux and 113 on Windows with one symlink-permission skip.

[The analysis contract](research-analysis-contract-20261202.md) records intake gates, treatment
of failed calibration targets, complete cost accounting, correlated queries/seeds, competitor
provenance and null-result decisions before the newly submitted CPU results are inspected.
It does not amend the frozen A1 protocol or turn the reused Fashion sample into a confirmation set.
The new intake tool is tested locally; actual PACE intake awaits the returned evidence directory.
Receipts: `research/longeval/analysis-followup-20261202.json`. No new efficacy claim follows.


## Audited PACE evidence and remaining execution — 2 December 2026

Job 7473644 is no longer awaiting intake. All 1,557 returned files and both numerical audits
passed. The original no-skip gate was not met: 250 remote tests passed and one optional TREC
reference test skipped; that exact Python source passed the missing check separately on Linux.
This qualification is preserved in the result receipt, not hidden by rewriting the remote report.

| Evidence | Observed result | Interpretation |
| --- | --- | --- |
| Exclusive-node static development costs | 1,260 rows; all 756 calibration decisions retained; 73 evaluation misses | Reliable accounting for this reused Fashion sample; no real-stream efficacy claim |
| Base versus repair, final target 0.99 | 9/9 versus 8/9 evaluation cells meet target | Does not support a generally superior repair policy |
| Whole-case median allocation + updates | Base 1.1505 s; repair 2.1041 s | Descriptive across correlated seed/order cells; do not charge the repeated width rows again |
| Conditional mechanism controls | Gap −0.8197 to +2.8846 pp; 33 positive, 4 negative, 17 zero cells | Configuration-dependent behavior, not universal causal identification |
| Product platform gate | 20 wheels; five OS/architecture targets; 260 source tests without skips | Release engineering evidence, not research novelty |
| Prepared CleanANN / LongEval jobs | 112 / 35 packaged tests pass | Execution readiness only; full-scale runtime and numerical results pending |

Full numbers and qualification: [PACE results](pace-independent-results-7473644.md).
Commands, package hashes and remaining gates: [execution handoff](execution-handoff-20261202.md).
The existing arXiv job preserves aggregates/build reports rather than all per-query arrays;
returned evidence alone will not permit independently reconstructing every bootstrap.


## arXiv and first cost-task intake — 3 December 2026

Job 7458177 has completed and its aggregates are audited: all 95 checksum entries and 21 build
reports match, the original archive verifies all 110 manifest-listed files, and its manifest is
byte-identical to the returned manifest. Thirteen distinct remote tests passed (17 passing
executions, including four repeats) and one pinned-model integration test skipped; production encoding separately reports a 1,000-abstract CPU cross-check.
The local audit has 14 passing synthetic corruption/consistency tests.

The reversal contrast is negative in both implementations and both query sets (−1.630 to
−2.592 pp). Epzero repair reduces the conditional gap by 74.35–74.75%, with recall gains of
0.2487–0.4505 pp. FAISS/uniform misses the prespecified +1 pp magnitude threshold (0.967 pp).
Do not report every prediction as satisfied. The pooled single-seed age curve deviates from
the planned within-query relative curve, and query arrays were not retained for local bootstrap
reconstruction. The exposure fit is descriptive, and concurrent build timings are not comparative
cost evidence. Four exit-trap metadata/status files lack entries in the remote checksum manifest.

Cost job 7478692_0 passes its original-package intake: 35 tests, seven arms, 105 curves and
63 decisions. It supplies seed 17/deletion fraction 0 only. Eight cells of the full nine-cell
cost grid remain unavailable locally; complete-grid inference stays gated. The staged CleanANN
replacement is prepared for the observed QoS limit; no replacement job IDs/results are reported.

Details and decisions: [A1 result audit](arxiv-results-7458177.md).
Receipts, reported aggregates and figure: `research/longeval/arxiv-intake-7458177/`.
Preserve the conditional measurement/mechanism thesis and all negative controls. Neither this
replication nor the first cost cell establishes a generally superior repair policy.
