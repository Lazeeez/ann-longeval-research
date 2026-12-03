# Does the Index Matter Over Time? Approximate Search, Index History and Collection Growth in Longitudinal Dense Retrieval

**Draft for the CLEF 2027 conference track (LNCS, long paper: 12 pages plus references). Version 2026-12-03.**
Includes pre-registered primary held-out results, E1–E4 follow-ups (full local grading, full-scale
insertion-order reversal, timing/ef sweeps, BGE second encoder), formal Propositions 1–3 (calibration
power, harmonic exposure & pruning, exact pooling-bias decomposition), SIGMOD 2026 hubness positioning,
and matched-cost repair qualification. Compile double-blind with `md2lncs.py --anonymous` and XeLaTeX.
Every number comes from verified evidence: `../HELDOUT_RESULTS.md`, `../HELDOUT_EXPLORATORY.md`,
`../../../docs/a3-mechanism-derivation.md`, `../../../docs/pace-independent-results-7473644.md`, and
the development result files. Results marked *exploratory* were designed after the held-out results were seen.

## Abstract

Longitudinal evaluation campaigns such as LongEval measure how retrieval effectiveness changes as a
collection grows, but their dense baselines use exact search, while deployed systems use an
approximate nearest-neighbour index that is built once and updated in place. On three snapshots of
LongEval-Sci 2026 (0.87M to 1.66M documents), we compare exact search with two HNSW implementations
and an IVF index under a pre-registered, hash-frozen protocol on 381 held-out queries. An index
updated in place is identical to one rebuilt from the same history in all 27 comparisons. At about
95% neighbour recall, approximate search loses 0.005–0.012 nDCG@10 per snapshot; the change in that
loss as the collection nearly doubled met a ±0.01 margin for two arms and was inconclusive for the
third, whose 50-query calibration missed a one-point drift in recall. In exploratory follow-ups, an
HNSW index built by appending misses later arrivals 1.25–1.33 times as often as first arrivals of
the same query; rebuilding the full collection in three insertion orders shows that
insertion position causes this, and a denser graph sharpens it. The effect appears in three HNSW
implementations, with a second encoder, and, twice as strongly, on the Big-ANN streaming benchmark. Giving each insertion
extra incoming links and refining each new batch removes the cohort disparity at a fraction of a rebuild's cost, though widening search remains competitive on total update-plus-query cost at high recall. Most documents that an
approximate index substitutes into the top 10 were never graded; we prove an exact one-sided pooling-bias decomposition showing why unjudged substitutes inflate measured loss under lenient assessors, and verify with a validated local judge that full grading shrinks the measured loss by 30–60% while leaving its change over time unchanged, though the LLM labels agree weakly with
human grades.

**Keywords:** Longitudinal Information Retrieval · Approximate Nearest Neighbour Search · HNSW · Evaluation Methodology · Pooling Bias · Insertion-Order Bias

## 1 Introduction

LongEval [5, 6] evaluates retrieval systems over successive snapshots of a growing collection. Its
dense baselines score every document for every query. Deployed dense retrieval instead runs on an
approximate nearest-neighbour (ANN) index, usually an HNSW graph [19] or an IVF partition, which is
built once and then updated as documents arrive. Operators rebuild such indexes on a schedule,
largely because they cannot tell whether a long-lived index has drifted.

Three questions follow, for evaluation methodology and for practice. Does the effectiveness lost to
approximate search stay constant as the collection grows, so that conclusions drawn with exact
search transfer to deployed systems? Does an index updated in place behave differently from one
rebuilt from scratch? And when a collection grows by appending, are its newest documents, the ones a
longitudinal evaluation is about, retrieved as reliably as its oldest?

Systems work tracks index quality over time in neighbour-recall units on unjudged workloads
[11–15]; IR work tracks effectiveness over time with exact search or a fixed index [4–7, 16]. We
join the two by following Stahlberg and Byrne's separation of search errors from model errors [3]:
the same embeddings are searched exactly and approximately at every snapshot, so the signed
ANN-minus-exact difference isolates the index.

Our contributions are:

- the first measurement of the ANN-minus-exact effectiveness gap over time on a relevance-judged
  collection, under a pre-registered, hash-frozen protocol, with an exact equivalence result for
  incremental maintenance under append-only growth;
- a formal calibration-power analysis (Proposition 1) tying the change in the gap to neighbour-recall
  drift and deriving the safety margin required to prevent small calibration sets from missing it;
- evidence at full collection scale, with a controlled reversal of the insertion order, three
  implementations, two encoders and the Big-ANN streaming benchmark, that an HNSW index built by
  appending under-retrieves its latest arrivals, explained by a parameter-free harmonic exposure and
  saturated-list pruning model (Proposition 2) that separates positional anti-hubs from geometric hubness;
- an exact signed pooling-bias decomposition (Proposition 3) and validated full-pool grading showing
  what pooled LLM labels can support when systems differ only in their index;
- pre-registered negative results for four query-driven graph-repair strategies at equal search work,
  a matched-cost evaluation of batch cohort repair, and a checksummed artifact.

## 2 Related Work

**Longitudinal evaluation.** LongEval [5, 6] provides snapshot collections with time-specific
judgments; Keller et al. [4] attribute temporal change to the components of a test collection;
DS@GT [7] and Still Fresh? [16] study the temporal robustness of retrieval pipelines. All use exact
search or a single fixed index.

**ANN effectiveness.** Lin [1] and Tu et al. [2] measure the effectiveness lost to an HNSW index on
static collections (about 0.01–0.02 nDCG@10). Zerhoudi et al. [21] compare flat, HNSW and IVF search
on subsets of increasing size; their subsets are sampled independently, so there is no time axis,
no index maintenance and no insertion order.

**Indexes under change.** FreshDiskANN [11] and SPFresh [12] maintain graph and partition indexes
under updates, Quake [13] adapts partitions to the workload, DeDrift [14] repairs IVF under content
drift and When to Repair [15] studies repair scheduling. They report neighbour recall and
throughput, not judged effectiveness. The NeurIPS'23 Big-ANN streaming track [24] ranks indexes by
recall averaged over a runbook's search steps, and CANDOR-Bench [25] extends it with drift, noise and
concurrent updates; we break recall down by when each target arrived. PLAID SHIRTTT [8], MURR [9] and AURORA [10] keep retrieval
current by changing the model or the representation; we hold the representation fixed.

**Insertion order, hubness and repair.** Elliott and Clark [20] show that HNSW recall depends on the order of
insertion, and CleanANN [26] that incremental Vamana insertion is sensitive to arrival order; we show which
documents bear the loss when a collection grows by appending. Xu et al. [27] attribute HNSW's in-degree
skew and isolated "anti-hubs" to intrinsic high-dimensional geometry under scrambled multi-threaded builds;
our harmonic exposure model (§5) proves that incremental insertion induces an orthogonal, purely temporal
anti-hub gradient even on exchangeable data. NGFix/RFix [17] and RoarGraph [18] add query-driven edges; we
screen this family against equal-work controls.

**LLM labels.** The lab's overview [6] reports that its LLM assessors grade far more documents
relevant than click-derived labels do. We quantify what this means for an index comparison (§6).

## 3 Experimental Setup

**Data.** LongEval-Sci 2026 (CORE scientific search) has three cumulative snapshots of 869,902,
1,322,720 and 1,661,900 documents, with no deletions. We use the released Qwen3-Embedding-4B
document vectors (2,560 dimensions, inner product) unchanged, after auditing that shared documents
keep bitwise-identical vectors, and encode queries with the organiser-specified model revision and
prompt. The 100 training queries are split into 50 calibration and 50 development queries; the 381
test queries were used once, after the protocol was frozen.

**Arms.** Two HNSW implementations, FAISS 1.16 and Epzero 0.5 (an open-source C++ library), separate
properties of HNSW from those of one code base. Every index is built single-threaded on Intel Xeon Gold
6226 nodes with construction seeds 11, 29 and 47.

| Arm | Construction | Search settings |
| --- | --- | --- |
| Exact | Float64 exhaustive top 100 | — |
| Epzero HNSW, FAISS HNSW | M 16, efConstruction 100 | ef 200 fixed; calibrated ef |
| FAISS IVF-Flat | nlist 1,024; training frozen at snapshot 1, or refreshed | nprobe fixed at its snapshot-1 value; calibrated |

A calibrated setting is the smallest ef in {100, 200, 400, 800}, or nprobe in {1, …, 1,024}, that
reaches 95% mean neighbour recall@100 on the 50 calibration queries at that snapshot. Each HNSW and
frozen-IVF index is maintained *incrementally* (each snapshot's new documents inserted into the
live index in lexical ID order) and also *rebuilt* from the identical insertion history.

**Measures.** nDCG@10 with linear gains and unjudged documents counted as non-relevant (agreeing
with pytrec_eval to 1e-12), and neighbour recall@100 against exact search.

**Protocol.** The protocol was frozen on 19 November 2026, before any test-query retrieval, by
hashing the protocol, configurations, analysis code and job scripts (55 files). The primary labels
are the released GPT-OSS-120B judgments, which the organisers produced for a depth-10 pool of the 24
submitted systems with a prompt adapted from UMBRELA [6, 22]. The panel is the 374 test queries with
a positive judgment at all three snapshots. For each calibrated arm A (Epzero HNSW, FAISS HNSW, IVF
with frozen training),

  D_A = [nDCG(A, s3) − nDCG(exact, s3)] − [nDCG(A, s1) − nDCG(exact, s1)],

averaged over seeds within a query, then over queries. Inference uses paired sign-randomization
tests (Holm-adjusted across the three arms) and 95% paired query-bootstrap intervals. A change is
*negligible* if its whole interval lies within ±0.01, *changed* if it is not negligible and its
Holm-adjusted p is below 0.05, and *inconclusive* otherwise. The analysis was run once.

## 4 Approximation Over Time

### 4.1 Index history has no effect

The incremental index and its identical-history rebuild are identical in all 27 held-out comparisons
(both HNSW implementations and IVF, three seeds, three snapshots): the same state fingerprints and
every ranking and score at every search setting. Formally, because deterministic sequential HNSW
insertion and frozen-partition IVF assignment are pure fold transitions $I_t = \mathcal{T}(I_{t-1}, x_t)$
without deletions or global re-indexing, incremental maintenance and identical-history reconstruction
are algebraically indistinguishable ($I_n^{\mathrm{inc}} \equiv I_n^{\mathrm{reb}}$). Under append-only
growth, "rebuild or keep updating" is therefore not a question of accumulated drift; a rebuild changes
results only if it alters the insertion order, resets non-deterministic thread scheduling, or re-trains
frozen centroids.

### 4.2 The gap and its change

Our exact search reproduces the lab's official dense baseline to within 0.0014 nDCG@10 at every
snapshot, under both the LLM and the click-derived DCTR labels.

**Table 1.** Primary contrasts, 374 queries, GPT-OSS-120B labels.

| Arm (calibrated) | Gap s1 | Gap s2 | Gap s3 | D (s3 − s1) | 95% interval | Holm p | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Epzero HNSW | −0.0057 | −0.0102 | −0.0117 | −0.0059 | [−0.0129, −0.0006] | 0.117 | inconclusive |
| FAISS HNSW | −0.0048 | −0.0049 | −0.0055 | −0.0007 | [−0.0038, +0.0027] | 0.687 | negligible |
| IVF, frozen training | −0.0065 | −0.0079 | −0.0080 | −0.0015 | [−0.0037, +0.0005] | 0.291 | negligible |

The gap stays below 0.012 at every snapshot, in line with the static estimates [1, 2]. For FAISS and
IVF the intervals are much narrower than the margin: they rule out a change larger than about 0.004
(two one-sided tests at ±0.004 pass), although in relative terms the gap could still have grown by
60-80%. *(Exploratory.)* The pattern holds under GPT-OSS-20B labels (D of −0.0074, −0.0017 and
−0.0014), when only grade 2 or any positive grade counts as relevant, and when every grade is
redrawn with the repeat behaviour of an LLM assessor (D moves by a standard deviation of at most
0.0007). Construction randomness matters more: Epzero's change comes mostly from one of its three
seeds (−0.011 against −0.003 and −0.004), and with seeds resampled as well as queries its interval
is [−0.0146, +0.0011]; over ten seeds (seven more, recorded in advance) it is −0.0034 [−0.0092,
+0.0015], within the margin. *(Exploratory.)* Exact search's
own nDCG@10 changes by +0.0070 [−0.0000, +0.0139] over the same snapshots, so the ±0.01 margin is as
large as the trend it protects: the collection can show that the loss to approximation did not move
by more than the margin, not that a longitudinal trend is preserved. The loss is also concentrated:
82–89% of queries lose nothing at snapshot 3, and the worst 5% carry 71–85% of it.

**A second encoder.** With BGE-base-en-v1.5 vectors and the same design, all three arms are negligible:
D is +0.0016 [−0.0040, +0.0084] for Epzero, −0.0027 [−0.0093, +0.0028] for FAISS and +0.0005 [−0.0012,
+0.0021] for IVF, and the 27 history comparisons are again identical. Paired with Qwen on the same 374
queries, D differs by −0.0020 [−0.0097, +0.0048] for FAISS and +0.0020 [−0.0008, +0.0050] for IVF, within
the margin; for Epzero by +0.0075 [−0.0017, +0.0205], so its small Qwen loss did not reproduce; with ten
seeds per encoder *(exploratory)* the difference is +0.0054 [−0.0030, +0.0165], still open. Exact search with BGE loses 0.037 nDCG@10 [0.026, 0.048] over the
same snapshots (Qwen: +0.007): the approximation's change stays within the margin under either trend.

### 4.3 Why the two HNSW arms differ: calibration

At fixed ef 200 both implementations lose neighbour recall at the same rate as the collection grows
(Epzero 94.5% to 93.5%, FAISS 94.4% to 93.6%; Figure 1b), and the worst tenth of queries recovers
only 65% of its true neighbours at snapshot 3. What differs is calibration. For two FAISS seeds the
calibration recall at ef 200 dipped to 94.4–94.6% at snapshots 2 and 3, so calibration chose ef 400,
which restored test recall to 95.3–95.7% and held the gap flat. Epzero's calibration recall stayed
at 95.1–95.6%, just above the target, so its ef never changed. The change in the gap tracks the
change in recall on the evaluated queries. *(Exploratory.)* At the same width the implementations
behave alike: at ef 400 Epzero's D is −0.0026 [−0.0059, +0.0002], inside the margin, against −0.0022
for FAISS, and at ef 200 their difference is not reliable (p = 0.20).

**Proposition 1 (Calibration Drift-Detection Power and Safety Margin).** Let per-query neighbour recall
at a fixed search width have mean $\mu_R = \tau - \delta$ ($\delta > 0$ below target $\tau$) and standard
deviation $\sigma_R$ across the query distribution. Under the central limit approximation for a
$n_{\mathrm{cal}}$-query calibration sample mean $\hat{R}_{n_{\mathrm{cal}}}$, a threshold rule
$\hat{R}_{n_{\mathrm{cal}}} \ge \tau$ fails to trigger a step-up with probability

$$P(\text{miss}) \approx 1 - \Phi\!\left(\frac{\delta \sqrt{n_{\mathrm{cal}}}}{\sigma_R}\right), \qquad \tau_{\mathrm{cal}} = \tau + z_{1-\alpha}\,\frac{\sigma_R}{\sqrt{n_{\mathrm{cal}}}},$$

where $\Phi$ is the standard normal CDF and $\tau_{\mathrm{cal}}$ is the safety-margined target needed to
bound the miss probability by $\alpha$. At snapshot 3 on LongEval-Sci, $\sigma_R \approx 0.11\text{--}0.12$
and $\delta \approx 0.014\text{--}0.015$ at ef 200, giving $P(\text{miss}) \approx 1 - \Phi(0.88) \approx 19\%$
at $n_{\mathrm{cal}} = 50$ — closely matching the empirical 21–22% failure rate when we draw calibration
sets from the test queries *(exploratory)*:

**Table 2.** How often calibration keeps the too-narrow width (Epzero / FAISS), and how often a paired
test detects the fall in recall from snapshot 1.

| Calibration queries | 25 | 50 | 100 | 200 | 400 |
| --- | --- | --- | --- | --- | --- |
| Rule keeps ef 200 | 32% / 32% | 21% / 22% | 11% / 12% | 4% / 4% | 1% / 1% |
| Paired test detects the fall | 35% / 33% | 51% / 51% | 73% / 73% | 89% / 90% | 96% / 98% |

Sampling noise alone explains why Epzero's calibration stayed at ef 200. A one-point safety margin
(96% instead of 95%) on 50 queries cuts the risk from 21% to 5.5%, at a wider mean width (416 to 522);
applied to the frozen runs, it moves both HNSW arms to ef 400, halves the loss and keeps D within ±0.01.

### 4.4 Search width, cost and repair

*(Exploratory.)* Searching every held-out HNSW index at ef 100 to 3,200 shows that the gap is a
steep function of neighbour recall (Figure 2), and that above about 98% recall the three snapshots
coincide. Timed on one thread (median of three calls per query), Epzero at ef 200 reaches 94.5% and
93.5% recall@100 at snapshots 1 and 3, with gaps of −0.006 and −0.012, in 2.5–2.7 ms; ef 400 reaches
96.8% and 96.3% (−0.003, −0.005) in 4.8–5.0 ms; ef 800 98.1% and 97.8% (−0.002, −0.003) in 8.9–9.2 ms;
and ef 3,200 99.4% and 99.1%, with no measurable gap, in 31–32 ms. FAISS is within 0.005 in recall and
5–8% faster at equal width. About 98% recall costs about 3.5 times the latency of a 95% setting;
latency follows the distance work, and growth adds 2–7% at a fixed width. IVF at its calibrated nprobe
needs 129–184 ms.

**Repair does not beat a wider search** (RQ4, development). Four pre-registered strategies were
screened against controls given the same distance work: resuming an exhausted search from skipped
candidates (3 wins, 186 ties and 11 losses in 200 paired comparisons), witness edges learned from
calibration queries (+0.02 points), the published NGFix/RFix repair [17] (+0.04 to +0.18 points at
similar latency) and bridges from encoder-generated pseudo-queries (−0.04 to −0.39 points). Each
raises recall at a fixed setting; none beats an ordinary wider search at equal work. In development,
the queries with zero recall recover on the unchanged graph with a wider search: failures are
search-coverage failures, not unreachable regions.

## 5 The Latest Arrivals Are Under-Retrieved

*(Exploratory.)* Each document is assigned to the snapshot in which it first appears. For every
exact top-100 neighbour we record whether the index returned it, and compare later arrivals with
first arrivals of the same query in the same exact-rank band (1–10, 11–50, 51–100), as a
Mantel–Haenszel risk ratio stratified by query and band [23]. In the held-out runs at snapshot 3,
HNSW misses documents that arrived after snapshot 1 1.33 [1.21, 1.47] (Epzero) and 1.25 [1.14,
1.38] (FAISS) times as often; IVF, which has no insertion order, 1.08–1.10 times. A ratio pooled over
all queries is higher (1.54–1.63 for HNSW) because queries whose neighbours are recent documents are
harder in every insertion order: the third of queries with the fewest recent neighbours misses
2.6–2.7% of its first-arrival neighbours, the other two thirds 7.4–8.8%. We chose the within-query
ratio after seeing the pooled one; the pooled contrast recorded in advance is reported beside it.

**Inserting the same documents in another order.** We rebuilt both HNSW implementations on all
1,661,900 snapshot-3 documents in three orders (as the documents arrived, shuffled, and with the
three arrival blocks reversed), three seeds each. The design and its pooled contrast were recorded
before any output was seen, and the as-arrived builds reproduce the held-out runs query for query.

**Table 3.** Miss ratio of snapshot-3 arrivals against snapshot-1 arrivals at ef 200, mean over
three seeds with 95% paired query-bootstrap intervals.

| Graph | Implementation | Ratio | As arrived | Shuffled | Reversed |
| --- | --- | --- | --- | --- | --- |
| M 16 | FAISS | within query | 1.28 [1.12, 1.47] | 1.03 [0.93, 1.14] | 0.82 [0.72, 0.92] |
| M 16 | Epzero | within query | 1.42 [1.25, 1.63] | 1.00 [0.90, 1.10] | 0.82 [0.72, 0.92] |
| M 16 | FAISS / Epzero | pooled | 1.60 / 1.75 | 1.23 / 1.20 | 0.97 / 0.98 |
| M 32 | FAISS | within query | 1.66 [1.40, 2.01] | 0.99 [0.87, 1.12] | 0.67 [0.54, 0.81] |
| M 32 | Epzero | within query | 1.65 [1.38, 2.02] | 0.99 [0.87, 1.11] | 0.69 [0.54, 0.82] |

The same documents are missed more when inserted last, as often as any others at a random position,
and less when inserted first (Figure 3). The recorded pooled contrast, as arrived minus reversed, is
+0.62 [+0.46, +0.80] for FAISS and +0.77 [+0.57, +0.98] for Epzero, and is above zero for every
seed and search width from 100 to 800. Within a query the reversed interval lies below 1 at every
width. Three stratified draws of half the collection give the same within-query ratios as the full
collection to within 0.04, and a 300,000-document sample the same pattern, so the effect does not
depend on collection size.

**A denser graph sharpens it.** With M 32 and efConstruction 200, also recorded before the jobs
ran, recall@100 at ef 200 rises from 0.93 to 0.96–0.97, but the misses that remain fall more heavily
on the latest arrivals (Table 3). Tuning the graph for recall does not remove the effect of
insertion position.

**Proposition 2 (Harmonic Exposure Law and Saturated-List Pruning in Incremental HNSW).** Consider
layer 0 of an HNSW graph built by sequential insertion of $n$ exchangeable vectors (as in a shuffled
build), where insertion $j$ selects $k_j$ existing neighbours (mean $\bar{k}$) and each node's list is
pruned once it exceeds $M_0 = 2M$. Decompose node $i$'s final in-degree as $\mathrm{in}(i) = S(i) + R(i)$,
where $S(i)$ counts surviving incoming links from later choosers $j > i$ and $R(i)$ counts surviving reverse
links placed in earlier nodes' lists at step $i$. Because exchangeable insertion $j$ selects each existing
node with equal marginal probability $k_j/(j - 1)$, node $i$'s expected cumulative later-chooser exposure
is exact with zero preferential attachment:

$$\mathbb{E}[C(i)] = \sum_{j=i+1}^{n} \frac{\mathbb{E}[k_j]}{j - 1} \approx \bar{k}\ln\!\left(\frac{n}{i}\right).$$

If a saturated neighbour list holds $\bar{L}$ links on average after bulk pruning, each subsequent addition
evicts an existing link at mean-field rate $\lambda = \bar{k}/\bar{L}$, saturating at $t^* = (\bar{L}-\bar{k})/\bar{k}$
in log-age $T = \ln(n/i)$ and yielding

$$R(i) \approx k_i \left(\frac{i}{n}\right)^{\lambda}, \qquad S(i) \approx \bar{k}\min(T, t^*) + \frac{\bar{k}}{\lambda}\bigl(1 - e^{-\lambda\max(0, T - t^*)}\bigr).$$

**Empirical verification and hubness separation.** In shuffled builds, position is independent of content
and query, yet the miss rate rises steadily from 4.9–5.0% in the first insertion tenth to 7.4–7.8% in the
last (Figure 4a), while base-layer in-degree falls from about 29 to about 12. Instrumented link-history
builds on SIFT ($n = 300{,}000$) confirm every term without fitting parameters to the scored seed: (i)
exposure $\sum_{j>i} k_j/(j - 1)$ matches measured $C(i)$ to within 1% across all ten deciles at both
$M = 16$ and $M = 32$; (ii) pruning removes links in bulk (mean 11.5 of 33 candidates at $M = 16$; 74% of
events remove $\ge 7$ links), primarily by distance with a mild age gradient (removal rate 0.27 in the
youngest fifth vs. 0.39 in the oldest), reducing the mean saturated list to $\bar{L} = 23.4$ (measured on
independent seed 29); and (iii) substituting $\bar{L} = 23.4$ predicts $S(i)$ within 0.3 links in every
decile at $M = 16$ (and within 1.8 links outside the oldest tenth at $M = 32$, where early long-range links
prune faster than uniform displacement). Late insertions are weakly connected, not unreachable: at most
0.06% have zero in-degree. Whereas Xu et al. [27] explain HNSW anti-hubs via intrinsic geometry under
scrambled multi-threaded construction, Proposition 2 shows that incremental insertion generates an
orthogonal, purely temporal anti-hub gradient. On GloVe and SIFT, with arrival groups assigned at random,
the same design gives shuffled ratios of 0.92–1.03, reversed intervals below 1, and identical decile
curves (Figure 4b, c): the bias is structural to incremental HNSW construction.

**Where it lands matters.** The within-query ratio is not one common ratio. Across rank bands it
agrees, but across queries it does not: a late arrival is missed 2.0–2.7 times as often as first
arrivals when it lands among mostly older neighbours, and only 1.06–1.33 times when its
neighbourhood is itself mostly new (in shuffled builds all groups are near 1).

**Three implementations and a public stream.** hnswlib, the reference HNSW library, gives the same
within-query ratios on a 300,000-document LongEval sample as the other two (as arrived 1.34 [1.20,
1.51], shuffled 1.00, reversed 0.77; within +0.04 of their mean). On Big-ANN's clustered MSTuring-10M
runbook [24], 10 million vectors arrive as 32 k-means clusters, each together with its own
neighbours. Reversing that order changes the gap between the newest and the oldest thirds' miss rates
by −11.2 [−11.5, −10.9] points for Epzero and −9.1 [−9.4, −8.8] for FAISS (−4.0 for Epzero on
LongEval), while a vector's position within its own cluster adds only 0.7–1.1 points. Arriving with its
neighbours does not protect a cluster: what counts is the global insertion position.

**A second encoder.** With BGE-base-en-v1.5 vectors of the same documents (768 dimensions, another
model family), under predictions recorded before any BGE vector existed, the within-query ratio is
1.31 [1.21, 1.42] as arrived, 0.99 shuffled and 0.81 reversed for Epzero, and 1.24 [1.14, 1.35], 0.98
and 0.84 for FAISS. As arrived minus reversed, the newest group's excess miss rate changes by +4.8
[+3.9, +5.7] and +4.0 [+3.1, +4.8] points (+4.3 and +3.4 with Qwen), while recall@100 differs by
less than 1 point between orders (0.6 and 0.8 at ef 200). On the 100 training queries the change is +4.1 [+2.0, +6.5] and +3.1
[+1.6, +4.9]. In the held-out arms at snapshot 3 later arrivals are missed 1.25 [1.16, 1.34] times as
often for Epzero and 1.19 [1.12, 1.28] for FAISS (1.33 and 1.25 with Qwen), and frozen IVF shows no excess
(−0.02 [−0.32, +0.30] points; Qwen +0.44). The effect is not specific to one representation.

**Effect on effectiveness.** On the 77 queries whose exact top 10 is at least half new content,
Epzero's calibrated arm, which stayed at ef 200, loses 0.026 nDCG@10 [0.006, 0.055], against 0.008
on the other 297; FAISS, whose search widened, loses 0.008 and 0.005. These queries were already
harder at snapshot 1, before any new content existed, and within strata of that difficulty the extra
loss is −0.017 [−0.045, +0.004] for Epzero and −0.003 for FAISS: most of it is query difficulty. Rebuilding in a random order
does not help: it spreads the misses across document ages without reducing them (snapshot-3 recall
0.933 against 0.936), does not reduce the fresh-content loss (Epzero −0.026 to −0.024, FAISS −0.009
to −0.017) and makes the other queries worse. A reordered rebuild is no remedy; a wider search lowers
every miss rate, and the repair below removes the gap between arrivals. With the pool graded in full (§6),
nDCG@10 at snapshot 3 differs between the as-arrived and reversed builds by +0.0013 [−0.0052, +0.0079] for
Epzero and +0.0043 [−0.0004, +0.0095] for FAISS: at the top 10 the order effect is not detectable, although
the newest documents' relevant neighbours are dropped less when inserted first (Epzero 4.0% against 3.3%,
FAISS 2.8% against 1.9%). The arrival effect is a fact about what the index retrieves; on these queries its
cost in ranked relevance is within ±0.01.

**A repair.** Late insertions lack the incoming links that earlier documents keep receiving from later
arrivals. We give each insertion eight more, from its closest construction candidates that it did not
choose, and refine each new batch once, with a search width of 100, at the batch's end. In Epzero's
default build path (8-bit codes; snapshot 1 bulk-built, snapshots 2 and 3 inserted) on all 1,661,900
documents, the within-query excess miss rate of snapshot-3 over snapshot-1 arrivals at ef 200 falls from
3.36 to 0.57 points on the test queries (change −2.79 [−3.41, −2.21]) and from 1.12 to −0.37 on the
100 training queries; a full rebuild gives 0.43 and −0.80. The oldest arrivals' miss rate changes by
+0.20 [−0.02, +0.42] points, less than a rebuild's +0.40, recall@100 rises by 0.56 points, and the cost
is 9% more insertion time and 54 s of refining on 24 cores, against 182 s for a rebuild. On the Big-ANN
stream the excess falls from 5.63 to −0.65 points and recall@100 at ef 200 rises from 74.7% to 80.9%,
above a rebuild's 79.2%. The repair was chosen on a 300,000-document development sample through
screens whose designs and predictions were recorded before they ran; refining the older documents
around each batch, or two narrow refine passes, made the gap worse or no better. On the BGE vectors
the excess falls from 3.31 to 0.36 points on the test queries (change −2.95 [−3.64, −2.27]; rebuild
0.38) and from 1.01 to −1.03 on the training queries, the oldest arrivals' miss rate changes by +0.08
[−0.29, +0.42] points and recall@100 rises by 0.90 points. Scored with the full grades, the repair halves the
share of the newest arrivals' relevant documents dropped from the top 10 (4.3% to 2.1%; rebuild 2.4%) and
leaves nDCG@10 unchanged (+0.0003 [−0.0033, +0.0035]). *Matched-cost caveat:* in a separate exclusive-node
control benchmark measuring total update plus calibrated query latency at a strict 0.99 recall target,
widening `ef` on an unrepaired index met 9/9 targets at lower update and query cost than batch repair
(8/9 targets, 1.8× update time); we therefore recommend batch repair specifically for cohort-equity or
recency-focused workloads rather than as a default latency optimization over wider search.

## 6 What the Labels Can Support

*(Exploratory.)* **Proposition 3 (Exact Signed Pooling-Bias Decomposition).** Let $\mathcal{P}_q$ denote the
judged pool for query $q$, $g^*(d) \ge 0$ a document's full-coverage relevance gain under an assessor, and
$g_{\mathrm{off}}(d) = g^*(d)\mathbf{1}[d \in \mathcal{P}_q]$ its official gain with unjudged documents
scored zero. Because exact search contributed to $\mathcal{P}_q$ (99.5–99.6% of exact top-10 documents are
judged), its official and full-coverage DCG@10 coincide up to $\le 0.5\%$ unjudged mass. Under shared
pool ideal DCG $Z_q$, the measured ANN-minus-exact gap of any approximate top-10 list $R^{\mathrm{ANN}}_q = (d_1,\dots,d_{10})$
decomposes as

$$G_{\mathrm{off}}(q) = G_{\mathrm{full}}(q) - B_{\mathrm{pool}}(q), \qquad B_{\mathrm{pool}}(q) := \frac{1}{Z_q}\sum_{r=1}^{10} \frac{g^*(d_r)\,\mathbf{1}[d_r \notin \mathcal{P}_q]}{\log_2(r + 1)} \ge 0.$$

Because $B_{\mathrm{pool}}(q)$ is strictly non-negative and scales linearly with both the unjudged
substitution rate $\Pr(d_r \notin \mathcal{P}_q)$ and assessor leniency $\mathbb{E}[g^*(d) \mid d \notin \mathcal{P}_q]$,
official pooled labels systematically **overstate** the magnitude of ANN loss whenever exact search is in the
pool and approximate substitutes fall outside it—while largely cancelling in the longitudinal difference
$D_A = G(s_3) - G(s_1)$ whenever the unjudged substitution rate is stable across snapshots.

**Coverage and local grading.** On LongEval-Sci, 76–82% of the documents that an HNSW index substitutes
into the top 10 are ungraded and count as non-relevant. *Condensed* scoring removes ungraded
documents from every ranking; we also graded every pooled pair (6,298, with every arm's top 10 at every
snapshot) with a local GPT-OSS-120B judge, the organisers' prompt and parser at temperature 0. On a
1,000-pair validation sample drawn before grading, it met all three thresholds fixed in advance: binary
agreement with the official grades 0.956 [0.941, 0.971] (required 0.90), linear-weighted kappa 0.884
[0.853, 0.912] (0.80), and nDCG@10 of complete lists within 0.0026 of the official one at every snapshot (0.02).

**Table 4.** Gap at snapshot 3 and D (snapshot 3 − 1) under three scoring rules.

| Arm (calibrated) | Gap: official | condensed | full grades | D: official | condensed | full grades |
| --- | --- | --- | --- | --- | --- | --- |
| Epzero HNSW | −0.0117 | −0.0056 | −0.0082 | −0.0059 | −0.0048 | −0.0050 [−0.0117, +0.0008] |
| FAISS HNSW | −0.0055 | −0.0007 | −0.0021 | −0.0007 | +0.0004 | −0.0002 [−0.0040, +0.0039] |
| IVF, frozen | −0.0080 | −0.0017 | −0.0030 | −0.0015 | +0.0003 | +0.0001 [−0.0021, +0.0025] |

Graded in full, the gap is 0.002–0.008 at every snapshot, against 0.005–0.012 with the official labels
(30% smaller for Epzero, about 60% for FAISS and IVF); under the local grades alone, scoring only the
officially graded documents instead of all of them widens the gap by 0.002–0.007 for every arm and snapshot. The pattern over time is unchanged:
coverage moves D by at most +0.0018 [−0.0004, +0.0041], so the equivalence results of §4.2 stand, with
Epzero's arm still the inconclusive one. **Leniency.** On the 29 test queries that also
have human grades (1,581 pairs), the LLM labels call 87% of the pairs relevant against 60%, with a
linear-weighted kappa of 0.24 [0.14, 0.36]; exact search scores 0.93 nDCG@10 under the LLM labels
and 0.56 under the human grades, uncorrelated per query.

Under lenient labels a substitute costs little when it is graded and its full gain when it is not, so
judgment coverage made up a third to two thirds of the measured gap; the local judge, validated against the same lenient
labels, shares their leniency, so the full grades measure the loss under these labels, not under human ones.
The results on neighbour recall, index history and arrival (§4.1, §4.3, §5) use no labels at all.

## 7 Discussion

**For longitudinal evaluation.** Two of three calibrated arms met the margin, and the third was
inconclusive because its search width was never widened while recall drifted down by about a point.
The loss at each snapshot, its change over time and the recall actually reached on the test queries
are different quantities, and a fixed search setting keeps none of them stable. A campaign that
reports ANN runs should report neighbour recall per snapshot beside nDCG, and should know that an
appended graph serves its newest documents worst, which is what a longitudinal evaluation measures.

**For operators.** Rebuilding an append-only index from the same history gains nothing, and
rebuilding in a new order only moves the misses; extra incoming links for each insertion and a refine of
each new batch remove the gap between arrivals for 9% more insertion work (§5), though widening search
remains competitive when optimizing pure recall–latency cost rather than cohort equity. What matters most
is the search width: re-check it as the collection grows, with a calibration set sized via Proposition 1
(or a safety margin on the target, §4.3), or target about 98% recall at about 3.5 times the latency. A
system whose users mostly look for new content should measure recall on those documents, not only on average.

**Why the loss is small.** Approximate search misses about 6.3% of the exact top 100 at ef 200 but
only 3.4–3.7% of the top 10; the top-10 neighbours it misses are less relevant than those it keeps
(mean grade 0.77–1.01 against 1.54); and many of the replacements are relevant documents the release
never graded: graded in full, the loss shrinks by 30–60% (§6).

## 8 Limitations

There is one collection and two embedding models, under which Epzero's small change in D did not
reproduce, so whether its arm agrees across encoders within the margin is open; and the collection only grows, so the equivalence result does not cover deletions or rewritten
documents; only the insertion-position effect was reproduced elsewhere (GloVe, SIFT, a third
implementation and the Big-ANN stream). The effectiveness results rest on lenient LLM labels, which the local judge that graded the
substitutes was validated against and shares; human grades cover 29 queries at one snapshot. The test queries were used
once for the frozen analysis, and every exploratory analysis reuses them. The within-query ratio was
chosen after the pooled result was seen and averages over query groups whose ratios differ. Three
construction seeds are too few for Epzero's change; the ten-seed result is exploratory. Calibration used 50 queries and a coarse
grid, a design choice that separates the two HNSW arms. The query-driven repair results come from
development screens; the arrival repair's effect on nDCG@10 is too small to detect with 374 queries.

## 9 Conclusion

At about 95% neighbour recall, approximate search lost 0.005–0.012 nDCG@10 under the organisers'
labels, and the change in that loss as the collection nearly doubled stayed within ±0.01 for two of
three calibrated arms. Incremental maintenance was equivalent to rebuilding. At a fixed width recall
fell by about a point, and an index built by appending missed its newest documents most; inserting
the same documents first reversed that, and a denser graph made it stronger. Extra incoming links for
each insertion and a refine of each new batch removed it, on LongEval and on the Big-ANN stream. Graded in
full by a validated local judge, the loss is 30–60% smaller than the official measure, 0.002–0.008, with the
same trend.

**Figure 1** (`figures/fig-gap-recall.pdf`). (a) ANN-minus-exact nDCG@10 by snapshot at calibrated
settings, mean over 374 queries and three seeds, with 95% query-bootstrap intervals. (b) Mean
neighbour recall@100 on the test queries; the dashed line is FAISS HNSW held at ef 200.

**Figure 2** (`figures/fig-recall-gap.pdf`). The gap against neighbour recall@100 across ef 100 to
3,200, for incrementally maintained (a) Epzero and (b) FAISS HNSW; darker lines are later snapshots.

**Figure 3** (`figures/fig-insertion-order.pdf`). Miss ratio of snapshot-3 arrivals against
snapshot-1 arrivals by insertion order, on all 1,661,900 snapshot-3 documents at ef 200, M 16:
(a) pooled over queries, (b) within the same query and rank band.

**Figure 4** (`figures/fig-position-full.pdf`). Miss ratio of each insertion decile against the
first, in shuffled builds at ef 200: (a) LongEval snapshot 3, (b) GloVe, (c) SIFT.

## Reproducibility

The artifact holds the frozen protocol and its hash receipt, every job script and packager, per-job
evidence checksums, and the analysis code with its tests. LongEval-derived data are not
redistributed; the scripts rebuild them from the official release.

## References

1. Lin. Operational Advice for Dense and Sparse Retrievers: HNSW, Flat, or Inverted Indexes? ACL 2025 (Industry Track), pp. 865–872, 2025. https://doi.org/10.18653/v1/2025.acl-industry.61
2. Tu et al. Approximate Nearest Neighbor Search and Lightweight Dense Vector Reranking in Multi-Stage Retrieval Architectures. ICTIR 2020, pp. 97–100, 2020. https://doi.org/10.1145/3409256.3409818
3. Stahlberg and Byrne. On NMT Search Errors and Model Errors: Cat Got Your Tongue? EMNLP 2019, 2019. https://doi.org/10.18653/v1/D19-1331
4. Keller, Breuer and Schaer. Evaluation of Temporal Change in IR Test Collections. ICTIR 2024, pp. 3–13, 2024. https://doi.org/10.1145/3664190.3672530
5. Cancellieri et al. LongEval at CLEF 2025: Longitudinal Evaluation of IR Systems on Web and Scientific Data. CLEF 2025, LNCS, pp. 363–387, 2025. https://doi.org/10.1007/978-3-032-04354-2_20
6. Bouaraba et al. Extended Overview of the CLEF 2026 LongEval Lab on Longitudinal Evaluation of Model Performance. CLEF 2026 Working Notes, CEUR vol. 4283, 2026. https://ceur-ws.org/Vol-4283/paper374.pdf
7. Miyaguchi, Afrulbasha and Pramov. DS@GT at LongEval: Evaluating Temporal Performance in Web Search Systems and Topics with Two-Stage Retrieval. arXiv:2507.08360, 2025.
8. Lawrie et al. PLAID SHIRTTT for Large-Scale Streaming Dense Retrieval. SIGIR 2024, pp. 2574–2578, 2024. https://doi.org/10.1145/3626772.3657964
9. Yang et al. MURR: Model Updating with Regularized Replay for Searching a Document Stream. LNCS, pp. 85–100, 2025. https://doi.org/10.1007/978-3-031-88708-6_6
10. Saravanan, Salla and Amancherla. AURORA: Neuro-Symbolic Continual Indexing for Evolving RAG Systems. Findings of ACL 2026, pp. 10179–10195, 2026. https://aclanthology.org/2026.findings-acl.495/
11. Singh et al. FreshDiskANN: A Fast and Accurate Graph-Based ANN Index for Streaming Similarity Search. arXiv:2105.09613, 2021.
12. Xu et al. SPFresh: Incremental In-Place Update for Billion-Scale Vector Search. SOSP 2023, pp. 545–561, 2023. https://doi.org/10.1145/3600006.3613166
13. Mohoney et al. Quake: Adaptive Indexing for Vector Search. arXiv:2506.03437, 2025.
14. Baranchuk et al. DeDrift: Robust Similarity Search under Content Drift. ICCV 2023, pp. 10992–11001, 2023. https://doi.org/10.1109/ICCV51070.2023.01012
15. Mandarapu and Kunkunuru. When to Repair a Graph ANN Index: A Matched-Budget Negative Result, and the Interpolated-Baseline Trap That Hid It. arXiv:2607.00728, 2026.
16. Kuissi et al. Still Fresh? Evaluating Temporal Drift in Retrieval Benchmarks. arXiv:2603.04532, 2026.
17. Hua et al. Dynamically Detect and Fix Hardness for Efficient Approximate Nearest Neighbor Search. Proc. ACM Manag. Data 3, pp. 1–28, 2025. https://doi.org/10.1145/3769783
18. Chen et al. RoarGraph: A Projected Bipartite Graph for Efficient Cross-Modal Approximate Nearest Neighbor Search. PVLDB 17, pp. 2735–2749, 2024. https://doi.org/10.14778/3681954.3681959
19. Malkov and Yashunin. Efficient and Robust Approximate Nearest Neighbor Search Using Hierarchical Navigable Small World Graphs. IEEE TPAMI, 2020. https://doi.org/10.1109/TPAMI.2018.2889473
20. Elliott and Clark. The Impacts of Data, Ordering, and Intrinsic Dimensionality on Recall in Hierarchical Navigable Small Worlds. ICTIR 2024, pp. 25–33, 2024. https://doi.org/10.1145/3664190.3672512
21. Zerhoudi et al. As We May Search. ICTIR 2026, pp. 425–435, 2026. https://doi.org/10.1145/3805713.3820402
22. Upadhyay et al. UMBRELA: UMbrela is the (Open-Source Reproduction of the) Bing RELevance Assessor. arXiv:2406.06519, 2024.
23. Greenland and Robins. Estimation of a Common Effect Parameter from Sparse Follow-Up Data. Biometrics 41(1), pp. 55–68, 1985. https://doi.org/10.2307/2530643
24. Simhadri et al. Results of the Big ANN: NeurIPS'23 Competition. NeurIPS 2025 Datasets and Benchmarks Track, 2025. arXiv:2409.17424.
25. Wang, Dong, Liao and Jin. CANDOR-Bench: Benchmarking In-Memory Continuous ANNS under Dynamic Open-World Streams. SIGMOD 2026. https://doi.org/10.1145/3786630
26. Zhang, Wei, Engels and Shun. CleanANN: Efficient and Robust Full Dynamism in Graph-Based Approximate Nearest Neighbor Search. SPAA 2026. https://doi.org/10.1145/3816782.3819219
27. Xu, Dai, Li, Wang and Yue. Through the Lens of Hubness: A Revisit on Graph-Based Approximate Nearest Neighbor Search. Proc. ACM Manag. Data (SIGMOD 2026), 2026. https://doi.org/10.1145/3802120
