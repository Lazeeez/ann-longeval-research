# Screen A1 replication on PACE

Design, reasons and the age curve's definition: `docs/screen-a1-replication.md` (recorded before the run). The job is
job 7458177's run (`arxiv-all.sbatch`) with three additions: it keeps the query-level data, computes measure 3 as
specified, and writes its checksums last with the node's name pseudonymized.

## Package (locally)

```bash
python scripts/pace/package-arxiv-replicate.py ../Oryx/build/arxiv-stream-03.tar.gz ../Oryx/build
```

The packager refuses to run unless the original package's SHA-256 is job 7458177's, every input matches that package's
manifest, and the frozen A1 modules are byte-identical to the ones the job ran.

**Built 5 December 2026:** `arxiv-replicate-01.tar.gz` in the Oryx checkout's `build` folder, 1,224,791,696 bytes, 114
files, SHA-256 `d41bd8f9c2d52f7b73e071cc4004595a1a2343b6d3b24ef9c12adb1ef5f7f925`; no LongEval module changed since
the original. Checked locally: every checksum verifies after unpacking; the package's 11 stream tests pass from `/tmp`
in an environment holding exactly the job's build packages (Epzero 0.6.0, FAISS 1.16.0, numpy 2.4.6, pytest 8.3.5); and
the job script's own retain, analysis, comparison and exit-handler lines, run on a miniature A1 (14 builds), passed: the
retained copy reproduced the analysis byte for byte, the node's name was gone from every file, and the checksum list
covered all 182 files including `exit-code.txt`. The encoder phase is unchanged from job 7458177 and was not re-run.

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

One H200 node with 16 CPUs, 200 GB memory and 80 GB node disk, 15 h 50 min limit (job 7458177 took 4 h 37 min).
Vectors and indexes stay on the node's disk, as before. Do not overlap it with other jobs that share the bench venvs.

## After completion

```bash
sacct -X --name=arxiv-replicate -S 2026-12-05 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-replicate-*.log
du -sh build/pace-arxiv-replicate/jobs/JOBID
tar -czf arxiv-replicate-01-evidence.tar.gz build/pace-arxiv-replicate/jobs/JOBID arxiv-replicate-JOBID.log
sha256sum arxiv-replicate-01-evidence.tar.gz
```

The job passes only if all 21 builds passed and the analysis re-run on the retained copy is byte-identical to the
analysis of the node data. The evidence holds `a1-analysis.json`, `a1-age-curve.json`, `retained/` (query-level
tables, primary-width labels, targets, cohorts, months, query vectors; no document vectors) and
`EVIDENCE-SHA256SUMS`, which covers every other file. After intake, delete the unpacked package and the evidence
tarball from scratch.
