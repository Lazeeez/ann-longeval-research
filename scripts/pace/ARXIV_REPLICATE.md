# Screen A1 on Epzero 1.0.1, on PACE

Design, reasons and the age curve's definition: `docs/screen-a1-replication.md` (recorded before the run). The job is
job 7458177's run (`arxiv-all.sbatch`) with Epzero 1.0.1 in place of 0.6.0, and three additions: it keeps the
query-level data, computes measure 3 as specified, and writes its checksums last with the node's name pseudonymized.
Package `arxiv-replicate-01` (0.6.0 plus a 1.0.1 arm) is superseded: do not submit it.

## Package (locally)

```bash
python scripts/pace/package-arxiv-replicate.py ../Oryx/build/arxiv-stream-03.tar.gz ../Oryx/build
```

The packager refuses to run unless the original package's SHA-256 is job 7458177's, every input matches that package's
manifest, and the frozen A1 modules are byte-identical to the ones the job ran.

The built package's size, file count and SHA-256 are recorded in the repository's copy of this file after each build
(a package cannot contain its own checksum).

**Built 5 December 2026:** `arxiv-replicate-02.tar.gz` in the Oryx checkout's `build` folder, 1,224,792,094 bytes, 114
files, SHA-256 `f2dfa9ee5849f0eb6586436d960ae562f74029abffcf0c91b0bdf54861ec9d23`; no LongEval module changed since the
original. Checked locally: every checksum verifies after unpacking; the package's 11 stream tests pass from `/tmp` with
exactly the job's build pins (Epzero 1.0.1, FAISS 1.16.0, numpy 2.4.6, pytest 8.3.5); and the job script's
build-to-end phases ran on a miniature A1: the installed-version check passed, 21 of 21 builds passed, the retained
copy reproduced the analysis byte for byte, the node's name was gone from every file, and the checksum list covered
all 519 files. The encoder phase is unchanged from job 7458177 and was not re-run.

## Submit (from the PACE LongEval checkout, `~/scratch/longeval-20261116/Epzero`)

Copy `arxiv-replicate-02.tar.gz` and `arxiv-replicate-02-receipt.json` there. Check scratch has at least 2 GB free
(the package is 1.2 GB; the returned evidence a few hundred MB). Then:

```bash
sha256sum arxiv-replicate-02.tar.gz            # must equal the receipt's sha256
test ! -e arxiv-replicate-02
tar -xzf arxiv-replicate-02.tar.gz
(cd arxiv-replicate-02 && sha256sum --check --quiet --strict SHA256SUMS && echo package OK)
sbatch arxiv-replicate-02/scripts/pace/arxiv-replicate.sbatch
```

One H200 node with 16 CPUs, 200 GB memory and 80 GB node disk, 15 h 50 min limit (job 7458177 took 4 h 37 min).
Vectors and indexes stay on the node's disk.

## After completion

```bash
sacct -X --name=arxiv-a1-v101 -S 2026-12-05 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-a1-v101-*.log
du -sh build/pace-arxiv-a1-v101/jobs/JOBID
tar -czf arxiv-a1-v101-evidence.tar.gz build/pace-arxiv-a1-v101/jobs/JOBID arxiv-a1-v101-JOBID.log
sha256sum arxiv-a1-v101-evidence.tar.gz
```

The job passes only if all 21 builds passed, the installed Epzero is 1.0.1, and the analysis re-run on the retained
copy is byte-identical to the analysis of the node data. The evidence holds `a1-analysis.json`, `a1-age-curve.json`,
`retained/` (query-level tables, primary-width labels, targets, cohorts, months, query vectors; no document vectors),
`builds/` and `EVIDENCE-SHA256SUMS`, which covers every other file. After intake, delete the unpacked package and the
evidence tarball from scratch.
