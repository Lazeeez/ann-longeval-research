# CleanANN staged PACE execution — 3 December 2026

The user's association permits only coc-ice. That job QoS caps CPU-minutes at 30,720. coc-cpu is a partition QoS and is not an alternative permitted job QoS. Original job 7478691 requested 64 × 950 = 60,800 CPU-minutes and remains unschedulable under that policy.

This add-on reuses `cleanann-execution-20261202` unchanged. It checkpoints reference preparation and separates the three independent native replay arms. It is a new execution protocol, not a relabeling of the original 64-worker preparation job. Existing arXiv and real-stream jobs are untouched.

| Stage | CPUs | Wall limit | CPU-minutes per job | Persistent output |
| --- | ---: | --- | ---: | --- |
| Prepare/download/build/tests | 8 | 2h | 960 | Public 10M prefix, queries, pinned Rust binary, test reports |
| Reference query shard (10 tasks, one at a time) | 16 | 15h50m | 15,200 | Verified block checkpoints for each 1,000-query shard |
| Merge/reference audit | 8 | 7h50m | 3,760 | All 100 ground-truth files and independent sample audit |
| Native replay arm (3 tasks, one at a time) | 64 | 7h50m | 30,080 | Native results and per-arm provenance |
| Collection | 2 | 1h | 120 | Complete result directory with SHA256SUMS |

No stage requests an exclusive node. This avoids whole-node CPU allocations increasing the charged request, but other jobs may occupy the node. Both widths still share each arm's evolving graph and all native build/search parameters, including 64 workers, remain fixed. No cross-arm latency or throughput claim is supported by these allocations. Eligibility still depends on actual Slurm configuration and available resources; accepted submission does not guarantee a start time.

Reference preparation calls the original block-distance/top-k function with identical arithmetic and tie handling. Query shards are an execution partition, not a new statistical split. Each completed block has a checksum and plan identity; interruption loses only work not yet checkpointed. The merge loads roughly 1.2 GB of cached block results into memory instead of rereading them for every checkpoint. Persistent dataset/reference storage is roughly 6–8 GB plus logs and failed attempts. Filesystem free space is not an account quota.

Native graph execution itself is **not** checkpointed: an interrupted arm must restart from its beginning. Completed preparation and other arms survive. There is no measured proof yet that a full arm fits 7h50m. A timeout is a failed execution, never a completed subset; do not drop queries, checkpoints, widths or arms to fit the limit.

## Submit

Copy `cleanann-staged-20261203.tar.gz` and its `.sha256` file to the PACE Epzero root. Keep the original execution package there. Run:

```bash
cd ~/scratch/longeval-20261116/Epzero
bash -e <<'BASH'
sha256sum --check --strict cleanann-staged-20261203.tar.gz.sha256
test ! -e cleanann-staged-20261203
tar -xzf cleanann-staged-20261203.tar.gz
bash cleanann-staged-20261203/submit-cleanann-staged.sh
BASH
```

The helper checks file hashes, enforces the observed CPU-minute cap, preflights requests and submits five dependent stages. It prints and saves all IDs and the persistent run directory. It does not cancel 7478691. After replacement IDs have been accepted, the original still-pending request can be cancelled. If any submission fails, inspect the saved job receipts and accounting; do not rerun the new-run helper blindly, because earlier stages may already be running.

## Resume

Use the same printed RUN directory. First confirm the earlier jobs have ended and inspect the failing stage logs in `RUN/jobs`. Do not start overlapping writers. For an interrupted reference array, resubmit the same shards; completed blocks are verified and reused:

```bash
sbatch --cpus-per-task=16 --time=15:50:00 --array=0-9%1 \
  cleanann-staged-20261203/cleanann-staged.sbatch truth "$RUN"
```

A failed array cancels dependent stages under `--kill-on-invalid-dep=yes`. After resuming it, submit new merge, arm and collection jobs with `afterok` dependencies on the replacement IDs, using the resource requests above. A completed replay arm is validated and skipped on retry; an incomplete arm starts a fresh attempt and keeps the old logs. Input, source or checkpoint mismatch is an error, not permission to overwrite completed evidence.

## Results and validation

Transfer `RUN/result-JOBID` in full after collection succeeds. It includes native per-arm output, canonicalized combined input paths, test receipts, hardware/job records and checksums. It excludes the 4 GB source vectors and large reference caches, which remain in RUN for reconstruction. Do not delete RUN before intake.

From the current local Oryx checkout: (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.)

```text
python scripts/pace/intake_cleanann_staged.py RETURNED_RESULT build/cleanann-execution-package-02/cleanann-execution-20261202 build/cleanann-staged-package-01/cleanann-staged-20261203 NEW_REPORT.json
python scripts/pace/analyze_followup.py NEW_ANALYSIS_FOLDER NEW_REPORT.json
```

The report explicitly identifies `cleanann-staged-20261203`. Structural intake checks both source packages, the 112 original test identities, 11 checkpoint tests, preparation provenance, every native arm, all 600 aggregate search rows, and equality of combined measurements to retained raw files. It does not independently recompute native recall without per-query neighbor outputs. Package hashes establish consistency, not authenticated remote execution.

Validation before handoff: 61 Windows and 61 Linux tests passed with no skips; 11 exact add-on package tests passed on Linux; the original 112 package tests passed; three fake-scheduler tests verified the dependency chain and early failure handling. Tiny-stream original versus sharded ground truth is byte-identical, including serial and spawned-worker execution. These checks validate tooling, not paper-scale runtime or efficacy.
