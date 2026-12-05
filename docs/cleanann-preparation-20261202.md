# CleanANN runbook and reference-label preparation, 2026-12-02

Implementation and `build/` paths refer to the sibling Oryx checkout. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.)

The next larger baseline must distinguish the released sequential workload from the earlier
execution pilot. This follow-up adds a tested reference-label preparer and records another
source/configuration gap. It does not establish a positive paper-result reproduction.

Subsequent [revision-history and author-artifact audit](cleanann-author-artifacts-20261202.md):
the wrapper's extra searches were removed in upstream's April 30 rebuttal fixes. Restoring them
would create a different variant. Released result inputs now anchor a concrete configuration;
the remaining uncertainty is its correspondence to the exact final-paper runs.

The [data-readiness follow-up](pace-readiness-20261202.md) verifies that the public MSTuring files
have 100 dimensions, despite the paper's table listing 128. The 128-dimensional tile estimate
below is hypothetical, not a verified property of those files; the tool reads actual headers.

## Released schedule

Source: `SylviaZiyuZhang/cleanann-rust`, commit
`d7a194f9fbce6ab2103ff395dca7fa57ca624610`, file
[`msturing-10M_slidingwindow_runbook.yaml`](https://github.com/SylviaZiyuZhang/cleanann-rust/blob/d7a194f9fbce6ab2103ff395dca7fa57ca624610/msturing-10M_slidingwindow_runbook.yaml).
The verified export has 400 stages: 100 insertions of 50,000 points, followed by 100
search/delete/insert triples. Search stages are 101, 104, ..., 398. Every search sees five million
live rows. Stage 400 inserts the last batch; there is no subsequent search. Preserve these
boundaries when reproducing the released workload. Adding a final search is a separate variant.

The prior 1,000-point Fashion pilot used one initial load, then insert/delete/search and an
initial search. It remains a valid execution check, but does not match this construction history
or checkpoint schedule. The file named `generate_msturing10m_runbooks.py` in this commit actually
contains parameters for a different SpaceV workload; its filename is not sufficient provenance.

The [final paper, sections 5.1–5.2](https://jshun.csail.mit.edu/CleanANN.pdf) describes staged initial
construction, sequential and concurrent workloads, and extra cleanup searches charged to deletion
cost when bloat exceeds a threshold. Concurrent grouped results must not be evaluated against
sequential checkpoint ground truth.

## Maintenance path that needs resolution

The pinned source's `InterleavedSearchOnDelete` documentation says it samples deleted points.
Its actual `delete` body simply calls `self.inner.delete(tags)`; its conditional constructor also
ignores the enable argument. Following the sequential path through `Managed::delete`,
`FullPrecisionStream::delete`, the `InplaceDelete` runner, and `DiskANNIndex::inplace_delete` shows
that the configured `mark_only` branch marks the point and returns. `Managed::needs_maintenance`
returns false when constructed with `new_no_maintenance`, as this path is for `mark_only`.

Relevant pinned files:

- `diskann-benchmark/src/backend/index/streaming/managed.rs`, wrapper near line 394 and delete paths near 318/460.
- `diskann-benchmark/src/backend/index/streaming/full_precision.rs`, delete near line 253.
- `diskann-benchmark/src/backend/index/benchmarks.rs`, sequential stack near line 1195.
- `diskann-benchmark-core/src/streaming/graph/inplace_delete.rs`, runner near line 78.
- `diskann/src/graph/index.rs`, mark-only return near line 2251.

This establishes what that sequential deletion path does. Search- and insertion-triggered repairs
elsewhere remain enabled. It is not a claim that CleanANN lacks repair, nor that the paper's
results are invalid. The interleaved/grouped APIs are distinct paths; their existence does not
activate this wrapper's documented behavior. Resolve which revision and trigger produced the
paper's cleanup policy before treating this checkout as a faithful cost baseline. Any local
implementation of the missing policy must be labeled a reconstruction, with its work charged
explicitly, and kept separate from unmodified upstream results. No author message has been sent.

## Exact reference preparation

[`cleanann_groundtruth.py`](../../Oryx/scripts/pace/cleanann_groundtruth.py) supports finite little-endian
float32 fbin inputs and sequential insert/delete/search runbooks. It preserves external row IDs,
validates the live history, rejects reinsertion, and derives aligned blocks from update boundaries.
It rejects more than 10,000 blocks. NumPy and PyYAML 6.0.3 are the preparation dependencies.

For each query it retains the nearest `min(k, block_size)` points per block, then merges only
currently live blocks at a search checkpoint. Under a common distance/ID total ordering, a global
top-k point must be among its block's top-k: otherwise at least k points in that same live block
would precede it. This also makes incremental top-k over chunks exact under that ordering.

Distances use direct float64 differences and sums, avoiding the cancellation of a norm/dot-product
expansion. Exact equal distances are ordered by original ID. Final files store uint32 IDs and
float32 distances, matching the existing ground-truth layout; ranking occurs before that cast.
The float64 ranking is a reference convention, not a guarantee of bit-identical float32 ANN
arithmetic near ties. Non-finite input and float32 distance overflow fail without a completion
receipt. Input hashes are checked before and after preparation. Output must be a new directory.

For the released 10M-point / 10K-query schedule at k=50, the computed resource estimates are:

| Quantity | Estimate |
| --- | ---: |
| Distance evaluations with block reuse | 100 billion |
| Distance evaluations from separate full live-set scans | 5 trillion |
| Block-cache payload | 1,200,000,000 bytes |
| 100 checkpoint ground-truth files | 400,000,800 bytes |
| Largest distance tile, 4,096 rows and 128 dimensions | 4,194,304 bytes |

These are arithmetic/storage estimates, not a measured 50x speedup or a peak RSS bound. Additional
arrays, mapped pages, sorting, merges and filesystem overhead consume resources. The implementation
is a single-process correctness reference; a paper-scale run remains substantial compute. Do not
run preparation on a PACE login node. An accelerated implementation would need independent
agreement checks, especially around ties, before replacing it.

Use the actual unclustered file-order dataset that matches the chosen released runbook. Earlier
`msturing-10M-clustered.fbin` experiments are different workloads; a matching shape does not prove
dataset identity. No large data download or new job submission was performed here.

```bash
python scripts/pace/cleanann_groundtruth.py inspect \
  BASE.fbin QUERIES.fbin msturing-10M_slidingwindow_runbook.yaml msturing-10M --k 50

# On an allocated compute node, after confirming dataset identity and storage:
python scripts/pace/cleanann_groundtruth.py prepare \
  BASE.fbin QUERIES.fbin msturing-10M_slidingwindow_runbook.yaml msturing-10M \
  --k 50 --output NEW_GROUNDTRUTH_DIRECTORY
```

`inspect` checks headers and the schedule without scanning payload values. `prepare` additionally
checks values and input hashes. Consume an output only after `complete.json` exists and its file
hashes verify. It contains the unchanged runbook, block caches, `gt/stepN.gt50`, a plan and a
completion receipt. There is no resume or automatic overwrite. Checksums establish consistency,
not authenticated data provenance.

## Validation and research implications

The released runbook was scaled by dividing row bounds by 10,000 and applied to the existing
1,000-point, 784-dimensional Fashion fixture with 16 queries. All 100 search checkpoints agreed
with the separate full live-set brute-force implementation: 1,600 query/checkpoint pairs,
80,000 ordered labels and 80,000 distances, with exact array equality. Evidence is in
`build/cleanann-groundtruth-validation-01/audit.json`; its preparation receipt hashes the files.
The helper `build/validate-cleanann-groundtruth.py` records source and generator hashes.

Regression tests additionally cover scalar-oracle comparisons, exact and float32-rounded ties,
noncontiguous live blocks, invalid histories, malformed files, changed inputs, overflow, and
paper-scale estimate arithmetic without allocating paper-scale data. On Windows all 70 tests in
the preparation, sliding and reproduction suites passed, including 26 new preparation tests.
Linux passed the previous 69-test set and all 26 tests in the final preparation-only rerun,
including the additional noncontiguous-block case. XML reports are retained under
`build/cleanann-groundtruth-tests-*`.
The larger ANN experiment
has not run. This preparation technique is infrastructure, not a claimed research novelty.

The research decision remains unchanged: require a defensible competitor and fully accounted
costs before making a remedy claim. Resolve the cleanup trigger and depth/cap configuration,
verify paper-data identity, then freeze a sequential quality experiment and a separate concurrent
throughput experiment. Keep conditional cohort retrievability and boundary conditions as the
fallback contribution if a joint quality/cost improvement does not survive those controls.
