# Remaining execution handoff — 2 December 2026

The product platform-validation gate is complete. The scientific result gates still require
cluster execution and result interpretation. Neither a prepared package nor green product CI
constitutes evidence of research efficacy.

## Product result

[CI run 46859406416](https://github.com/Lazeeez/Epzero/actions/runs/46859406416) passed on commit
`3ead98883826b4a03a5940e9fb9dc5c0b6a9d1cf`, branch `codex/collection-release-20261202`.
It produced **20 wheels**: CPython 3.10–3.13 on Linux x86-64/ARM64, macOS Intel/Apple Silicon,
and Windows x86-64. The installed source distribution passed **260 tests, zero skips** with
all declared integration adapters and the TREC reference present. The wheel jobs retain their
ordinary optional-dependency skip behavior; this is not a claim of zero skips on every wheel.

The first run detected Git line-ending conversion of a checksum-protected JSON compatibility
fixture. `.gitattributes` now preserves original fixture bytes; hashes were not weakened or
updated to hide the corruption. The corrected full matrix passed. Artifacts and their hashes
are under `build/release-ci-artifacts-20261202` and `build/release-ci-receipt-20261202.json`.
The development version remains `0.7.0.dev0`. Publishing was skipped. Main has not been merged
or tagged; the original working tree retains its changes.

## CleanANN execution package

`build/cleanann-execution-20261202.tar.gz` (2,229,013 bytes; 981 files):

```text
27bb2b62f82042e52b28167f813508fb432c159c6e39a1e7a5d9204ff13e0f20
```

The package preserves the 962 verified upstream source files at
`d7a194f9fbce6ab2103ff395dca7fa57ca624610`. It builds an unmodified optimized executable with
Rust 1.92.0. A local release build succeeded and passed the existing eight sliding cases / 808
checkpoints. Their recall remains saturated at 1.0: this is an execution check, not a positive
published-regime result. The old fixture's inherited “debug build” description does not describe
this new binary; its build log and SHA identify a separate release-mode execution.

On one exclusive **64-CPU, 200 GiB RAM, 80 GiB node-local disk** allocation, the job:

1. Verifies the package and runs its 112 tests.
2. Downloads only the first 10M public MSTuring rows and the 10K queries, using exact HTTP byte
   ranges and consistent strong ETags. A server ignoring Range fails before its body is consumed.
   The base header is rewritten to 10M × 100; it does not download the 400 GB full base.
3. Prepares float64 direct-distance references with independent blocks in 64 spawned workers.
   Serial/parallel tie-sensitive agreement is tested. Arithmetic is unchanged; no approximate
   GEMM distance shortcut or claimed measured speedup is introduced.
4. Checks all artifact hashes and independently scans complete live sets for eight fixed queries
   at the first, middle and last search checkpoints. Numeric corruption fails even if transport
   hashes have been recomputed. This is sampled numeric verification, not a second full oracle run.
5. Runs the three released bridge variants with their original ordered widths [128,200], 64
   workers, R64, insertion width128 and depth window [19,22). Inputs are checked before and after;
   the result checker validates all declared fields, stages, populations and timing identities.

Only evidence is copied to shared storage. Data, toolchains, build objects and references remain
node-local. Full runtime is unmeasured; the time limit is 15:50:00. No GPU is requested.
This is a **public-prefix replay of released author artifacts**. Author dataset hashes and the
exact Table 3 mapping are unavailable, and upstream aggregate output does not provide per-query
neighbor IDs. Those limitations remain even after a successful job. Do not relabel it as an
exact reproduction of the paper's inputs or an Oryx head-to-head comparison.

## LongEval cost package

`build/realstream-cost-20261202.tar.gz` (9,771,628 bytes; 225 files):

```text
c388f9eae94c2592170e385b1c16049a670077110aa7862029e8ff8dbe53faa4
```

This freezes a 300,000-document LongEval follow-up using the original deterministic sample,
three actual arrival cohorts and the lexical ID tie-break within each cohort. Explicit batch
boundaries replace the development runner's four equal batches. The old four-batch protocol
remains the default, and its original submitted archive is unchanged.

The pinned original research package supplies provenance-checked 381 × 2560 query vectors and
the verified public dense-data preparation code. Its query pool was already analyzed. A fixed
permutation (seed 20261202) divides 190 calibration / 191 evaluation queries; that division
protects width selection, not first-use confirmation. Do not call this an untouched test set.

The grid is seven arms (base, M32, repair, compact, compact+repair, rebuild, exact buffer),
seeds 17/29/43, deletion fractions 0/0.1/0.3, inner product, k100, ef100/200/400/800/1200,
and five query repetitions. Only chronological arrival is used for these cost measurements.
Random deletion is a controlled intervention, not an observed removal history. Every array
task runs seven fresh arm processes sequentially on an exclusive gold6226 node; construction
and querying use one workload thread. Calibration targets are 0.90/0.95/0.99; failed targets
remain in the audit. Update costs must be counted once across the five repeated-width rows.

Each task requests **24 CPUs, 64 GiB RAM, 160 GiB node-local disk**, and 15:50:00. Dense-data
downloads and preparation recur per task so no large shared cache is created. Package tests
passed 35/35 on Linux; bundled query provenance and preparation-module imports passed. Full
300k runtime has not been measured. Task 0 runs first; tasks 1–8 depend on its successful
completion, with one array task active at a time. The array covers 945 curve rows and 567
calibration decisions if all nine tasks complete. These measurements remain Python-inclusive
and sample-scale. A final comparative remedy claim still needs appropriate competitor and
cohort-efficacy evidence; this cost experiment alone does not establish either.

## Submission confirmed by the user — 2 December 2026

Both transferred archives passed the helper's checksum checks and Slurm accepted all three
submissions. The user-supplied queue snapshot reports:

| Job | Purpose | Supplied state |
| --- | --- | --- |
| 7478691 | CleanANN public-prefix replay | PENDING, reason None |
| 7478692_0 | First LongEval cost task: seed17, deletion0 | PENDING, reason None |
| 7478693_[1-8%1] | Remaining eight cost tasks | PENDING, reason None |
| 7458177 | Existing arXiv experiment | PENDING, reason QOSGrpGRES |

The validated helper submits the remaining array with `afterok:7478692`; the supplied queue
listing does not itself display that dependency. No run has completed in this snapshot.
Do not rerun the submission helper. Its receipts are in `build/research-submission-20261202`
on PACE. The local submission record is `build/research-submitted-20261202.json`.

A result-intake plan maps all nine seed/deletion tasks to their actual array IDs, freezes the
112/35 test identity expectations, and records required evidence and numeric coverage (600
CleanANN search rows; 945 cost curves and 567 calibration decisions). It is saved as
`build/research-intake-plan-20261202.json`. Original packages remain unchanged. Large vectors
and reference caches are not returned, so independent full exact-neighbor recomputation
requires reconstruction of verified inputs; transport/structural checks alone do not provide it.
No live scheduler monitoring is available from the local workspace.

## Original submission instructions (already executed)

Noninteractive SSH from the local workspace was denied. No credentials were requested or changed.
The user must perform the transfer/login step. From Windows PowerShell in the Oryx checkout:

```powershell
scp build/cleanann-execution-20261202.tar.gz build/realstream-cost-20261202.tar.gz build/submit-remaining-20261202.sh PACE_USER@PACE_LOGIN_HOST:~/scratch/longeval-20261116/Epzero/
```

On the PACE login node:

```bash
cd ~/scratch/longeval-20261116/Epzero
bash submit-remaining-20261202.sh
```

The helper verifies both archive digests, refuses existing extraction/submission directories,
checks Slurm acceptance with `--test-only`, then submits the independent CleanANN job, cost task 0,
and the dependent remaining cost tasks. It records each job ID immediately in
`build/research-submission-20261202`. If anything fails, inspect that directory before retrying;
do not blindly submit another copy. Scheduler acceptance/start times are not known locally.
It also prints accounting for arXiv 7458177 without changing that job.

Returned evidence will be under `build/pace-cleanann-replay/jobs/JOBID` and
`build/pace-realstream-cost/jobs/ARRAYID_TASKID`. Transfer complete job directories, including
status and checksum manifests. arXiv's existing output is `build/pace-arxiv-all/jobs/7458177`.
That submitted arXiv script preserves aggregates and build reports, not all per-query tables;
its returned aggregates cannot support an independent reconstruction of every bootstrap.
Do not claim that stronger audit without retained raw evidence.

## Paper completion gate

The current manuscript can incorporate the audited PACE development evidence and methods now.
Its final abstract, contribution strength and submission readiness depend on the arXiv outcome,
the returned competitor replay, and the real-stream cost results. Preserve null outcomes and
near-null DiskANN boundaries. There is no defensible promise of reviewer acceptance. A stronger
algorithm claim remains conditional on a useful joint quality/cost advantage beyond the controls.
