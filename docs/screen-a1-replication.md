# Screen A1 replication: same run, query-level data retained

Recorded 5 December 2026, **after** job 7458177's results were seen and **before** any replication run. This is a
post-result replication: it is labelled as such everywhere it is used, it changes none of the frozen thresholds,
measures or predictions of `screen-a1-arxiv-stream.md`, and the original analysis stays the primary record.

## Why

Job 7458177 ran the frozen A1 protocol but returned aggregates only. Its per-query count tables, returned labels and
exact targets lived on the node's temporary disk and were deleted, so its bootstrap intervals cannot be reconstructed
independently (they are reported, not reproduced; see `arxiv-results-7458177.md`). Its age curve also deviated from
the specified measure 3: it pooled targets by year in one seed (11) and one query set, instead of the within-query
miss rate by arrival year relative to the overall rate. Its checksum list was written before the exit handler copied
four files, so those were hashed locally rather than remotely. A paper needs all three fixed or explained.

## What is the same

Everything that determines the measured numbers: the same package inputs (the arXiv metadata, the two 5,000-query
sets and the manifest, copied byte for byte from `arxiv-stream-03.tar.gz` after checking its SHA-256
797b7bd912d227435cb004da99e01afb47f1e7cfde585178ab7125529fc865cb and each input's hash), the same frozen modules
(`encode.py`, `stream.py`, `analyze.py`, `prepare.py`, byte-identical to the ones job 7458177 ran: the packager
refuses to build otherwise), the same model revision, the same 21 builds (three orders and two implementations at
seeds 11, 29 and 47, plus three repaired Epzero builds), the same widths, the same environment pins, the same node
type and parallelism. Encoding on a GPU is not bit-exact, so the vectors may differ in the last digits from the
original run's; the 1,000-abstract CPU re-embedding check bounds that (minimum cosine 0.9999998808 in job 7458177).

## What is added

1. **Retention** (`research/arxiv_stream/retain.py`). After the builds, the job keeps a mirror of the node's layout:
   every build's per-query tables at every width for both query sets (as int16: counts per query, group and band are
   at most 100, and sums of three seeds fit), the primary-width labels for both query sets, each build's report, and
   the sample's exact targets, cohorts, months and query vectors. No document vector is kept. A few hundred MB.
2. **Reproduction check.** The job re-runs the unchanged `analyze` on the retained copy and fails unless its output is
   byte-identical to the analysis of the full node data. The local test does the same on a miniature run.
3. **Measure 3 as specified** (`research/arxiv_stream/age_curve.py`). Operational definition, fixed here: in the
   `appended` builds of each implementation and query set, seeds summed within query; for query q and arrival year
   y, with n_qy targets, m_qy missed, and r_q the query's overall miss rate,
   `excess_y = 100 * sum_q (m_qy - n_qy r_q) / sum_q n_qy` points (primary) and
   `ratio_y = sum_q m_qy / sum_q n_qy r_q` (secondary). Intervals resample queries with the analysis's draws (5,000,
   seed 20261128). Years with fewer than 100 targets per seed are marked sparse and not interpreted. No prediction is
   attached to measure 3, as in the original protocol: it is descriptive.
4. **Evidence handling.** The checksum list is written last, in the exit handler, after every copy. The compute
   node's name is replaced by `pace-compute-node` wherever it is written (hardware summary, pytest's XML), so the
   returned evidence can be committed without redaction.

## Current release (added 5 December 2026, before any run)

Job 7458177 and the replication's main arms use Epzero 0.6.0, so the replication repeats what was run. The released
stable library is now Epzero 1.0.1 (concurrency fixes, new SIMD kernels, allocation changes; its persistence and API
are compatible with 0.6.0, and the A1 code runs on it unchanged: the 11 A1 tests pass on 1.0.1). A paper published in
2027 should also say whether the effect holds on the current release, so the same job adds a **current-release arm**:
the 12 Epzero builds (appended, reversed, shuffled and repaired at seeds 11, 29 and 47) again with Epzero 1.0.1, in
their own environment, on the same node, sample and settings. FAISS is not repeated (its version is unchanged).

It is analysed separately by the same unchanged code (`a1-analysis-epzero-1.0.1.json`, with its own age curve and its
own retained copy and byte-for-byte check) and never pooled with the 0.6.0 builds. Its role is descriptive: the paper
reports whether each Epzero contrast keeps its sign and whether its interval overlaps the 0.6.0 one. The frozen
predictions are scored on it only as a labelled sensitivity check; a pass on 1.0.1 does not replace a miss on 0.6.0, or
the other way round. A difference between releases is reported as a finding about the library versions, not hidden.
Cost: about one more hour on the node (33 builds instead of 21).

## How the result will be used

- The paper's primary A1 numbers remain job 7458177's. The replication's role is (a) to make the intervals
  reproducible from retained query-level tables, (b) to report measure 3 as specified, and (c) to show the
  conditional gaps re-occur on a second execution.
- If a replication contrast differs from the original by more than its interval width, both are reported and the
  difference is discussed; neither is dropped.
- Prediction outcomes are reported for both runs side by side. The missed cell of the original (FAISS / uniform below
  +1 point) is not re-scored as a pass if the replication happens to clear the threshold.

## Cost

One H200 node, about 4 h 40 min as job 7458177 took, plus a few minutes for retention and the second analysis; the
same 15 h 50 min limit. Scratch receives a few hundred MB (no vectors or indexes).
