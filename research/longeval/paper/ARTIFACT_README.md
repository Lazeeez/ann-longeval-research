# Reproducibility Artifact (Anonymized for Double-Blind Peer Review)

**Paper:** *Does the Index Matter Over Time? Approximate Search, Index History and Collection Growth in Longitudinal Dense Retrieval*

This archive contains the pre-registered protocol, immutable SHA-256 freeze receipt, experiment and statistical analysis code, aggregate output summaries, unit tests, and camera-ready figure-generation scripts supporting all claims in the manuscript.

> **Data Redistribution Notice:** Official LongEval-Sci 2026 document embeddings, text passages, queries, and relevance judgments are **not** redistributed in this archive. All scripts reconstruct every evaluation deterministically from the pinned official LongEval-Sci 2026 release.

---

## Archive Layout

| Path | Contents |
| --- | --- |
| `SHA256SUMS.txt` | SHA-256 checksums of every file in this artifact |
| `protocol/FINAL_PROTOCOL_V1.md` | Pre-registered held-out evaluation protocol (frozen prior to any test-query retrieval) |
| `protocol/FINAL_PROTOCOL_V1_FREEZE.json` | Immutable cryptographic freeze receipt recording SHA-256 hashes of all 55 protocol, code, and job files |
| `protocol/HELDOUT_RESULTS.md` | Primary frozen held-out results and verification checks |
| `protocol/HELDOUT_EXPLORATORY.md` | Post-freeze exploratory analyses (insertion-order reversal, ef sweep, BGE, Big-ANN, local GPT-OSS-120B grading) |
| `research/longeval/*.py` | Retrieval runners, index backends (`faiss-cpu`, `epzero`, `hnswlib`), paired randomization/bootstrap inference, cohort stratification, and pooling-bias diagnostics |
| `research/longeval/tests/*.py` | Automated verification tests (`pytest`) |
| `research/longeval/*.json` | Committed aggregate statistics (no raw documents, queries, or judgments) |
| `paper/` | Double-blind LaTeX sources (`sigir2027.tex`, `clef2027.tex`, `paper_body.tex`, `references.bib`), `figures.py`, and vector PDF figures (`paper/figures/*.pdf`) |

---

## Quick Verification

### 1. Verify Archive & Protocol Integrity
```bash
sha256sum -c SHA256SUMS.txt
```

### 2. Run Automated Analysis & Protocol Unit Tests
Requires Python 3.11+ with `numpy`, `scipy`, `pytest`, `faiss-cpu`, and `epzero==1.0.0` (MIT open-source wheel from PyPI):
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install numpy scipy pytest matplotlib faiss-cpu epzero==1.0.0
pytest -q research/longeval/tests
```

### 3. Regenerate Manuscript Figures & Compile PDFs
Once LongEval aggregate analysis outputs are placed in `BUILD_DIR`:
```bash
python research/longeval/paper/figures.py BUILD_DIR paper/figures
(cd paper && tectonic sigir2027.tex)   # ACM SIGIR 2027 format (9 pages total)
(cd paper && tectonic clef2027.tex)    # Springer LNCS CLEF 2027 format (14 pages total)
```
