# Screen A2: CleanANN's bridges against the arrival bias

Recorded on 28 November 2026, after CleanANN's code was read and before any CleanANN build. For paper A
(`plan-paper-a.md`). Exploratory, the samples of screens M3 and A4.

## Held-out protocol and practical controls — 2 December 2026

The separately instrumented Rust runner now supports an explicit adaptation/evaluation split.
At every checkpoint, 64 adaptation queries run once, tracked repair work drains, then 64 distinct
evaluation queries run without query bridges or repairs. One worker enforces phase ordering.
The analyzer checks disjoint vectors and IDs, completed task accounting, exact live-set recall,
and unchanged tracked mutation counters during evaluation. The same groups recur across
checkpoints; the evaluation group must not be used to select settings.

All six configurations passed at four checkpoints: 1,536 held-out query records, zero tracked
evaluation mutations, zero outstanding/abandoned repair tasks at required boundaries. Both groups
achieved recall 1.0 everywhere. This establishes protocol execution on the synthetic 1,024-vector
stream only. It does not reproduce a positive published regime or establish a repair advantage.
The diagnostic query routing is an explicit intervention; it must not replace the unmodified
baseline silently. Depth rounding, dataset-size semantics and the example/paper discrepancy
remain unresolved. An authors' clarification has not been requested or received.

The independent Oryx `scripts/pace/stream_controls.py` pilot fixes six configurations: base
M16/ef32; ef128; M32; 8 backlinks plus new-batch refine at ef100; shuffled rebuilding at every
checkpoint; and exact current-batch buffering with previous-buffer insertion at the next step.
It completed 216 checkpoints (three seeds, three orders, four checkpoints, six configurations)
on 2,048 synthetic L2 vectors, 32 dimensions and 64 queries. All 13,824 returned-query records
passed an independent audit of exhaustive targets, live IDs, recall and cohort/rank counts.
Settings and input/runner/native hashes were recorded before index construction.

Mean final-checkpoint recall across nine seed/order cells: base 0.998438, wide search 1.000000,
more links 0.999479, repair 0.998090, rebuild 0.996875, exact buffer 0.999306. The repair's
mean final delta is slightly negative. These saturated, synthetic results are diagnostic and
must not be presented as a ranking of the methods on real workloads. The Python exact buffer's
latency includes its Python scan/merge implementation, so it does not predict a native buffer's
performance. Reported native memory excludes process and allocator overhead. Per-query bootstrap
intervals are conditional on one corpus/seed; the repeated checkpoints are not independent samples.

**Consequence:** freeze the broader real-data comparison before inspecting its held-out results.
Measure the entire recall/latency/update-work/memory tradeoff, including rebuild peak memory and
completed maintenance. A single common ef value is not an equal-cost comparison. Preserve negative
and null results, including configurations where repair is unnecessary or loses to wider search.
The pilot implements append-only L2 controls; production buffering, deletion workloads, published
competitors and matched-budget curves are still outstanding.

Machine-readable evidence, hashes and test results:
[`a2-progress-20261202.json`](../research/longeval/a2-progress-20261202.json).
Local raw artifacts: Oryx `build/cleanann-heldout-01`, `build/stream-controls-01`.

Consumer work completed in parallel: serialized Collection wrapper operations, cooperating-process
snapshot locks, explicit retention with preview, and the `epzero-collection` command for supplied
embeddings. CLI updates lock the complete load/update/publish sequence. Two concurrent CLI writers
repeatedly updated and pruned snapshots without losing either history. Collection tests: 61 pass
on Linux; 59 pass and two platform skips on Windows. The fresh Linux wheel's installed command was
also executed. Research Python tests: 60 pass on each OS; Rust counters: three pass. The library
is still snapshot-based: independent loaded objects remain last-writer-wins, raw native access
needs coordination, and these tests do not establish a WAL transaction or network-filesystem safety.

## Scope correction — 2 December 2026

This is a historical screen of the older C++ `CleANN` fork at `6bee643`, not a reproduction of
the final SPAA 2026 CleanANN system. The measurements and amendments below are retained unchanged.
Their references to the "paper's window" describe the settings selected for that screen; they do
not match the final published experiment setup. The final paper's §5.1 specifies R = 64,
L_I = 128, α = 1.2, and depth set S = {log₂|D| − 1, log₂|D|, log₂|D| + 1}, and links the Rust
implementation at https://github.com/SylviaZiyuZhang/cleanann-rust.
Source: https://jshun.csail.mit.edu/CleanANN.pdf (SPAA 2026, §5.1).

The original negative conclusion is limited to the tested fork, parameters, and samples. It does
not establish that the final published CleanANN method fails to mitigate arrival bias. Its result
against that method remains pending. Do not use this screen as evidence of superiority over the
final system.

Before the replacement experiment: pin and archive the final paper and Rust commit; check the
implementation's depth rounding and whether |D| changes during insertion; reproduce a positive
paper regime; freeze arrival-cohort metrics and held-out evaluation; then compare complete systems
at measured cost and memory. Treat a bridge-component ablation in a common graph as a separate
experiment. No new CleanANN builds or measurements accompany this correction.

## Rust source audit and execution checks — 2 December 2026

The source now archived locally is `SylviaZiyuZhang/cleanann-rust`, branch
`dynamic-concurrent-benchmark`, commit `d7a194f9fbce6ab2103ff395dca7fa57ca624610`.
This is a candidate reproduction baseline, not a verified final-paper artifact. The default
`main` revision inspected (`e5c83f54b3b193f35a9ed57c4e8d8871ff1e9bf2`) lacked the CleanANN
implementation. The final-paper PDF downloaded from https://jshun.csail.mit.edu/CleanANN.pdf
has SHA-256 `32633601f4de76ed786f3273cda0cb1b04202050b7ba251df25466a381b50a74`.

Source findings at the pinned revision:

- `diskann/src/graph/index.rs` requires matching start/end depths within both half-open windows.
  Thus the usable depths are the intersection of those windows. Some stored configurations use
  start [19,22) and end [20,30), allowing only depths 20 and 21. These are configuration facts,
  not evidence that bridge insertions actually occurred.
- `cousin_prob` is declared in `diskann/src/graph/config/experimental.rs` but has no read in
  `diskann/src`. Setting it to zero is not a bridge-off ablation. Use the insertion/search flags.
- `diskann-benchmark-core/src/search/graph/knn.rs` enables stochastic query-time bridges at
  `search_cousin_edges_probability`, and otherwise invokes query-time repair when repairs are
  enabled. Evaluation queries can change the graph even with search bridges disabled.
- The 10M example settings include [19,22); interpreting the paper's depth set with
  floor(log2(10M)) gives [22,25). The source accepts explicit integers; it does not resolve
  the paper's rounding or whether dataset size means full corpus versus current live set.
  These discrepancies remain open. A successful build does not resolve them.
- Upstream LFS fixture retrieval returned missing-object errors. The package excludes those
  fixtures instead of treating pointer files as data.

Implementation and run instructions are in the sibling Oryx repository:
[`cleanann_reproduction.py`](../../Oryx/scripts/pace/cleanann_reproduction.py),
[`tests`](../../Oryx/scripts/pace/tests/test_cleanann_reproduction.py), and
[`PACE README`](../../Oryx/scripts/pace/README.md). The deterministic package includes checksums,
the pinned source, settings, tests, and a disclosed test-only compatibility patch.

Completed locally on Ubuntu through WSL, Rust 1.92.0, NumPy 2.4.6:

- Unmodified benchmark source builds successfully in debug mode.
- 30 Python harness tests pass, including exhaustive independent ground-truth checks after
  deletion, output rejection tests, and package integrity/repeatability checks.
- The unmodified upstream unit-test target fails to compile: its test provider lacks
  `RepairCounterAccess`. A patch adds that interface only in a separate test source tree.
  With the patch, 22 selected generated-data runbook tests pass. This does not validate graph
  repair semantics; graph algorithm tests and file-based fixture tests were not run.
- Four fresh benchmark processes each complete an eight-stage stream with 1,024 vectors,
  32 dimensions, 64 independent queries, and four search checkpoints. The arms disable bridges,
  enable insertion bridges, enable insertion plus 5% query bridges, or widen the depth window.
  Every arm retains repairs. All 16 search checkpoints report recall@10 = 1.0 against exact
  current-live-set targets at L=128. Output validation checks the stages, counts, and settings.

This synthetic workload checks execution and data plumbing only. It cannot measure arrival
bias, demonstrate bridge activity, establish a quality advantage, or support performance claims.
The driver does not export per-query returned IDs or counts of bridge candidates, successful
insertions, repairs, and releases. Timing from debug builds is not used as research evidence.
Local raw outputs are under Oryx `build/cleanann-local-evidence`; no historical aggregate changed.

Next gates, in order:

1. Add separately disclosed diagnostic instrumentation for traversal depths, eligible bridge
   pairs, attempted/successful updates, repair/release counts, and per-query returned IDs.
   Establish that enabled mechanisms execute, and that disabled controls remain inactive.
2. Resolve the paper/example configuration discrepancy and reproduce a positive published
   regime before interpreting a negative arrival-bias comparison. Report unresolved variants
   separately; do not select a window on the final held-out cohort result.
3. Separate a read-only diagnostic evaluation from query-driven adaptation. Feed all adaptive
   systems an identical adaptation stream, then evaluate on held-out queries; count maintenance
   work in cost. Test the original service behavior separately with query order recorded.
4. Freeze the fixed-corpus arrival-order intervention, query cohorts, within-query rank controls,
   seeds, primary effect, and uncertainty analysis before the new large run. Compare larger
   search budgets, extra graph memory, periodic repair/rebuild, and a recent-vector exact buffer
   at measured query/update cost and memory. Bridge component ablations remain separate from
   complete-system comparisons.

No additional PACE experiment was submitted during these checks. The optional packaged job is
a portability check only; it is not the next large-scale paper experiment.

## Mechanism and background-task diagnostics — 2 December 2026

The first instrumentation gate above is now implemented in a separately disclosed diagnostic
fork. Oryx `scripts/pace/cleanann_diagnostics.py` produces a reviewable patch and source manifest;
`cleanann_diagnostics.rs` counts depth eligibility, bridge submissions/completed add-and-prune
calls, repair adjacency writes, soft releases, and task completion/error/drop. Numeric neighbor
IDs are exported and checked independently against exact live-set targets. The pinned upstream
checkout and the original readiness package remain unchanged.

**Twelve local stream checks:** six configurations, each in adaptive service and read-only
diagnostic modes; 1,024 vectors, 64 queries, two repetitions at four checkpoints. All 6,144 query
records were checked for duplicate/inactive IDs and matched reported recall; all recalls were 1.0.
All 3,072 read-only queries had zero pending repairs at entry/exit, unchanged instrumented mutation
counters, and identical ordered results across repetitions. Read-only mode waits for existing
repairs before querying; simply disabling query bridges would not achieve this.

The bridge-disabled and disjoint-depth controls submitted zero edges. In service mode, the fixed
floor-log depth window completed 26 add-and-prune calls; the wide-depth control completed 122,800.
These counts prove mechanism execution in this workload, not quality improvement, retained-edge
counts, or a reason to select the wider window for the paper. Both controls achieved the same recall.

**A maintenance-completion failure hidden by recall:** the wide-window/every-query bridge control
dropped 6,495 repair tasks before they reported completion. A second instrumented run isolated
the shutdown boundary: 6,694 tasks were pending before the search runtime was dropped, and 6,647
were abandoned by the time shutdown returned. No panic message appeared in that trace. Source
inspection shows `diskann-benchmark-core/src/search/api.rs::search_all` creates and drops a
runtime for each parameter run, while graph repair uses detached `tokio::spawn` tasks. Tokio's
documented shutdown behavior permits spawned tasks to be dropped before completion:
https://docs.rs/tokio/latest/tokio/runtime/struct.Runtime.html#shutdown.

An explicit `service-drained` intervention waits for tracked repairs before dropping the search
runtime. In two separate processes, this control completed all scheduled repairs with zero
abandoned or pending tasks. The first drained run completed 15,534 tasks; both runs retained
recall 1.0. Task counts differ because repair scheduling changes subsequent graph work. These
are not paired quality or timing comparisons, and the debug/instrumentation timings are not
performance evidence. The unmodified runtime behavior is retained as a separately labeled arm;
the diagnostic correction must never silently replace it in a purported reproduction.

The twelve-run suite therefore has eleven full passes and one `incomplete-maintenance` result.
The latter retains its valid returned-ID/recall evidence while failing the maintenance gate.
The runtime comparison similarly preserves its failing service arm. Aggregate evidence and hashes:
[`a2-cleanann-diagnostics.json`](../research/longeval/a2-cleanann-diagnostics.json).
Raw logs and patches remain under Oryx `build/cleanann-diagnostics-03` and `-04`.

Validation: 49 Python harness tests pass on Windows and Linux; three standalone Rust counter
tests pass, including task failure/drop accounting. The generated patch applies cleanly to the
verified pinned source, and the diagnostic benchmark compiles. Separately, the consumer
collection persistence/update tests pass all 44 cases on a fresh Linux source build of Epzero
0.6.0, including abrupt-process-exit recovery and legacy snapshots. Test fixtures now pass string
paths explicitly to the native save API. This supersedes reliance on the older installed Linux
extension for product validation.

**Research consequence:** maintenance completion must be an explicit measurement condition.
Measure work while adapting, work remaining when queries finish, completion/error/drop counts,
and the cost of reaching a quiescent checkpoint. Keep adaptive service and read-only evaluation
as distinct protocols. These diagnostics are a prerequisite for the existing arrival-cohort
study; they are not yet an independent novelty claim or evidence against published CleanANN.
Still required: resolve the paper/example settings, reproduce a positive published regime,
and implement disjoint adaptation/held-out queries before the large comparison. No PACE job
was submitted or changed for this work.

## Why

CleanANN (Zhang, Wei, Engels and Shun, SPAA 2026) reports that FreshVamana's insertion is not robust to
insertion order and repairs it with GuidedBridgeBuild: during each insertion's search, nodes of the search tree
at the same depth within a depth window are linked to each other. It measures recall per round, not which
vectors bear the misses. The question here is whether its bridges remove the arrival bias, against the repair
used in this study and against the list slack that screen A4 found protects late arrivals.

## The implementation

The authors' code, `github.com/SylviaZiyuZhang/CleANN` at commit `6bee643` (16 September 2025; MIT), a fork of
DiskANN, built in its own environment (`~/cleann`, Python 3.11, numpy 1.25.0 as its build pins) with
`-include cstdint` added to the compiler flags (its `ann_exception.h` uses `uint32_t` without including it; GCC
13 rejects that). Nothing in its source is changed. GuidedBridgeBuild is compiled in (`LAYER_BASED_PATH_COMPRESSION`,
on by default) and governed at run time by depth windows: a start node's depth in [start_lb, start_hb), an end
node's in [end_lb, end_hb), and the two depths equal. Read from the code: the defaults in
`concurrent_experiments/utils.py` (start [3, 5), end [9, 64)) cannot satisfy the equal-depth condition and add no
bridge; the experiments' settings B9 ([19, 22), [20, 64)) and B10 ([20, 64), [20, 64)) do.

## Arms

`backend cleann` in `research/longeval/vamana_screen.py`, M3's DiskANN arm otherwise unchanged (R 32, L 100, α
1.2, one insertion thread, the frozen point, DiskANN's 1.3 slack, which CleanANN inherits):

- **bridges on:** start and end depths [20, 64) (B10), cleaning threshold 7 (no deletions here, so unused);
- **bridges off:** start [3, 5), end [9, 64), the same binary adding no bridge.

Orders as arrived and shuffled, seed 11, on M3's LongEval sample and SIFT sample: 8 builds. Measures as M3: the
as-arrived within-query miss ratio of cohort 3 against cohort 1 at L 200, k 100; the in-degree of the first and
last insertion tenths in shuffled builds; recall@100 at L 200; build seconds.

## Predictions

1. With bridges off, CleanANN matches DiskANN's library within 0.15 in the as-arrived ratio on both samples
   (DiskANN: 0.99 on LongEval, 1.43 on SIFT).
2. Bridges change the as-arrived ratio by less than 0.15 on both samples: they are not aimed at late arrivals,
   and the slack already protects them.
3. Bridges raise build time by at least 20%.

A result against a prediction is reported as such. Aggregates only, in `research/longeval/`.

## Amendments (28 November 2026, from checks on synthetic data, before any A2 build)

- **Start.** CleanANN's index refuses inserts until it has been built (`assert(_has_built)` in `insert_point`);
  its experiments bulk-build a first batch (`_index.build`). Here the first 1% of each insertion order (3,000
  vectors) is bulk-built and the rest inserted one at a time, identically for both arms. M3's DiskANN arm
  inserted everything from empty; prediction 1 compares across that difference.
- **The bridges-on window.** The paper's own rule, both depth windows [⌊log₂|D|⌋ + 2, ⌊log₂|D|⌋ + 5), which is
  [20, 23) for 300,000 vectors, replaces B10 as the primary arm. Checked on 30,000 random 64-dimensional vectors
  (inserted after a 300-vector bulk start, L 100, R 32): with the window at the same rule ([16, 19)), recall@10
  rose from 0.150 / 0.243 / 0.361 to 0.185 / 0.302 / 0.426 at L 10 / 20 / 40, and the build took 1.21× as long;
  B10's window also changed results but less. A shallow window ([3, 12)) doubled recall at 7.5× the build time,
  so the bridge code changes the graph whenever its window is reached.
- **No in-degree.** `save()` fails an assertion in `reposition_points` after inserts, so the graph cannot be read
  back; the in-degree measure is dropped for A2. The miss ratios and recall come from searches, as for every arm.

## Amendment 2 (28 November 2026, after the paper-window builds and a depth probe, before any shallow-window build)

**The paper's window hardly fires here.** With both windows at [⌊log₂|D|⌋ + 2, + 5) = [20, 23), CleanANN's builds
on the 300,000-vector samples gave the same build time as without bridges and nearly the same recall (SIFT as
arrived 1.50 against 1.47; LongEval 1.011 against 1.011, recall@100 0.9630 against 0.9629): the insertions' search
trees rarely reach depth 20.

**Depth probe** (first 50,000 SIFT vectors, the sample's first 500 queries, 1% bulk start, R 32, L 100, α 1.2;
recall@10 at L 10 / 20; `~/a2/probe`):

| Window | Build vs off | Recall@10 | Results identical to off (L 10) |
| --- | --- | --- | --- |
| off | 1.00× | 0.888 / 0.962 | |
| [16, 19) (the paper's rule at 50,000) | 0.99× | 0.887 / 0.963 | 96% |
| [12, 15) | 1.08× | 0.879 / 0.959 | 74% |
| [8, 11) | 2.82× | 0.881 / 0.958 | 55% |
| [4, 7) | 3.60× | 0.879 / 0.958 | 58% |

Bridges that act lower SIFT's recall by about a point here (on random 64-dimensional vectors they raised it).

**Added arm `shallow`:** both windows [⌊log₂|D|⌋ − 4, ⌊log₂|D|⌋ − 1), the probe's [12, 15) scaled to the samples'
size, which is [14, 17) for 300,000; as arrived and shuffled, seed 11, both samples. **Predictions:** (a) the
as-arrived ratio changes by less than 0.15 from bridges off on both samples; (b) recall@100 at L 200 is within 0.5
points of bridges off; (c) the build takes at most 1.5× as long.

## Result, the paper's window (28 November 2026)

Eight builds; aggregates `research/longeval/a2-cleanann.json`. Within-query miss ratio of cohort 3 against cohort 1
at L 200, k 100, query-bootstrap intervals.

| Sample | Bridges | As arrived | Shuffled | Recall@100 at L 200 | Build, as arrived / shuffled |
| --- | --- | --- | --- | --- | --- |
| SIFT | off | 1.47 [1.19, 1.81] | 0.95 | 0.9944 | 963 / 1,000 s |
| SIFT | on, [20, 23) | 1.50 [1.21, 1.86] | 0.89 | 0.9944 | 950 / 994 s |
| SIFT | DiskANN library (M3) | 1.43 [1.16, 1.76] | 0.90 | 0.994 | |
| LongEval | off | 1.01 [0.86, 1.18] | 0.99 | 0.9629 | 3,087 / 3,214 s |
| LongEval | on, [20, 23) | 1.01 [0.85, 1.19] | 0.96 | 0.9630 | 3,087 / 3,227 s |
| LongEval | DiskANN library (M3) | 0.99 [0.84, 1.16] | 0.97 | 0.96 | |

**Predictions.** (1) Without bridges CleanANN matches DiskANN's library within 0.15: **held** (SIFT 1.47 against
1.43, LongEval 1.01 against 0.99). (2) Bridges change the as-arrived ratio by less than 0.15: **held** (+0.03,
+0.00). (3) Bridges raise build time by at least 20%: **failed** on both (−1%, 0%): at the paper's window they
barely fire (amendment 2). The shallow-window arm is pending.

**Reading.** At its stated bridge setting, CleanANN's arrival behaviour is DiskANN's, which the list slack sets
(screen A4); its bridges neither cause nor remove the bias here.

## Result, the shallow window (28 November 2026)

Both windows [14, 17); aggregates added to `research/longeval/a2-cleanann.json`.

| Sample | Bridges | As arrived | Shuffled | Recall@100 at L 200 | Build vs off |
| --- | --- | --- | --- | --- | --- |
| SIFT | off | 1.47 [1.19, 1.81] | 0.95 | 0.9944 | 1.00× |
| SIFT | shallow | 1.53 [1.23, 1.88] | 0.91 | 0.9938 | 0.74× |
| LongEval | off | 1.01 [0.86, 1.18] | 0.99 | 0.9629 | 1.00× |
| LongEval | shallow | 1.00 [0.85, 1.16] | 0.97 | 0.9625 | 1.11× |

**Predictions (amendment 2):** (a) the as-arrived ratio changes by less than 0.15: **held** (+0.05, −0.01); (b)
recall@100 within 0.5 points of bridges off: **held** (−0.06, −0.04); (c) build at most 1.5×: **held** (0.74×,
1.11×; the faster SIFT build was not predicted). **A2's conclusion:** with the authors' code, at the paper's window
and at a window where the bridges act, GuidedBridgeBuild neither causes nor removes the arrival bias; CleanANN's
arrival behaviour is the list slack it inherits from DiskANN.

## Unmodified sliding-window check — 2 December 2026

Pinned Rust commit d7a194f9fbce6ab2103ff395dca7fa57ca624610 passed an additional unmodified
single-worker execution check: 1,000 Fashion development vectors, 16 queries, half-corpus start,
100 insert/delete rounds, four bridge-window variants and L=32/128. All eight cases had recall 1.0
at all 808 search checkpoints. The export verified 962 source files; configuration, binary and raw
output hashes are retained. This static, small, debug-build check cannot select the paper's depth
convention or reproduce its positive result. Query-time mutation remains active and background
completion is not guaranteed by a returned stage. Details and primary literature links:
[independent results](independent-results-20261202.md).

Historical terminology correction: every older section calling [floor(log2 N)+2,+5) "the paper's
window" refers to the earlier C++ screen's interpretation, superseded by the final-paper audit.
The old tables remain unchanged. Their conclusion applies only to that fork and those settings;
it is not a conclusion about final CleanANN or its general ability to repair cohort disparities.
