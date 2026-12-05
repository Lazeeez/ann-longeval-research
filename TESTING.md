# Testing this repository

Every test here was run on 5 December 2026 with nothing skipped. That takes four Python environments, because the
experiments pin the library versions they ran on and two optional libraries have no common Python version.

| Environment | Python | Install | Runs |
| --- | --- | --- | --- |
| Current release | 3.12 | `pip install -r research/requirements-current.txt` (Epzero 1.0.1) | `pytest research scripts paper-a`: everything except the runs below (they are what it skips) |
| A1 as run | 3.12 | `pip install --only-binary=:all: epzero==0.6.0 faiss-cpu==1.16.0 numpy==2.4.6 pytest==8.3.5` | `pytest research/arxiv_stream`: 11 passed (also 11 on 1.0.1) |
| Encoder | 3.11 or 3.12 | torch 2.9.0 (CPU), then `research/longeval/encoder-requirements.txt` | `LONGEVAL_BGE_MODEL=<verified BGE-base folder> pytest research/longeval/tests/test_bge_encoder.py`: 6 passed |
| DiskANN | 3.11 | `diskannpy` (no CPython 3.12 build), numpy, pytest | `pytest research/longeval/tests/test_vamana_screen.py`: 3 passed |

Two tests need a packaged run: `LONGEVAL_TEST_PACKAGE=<unpacked longeval-ngfix-screen-03> pytest
scripts/pace/tests/test_ngfix_launch.py` (2 passed). The packages contain LongEval data: unpack them only outside the
repository.

**Frozen environments.** `research/longeval/requirements.txt` pins Epzero 0.5.0, the version the frozen LongEval
protocol (paper B) ran. With it, the four A1 stream tests fail by design (`TypeError` from Epzero 0.5.0's `Index`,
which lacks the repair arguments A1 uses); everything else passes. Do not change those pins: they document what was
run. Each PACE job also pins its own environment in its sbatch file (A1: Epzero 0.6.0, plus 1.0.1 for the
replication's current-release arm; the real-stream cost grid compiles the engine source it packages, a 0.7.0.dev0
snapshot of 2 December 2026).

**What the tests do not cover.** They check code and audits on synthetic or miniature data. Paper-scale results
come only from the PACE jobs and their recorded intakes; no local test reproduces a paper number.
