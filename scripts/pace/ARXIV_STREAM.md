# Screen A1 on PACE: BGE vectors of arXiv abstracts in submission order

Design and predictions: `docs/screen-a1-arxiv-stream.md` (recorded before any vector existed). This job
only produces vectors; the builds and the analysis are separate.

## Prepare (locally)

```bash
python -I research/arxiv_stream/harvest.py HARVEST_DIR --delay 3       # resumable; about 7 hours
python -m research.arxiv_stream.prepare HARVEST_DIR PREPARED          # refuses an incomplete harvest
python scripts/pace/package-arxiv-stream.py PREPARED BUILD_DIR
```

## Submit (from the PACE LongEval checkout, which holds the CPU environment and uv)

Copy `arxiv-stream-01.tar.gz` there, compare its SHA-256 with `arxiv-stream-01-receipt.json`, then:

```bash
sha256sum arxiv-stream-01.tar.gz
tar -xzf arxiv-stream-01.tar.gz
(cd arxiv-stream-01 && sha256sum --check --quiet --strict SHA256SUMS && echo package OK)
sbatch arxiv-stream-01/scripts/pace/arxiv-bge.sbatch
```

One H200 node, 6-hour limit. The encoder is the LongEval BGE arm's, unchanged; it prints its rate every
minute and stops if a GPU run is slower than 200 abstracts a second. A sample of 1,000 abstracts is encoded
again on the CPU, one at a time, and must agree to a cosine of 0.9999 (the design asks for at least 100).

## After completion

```bash
sacct -X --name=arxiv-bge -S 2026-11-28 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-bge-*.log
tar -czf arxiv-bge-01-evidence.tar.gz build/pace-arxiv-bge/jobs arxiv-bge-*.log
sha256sum arxiv-bge-01-evidence.tar.gz
```

The vectors (about 8.6 GB) are derived from CC0 metadata but stay outside the repository like every other
input; only aggregates are committed.

## Builds (after the encoding passed)

`arxiv-stream.sbatch` makes its own environment on the node (Epzero 0.6.0, FAISS 1.16.0 from PyPI) and runs the
package's tests first. One job writes the sample, with the exact top 100 of both query sets; then one job per
build, each on an exclusive Gold 6226 node (16-hour limit), reading a copy of the sample on node disk:

```bash
S=$(sbatch --parsable arxiv-stream-01/scripts/pace/arxiv-stream.sbatch sample ENCODING_JOB_ID)
for order in appended reversed shuffled; do for backend in epzero faiss_hnsw; do for seed in 11 29 47; do
  sbatch --dependency=afterok:$S arxiv-stream-01/scripts/pace/arxiv-stream.sbatch build $order $backend $seed
done; done; done
for seed in 11 29 47; do sbatch --dependency=afterok:$S arxiv-stream-01/scripts/pace/arxiv-stream.sbatch repaired $seed; done
```

That is 22 jobs: the sample, 18 order builds (the frozen order runner, `insertion_pilot.py run`, unchanged) and
3 repaired builds. Keep every job of the screen on Gold 6226 and do not overlap it with jobs on other CPU types.

```bash
sacct -X --name=arxiv-stream -S 2026-11-28 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-stream-*.log
tar -czf arxiv-stream-01-evidence.tar.gz build/pace-arxiv-stream/jobs arxiv-stream-*.log
sha256sum arxiv-stream-01-evidence.tar.gz
```

The evidence holds reports, per-query tables and returned labels (no vectors).

## Package built (28 November 2026)

`arxiv-stream-01.tar.gz` in the local `build` directory: 1,224,781,297 bytes, 110 files, SHA-256
`c674fab87456dc38924bb20331f8b3a03f4fd262ec94f39c76cf03d9cd803f6b` (receipt `arxiv-stream-01-receipt.json`); corpus
3,259,971 abstracts, 5,000 + 5,000 queries. Checked locally: every package checksum verifies after unpacking; the
encoder's and preparation's tests pass in the encoder environment; the stream's tests pass in a clean environment
holding exactly the build job's packages (Epzero 0.6.0, FAISS 1.16.0, numpy 2.4.6, pytest 8.3.5).

## Submitted (29 November 2026)

Encoding job 7403002 (`arxiv-bge`, one H200), pending on resources at first check. When it passes, the sample job
takes its ID: `sbatch --parsable arxiv-stream-01/scripts/pace/arxiv-stream.sbatch sample 7403002`.

## Job 7403002 (package -01): stopped by the speed guard

The job read all 3,259,971 abstracts, counted tokens (0.56% truncated at 512) and encoded 888,144 of them on the
H200 (100% busy, 43 GB) at about 205 a second, then stopped: the guard it imported from the LongEval encoder refuses
a GPU run slower than 200 documents a second. The run was legitimate: arXiv's abstracts (mean 172 tokens) carry more
per-document overhead than LongEval's documents (324), so the encoder, float32 with TF32 off as in the LongEval arm,
ran at about 35,000 tokens a second against LongEval's 98,000.

Package -02 (1 December 2026) changes two things and nothing in the encoding: A1's encoder has its own guard at 60
abstracts a second (a CPU fallback runs at 6-8), and the job's limit is 12 hours (the corpus needs about 4.5 at this
rate). Submit as above with `arxiv-stream-02` in place of `arxiv-stream-01`; the builds then read the sample job's
vectors as before.

Package -02 built and checked: `arxiv-stream-02.tar.gz`, 1,224,785,362 bytes, 111 files, SHA-256
`89d7a0d025a7bc87918aab5927b16319affda40f12d9455e1705026f3fd9c9a3`, the same prepared inputs as -01. Its checksums
verify after unpacking; the encoder's and preparation's tests pass in the encoder environment; the new guard accepts
205 abstracts a second and refuses 8; the stream's tests pass in a clean copy of the build job's environment.

Package -02 verified on PACE ("package OK") and submitted on 1 December 2026: encoding job 7439240.

## Job 7439240 (package -02): vectors lost to a full scratch

The encoding completed (3,259,971 abstracts in 8,089 s, about 400 a second; CPU re-check cosine 0.99999988), then
copying the 10 GB of vectors to scratch failed at 167 MB with "Disk quota exceeded" (scratch at 300 of 300 GB). The
node-local copy went with the job.

## Package -03 (1 December 2026): the whole screen on one node

Big files stay on the compute node's disk. `arxiv-all.sbatch` runs on one H200 node (16 cores, 200 GB, 80 GB node
disk, 15 h 50 min, under the 960 GPU-minute cap): the encoding, the sample with its exact targets, the 21 builds
(8 at a time, the three repaired builds first, each single-threaded) and `research/arxiv_stream/analyze.py`, all on
node disk. Scratch receives only the analysis (`a1-analysis.json`), the encoding report and each build's report and
log. Its build and analysis section was run unchanged on a 6,000-vector stream locally (21 builds, 4 at a time).

`arxiv-stream-03.tar.gz`: 1,224,786,911 bytes, 112 files, SHA-256
`797b7bd912d227435cb004da99e01afb47f1e7cfde585178ab7125529fc865cb`; checksums verify after unpacking; the encoder's
tests pass in the encoder environment and the stream's in a clean copy of the build environment.

Before submitting, check that PACE grants the node shape, then submit:

```bash
sbatch --test-only arxiv-stream-03/scripts/pace/arxiv-all.sbatch
sbatch arxiv-stream-03/scripts/pace/arxiv-all.sbatch
```

After completion:

```bash
sacct -X --name=arxiv-all -S 2026-12-01 --format=JobID,State,ExitCode,Elapsed
grep -H '^PASS\|^exit_code' arxiv-all-*.log
tar -czf arxiv-all-evidence.tar.gz build/pace-arxiv-all/jobs arxiv-all-*.log
sha256sum arxiv-all-evidence.tar.gz
```
