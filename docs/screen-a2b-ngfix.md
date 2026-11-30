# Screen A2b: NGFix against the arrival bias

Recorded on 29 November 2026, before any code for it was written or run. For paper A (`plan-paper-a.md`, A2).
Exploratory.

## Why

NGFix (arXiv:2510.22316; code `github.com/yuhuifishash/NGFix`, commit `9acd987`) repairs an HNSW graph after
it is built, using training queries and their exact neighbours: it adds edges where those queries' searches fail
(NGFix) or reach their neighbours late (RFix). It is query-driven, unlike the insertion-time repair of this study
and CleanANN's bridges. This project integrated it before (`research/longeval/ngfix_driver.cpp`, PACE job
7141656) on an 8,192-vector sample and measured overall recall only. The question here is whether it removes
the arrival bias when it repairs a graph grown by appending.

## Design

**Implementation.** The existing adapter, `research/longeval/ngfix_driver.cpp`, unchanged: ngfixlib's
`HNSW_NGFix` (inner product, M 16, its second width 48 as in the adapter), serial insertion in the order the base
file lists the vectors, then four variants of the same graph (`base`, `ngfix`, `rfix`, `ngfix_rfix`; NGFix
applied at (100, 100) and (10, 10) per training query, RFix at 10, as in job 7141656), each searched at ef 100,
200, 400 and 800, k 100. Compiled on a Gold 6226 node with GCC 13.3.0 and `-march=skylake-avx512` from the
pinned source in the verified package `longeval-ngfix-screen-02` (its kernels need AVX-512).

**Data.** The two inner-product samples of screens M1 and M3: LongEval (300,000 documents, the 381 test
queries) and GloVe (300,000 vectors, 1,000 queries, arrival cohorts assigned at random). Each sample's queries are
split by seed 2029 into a training half, used only to fit NGFix and RFix, and a test half, used only to score:
190 / 191 on LongEval, 500 / 500 on GloVe. The training queries' exact top 200 over the sample (float64
inner product, ties by position) is what NGFix is given.

**Orders.** As arrived (the sample's cohorts in order) and shuffled (seed 11), as in the order study. The base
file lists the vectors in insertion order; the adapter's IDs are mapped back to sample positions.

**Measures** (test queries; ef 200 unless stated; 5,000-draw query bootstrap): the within-query miss ratio of
cohort 3 against cohort 1 and the newest cohort's within-query excess (Mantel–Haenszel, strata query × exact-rank
band), in `base` and in each repaired variant, as paired differences; recall@100; the repair's time.

## Predictions

1. In the as-arrived `base` graph the ratio is above 1.10 on both samples (an HNSW graph grown by appending).
2. `ngfix_rfix` removes less than half of the as-arrived `base` graph's newest-cohort excess on both samples: it
   repairs the graph where the training queries fail, not where the newest vectors are.
3. `ngfix_rfix` raises test recall@100 at ef 200 by at most 1 point on both samples (job 7141656 found modest
   gains).

LongEval's 191 test queries give wide intervals; the result there is read as a direction. A result against a
prediction is reported as such. Aggregates only, in `research/longeval/`.

## Result (1 December 2026)

PACE job 7404731 (one Gold 6226, package `ngfix-arrival-01`; evidence archive SHA-256 5915970f…0460d, checked
locally, every file verified; the job's tests passed and its manifest matches the package built). Aggregates
`research/longeval/a2b-ngfix.json`. Graph builds took 72 s (GloVe) and 478–494 s (LongEval) on one thread; NGFix
with RFix took under a second to fit. Test queries, ef 200, 5,000-draw query bootstrap.

| Run | `base` ratio | `base` newest excess | `ngfix_rfix` minus `base`, excess | Recall@100, `base` → `ngfix_rfix` |
| --- | --- | --- | --- | --- |
| GloVe, as arrived | 1.16 [1.11, 1.21] | +3.12 [+2.17, +4.04] points | −0.10 [−0.34, +0.12] | 0.7949 → 0.7968 |
| GloVe, shuffled | 1.01 [0.96, 1.05] | +0.13 [−0.71, +1.02] | −0.10 [−0.34, +0.13] | 0.7971 → 0.7989 |
| LongEval, as arrived | 1.25 [1.07, 1.47] | +1.37 [+0.39, +2.34] | −0.14 [−0.40, +0.08] | 0.9433 → 0.9448 |
| LongEval, shuffled | 0.98 [0.83, 1.15] | −0.14 [−1.12, +0.81] | −0.07 [−0.29, +0.14] | 0.9443 → 0.9463 |

NGFix alone moves the excess as `ngfix_rfix` does (−0.11, −0.14); RFix alone moves it by 0.01 or less.

**Predictions.** (1) The as-arrived `base` ratio above 1.10 on both samples: **held** (1.16, 1.25). (2) `ngfix_rfix`
removes less than half of the as-arrived excess: **held** (3% on GloVe, 10% on LongEval, neither interval excluding
0). (3) Test recall rises by at most 1 point: **held** (+0.18, +0.15).

**Reading.** NGFix repairs the graph where its training queries fail; that leaves where the newest vectors sit
almost untouched. A query-driven repair and an insertion-time one address different defects, and only the second
addresses arrival.
