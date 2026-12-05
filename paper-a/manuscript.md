# Arrival-Cohort Retrievability in Incrementally Built Graph Indexes

*Working draft for PVLDB (plan: `docs/plan-paper-a.md`; evidence: `docs/paper-a-evidence-map.md`). Started on
28 November 2026. Updated 3 December 2026 with qualified arXiv A1 aggregate intake. Final CleanANN reproduction and the complete cost-matched grid remain pending.*

**Draft scope update, 2 December 2026.** Statements below summarize their recorded configurations,
not a universal property of incremental graphs. DiskANN's near-null LongEval result is a boundary
condition. The historical C++ CleANN experiment is not a final-paper comparison. A local synthetic
control pilot did not show a consistent repair advantage; it is protocol evidence, not a replacement
for the real-stream study. Update all generality and cost claims after the gates in
`docs/plan-paper-a.md`; the current draft is not submission-ready.

## Abstract

Incremental graph indexes are commonly evaluated by average nearest-neighbour recall. We study
whether this aggregate obscures differences in retrievability between document arrival cohorts.
Recorded experiments on LongEval-Sci, arXiv submission-order data and public streaming workloads show cohort disparities in
several HNSW and Vamana configurations, with a near-null DiskANN/LongEval case. Reversing fixed
content cohorts and conditioning on query and exact-rank band help distinguish insertion position
from query difficulty. We examine an exchangeable-choice exposure model and measured pruning
behavior, while recognizing geometry and graph state as possible violations of the model.
Extra backlinks, refinement, deletion and compaction change cohort outcomes in the recorded
settings. Their general cost advantage is unresolved. Additional small development controls are
mostly saturated and do not show a uniform repair benefit. The final CleanANN positive-regime
reproduction and matched-cost real-stream comparisons remain open. On arXiv, reversal changes the
conditional newest-versus-oldest miss-rate gap by −1.63 to −2.59 percentage points across two
implementations and two query sets. One prespecified +1-point magnitude prediction misses its
threshold. This replication is audited from aggregates; query-level bootstrap reconstruction is unavailable.
The intended contribution is a conditional measurement and mechanism study with explicit
maintenance budgets; this draft is not yet a submission-ready efficacy claim.

## 1. Introduction

Vector search systems add data continuously: documents, products and messages arrive in order, and rebuilding a
graph index from scratch for every batch is expensive. Incremental insertion, as in HNSW [@malkov2020hnsw] and
FreshDiskANN [@singh2021freshdiskann], is therefore an important deployment path. Streaming benchmarks such as
Big-ANN [@simhadri2024bigann] report aggregate recall alongside performance; we examine what this aggregate can obscure.

That average treats every vector alike. But in a growing collection the newest vectors are often what users look
for, and they are exactly the ones an incrementally built graph has had the least time to connect. We ask
whether a graph index finds its newest vectors less often than its oldest, why, and what it costs to fix.

**Contributions.**

1. **A measurement** that separates arrival from query difficulty: for each query and exact-rank band, the miss
   rate of a later cohort against the first (a Mantel–Haenszel ratio [@mantel1959]), and a controlled reversal that holds the
   final collection, queries and exact targets fixed and moves the same cohorts to the other end of the build.
2. **Configuration-dependent disparities across systems**: three HNSW implementations and two Vamana implementations, a real growing
   collection, a public streaming runbook, random cohorts on public data and arXiv in submission order
   (qualified aggregate audit; one magnitude prediction misses its threshold).
3. **A conditional mechanism model**: exchangeable-choice exposure minus approximate pruning, whose rate is
   set by the mean size of a full neighbour list; and a configuration-specific list-slack ablation
   that helps explain the near-null DiskANN/LongEval result.
4. **A measured maintenance tradeoff** among wider search, additional links, refinement, compaction,
   rebuild and a reference exact buffer, with exploratory historical competitor comparisons.
   Current controls do not establish a generally best repair. Positive-regime final CleanANN
   replay and real-stream matched-cost measurements remain pending.

## 2. Setting

An incremental graph index inserts vectors x_1, ..., x_n in order. Insertion j searches the current graph, chooses
k_j ≤ M out-neighbours with a pruning rule (HNSW's heuristic, or Vamana's RobustPrune with α > 1), and adds the
reverse link to each chosen neighbour, pruning that neighbour's list when it would exceed its bound M₀ (2M in
HNSW's base layer; R, or ⌊1.3 R⌋ before pruning in DiskANN [@subramanya2019diskann]). Search is a beam search of width ef (or L) from an
entry point.

**Arrival cohorts.** Document membership is fixed by first arrival in LongEval [@cancellieri2025longeval] snapshots, original runbook
thirds, or a seeded random assignment on public data. Reversal moves these same content cohorts; it does
not relabel them by their new insertion position. Position-decile diagnostics are a separate analysis.
Each query's top-100 reference targets may span multiple cohorts; eligibility depends on the statistic.
Ground-truth precision and candidate truncation are study-specific and must accompany each result.

**The within-query ratio.** For each query and exact-rank band (1–10, 11–50, 51–100) we count targets returned and
missed by cohort, and combine the strata into a Mantel–Haenszel risk ratio of a later cohort's miss rate against
the first's. Comparing within a query matters: queries whose neighbours are mostly new are harder in every
insertion order, and a pooled ratio confounds arrival with difficulty. The LongEval order-analysis code
averages the statistic over fixed seeds, then applies the same resampled query indices across builds
(5,000 draws, percentile intervals). The frozen arXiv A1 protocol instead averages seeds within query
before its query bootstrap. Neither procedure independently resamples seeds or estimates variability
over an unseen population of build seeds.

## 3. The bias across systems

**A real growing collection.** The processed LongEval-Sci vector snapshots contain 869,902, 1,322,720
and 1,661,900 vectors, respectively (recorded vector-scan manifests; these are processed index counts). Rebuilt on all 1,661,900 documents in three orders (as arrived, shuffled, cohorts reversed; three
seeds; M 16, efConstruction 100; ef 200; 381 queries), snapshot-3 arrivals are missed more as arrived and less
reversed:

| Graph | Implementation | As arrived | Shuffled | Reversed |
| --- | --- | --- | --- | --- |
| M 16 | FAISS HNSW | 1.28 [1.12, 1.47] | 1.03 [0.93, 1.14] | 0.82 [0.72, 0.92] |
| M 16 | Epzero | 1.42 [1.25, 1.63] | 1.00 [0.90, 1.10] | 0.82 [0.72, 0.92] |
| M 32 | FAISS HNSW | 1.66 [1.40, 2.01] | 0.99 [0.87, 1.12] | 0.67 [0.54, 0.81] |
| M 32 | Epzero | 1.65 [1.38, 2.02] | 0.99 [0.87, 1.11] | 0.69 [0.54, 0.82] |

Overall recall@100 differs by at most 0.44 points between orders, while the newest cohort's miss rate moves by 2.5
points and the oldest's by 1.6 in the opposite direction: an average over the collection cannot see the effect. A
denser graph (M 32) raises recall from 0.93 to 0.96–0.97 and sharpens the bias. hnswlib [@malkov2020hnsw] gives the same ratios on a
300,000-document sample (as arrived 1.34 [1.20, 1.51], shuffled 1.00, reversed 0.77), and a second encoder
(BGE-base [@xiao2023cpack]) 1.31 / 0.99 / 0.81.

**Position, not content.** With arrival groups assigned at random on SIFT and GloVe, shuffled ratios are 0.92–1.03
and reversed ratios' intervals lie below 1. In shuffled builds the miss rate rises steadily with insertion position
(4.9–5.0% in the first tenth to 7.4–7.8% in the last, LongEval), with position independent of content.

**A public streaming runbook.** Big-ANN's clustered MSTuring-10M runbook streams 10 million vectors as 32 clusters,
each arriving with its own neighbours. Reversing the order changes the gap between the newest and oldest thirds' miss
rates by −11.22 [−11.52, −10.91] points (Epzero) and −9.08 [−9.38, −8.79] (FAISS HNSW); a vector's position within
its own cluster adds only 0.7–1.1 points. What counts is the global insertion position.

**Vamana.** An independent implementation of FreshDiskANN's insertion shows the bias as strongly as HNSW (as
arrived 1.32 on LongEval, 1.99 on SIFT; reversed 0.65 and 0.42). DiskANN's library shows it on SIFT (1.43) but
hardly on LongEval (0.99); §5 explains why.

**arXiv in submission order (A1).** The returned run indexes 3,259,971 abstracts from 1986 to
November 2026 as normalized 768-dimensional BGE-base vectors, with 5,000 held-out new-content
queries and 5,000 uniform queries. Epzero 0.6.0 and FAISS HNSW [@douze2024faiss] use M=16, efConstruction=100,
seeds 11/29/47 and sequential insertion; primary evaluation is recall@100 at ef=200. The three
content cohorts stay fixed under reversal. Here the statistic is a Mantel–Haenszel **risk
difference**, rather than the ratios in the LongEval table above.

| Query set | Implementation | As-arrived excess (pp) | Reversed minus as-arrived (pp) |
| --- | --- | --- | --- |
| New-content | Epzero | 1.581 [1.374, 1.784] | −2.592 [−2.829, −2.350] |
| New-content | FAISS HNSW | 1.258 [1.071, 1.451] | −1.902 [−2.105, −1.696] |
| Uniform | Epzero | 1.293 [1.140, 1.459] | −2.200 [−2.380, −2.027] |
| Uniform | FAISS HNSW | 0.967 [0.823, 1.115] | −1.630 [−1.791, −1.479] |

Intervals are the returned 95% query-bootstrap intervals, with seeds combined within query.
The retained aggregates permit configuration and arithmetic checks, but not independent
reconstruction of query-level estimates or intervals. Three of four cells meet the prespecified
appended excess above +1 pp with an interval above zero; FAISS/uniform **does not meet the
magnitude prediction**. All four reversal cells meet the prespecified negative-change criterion.
All four shuffled last-versus-first insertion-decile intervals are positive.

Epzero's eight-extra-backlink, monthly refinement arm reduces the excess to 0.399 [0.225, 0.577]
pp on new-content and 0.332 [0.195, 0.472] pp on uniform queries, reductions of 74.75% and
74.35%. Mean recall improves by 0.4505 and 0.2487 pp respectively; both sets meet the recorded
oldest-cohort harm bound. This is not a cost-effectiveness comparison: builds overlapped on
the node, and refinement used two threads. The saved age curve is pooled, seed-11 and new-content
only, a deviation from the planned within-query relative curve; it is not used as confirmatory
evidence. Full intake, prediction accounting and qualifications:
[A1 result audit](../docs/arxiv-results-7458177.md).

## 4. The mechanism

**Exposure.** Under an exchangeable-choice assumption, insertion j chooses any given existing node with
probability k_j/(j − 1), so node i has an expected number of selections equal to Σ_{j>i} k_j/(j − 1) ≈ k̄ ln(n/i) later arrivals. Measured in
300,000-vector builds of LongEval and SIFT at M 16 and M 32, the number of later choosers matches this sum to within
1% in every tenth of those builds. This empirical fit does not prove uniform selection: random insertion
order alone does not remove geometry, hubness or graph-state effects. The number of neighbours an insertion keeps
grows over the build (13.1 to 17.1 at M 32, 10.6 to 12.3 at M 16), and the sum must use each insertion's own count.

**Pruning.** A node's in-degree is the links kept from later choosers, S(i), plus reverse links in earlier nodes'
lists, R(i). Recording every link's creation and removal in a 300,000-insertion build shows how lists are pruned:
in bulk (a full list of 33 candidates is cut to about 21), mainly by length (the farthest fifth of a list is removed
2.6 times as often as the closest), with a smaller effect of a link's age of its own (1.5 times, oldest against
youngest fifth).

**A model with nothing fitted to the build it predicts.** Let L̄ be the mean size of a list that has been pruned at
least once, measured in a build with another seed (23.4 at M 16). A link in a full list is removed at rate 1/L̄ per
addition; the additions after position p number A(p) = Σ_{j>p} k_j/(j − 1). Then

  S(i) = Σ_{j>i} (k_j/(j − 1)) · exp(−max(0, A(j) − (L̄ − k_j)) / L̄),  R(i) = k_i · exp(−A(i)/L̄).

At M 16 this predicts S within 0.3 links and R within 1.4 links in every tenth of a build it was not fitted on; the
oldest tenth keeps 26.0 links from later nodes against 26.3 predicted. At M 32 the reverse links that newer nodes
keep are under-predicted by up to 4.3 links; a simulated list process with the measured bulk-pruning rhythm and age
profile brings that to 1.8 but over-predicts the oldest tenth's S, which loses more than its age alone explains,
consistent with pruning by length. The exposure expectation is exact under its exchangeability assumption; the recorded pruning-model errors are about 4 links
in the oldest tenth and 1.8 elsewhere.

**Consequence.** The newest nodes enter with about k̄ incoming links and gain few before the build ends; the oldest
end with about 2.4 k̄. Late nodes are not unreachable (at most 0.06% have no incoming link); at ef 200 no missed
target was ever scored by the search. The misses are coverage failures of the traversal.

## 5. List slack as a configuration-dependent explanation

The independent Vamana driver and DiskANN's library differ in two known ways: DiskANN appends reverse links until a
list would exceed ⌊1.3 R⌋ before pruning it back to R, and it starts searches from a frozen node. Adding each to the
driver (R 32, L 100, α 1.2):

| Driver variant | SIFT, as arrived | LongEval, as arrived | Newest tenth's in-degree, SIFT / LongEval |
| --- | --- | --- | --- |
| as published (FreshDiskANN) | 1.99 | 1.32 | 18.6 / 17.4 |
| + list slack 1.3 | 1.29 [1.07, 1.56] | 1.04 [0.92, 1.17] | 25.0 / 27.4 |
| + frozen start, copy of the first vector | 1.98 | 1.31 | 18.6 / 17.4 |
| DiskANN's library | 1.43 | 0.99 | 26.4 / 28.1 |

Slack alone moves the driver to DiskANN's behaviour on both datasets, and DiskANN's own frozen start (a copy of the
first inserted vector) changes nothing: a newcomer's reverse links are kept until a
list holds 41 links, so its incoming links are not pruned away as the build continues. (A frozen node at the data's
mean, which DiskANN does not use, wrecked the graph on unit-normalised embeddings: α-pruning let it occlude most
other candidates.)

## 6. Repair

**The idea.** A late insertion lacks the incoming links that exposure gives earlier nodes from later arrivals. Stand
in for those later arrivals: when a vector is inserted, ask its closest construction candidates that it did not
choose to link to it (`extra_backlinks`), and reconnect each new batch once (`refine_links` from the batch's first
position, at a search width of 100). These interventions change construction and the stored graph;
the retrieval algorithm is unchanged.

**How it was found.** Seventeen development screens on a 300,000-document LongEval sample, each with its prediction
recorded before its run, narrowed the design: extra incoming links remove most of the newest cohort's excess at
small cost (4 links: 1.62 → 0.78 points, 8 links: → 0.41); a guaranteed floor of incoming links at insertion does
nothing, because the gradient is accumulation, not rejection; refining each batch at width 100 removes the rest.

**At full scale** (all 1,661,900 LongEval documents, three seeds, ef 200, decision margins recorded first):

| Repair | Newest cohort's excess (381 queries) | Confirmation queries (100) |
| --- | --- | --- |
| none (grown) | 3.36 points | 1.12 |
| 8 links + refine each batch at 100 | 0.57 (−2.79 [−3.41, −2.21]) | −0.37 |
| rebuild | 0.43 | |

The estimated difference from a rebuild is +0.14 [−0.48, +0.79] points of excess; this interval alone
does not establish equivalence. In this experiment, the oldest cohort is
no worse (+0.20 [−0.02, +0.42] points, less than a rebuild's +0.40), and recall@100 rises 0.56 points. The cost is
1.09× single-threaded insertion time and 54 s of refining on 24 cores per batch, against a 182 s rebuild; search work
rises 2.5%. On the Big-ANN stream the newest third's excess goes from 5.63 to −0.65 points and recall@100 at ef 200
from 74.7% to 80.9%, above a rebuild's 79.2%. With a second encoder, 3.31 → 0.36 points.

**With deletions.** Sparse deletions (10% of the live documents tombstoned before each later cohort) leave the bias as
it was (+1.88 grown against +1.64 rebuilt) and the repair removes it (−1.93 [−2.36, −1.52] points). Heavy deletion
with tombstones (Big-ANN's deletion runbook: 10 million inserted, 5.4 million deleted) doubles it, in both
implementations measured:

| Arm (Epzero, three seeds) | Newest cohort's excess | Miss rate, oldest / newest third | Recall@100 |
| --- | --- | --- | --- |
| grown, tombstones | +8.37 [+7.99, +8.74] | 13.5 / 18.6% | 0.772 |
| rebuilt from the live set | +4.22 [+3.81, +4.62] | 20.1 / 21.6% | 0.731 |
| repaired, tombstones kept | +6.20 [+5.86, +6.53] | 11.4 / 14.5% | 0.827 |
| rebuilt and repaired | +1.23 [+0.87, +1.60] | 17.0 / 16.2% | 0.797 |

Tombstoned nodes keep routing searches, which raises recall by 4 points but mostly for the old documents built around
them; new arrivals cannot link to them. The repair alone helps every cohort but closes only a quarter of the gap.
Compaction and the repair address the two causes separately: rebuilding the live set removes the tombstones' routing
(+8.37 → +4.22), and growing it with the repair removes the arrival order's (+4.22 → +1.23), 85% of the grown index's
excess in all, with recall 2.5 points above it. Keeping the tombstones gives the highest recall (0.827) but most of
the bias.

**Exploratory repair comparisons.** The CleanANN screen used the older C++ `CleANN` fork at commit
`6bee643`, with R 32, insertion budget 100 and a depth window [20, 23) on 300K vectors. The as-arrived
ratio was 1.47 without and 1.50 with bridges on SIFT, and 1.01 with and without on LongEval. A shallower
window [14, 17) also left the ratios close to the no-bridge arm (1.53 on SIFT and 1.00 on LongEval).
These are measurements of that fork and those settings, not a reproduction of the final published system.

The final SPAA 2026 paper (§5.1) links `SylviaZiyuZhang/cleanann-rust` and specifies R = 64,
L_I = 128, α = 1.2 and S = {log₂|D| − 1, log₂|D|, log₂|D| + 1}. The earlier screen's window was
misattributed to that final setup. A public-prefix replay of the final Rust artifact is pending; author input hashes and an exact
paper-table mapping are unavailable, so it is not yet a paper-level numerical reproduction. An
arrival-cohort comparison is also pending;
we draw no conclusion here about the final method's ability to remove the bias.
See `docs/screen-a2-cleanann.md` for the dated provenance correction and unchanged measurements.

NGFix, one component of Hua et al.'s hardness-detection and repair work [@hua2026ngfix], repairs a built HNSW graph with training queries and their exact neighbours, adding edges where their
searches fail. With the authors' code (one thread, M 16), fitted on half of each sample's queries and scored on the
other half, it removes 3% of the newest third's excess on GloVe (+3.12 → +3.01 points, interval of the change
[−0.34, +0.12]) and 10% on LongEval (+1.37 → +1.23, [−0.40, +0.08]), and raises recall by 0.15–0.18 points. These limited settings do not establish a general failure of
query-driven repair to benefit recent documents; both change intervals include zero.

## 6.1 Audited development cost controls

An exclusive PACE CPU run evaluated seven arms over three seeds, three within-batch orders,
four deletion checkpoints and five search widths on the reused Fashion development sample.
All 1,260 curve rows and 54 mechanism rows passed independent numerical audits. Calibration
selected widths separately from evaluation, retaining all target failures: among 756 correlated
configuration/target decisions, calibration reached every requested target, but evaluation
missed it in 73 cases. This is not an estimated population failure probability.

| Arm | Median allocation + all updates (s) | Median sampled peak RSS (MiB) | Final target 0.99 met (of 9 cells) |
| --- | ---: | ---: | ---: |
| Base | 1.1505 | 103.44 | 9 |
| More links (M32) | 1.1821 | 105.44 | 4 |
| Repair | 2.1041 | 103.46 | 8 |
| Compact | 1.5973 | 124.01 | 4 |
| Compact + repair | 2.6047 | 124.03 | 8 |
| Rebuild | 0.8458 | 137.77 | 6 |
| Python exact buffer | 0.4716 | 116.21 | 6 |

Costs count allocation once and each update once, despite repeated query-width rows. These
are descriptive medians across correlated configurations, not confidence intervals or paired
causal estimates. RSS includes the interpreter and input arrays and is sampled before query
sweeps; it is not a certified service peak. Query costs include Python dispatch and buffer
merging, so the reference buffer's expense does not refute an optimized native implementation.
All arms met the final 0.95 evaluation target in these nine cells. A general repair advantage
does not follow: at target 0.99, the base arm met more evaluation cells while paying less update
cost than repair. Retain the full curves rather than selecting a favorable threshold.

The remote correctness suite had 250 passes and one missing optional TREC check; the exact
submitted Python metric source subsequently passed that check separately on Linux. This is
an explicit validation qualification, not a claim that the original 251-test no-skip gate passed.
The numeric audits themselves passed. See `docs/pace-independent-results-7473644.md` and its
receipt for provenance. The prepared LongEval follow-up preserves actual arrival boundaries,
uses fixed calibration/evaluation query indices, and spans deletion fractions 0/0.1/0.3.
Its already-used query pool makes it exploratory. Task 7478692_0 (seed 17, no deletion)
has passed intake with seven arms, 105 curves and 63 decisions; the other eight task cells
have not been returned locally. Complete-grid cost conclusions remain pending.

## 7. Related work

**Insertion order.** Elliott and Clark [@elliott2024ordering] showed that HNSW's recall depends on insertion order when the order is
correlated with the data (ordering by intrinsic dimensionality or category moves recall by up to 12 points).
CleanANN [@zhang2026cleann] showed that FreshVamana's insertion is not robust to the order of insertion on clustered synthetic data
(recall per round about 10 points below a rebuild under a uniformly random order) and repaired it with bridge edges.
Our intended distinction is conditional document-cohort measurement, beyond aggregate order sensitivity;
this is not a claim of exhaustive absence of cohort analysis from all prior work.

**Dynamic indexes.** FreshDiskANN [@singh2021freshdiskann] studies streaming graph maintenance and consolidation; IP-DiskANN
[@xu2025ipdiskann] studies in-place updates. These are relevant alternatives when accounting for query, update and memory
cost together. Our repair screens do not establish superiority over complete dynamic systems.

**Evaluation.** Big-ANN [@simhadri2024bigann] includes a streaming evaluation track. PQR-Search [@loh2026pqr] and CTR [@li2026ctr] distinguish aggregate
recall from query-level quality requirements under different assumptions. Our question concerns the
documents being missed, grouped by arrival cohort. This distinction is not a claim that earlier
benchmarks never measure subgroups.

**Growing networks.** In preferential-attachment models [@barabasi1999] degree can grow with age. Section 4 uses a
conditional exchangeable-choice model of exposure and an approximate pruning process. It does not
prove that HNSW or Vamana implements uniform attachment; node geometry and hubness can break the assumption.

**Recent repair and guarantee work.** REWEAVE [@li2026reweave]
uses online HNSW rewiring from query feedback; generic adaptive graph repair is therefore not a
sufficient novelty claim. PQR-Search [@loh2026pqr] and
Certify-then-Rectify (CTR) [@li2026ctr] address recall guarantees/certification
with their own assumptions, distinct from our document-cohort measurement. In-place deletion
repair in IP-DiskANN [@xu2025ipdiskann] is relevant to complete-system cost comparisons.
Use the corrected SPatch v2 [@mishra2026spatch] theoretical claims rather than the
withdrawn linear patch-edge sufficiency claim. These targeted readings do not establish novelty
by exclusion; see `docs/independent-results-20261202.md` for review scope and current gates.

## 8. Limitations

- **One labelled real collection.** LongEval-Sci is the only real growing collection with relevance labels; the
  neighbour-level bias is replicated on public data, a public runbook and arXiv (qualified aggregate intake), the effectiveness results
  only on LongEval.
- **Development and prerecording.** The measure was chosen after the first pooled result. Dated protocols
  record subsequent decisions, including the frozen A1 screen; this audit does not certify the timing
  of every historical decision. Reused development queries are not an untouched confirmation set.
- **The model is conditional.** Exposure is exact only under exchangeable selection, not automatically
under random insertion. Pruning is approximate; the measured-rate model
  predicts the links kept from later nodes within 0.3 links and reverse links within 1.4 at M 16, but under-predicts
  newer nodes' reverse links at M 32 by up to 4.3, and
  the list-process model trades that error for the oldest tenth's.
- **Construction concurrency.** Primary controlled-order builds insert sequentially to fix the order.
  Refinement can use multiple cores. The pending CleanANN replay uses 64 workers, so within-batch
  scheduling is not the same controlled intervention. These experiments answer different questions.
  A1 repaired builds used two refinement threads despite the plan's general single-thread wording.
- **Implementations.** Three HNSW implementations (FAISS, hnswlib, Epzero) and two Vamana (DiskANN, an independent
  driver); other graph families (NSG, τ-MNG, RoarGraph) are untested.

- **Development nulls and cost validity.** The new static image controls are mostly saturated and
  show no uniform conditional cohort disadvantage or repair benefit. Their queries were previously
  used in development. Other diagnostics overlapped local cost runs, invalidating comparative
  timing claims. The exclusive-node rerun has now completed with disclosed supplemental test
  validation; the static development results below still do not establish a real-stream cost advantage.
- **Competitor validity.** Eight unmodified Rust CleanANN sliding checks all achieved recall 1.0,
  which validates execution but not a positive published regime or a depth convention. The final
  competitor gate is still open; the historical C++ screen cannot establish final-method failure.

- **A1 retention and protocol deviations.** Query tables, labels and vector/target arrays were not
  returned, so the reported within-query estimates and bootstrap intervals cannot be independently
  reconstructed locally. Four metadata/status files were copied after checksum generation and are
  locally hashed only. Thirteen distinct remote tests passed (17 passing executions, four repeats)
  and the pinned-model integration test skipped;
  production encoding separately records a 1,000-abstract CPU cross-check. The saved pooled,
  single-seed age curve differs from the planned within-query relative measure. A1 reference
  targets use float32 top-200 selection followed by float64 rescoring, not exhaustive float64 ranking.
  Exposure R² near 0.929 is an in-sample fit to ten decile means, not causal identification.

Reference identities, version checks and the scope of the methods audit are recorded in
[references.md](references.md) and [the audit](../docs/followup-methods-audit-20261202.md).
