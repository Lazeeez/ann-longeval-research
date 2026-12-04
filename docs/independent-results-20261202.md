# Independent work: results and remaining evidence, 2 December 2026

The local implementation, development experiments and validation listed below are complete.
No command changed arXiv job 7458177. Remote cost measurement and a positive-regime reproduction
of final CleanANN remain open; preparing a runner does not complete either experiment.

## Product changes and validation

Collection compaction now rebuilds the keyword index from live postings, preserving document
labels, lengths, term frequencies, stemming configuration and BM25 behavior. Obsolete vocabulary
and posting storage are removed. Automatic text cleanup also rebuilds vocabulary when its existing
dead-document threshold fires. Graph compaction accepts `shrink_capacity=True`; the CLI exposes
`compact --shrink-capacity`. Default graph compaction retains capacity for subsequent writes.
Old and new structures coexist during reconstruction. Native allocation estimates exclude text,
Python objects and allocator overhead, and freeing objects need not immediately reduce process RSS.

The new `embed` and `encode-query` commands use an explicitly supplied local Sentence Transformers
model. Input validation rejects duplicate IDs, empty text, inconsistent dimensions and nonfinite
or zero vectors. Batched JSONL output is published atomically without overwriting an existing file.
The destination must support hard links. The model identity and prefix are not enforced by the
collection; applications must retain them. Document chunking and semantic-quality evaluation are
still application responsibilities. The real adapter check used an offline bag-of-words fixture,
not a learned model quality benchmark.

The supported architecture remains an embedded library and CLI with coordinated writers and
generation snapshots. A document-level WAL or shared multi-client service is not implemented.
See [the deployment decision](../../Oryx/docs/collection-deployment.md) and [usage documentation](../../Oryx/engine/python/README.md).

| Check | Observed result |
| --- | --- |
| Linux candidate wheel, CPython 3.12 | 169 collection/native-interface tests passed; 82 research tests passed |
| Windows candidate wheel, CPython 3.11 | 167 collection/native-interface tests passed, two platform skips; 82 research tests passed |
| Linux C++ regression suite | 128 tests passed |
| Sustained Linux workload | 2,048 live documents, 200 cycles, 12,800 replacements, 4,710 reader checks |
| Final sustained storage | 2,048 graph slots; 4,098 text terms, all live; 726,592 native graph bytes; process RSS 57,188,352 bytes |
| Linux recovery | 48 cycles, 16 deliberate process exits, 3,724 reader checks, four committed compactions |
| Windows recovery | 24 cycles, eight deliberate process exits, 660 reader checks, two committed compactions |
| Embedding backend | Two documents encoded with a real, offline Sentence Transformers 5.1.2 fixture |

The sustained workload compacted and saved every ten cycles and checked reloaded vector/text
identity. Its local paired-reader p50/p95/p99 observations were 0.097/0.656/2.493 ms. These are
diagnostic timings, not service-level guarantees or cross-method performance comparisons. Recovery
checks cover abrupt process exit on local filesystems, not power loss or network storage.
New wheels identify themselves as `0.7.0.dev0`; neither was published. Platform wheel CI, additional
Python/architecture coverage and a release review remain necessary before a public release.

## Development research results

### Cost and calibration runner

The Fashion-MNIST development sample contains 8,192 vectors and 64 queries. Seven arms, three
seeds, three within-batch orders, four deletion checkpoints and five search widths produced
1,260 rows and 80,640 query records. Each seed/order/arm ran in its own process. All arms use the
same live corpus at a checkpoint. The first 32 queries select a width on calibration recall;
the other 32 evaluate it. They are disjoint within the experiment, but this dataset was already
used during development and is not an untouched final test set.

The independent audit reconstructs exact live targets, schedules, returned IDs and recall. It
does not remeasure latency or RSS. Update costs repeat across search-width rows and must be counted
once per checkpoint. Width selection can fail the target on evaluation; such failures are retained.
Other local diagnostics overlapped the run, so its timing values must not support comparative
performance claims. The exclusive-node CPU package runs workloads sequentially to address this.
Even that rerun will be a development cost check, not paper-scale efficacy evidence.

At ef=16, final mean evaluation recall across nine seed/order cells was about 0.9875–0.9997.
Near saturation, these observations do not establish a useful repair advantage. See the aggregate
JSON and original audit for every cell rather than treating these means as a ranking.

### Mechanism controls

A separate 2,048-vector sample crossed forward/reverse/shuffled insertion with M=8/16/32 and
three seeds, before and after 30% deletion: 54 rows and 3,456 query records. Per-node insertion
choices, retained adjacency and exact targets are saved. Cohort miss differences condition on
query, exact-rank band and a fixed content-density proxy. Conditional gaps were small and varied
in sign across configurations; no uniform cohort disadvantage emerged on this easy sample.

The audit reconstructs targets, density bands, adjacency counts and conditional gaps. It does not
independently replay the full insertion history or establish causality. Increasing M changes
several construction properties, so it is not an isolated pruning intervention. The expectation
sum(k_j/j) is an exchangeable-choice model; random insertion order alone does not prove that
graph selection is uniform across existing nodes. Geometry, hubness and prior graph state matter.

### CleanANN sliding-window check

The unmodified pinned Rust candidate `d7a194f9fbce6ab2103ff395dca7fa57ca624610` was built after
verifying 962 exported source files against Git blob identities. The documented export omits LFS
fixtures and stored results. On 1,000 static image vectors with 16 queries, a half-corpus initial
load followed by 100 insert/delete rounds was checked at L=32 and L=128 for four bridge settings:
off, full-N floor window, live-N floor window and example [19,22). R=64, L_I=128, alpha=1.2,
one worker and a bridge cap of ten were explicit choices.

All eight cases completed; recall was 1.0 at all 808 search checkpoints (12,928 query evaluations).
This checks execution and configuration handling. It neither selects a correct depth convention
nor reproduces a published positive regime. Query-time repairs remain active, including in the
bridge-off arm; stage return does not guarantee every upstream background repair has completed.
The separately drained/held-out diagnostic remains an intervention, not the published baseline.
No comparative timing claim is made from the debug build.

## Literature and research direction

Primary sources reviewed in this follow-up include the final CleanANN paper and current preprints
listed below. This is a targeted review of relevant methods, claims and revisions, not an exhaustive
proof audit or a guarantee of novelty or acceptance. Recent preprints require versioned citations.

| Source | Consequence for this project |
| --- | --- |
| [Elliott and Clark, insertion order](https://arxiv.org/abs/2405.17813) | Ordering effects and data difficulty are established prior work. Generic order sensitivity is not the contribution. |
| [CleanANN, final paper](https://jshun.csail.mit.edu/CleanANN.pdf) | Workload-aware links and query-adaptive repair overlap generic dynamic graph improvement. Reproduce a positive published regime before comparative claims. |
| [NGFix](https://arxiv.org/abs/2510.22316) | Query-driven edge repair is prior work. Account for training queries, exact-target computation, adaptation and held-out evaluation. |
| [REWEAVE, v1](https://arxiv.org/html/2611.16060v1) | Online HNSW rewiring from query feedback overlaps a generic budgeted graph-repair pitch. Explicitly distinguish document-arrival cohorts and the complete maintenance budget. |
| [PQR-Search, v2](https://arxiv.org/abs/2611.07579v2) | Per-query probabilistic recall guarantees concern a different axis from document-cohort misses; its randomness and independence assumptions matter. Do not claim general recall certification. |
| [Certify-Then-Recover, v3](https://arxiv.org/abs/2607.02338v3) | Certification with recovery/fallback further narrows a broad guarantee-based novelty claim. |
| [IP-DiskANN](https://arxiv.org/abs/2502.13826) | In-place deletion repair is a relevant alternative to tombstones plus periodic rebuilding. Compare complete update and memory costs. |
| [SPatch/random-walk deletion repair, v2](https://arxiv.org/abs/2512.18060v2) | The revision withdraws the earlier linear patch-edge sufficiency claim and strengthens assumptions/sample requirements. Cite the corrected revision; distinguish theorem and empirical algorithm claims. |

The strongest working direction remains **conditional arrival-cohort retrievability under an
explicit maintenance, query and memory budget**. The product reliability work makes the system
usable, but does not by itself establish a new ANN result. Proceed as follows:

1. Preserve the frozen arXiv protocol and LongEval evidence. Keep content cohorts separate from
   insertion positions, report conditional and absolute miss rates, and retain all null results.
2. Validate the cost runner on one exclusive CPU node. For paper experiments, scale to real streams,
   use a sufficiently large untouched query population, predeclare memory/update/query budgets and
   report unreachable recall targets. Include initial build, exact-target/adaptation work and
   transient rebuild memory. Compare wider search, more links, rebuild and buffering before repair.
3. Reproduce a positive final CleanANN regime on the paper's datasets. Freeze configuration
   interpretations and verify repair completion accounting. Resolve the full-N/live-N, rounding
   and bridge-cap ambiguity from provenance or a clearly disclosed sensitivity study. Do not
   silently select settings after observing our desired cohort outcome.
4. Test mechanism predictions on an untouched stream/configuration. Isolate pruning/list slack
   from degree, content density/hubness and query drift; the current M grid is only a diagnostic.
5. Lead with a measurement/mechanism paper if the effect is reproducible and informative but no
   remedy wins the cost frontier. Lead with a systems remedy only after a meaningful advantage
   survives these controls. If the second real stream is near-null, narrow the domain of the claim.

An independent CPU run is ready in `independent-20261202.tar.gz`; it requires no GPU and no
dependency on 7458177. Final CleanANN paper-scale execution is still a separate unresolved gate.
No author message, remote submission or publication has been sent.

## Evidence locations

Raw outputs under Oryx `build/`: `fashion-budget-01`, `fashion-mechanism-01`,
`cleanann-sliding-03`, `collection-sustained-01`, `collection-recovery-reclamation-01`,
`collection-recovery-reclamation-windows-01`, `independent-release-linux-02`,
`independent-release-windows-01` and `reclamation-linux-01` (native reports).
The sibling research aggregate is `research/longeval/independent-work-20261202.json`.
The evidence archive contains input provenance, raw results, tests, source and both candidate wheels;
its SHA256SUMS and readback receipt check transport integrity, not scientific validity.
