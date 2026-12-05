# Screen A1 on Epzero 1.0.1: the same run on the released library, query-level data retained

Recorded 5 December 2026, **after** job 7458177's results were seen and **before** any run of this design. It changes
none of the frozen thresholds, measures or predictions of `screen-a1-arxiv-stream.md`.

**Amendment, 5 December 2026, before any run (user decision: every Epzero experiment moves to the released 1.0.1).**
The first version of this design repeated job 7458177 on Epzero 0.6.0 and added a 1.0.1 arm beside it. It now runs
A1 once, with Epzero 1.0.1 in place of 0.6.0; the 0.6.0 rebuild is dropped (package `arxiv-replicate-01` is
superseded by `arxiv-replicate-02` and must not be submitted). Job 7458177 (0.6.0) stays on record as the original
run; this run becomes the paper's primary A1 result.

## Why

Two reasons. First, the paper's claims should rest on the library people install: Epzero 1.0.1 (concurrency fixes, new
SIMD kernels and allocation changes since 0.6.0; persistence and API compatible, and the A1 code runs on it unchanged:
its 11 tests pass on 1.0.1). Second, job 7458177 returned aggregates only. Its per-query count tables, returned labels
and exact targets were deleted with the node's disk, so its bootstrap intervals cannot be reconstructed (they are
reported, not reproduced; see `arxiv-results-7458177.md`); its age curve deviated from the specified measure 3 (pooled
by year, seed 11 and one query set only); and its checksum list was written before the exit handler copied four files.

## What is the same as job 7458177

The package inputs (the arXiv metadata, the two 5,000-query sets and the manifest, copied byte for byte from
`arxiv-stream-03.tar.gz` after checking its SHA-256 797b7bd912d227435cb004da99e01afb47f1e7cfde585178ab7125529fc865cb and
each input's hash); the frozen modules (`encode.py`, `stream.py`, `analyze.py`, `prepare.py`, byte-identical to the
ones job 7458177 ran: the packager refuses to build otherwise); the model revision; the 21 builds (three orders and
two implementations at seeds 11, 29 and 47, plus three repaired Epzero builds); the widths; FAISS 1.16.0, numpy 2.4.6
and pytest 8.3.5; the node type and parallelism. Encoding on a GPU is not bit-exact, so the vectors may differ in the
last digits from the original run's; the 1,000-abstract CPU re-embedding check bounds that.

**What differs:** Epzero 1.0.1 instead of 0.6.0 for the 12 Epzero builds (the job checks the installed version).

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

## How the result will be used

- The paper's primary A1 numbers come from this run (Epzero 1.0.1 and FAISS 1.16.0), with intervals anyone can
  recompute from the retained tables. Job 7458177 (Epzero 0.6.0) is reported as the original run, side by side.
- The frozen predictions are scored on this run as written. The original's missed cell (FAISS / uniform below +1
  point) stays a miss in the record of job 7458177 whatever this run shows; FAISS's version did not change, so that
  cell is a direct re-execution and any difference there is run-to-run variation.
- An Epzero contrast that differs between the two runs by more than its interval width is reported as a difference
  between library versions and discussed; neither run is dropped.

## Cost

One H200 node, about 4 h 40 min as job 7458177 took, plus a few minutes for retention and the check; the same
15 h 50 min limit. Scratch receives a few hundred MB (no vectors or indexes).
