# Active limitations and caveats (papers A and B)

State on 5 December 2026. Each item says what limits a claim, why, and what removes it. The manuscripts' own
limitation sections remain the authority for wording; this page is the working list. The SAH-SQ4 paper's list is in
the Epzero-Pro repository (`docs/sah-sq4-paper-plan.md`).

## Paper A: arrival-cohort retrievability

**Evidence still missing (gates for submission)**
- *Real-stream cost grid:* 1 of 9 cells has returned (job 7478692, seed 17, no deletion). Until all nine are in, no
  claim about repair's cost against wider search, more links, compaction or rebuild. The grid compiles a 0.7.0.dev0
  engine snapshot of 2 December, from before the 1.0 release's deletion-path fixes (TombstoneBeam, lock stripes,
  memory ordering) and SIMD work; results must name that engine. The same grid on the released 1.0.1 engine is
  packaged (`realstream-cost-v101`, `docs/realstream-cost-v101.md`); cost claims about the library come from it.
- *Final CleanANN:* the public-prefix replay of the final Rust artifact has not run (the original job exceeded the
  CPU-minute cap; the staged package `cleanann-staged-20261203` awaits submission). The historical C++ CleANN screen
  is not a comparison with the published system, and no positive published regime has been reproduced.
- *A1 intervals:* reported by job 7458177, not reproducible from retained data. The replication package
  (`arxiv-replicate-01`) keeps the query-level tables and adds an Epzero 1.0.1 arm; until it returns, A1 is an
  aggregate audit.

**Limits of what is measured**
- *Effect size and one missed prediction:* the arXiv excess is 0.97-1.58 points (LongEval 2-3); FAISS with uniform
  queries misses the pre-registered +1-point threshold, and that miss stands whatever a replication shows.
- *Library versions:* A1 ran Epzero 0.6.0; LongEval experiments ran 0.5.0. The current release (1.0.1) is measured
  only by the replication's added arm (pending). All code also passes its tests on 1.0.1 (TESTING.md).
- *Generality:* disparities appear in several HNSW and Vamana configurations but DiskANN on LongEval is near-null;
  list slack explains part of DiskANN's protection in the screens run. Claims are conditional on the configurations
  measured.
- *Mechanism:* the exposure model assumes exchangeable choice among existing nodes; random insertion order alone does
  not establish it, and geometry and hubness can violate it. Varying M changes several construction properties at
  once, so the M grid is a diagnostic, not an isolated pruning intervention.
- *Repair cost:* on the reused 8,192-vector Fashion development sample, a full rebuild cost less update time than the
  repair (0.85 s against 2.10 s); repair's advantage, if any, must come from scale, which only the real-stream grid
  can show. Repaired builds used two refinement threads, so their timings do not compare with single-threaded arms.
- *Data reuse:* the LongEval query pool was used during development; LongEval results are therefore not untouched
  confirmation, and the cost follow-up is exploratory.
- *Reference neighbours:* exact float32 top-200 rescored in float64, then top 100; not a certificate of exhaustive
  float64 ranking.
- *Novelty:* insertion-order sensitivity (Elliott and Clark), query-driven repair (NGFix, REWEAVE) and recall
  guarantees (PQR-Search, Certify-then-Rectify) are prior work; the contribution is conditional cohort measurement,
  the mechanism and budgeted maintenance, not order sensitivity as such.

**Submission mechanics**
- The draft fills about 5 of 12 PVLDB pages and has no figures; it still carries draft hedges, plain-text math and
  three internal links (`paper-a/build_venues.py` lists them).
- PVLDB is single-blind: reviewers will see that the author also wrote Epzero. Keep presenting it as one
  implementation among several and declare the relationship where asked.
- Paper B, if under review at SIGIR when paper A goes to PVLDB, must be cited as "under submission" and declared.
- The PVLDB artifact URL is a placeholder until the Zenodo deposit (`paper-a/package_artifact.py`) has its DOI. The
  deposit leaves out paper B's manuscript; it still contains the LongEval experiment code and aggregates paper B also
  draws on, which a reviewer of paper B could connect to the author while paper B is under double-anonymous review.
- A PVLDB rejection blocks resubmission there for a year; the fallbacks are SIGMOD 2028 and SISAP 2027.

## Paper B: index history in longitudinal dense retrieval

- *Frozen environment:* the protocol ran Epzero 0.5.0 and its frozen files must not change; there is no current-release
  (1.0.1) sensitivity run yet. One could be added as a labelled post-protocol check, as for A1.
- *Anonymity:* SIGIR 2027's reproducibility track is double-anonymous and its preprint policy is still "TBA". The
  manuscript and both PDFs are in this public repository under the author's account, which can identify the
  submission; the blind artifact packager removes identifiers from the archive only, not from the repository.
- *Venue versions:* the SIGIR and CLEF versions share `paper_body.tex`; they may only be used one after the other
  (SIGIR decision 5 April 2027, CLEF's 2027 deadline not yet announced).
- *Open analysis:* the Epzero contrast of the ten-seed BGE analysis is still open (see the follow-up logs); the
  manuscript must not imply it.

## Environments

`research/longeval/requirements.txt` pins Epzero 0.5.0 for the frozen protocol, so the A1 stream tests (which need
0.6.0 or later) fail there by design; `research/requirements-current.txt` (Epzero 1.0.1) runs the whole suite.
