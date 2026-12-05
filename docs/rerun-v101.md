# Rerunning every Epzero experiment on Epzero 1.0.1

Decided 5 December 2026 (user): every benchmark and experiment moves to the released Epzero 1.0.1. Paper B runs again
as protocol v2 (`research/longeval/FINAL_PROTOCOL_V2.md`); every Paper A experiment that uses Epzero runs again; the
original runs stay on record under the version they used.

## How only the library changes

The original packages are frozen and untouched. `scripts/pace/derive-v101.py` derives `NAME-v101` from each: the job
scripts use the twin environment `build/pace-longeval/venv-v101` (the frozen `research/longeval/requirements.txt` with
Epzero 1.0.1 instead of 0.5.0; made once by `scripts/pace/longeval-v101-env.sh`), write to `build/pace-X-v101/`, and are
named `*-v101`; packages that compile a development engine get the v1.0.1 engine tree instead. Inputs are read
unchanged. Packages whose preflight checks packaged held-out baselines against the running binary are **stage 2**:
they are derived from the 1.0.1 held-out run's reports once that run is back. Tests: `scripts/pace/tests/test_derive_v101.py`.

## Packages

| Package | Paper | Evidence it reruns | Stage | Bytes | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| `longeval-heldout-01-v101` | B (primary) | HELDOUT_RESULTS (15 jobs: 12 HNSW, 3 IVF) | 1 | 9,273,345 | `c7bf2ecf244f3f9d1fbdab91b8f54635e78615aa9d3d8c4d2863c6210957274f` |
| `longeval-heldout-seeds-01-v101` | B | ten construction seeds (7 more seeds) | 1 | 9,337,274 | `8bb394146c15695536e7070e8384b65ef5780595711f3c3f27995e1bc06444ea` |
| `longeval-bge-heldout-01-v101` | B | held-out evaluation on BGE vectors (E4) | 1 | 28,976,540 | `dc10235432b92e4117461294f91814aa9955f3bd455b18bb939157871c46e779` |
| `longeval-bge-seeds-01-v101` | B | BGE ten seeds | 1 | 29,002,935 | `7b27a2e3a4c20127312c67989bb60edcdd3055860a3fc6010a5f53b925b3e567` |
| `longeval-bge-order-01-v101` | A | BGE arrival-order reversal and engine arm | 1 | 4,848,629 | `124167d3eee46ad7f0f3babd6342ef774064bbdaa8c914cd4b2793f1920493ab` |
| `longeval-engine-arm-03-v101` | A | repaired-Epzero arm at full scale | 1 | 9,675,258 | `393b1a69dd78b36c1486184a26881d1a5a30833a360a382760cb71e52743e3a8` |
| `bigann-stream-02-v101` | A | Big-ANN streaming runbook, order and engine arms | 1 | 544,314 | `0a5d4d5dc0b3ac8462abf8f7e04a9a7cf608c5da1ff4b5aa3c2b22148918052b` |
| `arxiv-replicate-02` | A | A1 arXiv in submission order, with retention | 1 | 1,224,792,094 | `f2dfa9ee5849f0eb6586436d960ae562f74029abffcf0c91b0bdf54861ec9d23` |
| `realstream-cost-v101` | A | real-stream cost grid (9 cells) | 1 | 9,778,547 | `a73608db55b74f1a6f5f63b193ea46bfeb602d00dcd36627bc22786a8b700a56` |
| `longeval-heldout-ext-01-v101` | B | shuffled order and ef sweep (secondary) | 2 | after stage 1 | |
| `longeval-heldout-cost-02-v101` | A, B | latency at every width | 2 | after stage 1 | |
| `longeval-insertion-order-02-v101` | A | insertion order on the full collection, denser graph (sections 13-15) | 2 | after stage 1 | |
| `longeval-insertion-order-03-v101` | A | the order rerun (section 19) | 2 | after stage 1 | |

Not rerun because they do not use Epzero: the encodings (Qwen and BGE vectors, A1's BGE vectors are re-encoded inside
its own job), exact references, judgments, the hnswlib screen (X1), the DiskANN and Vamana screens (M3, A4), NGFix
(A2b, authors' code) and CleanANN (A2). Laptop screens A3 (mechanism) and A5 (deletion) are rerun locally on 1.0.1.

## Checked locally, 5 December 2026

Each stage-1 package: every checksum verifies after unpacking, the job script parses, and the job's own test files pass
with `PYTHONPATH` set to the package on PyPI Epzero 1.0.1 (held-out 27, seeds 30, BGE held-out 33, BGE seeds 34, BGE
order 26, engine arm 21, Big-ANN 14); the three that compile an engine also build it from the package (reports 1.0.1)
and pass the same tests against that build. Stage 2 was exercised on the real v1 reports: without `--baselines` and
with 0.5.0 reports the tool refuses; with reports marked 1.0.1 it replaces all six baselines and keeps the package
name. No package was run on the LongEval data locally (that data stays on PACE).

## Stage 2 (after `longeval-heldout-01-v101` returns)

```bash
# locally, from this repository, with the returned evidence unpacked under ../Oryx/build/v101-evidence/
for p in longeval-heldout-ext-01 longeval-heldout-cost-02 longeval-insertion-order-02 longeval-insertion-order-03; do
  python scripts/pace/derive-v101.py ../Oryx/build/$p.tar.gz ../Oryx ../Oryx/build/v101-stage2 \
      --baselines ../Oryx/build/v101-evidence/build/pace-longeval-heldout-v101/jobs
done
```
