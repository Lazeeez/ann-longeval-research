# Evaluation protocol v2: FINAL_PROTOCOL_V1 on Epzero 1.0.1

Recorded 5 December 2026, before any v2 run. FINAL_PROTOCOL_V1.md and its freeze receipt
(`FINAL_PROTOCOL_V1_FREEZE.json`) are unchanged and remain the record of what v1 ran.

## What v2 is

Every arm, query set, judgment family, outcome, contrast, threshold, multiplicity family and reporting rule of
FINAL_PROTOCOL_V1, executed again with the released Epzero 1.0.1 in place of Epzero 0.5.0. Nothing else changes: the
archived document vectors and the 381 test-query vectors (job 7164678), the exact references, the calibration queries,
the construction seeds (11, 29, 47), M 16 and efConstruction 100, the ef rule, FAISS 1.16.0 and every other pinned
package, the frozen analysis (`heldout_analysis.py heldout`), the ±0.01 margin, the Holm family of three tests, 100,000
sign-randomization draws and 10,000 bootstrap samples.

Execution: the packages of the v1 run and its follow-ups, derived by `scripts/pace/derive-v101.py` into `*-v101`
packages that differ only in the interpreter (the twin environment `build/pace-longeval/venv-v101`, made by
`scripts/pace/longeval-v101-env.sh`), the result folders, the job names and, where a package carries held-out baselines,
those baselines (taken from the v2 held-out run). FAISS arms are rerun too, so every v2 report comes from one
environment and one recorded native binary.

## What v2 is not

v2 is defined **after** v1's held-out outcomes were read (HELDOUT_RESULTS.md, 20 November 2026). Its rules are copied,
not chosen, but it cannot be a blind confirmation. Therefore:

- v1 keeps its status as the pre-registered confirmatory result. Its labels (Epzero calibrated ef: *inconclusive*;
  FAISS: *negligible*; and the rest of HELDOUT_RESULTS.md) stand whatever v2 shows.
- v2 is reported as the same protocol on the current release. The paper may lead with v2's numbers, as decided on
  5 December 2026, but must state that v2 was run after v1's results were known, must show v1 beside it, and must not
  describe a v2 label as a confirmation that replaces a v1 label.
- Where v1 and v2 disagree for an Epzero arm, that is a finding about the library version (0.5.0 against 1.0.1) and is
  reported as such. FAISS did not change version; a FAISS difference between v1 and v2 is run-to-run variation and is
  reported with the evidence that explains it, if any.

## Order of execution

1. `longeval-heldout-01-v101` (the 15 primary jobs: 12 HNSW, 3 IVF), then the v2 analysis with the frozen analysis
   code. Also, independent of it: `longeval-heldout-seeds-01-v101`, `longeval-bge-heldout-01-v101`,
   `longeval-bge-seeds-01-v101`.
2. When step 1's evidence is back: derive the stage-2 packages from it (`--baselines`): `longeval-heldout-ext-01-v101`
   and `longeval-heldout-cost-02-v101` (their preflight requires baselines made by the running binary).
