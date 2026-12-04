# Plan: paper A, arrival bias in incrementally built graph indexes

Recorded on 28 November 2026. The LongEval effectiveness results stay in paper B (CLEF 2027,
`research/longeval/paper/manuscript-clef2027.md`); paper A is the systems result on its own.

## The paper in one paragraph

Incremental insertion can disadvantage late-arriving vectors in the measured graph indexes and
workloads, even when overall recall changes little. The study tests whether incoming-link exposure
and pruning explain this disparity, using fixed content cohorts, reversal/shuffling and controlled
graph interventions. The observed effect depends on graph design and workload: DiskANN on LongEval
is an important near-null case. Extra backlinks and batch refinement reduce disparities in the
reported settings, while deletion and compaction change the outcome. The open contribution is the
generality and mechanism of cohort-level harm, plus the measured quality/cost frontier of remedies.
Claims about a universal defect, a generally best repair or superiority to final CleanANN remain
unsupported. The previously reported roughly 9% update overhead is specific to its measured setting.

## Current decision gates — 2 December 2026

The strongest defensible direction is a measurement and mechanism study of **arrival-cohort
retrievability under bounded maintenance cost**. This is a working research judgment, not a
novelty guarantee or a prediction of acceptance. "Ordering changes HNSW recall" is already
established by [Elliott and Clark](https://arxiv.org/abs/2405.17813). Dynamic insert/delete/search
is already addressed by [FreshDiskANN](https://arxiv.org/abs/2105.09613), and workload-aware graph
linking and query-adaptive deletion repair are central to
[CleanANN](https://jshun.csail.mit.edu/CleanANN.pdf). The contribution must distinguish temporal
cohort harm from content difficulty, explain the conditions under which it occurs, and measure
the cost of remedying it against credible alternatives. Do not claim a new dynamic ANN algorithm
from extra links/refinement alone. The existing hubness literature remains a required direct
comparison; the publisher full text for DOI 10.1145/3802120 was inaccessible in this follow-up,
so this update does not infer its missing experimental details from secondary summaries.

1. **Generality gate:** retain A1's frozen arXiv design and job 7458177. Analyze its returned IDs
   only after completion and input/output integrity checks. Keep the original content cohorts
   when reversing/shuffling insertion order; separately record insertion-position groups. Report
   within-query and exact-rank strata, zero-event strata, all seeds and both query populations.
   A null arXiv result narrows the claim; it is not a reason to change the query selection.
2. **Competitor gate:** complete a positive-regime reproduction from the final CleanANN paper
   with disclosed configuration interpretations. The held-out diagnostic protocol now works, but
   synthetic recall saturation and instrumented debug timings do not pass this gate. Keep
   unmodified service behavior and explicitly drained/held-out interventions separate. Use a
   disjoint adaptation stream for query-driven competitors such as NGFix as well.
3. **Cost gate:** extend the now-tested six-arm control runner to the real stream's metric,
   scales and deletion regimes. Predeclare effort/memory/buffer/rebuild grids and query populations;
   plot full tradeoff curves, including target recall levels that an arm cannot reach. Account for
   insertion, all repair completion, query service, resident memory and transient rebuild memory.
   Add repeated native timing on a fixed PACE CPU class before drawing performance conclusions.
   Local Python-inclusive timings and a common ef are insufficient.
4. **Mechanism gate:** preserve reversal and shuffled controls; separate pruning/list slack,
   incoming-link exposure, data density/hubness and query drift. Treat the exposure model as a
   conditional model, not a claim that every insertion selects each old node uniformly. Retain
   counterexamples such as the measured DiskANN/LongEval near-null result. Validate mechanism
   predictions on an untouched stream/configuration rather than refitting them to every outcome.
5. **Decision gate:** pursue a systems remedy only if it offers a reproducible, practically useful
   point on the joint quality/cost frontier beyond wider search, more memory, rebuild and exact
   buffering. Otherwise lead with the measurement/mechanism contribution and its boundary
   conditions. A cancellation issue in one instrumented benchmark driver is a reproduction caveat,
   not by itself a novel ANN result or evidence that the published system is ineffective.

For the product, keep the current graph engine while this evidence develops. The new CLI,
atomic collection publication, coordinated cleanup and repeated-writer tests make local usage
concrete now. A future recent-vector buffer needs a native implementation and deletion-aware
document identity before adoption; its Python reference arm is not a production architecture.
The next reliability gate is sustained mixed query/update load with restart/recovery and measured
latency, memory and disk bounds. Per-object serialization is deliberately conservative and can
limit throughput. A document WAL or shared multi-writer service is a separate architectural project;
the existing snapshot guarantee must not be marketed as that capability.

The 2 December held-out/control results and product validation are recorded in
`screen-a2-cleanann.md` and `research/longeval/a2-progress-20261202.json`. These gates supersede
any reading of the older broad thesis as an established universal property. No new PACE submission
or GPU allocation is required for the local work completed here.

Follow-up execution: deletion-aware controls now support L2/IP/cosine, fixed live sets across
within-batch order variants, native compaction and an explicit effort grid. Synthetic and static
image development matrices each passed 504 cells/32,256 query audits; the image sample remained
near saturation and is not a timestamped stream. Product mixed-reader recovery passed 120 cycles
with 40 forced exits across Windows/Linux, and compaction is available through the Collection API
and CLI. Historical label metadata and reserved capacity still grow/retain space, so bounded total
memory and production service guarantees remain open. See `screen-a5-deletion-repair.md` for the
full results, null findings and next gates. These checks do not close A1 or final CleanANN reproduction.

Metadata follow-up (2 December): the historical-label storage issue above is now addressed by
sparse version-2 metadata with legacy/v1 readers and interruption-tested migration. In the
paired 8,192-cycle Linux probe, eight live documents needed eight metadata entries and 180 bytes
instead of 65,544 entries and 393,288 bytes, with identical native memory estimates. Additional
recovery passed 72 cycles, 24 forced exits and 4,163 reader checks. Native reserved capacity,
text-vocabulary growth, total RSS and service performance remain open; old readers must upgrade
for newly saved v2 collections. Full evidence is in `screen-a5-deletion-repair.md` and
`research/longeval/collection-metadata-20261202.json`. This product fix does not establish ANN
novelty or change the outstanding real-stream and published-competitor research gates.

## Venue and timeline

| Step | Date |
| --- | --- |
| Experiments A1-A5 below | December 2026 to early February 2027 |
| Draft complete, internal review | 15 February 2027 |
| PVLDB volume 20 abstract / paper (the last monthly round of VLDB 2027) | 25 February / 1 March 2027, 5 pm Pacific |
| arXiv preprint | at submission, once the venue's preprint and anonymity rules are checked |

Fallbacks, in order: the next PVLDB volume's monthly rounds; SIGMOD 2028 (rounds not yet announced; SIGMOD
2027's were January, April, July and October); SISAP 2027 (2026's deadline was 12 June). One venue at a
time. Epzero is presented as one HNSW implementation among others, as in the existing manuscripts.

## What reviewers will ask, and the experiment that answers it

**A1. A second real stream with real arrival times** (the main gap: LongEval is one collection, Big-ANN's
stream is synthetic in its order). arXiv abstracts in submission order: the arXiv ID encodes the month,
and arXiv's metadata (abstracts included) is CC0 and available through OAI-PMH without an account.
Every abstract to 25 November 2026 (3,259,971 after the held-out queries), embedded once with BGE-base-en-v1.5 on a PACE GPU (the LongEval pipeline),
inserted month by month. Queries: held-out abstracts from the last months (new content) and from across
the range, kept out of the index. The VIBE arXiv set cannot be used: its source has text only, no IDs or
dates, and its row count does not match. Design and predictions are recorded in `screen-a1-arxiv-stream.md`
before any vector is embedded.

**A2. Against published repairs, at measured cost.** Scope corrected 2 December 2026.
The completed older C++ `CleANN` screen (`6bee643`) does not reproduce the final SPAA 2026 paper.
Retain its measurements as exploratory evidence; do not claim that they establish a failure of the
final CleanANN system. The final paper's §5.1 links
https://github.com/SylviaZiyuZhang/cleanann-rust and specifies R = 64, α = 1.2, L_I = 128 and
S = {log₂|D| − 1, log₂|D|, log₂|D| + 1}; search L is swept.
Source: https://jshun.csail.mit.edu/CleanANN.pdf.

Next: pin the final paper and implementation commit; resolve depth rounding and dataset-size
semantics from code; reproduce a positive paper regime before testing arrival bias. Freeze the
cohort/rank controls and final held-out evaluation first. Compare complete systems at measured
query/update/maintenance cost and memory, and separate common-graph bridge ablations from that
comparison. Include wider search, extra graph memory, periodic repair, and a recent-vector exact
buffer as practical controls. NGFix remains a separate query-driven repair comparison.
The final CleanANN reproduction is pending. A subsequent 2 December source audit pinned the
Rust implementation and passed small native execution checks; it also found unresolved depth
settings and query-time mutation issues. See the dated audit and next gates in
`screen-a2-cleanann.md`. These checks do not supply comparative efficacy evidence.

**A3. The mechanism, derived.** A closed form for the incoming links from later nodes, s(i), and from
earlier ones, r(i), under random insertion with pruning, checked against screen M1's measured in-degree by
position. Related work: preferential attachment and the age-degree correlation in growing networks.

**A4. Why DiskANN shows it less.** Its 1.3R slack on neighbour lists and its frozen start point varied one
at a time in the independent driver (screen M3's open question).

**A5. A repair for heavy deletion.** Under the Big-ANN deletion runbook the repair closed a quarter of a
doubled gap, because tombstones keep routing searches for the old documents. Arms: compaction (rebuild the
live set's links), and refining the live neighbours of tombstoned nodes when they are deleted.

## Material already in hand

Order rerun and reversal (LongEval, two implementations, frozen), random-cohort controls on public data,
the Big-ANN stream (`BIGANN_STREAM.md`), screens M1 (exposure), M2 (deletions), M3 (Vamana and DiskANN), X1
on hnswlib, the repair screens D1-D17, analyses R1 and R2.

## Independent work closure and revised priorities — 2 December 2026

The local seven-arm cost runner, density-conditioned mechanism controls, unmodified Rust sliding
check, product reclamation, ingestion and Windows/Linux candidate builds are complete. See
[the detailed result and literature update](independent-results-20261202.md) and
`research/longeval/independent-work-20261202.json`. Earlier open vocabulary/capacity items above
are now addressed by tested text rebuilding and opt-in capacity shrinking; total RSS/service
guarantees are still not established.

New development results are mostly saturated and do not establish a repair advantage. Local cost
timings overlapped unrelated diagnostics and cannot support comparative performance claims.
An exclusive-node CPU rerun is packaged independently of 7458177. Final CleanANN positive-regime
reproduction and real-stream matched-cost efficacy remain outstanding; small perfect-recall checks
do not close either gate. REWEAVE and current recall-certification work further narrow a generic
repair/guarantee novelty pitch. Prioritize conditional document-cohort measurement and mechanism,
with explicit budgets and counterexamples. A systems-remedy paper remains conditional on the
joint cost/quality frontier, not on an implementation being available. No acceptance probability
can be inferred from these checks.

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

## Source-release validation follow-up — 2 December 2026

The source-distribution candidate now includes the repository license and passes an isolated
Linux rebuild plus all 260 packaged Python tests with the three optional adapters and TREC
reference installed. Archive-verifier tests pass 11/11 on Linux and Windows. A local CI change
adds source-artifact validation and testing as a publishing prerequisite; remote platform CI
has not run. See [release validation](release-validation-20261202.md) and
`research/longeval/release-validation-20261202.json`. This closes a local product packaging/test
gap, not the scientific efficacy gates. User-provided queue evidence identifies CPU job 7473644
as running and arXiv 7458177 as pending; neither has supplied completion evidence yet.

## CleanANN reference preparation follow-up — 2 December 2026

The released MSTuring sequential runbook is now audited: 100 construction batches, 100 searches at stages 101..398, and no search after the final insertion. A new block-reused exact-reference preparer passed scalar and full-scan checks; the scaled Fashion audit matched 80,000 ordered labels and distances across all 100 checkpoints. This is infrastructure validation, not new efficacy evidence.

A source trace also identifies that the pinned sequential mark-only deletion path does not perform the extra searches documented by its wrapper. The paper's cleanup trigger/revision must be resolved before cost comparisons are called faithful. Search/insertion repairs elsewhere remain enabled. See [the preparation report](cleanann-preparation-20261202.md) and `research/longeval/cleanann-preparation-20261202.json`. Neither submitted job, package, frozen A1 protocol, nor prior result was changed.

## CleanANN author-artifact provenance follow-up — 2 December 2026

History identifies the extra-deletion-search removal in upstream's April 30 rebuttal fixes. Do not restore it as a supposed checkout repair. The released author artifacts now anchor three concrete bridge ablations, [19,22) depth bounds, cap 10, 64 workers and ordered widths [128,200]. All 1,812 aggregate search rows passed structural checks; they remain secondary evidence, not our reproduction. SpaceV's example fixture has different widths and omits the insertion-only arm, so it cannot be silently substituted.

A path-only MSTuring replay config is ready locally; execution requires verified unclustered data, exact checkpoint truth, the pinned binary and suitable compute. Exact final-paper run provenance remains unresolved. See [the history/artifact audit](cleanann-author-artifacts-20261202.md) and `research/longeval/cleanann-author-artifacts-20261202.json`. No A1 change or new efficacy claim.

## Data-readiness correction — 2 December 2026

Public MSTuring base/query header reads confirm 100 dimensions, contradicting the paper table's 128. The earlier replay-requirement metadata repeated 128 without verification and is superseded by `research/longeval/pace-readiness-20261202.json`. The runtime replay configuration and audited author traces are unchanged. Do not reshape data to match the paper table or substitute the clustered stream.

A standalone read-only PACE snapshot tool is tested on Linux and Windows. The next input is remote job 7473644 evidence status and actual candidate data headers/paths; no new synthetic run resolves their absence. See [commands and evidence](pace-readiness-20261202.md).

## Independent CPU job completed — 2 December 2026

User-supplied readiness output at 07:21:29 UTC reports job 7473644 COMPLETED, Slurm exit 0:0, elapsed 00:09:48, and workload status `exit_code=0 phase=done`. All expected evidence-file presence checks passed. Full evidence transfer and independent numerical intake are pending; this is not yet a verified performance or research conclusion. Job 7458177 remained pending for Priority. The bounded filename scan found no candidate MSTuring files, which does not establish absence elsewhere. Receipt: `research/longeval/pace-7473644-status-20261202.json`. No resubmission is needed for intake.

## PACE result intake and decisions — 2 December 2026

Job 7473644 evidence is received and numerically audited: 1,557 files, 1,260 cost rows and 54 mechanism rows. The original no-skip gate failed because the optional TREC dependency was missing: 250 remote tests passed, one skipped. The exact submitted Python metric/test source passed separately on Linux with the reference installed. Intake is explicitly qualified; no original record or threshold was changed.

All 756 calibration decisions are retained: zero unreachable calibration targets, 73 evaluation misses, 683 successes. At final target 0.99 the base arm meets 9/9 evaluation cases; repair meets 8/9 while paying more update cost. Compaction/rebuild trade query latency against memory and target reliability. The Python exact buffer has expensive queries. Do not make a generic repair or buffer the product default or the paper thesis from this sample. Keep explicit compaction and prioritize untouched real-stream confirmation with quality/cost controls. See [full results and qualification](pace-independent-results-7473644.md) and `research/longeval/pace-independent-7473644/result-receipt.json`.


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


## New execution jobs submitted — 2 December 2026

The user confirmed submissions 7478691 (CleanANN), 7478692_0 (initial cost task), and
7478693_[1-8%1] (remaining cost tasks, submitted dependent on successful 7478692). All were
pending in the supplied snapshot; arXiv 7458177 remained pending for QOSGrpGRES. No numerical
conclusion changes. See [submission state and intake limits](execution-handoff-20261202.md).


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
