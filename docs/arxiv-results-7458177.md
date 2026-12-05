# arXiv A1 and first real-stream cost intake — 3 December 2026

The returned arXiv experiment supports an insertion-order effect on cohort retrievability in both tested HNSW implementations and both query sets. Epzero's repair reduces the measured gap by about 74% in this configuration. This is a qualified aggregate result, not an independently reconstructed query-level analysis or a cost-effectiveness claim.

## Evidence and checks

Job **7458177** completed with Slurm exit 0:0, elapsed 04:36:58 in the user-supplied accounting. Local evidence is in `build/pace-incoming/`; the receipt is `build/arxiv-intake-7458177.json`. All 95 entries in `EVIDENCE-SHA256SUMS` match, including all 21 build reports, arm identities, logs, resource files and the analysis. Build coverage is exactly two implementations × three orders × three seeds, plus three repaired Epzero builds. All recorded build exits are zero.

The retained original 1.225 GB submission archive also matches its pre-existing SHA-256 receipt (`797b7bd912d227435cb004da99e01afb47f1e7cfde585178ab7125529fc865cb`). All 110 manifest-listed package files, including compressed input payloads, were hashed in the archive. Its manifest is byte-identical to the returned manifest. See `build/arxiv-archive-audit-7458177.json`. Current local analysis and execution code also match the submitted hashes; two documentation files have subsequent dated additions. Hash consistency does not authenticate remote execution.

The returned checksum list omits `encoding-report.json`, `sample.json`, `build-status.txt` and `exit-code.txt`: the submitted shell script copies these in its exit trap, after making the checksum list. They are internally checked and hashed locally, explicitly distinguished from remotely listed files. The sample's encoding-report hash matches the returned encoding report. The original preliminary receipt's `manifest_sha256` field referred to **EVIDENCE-SHA256SUMS**, not `manifest.json`; the final receipt names both hashes explicitly.

Remote tests: **17 passing executions, one skipped execution**, representing **13 distinct passing tests and one distinct skipped test**; four preparation tests ran in both environments. The skip was the pinned-model encoder integration test because `LONGEVAL_BGE_MODEL` was unset. Separately, the production encoding report records 1,000 abstracts re-embedded individually on CPU with minimum cosine 0.9999998808 against GPU embeddings, exceeding 0.9999. This does not retroactively turn the skipped unit test into a pass. The recorded 1,000-abstract check exceeds the plan's stated 100-abstract check.

The new intake auditor independently checks configuration, complete arm/width coverage, recall mappings, subtraction of contrasts, exposure regressions, prediction flags and the pooled age curve's consistency with seed-11 recall. It does **not** recompute within-query risk differences or bootstrap intervals: their per-query count tables, returned labels, vectors and exact targets were not retained in this result package. Fourteen synthetic audit tests pass, including deliberate corruption and the distinction between a positive effect and a one-point prediction. These are validator tests, not new scientific runs.

## Configuration

- 3,259,971 indexed abstracts, 768-dimensional normalized BGE-base-en-v1.5 vectors; pinned model revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`.
- 5,000 new-content queries and 5,000 uniform queries held out before embedding. These are abstract queries, not labeled consumer search requests.
- Oldest, middle and newest fixed content thirds each contain 1,086,657 documents. Reversal moves those cohorts and preserves order within each third.
- Epzero **0.6.0**, uncompressed, and FAISS HNSW; M=16, efConstruction=100, seeds 11/29/47. Primary recall@100 and contrasts at ef=200; widths 100/200/400/800 are retained.
- Repair: eight extra backlinks and refinement at ef=100 after each calendar month. Insertion is sequential; returned repaired reports specify **two refinement threads**, qualifying the plan's single-thread wording. Eight builds could overlap on the node, so their timings cannot establish comparative costs.
- Reference neighbors use exhaustive float32 top-200 candidates rescored in float64, then top-100 selection. This is not a certificate of exhaustive float64 ranking.

## Primary results

Numbers are percentage points, with **reported** 95% query-bootstrap intervals. The measure is a Mantel–Haenszel miss-rate difference, newest versus oldest, stratified by query and exact-rank band. Seeds are combined within query; the 5,000 bootstrap draws resample queries while keeping the three seeds fixed. These intervals do not quantify variation over unseen build seeds or adjust for all tested contrasts.

| Queries | Implementation | As-arrived excess | Reversed minus as-arrived |
| --- | --- | --- | --- |
| New-content | Epzero | 1.581 [1.374, 1.784] | −2.592 [−2.829, −2.350] |
| New-content | FAISS HNSW | 1.258 [1.071, 1.451] | −1.902 [−2.105, −1.696] |
| Uniform | Epzero | 1.293 [1.140, 1.459] | −2.200 [−2.380, −2.027] |
| Uniform | FAISS HNSW | 0.967 [0.823, 1.115] | −1.630 [−1.791, −1.479] |

The reversal result supports insertion position as an explanation for the measured disparity under this controlled build intervention. It does not isolate pruning from other graph-state changes or imply the effect holds for every ANN implementation.

| Epzero queries | Repaired excess | Relative gap reduction | Mean recall before → after |
| --- | --- | --- | --- |
| New-content | 0.399 [0.225, 0.577] pp | 74.75% | 97.6515% → 98.1020% |
| Uniform | 0.332 [0.195, 0.472] pp | 74.35% | 98.0904% → 98.3391% |

The recall improvements are **0.4505 and 0.2487 percentage points**, not 74%. The latter percentage describes reduction of the conditional cohort gap. The oldest cohort's pooled miss-rate increase is 0.0542 pp (upper bound 0.1381) for new-content queries and 0.0191 pp (upper bound 0.0708) for uniform queries.

Prediction 1 **misses its prespecified magnitude in one of four cells**: FAISS/uniform is positive with its interval above zero, but its point estimate is below +1 pp. Keep that failure explicit. All four reversal cells meet the −1 pp criterion with intervals below zero. All four shuffled-position contrasts have intervals above zero. Both query sets satisfy all three repair criteria. All six exposure fits meet R²≥0.9 (approximately 0.929); these are descriptive, in-sample regressions on ten decile means, not confirmation of exchangeable attachment or a validated causal model.

The saved age curve deviates from the planned within-query curve relative to overall miss rate: it pools targets by year and uses only seed 11 and new-content queries. Treat it as exploratory and do not substitute it for the specified measure. Some early years have very few targets.

Plot and machine-readable primary table: `build/arxiv-results-7458177/primary-contrasts.{png,svg,csv}`. The figure labels intervals as reported, not independently reconstructed.

## First cost task

Job **7478692_0** also passes structural/numerical consistency intake against its original frozen package: **35 tests passed**, seven arms, 105 curves and 63 calibration decisions. It is only **seed 17, deletion fraction 0**, one of nine planned task cells. Receipt: `build/realstream-intake-7478692_0.json`.

The complete analysis still requires all nine cells: seeds 17/29/43 crossed with deletion fractions 0/0.1/0.3, totaling 945 curves and 567 decisions. Do not select an apparent winning arm from the first cell or bypass the full-grid gate. Input vectors stayed on node-local storage, so this intake does not independently recalculate nearest-neighbor recall. The LongEval query pool was used previously in development; the cost follow-up remains exploratory.

## Research and product decisions

The strongest current direction remains **configuration-dependent arrival-cohort retrievability, a controlled insertion-order intervention, and the maintenance cost needed to reduce disparities**. A1 adds a second real arrival-ordered corpus to the neighbor-retrieval evidence. It does not add relevance judgments or establish a new universally superior graph algorithm. Keep the DiskANN/LongEval near-null case and the static controls where repair did not consistently help.

Next, finish the complete real-stream cost grid and the final Rust CleanANN public-prefix replay. Report target failures, memory, update/maintenance costs and query latency together. If repair is dominated at matched quality/cost, the measurement and conditional mechanism paper can remain useful; do not rewrite the thesis around a selected winner. CleanANN's staged replacement fits the observed QoS CPU-minute limits, but submission/completion has not yet been reported and native replay arms are not checkpointed.

Before submission, address the missing query-level A1 artifacts. First check for retained node/job outputs if available; the submitted job was intentionally aggregate-only, so do not assume recovery is possible. If absent, a newly versioned rerun must retain compact per-query count tables and rank/label provenance, finalize checksums after all evidence copies, and implement the originally specified age curve. Label this as a post-result replication, preserve the existing analysis, and avoid changing thresholds after seeing results. It need not retain full embeddings indefinitely to retain the count tables needed for bootstrap reproduction. No duplicate GPU job is submitted here.

For consumers, these results favor optional quality diagnostics by arrival cohort and explicit maintenance controls over enabling expensive repair by default. A product diagnostic needs a representative query sample and trustworthy reference neighbors; raw degree statistics alone are not a recall guarantee. Keep the public 1.0 release and independent benchmark acceptance separate from these research conclusions. The stable candidate has green CI, but publishing and upstream benchmark acceptance remain outstanding.

## Reproduce the local audit

Run from the Oryx working tree; `build/` paths in this report refer to that tree. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.) A retained copy
of the returned arXiv evidence and receipts is also in the sibling research repository under
`research/longeval/arxiv-intake-7458177/`.

```powershell
build/collection-venv/Scripts/python.exe scripts/pace/intake_arxiv.py build/pace-incoming ../Epzero-research build/arxiv-intake-7458177.json
build/collection-venv/Scripts/python.exe -m pytest scripts/pace/tests/test_intake_arxiv.py -q -p no:cacheprovider
build/collection-venv/Scripts/python.exe scripts/pace/render_arxiv.py build/arxiv-intake-7458177.json build/arxiv-results-7458177
```

The original frozen package, returned evidence, prerecording and numerical outputs are unchanged.
