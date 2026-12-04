# Analysis contract after submission, 2 December 2026

The user reported submitting the independent CPU job. Its job ID and results have not been
provided. The original `independent-20261202.tar.gz` SHA-256 is
`c8e36bcc87feabba5d9dbe1ee6a2f08c073a07db7c6b9bfb8cd456911c4abeaa`.
Keep that archive and arXiv job 7458177 unchanged. This document records interpretation and
intake rules before the new CPU results are inspected. It does not retroactively preregister
the already inspected Fashion development data or amend A1's frozen protocol.

## Gates before interpretation

1. Preserve the complete job evidence directory, including failures and logs. Check transport
   SHA256SUMS, exact file coverage, the package manifest and `exit_code=0 phase=done`. A copied
   subset, partial run or nonzero exit cannot be described as a successful complete matrix.
2. Verify the original package's 251 tests passed without skips on Linux, required package
   versions, source hashes, common native binary identity, and the frozen workload dimensions.
   A source-built installation may appear in `pip freeze` as a local file URL; workload plans
   must still report version 0.7.0.dev0.
3. Recompute the budget and mechanism audits from the supplied original inputs. Compare the
   saved reports with these results. Verify product-workload completion receipts and their file
   hashes. These checks do not independently replay native snapshot operations.
4. Inspect the hardware and scheduler evidence. An exclusive-node request and a successful
   process exit do not themselves prove fixed CPU frequency, absence of throttling, or complete
   isolation from operating-system activity. Timings are observations on the recorded node.

`scripts/pace/intake_independent.py JOB ORIGINAL_PACKAGE NEW_REPORT.json` implements the file,
configuration, completion and numerical-result gates. Run it with Python 3.11 or newer and NumPy.
Write the report outside both input directories. It executes no returned code and does not load
native snapshots. Self-consistent checksums are not an authenticated attestation of where a job ran.
The submitted package does not contain this later intake tool; no resubmission is required.

## Submitted development experiment

The seven arms, three seeds, three within-batch orders, four checkpoints and five widths remain
fixed. All 1,260 cells and 756 calibration decisions must be reported, including failures to meet
evaluation targets. The 32 calibration queries choose the fastest measured calibration-median
width meeting the selected recall target (0.90, 0.95 or 0.99), with ef as the tie-breaker. The
32 evaluation queries assess that choice. Do not switch to the fastest evaluation width, remove
an inconvenient seed, or add a target after inspecting results and call it confirmatory.

Report the following separately:

- Full recall/latency curves for every arm and checkpoint, with all seeds/orders retained.
- Calibration target unreachable on the tested grid; reachable but missed on evaluation; and
  achieved on evaluation. A high evaluation mean is not a per-query recall guarantee.
- Initial allocation once, then insertion, deletion, maintenance and total update time once per
  arm/checkpoint. These costs repeat in ef rows: summing across widths overcounts maintenance.
- Current process RSS and process high-water RSS, plus native allocation and buffer bytes. The
  process high-water value is cumulative since worker startup. Do not sum high-water values or
  interpret differences as separately measured maintenance peaks. Native peak estimates are
  lower bounds, not total resident memory. Process memory is sampled after each update, before
  that checkpoint's query sweep; additional memory first allocated during the final query sweep
  is not captured. This run cannot certify a total peak-memory budget for query service.
- Query latency includes the Python wrapper and, for the exact buffer, Python scan/merge work.
  Repeated queries measure warm-cache variability; three repeats are not three independent users.

The Fashion sample and its queries have already influenced development. Nine seed/order cells
are nine algorithmic configurations on one corpus, not nine independent datasets. Do not report
their standard error as evidence of population generalization. Local overlapped timings remain
excluded from comparative performance conclusions even if they agree with PACE.

## Real-stream confirmation: preserve existing commitments

A1's document order, content thirds, two query populations, encodings, arms, seeds, ef grid,
primary measures, 5,000-draw query bootstrap and prediction margins remain as recorded in
`Epzero-research/docs/screen-a1-arxiv-stream.md`. Its builds run alongside one another, so their
timings must not be used for arm-to-arm performance comparison. The new CPU development job
cannot retroactively supply isolated timings for those arXiv builds.

For a later cost experiment, create a separate frozen manifest before executing it. Specify
corpus and query IDs/hashes, metric, exact-target tie rule, update sequence, hardware, seeds,
construction parameters, search/memory/maintenance grids and all reported outcomes. Use the
same live IDs and exact targets for every arm at a checkpoint. Define whether update throughput
includes preprocessing, exact-neighbor supervision, adaptation, asynchronous task completion,
buffer merging and rebuilding. Report excluded work separately, including its time and memory.

Preserve original content cohorts under insertion reversal; insertion-position groups are a
different variable. Condition cohort comparisons on query and exact-rank band. Density/hubness
adjustments are additional analyses with their own eligibility counts, not replacements for a
primary measure that produced an inconvenient result. Report zero-event and unmatched strata.
Do not collapse a failed prediction on one query population into a pooled positive result.

For paired comparisons, keep the same query and seed identities across arms in each resample.
Follow A1's existing seed-averaging rule for A1. Any later hierarchical seed/query resampling is
a separately labeled sensitivity analysis; three construction seeds cannot support precise
claims about all seeds. Never treat a query's k targets, repeated timings or repeated checkpoints
as independent observations. Preserve correlations when the same query occurs at several times.

Report the predeclared primary contrast and absolute effect with its interval first. Show every
secondary contrast and identify the family of tests if making multiplicity-adjusted claims.
No significance-based selection of a preferred density band, ef, checkpoint, cohort boundary or
competitor setting. Unexpected effects can motivate a new frozen follow-up, not a rewritten plan.

## Competitor and mechanism decisions

Final CleanANN remains a separate gate. All eight small unmodified sliding-window cases reached
perfect recall, so they cannot identify the correct depth convention or a positive paper regime.
The strengthened audit now checks the complete declared configuration, including graph degree,
construction width, alpha, metric, starting strategy, worker count, search repetitions and
runbook deletion settings. It accepts upstream float32 rounding, known null defaults and path
expansion from the original configuration. Changed inputs fail before a benchmark is launched.

Before a large reproduction, record the intended paper figure/table and released configuration
provenance, dataset version and size, initial load, number of updates, worker counts, bridge
settings and complete repair accounting. Existing examples disagree on bridge caps and do not
settle full-corpus versus live-size depth semantics. Report a disclosed sensitivity study if
provenance cannot resolve this; do not choose the configuration that favors our method.
The following clarification questions are prepared but have not been sent to the authors:

1. Which release/configuration produced the final paper's selected positive workload?
2. Does the depth formula use total dataset size or the current live set, and how are noninteger
   logarithms mapped to inclusive/exclusive integer bounds?
3. Which bridge cap, probability controls and initial-load procedure were used for that result?
4. Are all asynchronous repairs completed at checkpoint timing boundaries, and how is their
   cost attributed to queries versus maintenance?
5. Which revision and bloat trigger implement the paper's extra searches on deleted points?
   The pinned sequential mark-only deletion path does not perform the searches documented by
   its `InterleavedSearchOnDelete` wrapper. See the
   [source trace and released-schedule audit](cleanann-preparation-20261202.md).
   Follow-up history identifies the removal in upstream's April 30 rebuttal fixes; ask about
   the final-paper/artifact correspondence, rather than treating the removal as a local bug.
   The [author-artifact audit](cleanann-author-artifacts-20261202.md) anchors concrete recorded
   settings and identifies the SpaceV fixture's different width sweep.

The pinned source establishes half-open depth bounds and same-depth bridge pairing. Its
`cousin_prob` field is passed through configuration but not read by the bridge implementation;
setting that value to zero is not a bridge-off control. These are observations about the pinned
candidate, already recorded in the baseline audit, not proof that the published result is invalid.
Do not send an author message without explicit user authorization.

Mechanism claims require a controlled intervention. Changing M also changes candidate selection,
degree and traversal, so the existing M grid does not isolate pruning. Random order does not prove
uniform neighbor selection. A later isolated slack/pruning intervention should hold input order,
construction budget, distance metric and query population fixed, record achieved degree and
memory, and test the model's prediction on an untouched configuration before refitting parameters.

## Research decision

Lead with conditional document-arrival retrievability and its boundary conditions if replicated
effects remain informative but remedies do not improve the joint quality/cost frontier. Claim a
systems remedy only when it improves a predeclared, practically meaningful operating point against
wider search, more links, rebuilding, buffering and a valid published competitor, while protecting
old-cohort quality. If arXiv is near-null, narrow the claimed domain. If the effect disappears under
controls, report that outcome and revisit the thesis rather than searching for favorable slices.

The product's retention, persistence and ingestion improvements are useful independently of this
research outcome. No paper acceptance probability follows from local tests or implementation size.

## Post-intake qualification for job 7473644

The returned job has 250 passed tests and one optional test skipped because `pytrec_eval` was
not installed. The original no-skip gate above was therefore **not met**, and the first strict
intake rejected the run. This finding is preserved rather than rewriting the remote test count.
The missing `test_measures_match_trec_eval` was then run separately on Linux against the exact
submitted test and `ir.py` hashes, with NumPy 2.4.6 and pytrec-eval-terrier 0.5.11, and passed.
It checks Python retrieval metrics; it does not rerun the remote native workloads.

The intake tool's default remains strict. An explicit `--trec-supplement` option accepts only
this named missing-dependency skip with hash-checked source, environment and passing test proof,
and reports `passed_with_supplemental_validation`. It cannot cover another skipped test or a
failure. This is a disclosed post-intake qualification, not a retroactive claim of a skip-free
PACE suite. The numerical audits and all other gates passed without changing their criteria.
The future batch template installs the missing dependency explicitly; the original submitted
archive, returned evidence, experiment settings and analysis thresholds remain unchanged.
