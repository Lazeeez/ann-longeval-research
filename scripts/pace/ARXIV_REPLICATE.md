# Screen A1 replication on PACE

Design, reasons and the age curve's definition: `docs/screen-a1-replication.md` (recorded before the run). The job is
job 7458177's run (`arxiv-all.sbatch`) with four additions: it keeps the query-level data, computes measure 3 as
specified, adds a current-release arm (the 12 Epzero builds again on Epzero 1.0.1, analysed separately), and writes its
checksums last with the node's name pseudonymized.

## Package (locally)

```bash
python scripts/pace/package-arxiv-replicate.py ../Oryx/build/arxiv-stream-03.tar.gz ../Oryx/build
```

The packager refuses to run unless the original package's SHA-256 is job 7458177's, every input matches that package's
manifest, and the frozen A1 modules are byte-identical to the ones the job ran.

The built package's size, file count and SHA-256 are recorded in the repository's copy of this file after each build
(a package cannot contain its own checksum).

**Built 5 December 2026 (with the current-release arm):** `arxiv-replicate-01.tar.gz` in the Oryx checkout's `build`
folder, 1,224,792,775 bytes, 114 files, SHA-256 `f5cdb7911a134b276a2df6c269c8ab86a422f7f42f913142cef338690e48fd04`;
no LongEval module changed since the original. Checked locally: every checksum verifies after unpacking; the package's
11 stream tests pass from `/tmp` with exactly the job's pins on Epzero 0.6.0 and again on Epzero 1.0.1; and the job
script's build-to-end phases ran on a miniature A1 with both real environments: 33 of 33 builds passed (the 12
current-release builds verifiably on the 1.0.1 interpreter), both analyses and age curves were written, both retained
copies reproduced their analyses byte for byte, and the checksum list covered all 816 files. The encoder phase is
unchanged from job 7458177 and was not re-run.

## Submit (from the PACE LongEval checkout, `~/scratch/longeval-20261116/Epzero`)

Copy `arxiv-replicate-01.tar.gz` and `arxiv-replicate-01-receipt.json` there. Check scratch has at least 2 GB free
(the package is 1.2 GB; the returned evidence a few hundred MB). Then:

```bash
sha256sum arxiv-replicate-01.tar.gz            # must equal the receipt's sha256
test ! -e arxiv-replicate-01
tar -xzf arxiv-replicate-01.tar.gz
(cd arxiv-replicate-01 && sha256sum --check --quiet --strict SHA256SUMS && echo package OK)
sbatch arxiv-replicate-01/scripts/pace/arxiv-replicate.sbatch
```

One H200 node with 16 CPUs, 200 GB memory and 80 GB node disk, 15 h 50 min limit (job 7458177 took 4 h 37 min for
21 builds; expect about 5 h 40 min for 33).
Vectors and indexes stay on the node's disk, as before. Do not overlap it with other jobs that share the bench venvs.

## After completion

```bash
sacct -X --name=arxiv-replicate -S 2026-12-05 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-replicate-*.log
du -sh build/pace-arxiv-replicate/jobs/JOBID
tar -czf arxiv-replicate-01-evidence.tar.gz build/pace-arxiv-replicate/jobs/JOBID arxiv-replicate-JOBID.log
sha256sum arxiv-replicate-01-evidence.tar.gz
```

The job passes only if all 33 builds passed and each analysis re-run on its retained copy is byte-identical to the
analysis of the node data. The evidence holds, for the replication (Epzero 0.6.0 and FAISS) and for the current-release
arm (Epzero 1.0.1): `a1-analysis[-epzero-1.0.1].json`, `a1-analysis[-epzero-1.0.1]-age-curve.json`,
`retained[-epzero-1.0.1]/` (query-level tables, primary-width labels, targets, cohorts, months, query vectors; no
document vectors) and `builds[-epzero-1.0.1]/`; plus `EVIDENCE-SHA256SUMS`, which covers every other file. After intake, delete the
unpacked package and the evidence tarball from scratch.
