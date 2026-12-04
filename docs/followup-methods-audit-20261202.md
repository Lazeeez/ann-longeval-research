# Methods and reference audit, 2 December 2026

This pass checks the working manuscript against retained code, vector-scan receipts, frozen protocols and primary publication pages. It is not a new audit of every historical numerical table. No submitted experiment or archived result was edited.

| Issue | Correction and evidence |
| --- | --- |
| First collection size rounded to 1.0M | Processed vector scans report 869,902 / 1,322,720 / 1,661,900; manuscript now distinguishes these from raw corpus counts. Sources: Oryx `build/longeval-preparation-01/vectors/snapshot-{1,2,3}/scan.json`. |
| Reversal could imply relabeling cohorts | Cohort membership remains fixed; reversing build order moves the same content. Position-decile diagnostics are separate. |
| Blanket query-and-seed bootstrap claim | `research/longeval/insertion_strata.py:_seed_mean` averages per-seed statistics over fixed seeds with paired query resampling. Frozen A1 instead specifies seeds averaged within query. Neither independently resamples seeds. |
| Exact-target description too broad | Ground-truth arithmetic and candidate truncation must be specified by study. A1 float32 top-200 candidates rescored in float64 are not an exhaustive float64 ranking certificate. |
| Null difference called indistinguishable | A difference interval containing zero does not prove equivalence; manuscript now gives the estimate and interval directly. |
| DiskANN mechanism framed universally | List-slack explanation is restricted to measured configurations. Geometry, hubness and graph state can violate the exchangeable-choice assumption. |
| All builds called single-threaded | Controlled-order insertion is sequential; refinement can be parallel and pending Rust replay uses 64 workers. |
| CleanANN called faithful paper reproduction | Public-prefix final-artifact replay has no author input hashes or exact paper-table mapping. Public MSTuring is 100D, while the paper lists 128D; do not reshape/pad. |
| NGFix identified as entire competing method | It is a component of Hua et al.'s hardness and repair work, not a reproduction of every component. |
| CTR name incorrect | Version 3 is Certify-then-Rectify, not Certify-Then-Recover. |
| SPatch theorem version | Version 2 explicitly retracts linear patch-edge sufficiency and adds theorem qualifications; no new proof verification is claimed here. |
| Overbroad historical preregistration claim | Dated protocols are evidence for specific decisions; this pass does not certify every historical decision's timestamp. |
| Unverified compressed related-work claims | Detailed MERIT, Ada-ef, GRAB-ANNS, CANDOR and VIBE claims were removed from the current narrative pending a claim-specific primary-source check. Historical research notes are retained. |

## Research direction after the pending gates

The defensible candidate contribution is conditional document-cohort retrievability plus measured mechanism and maintenance budgets. Insertion-order sensitivity, generic graph repair and query-level recall guarantees already have direct precedents. No acceptance probability or exhaustive novelty claim follows from this review.

If A1 reproduces the reversal effect, add a separate-domain replication with its fixed protocol and uncertainty limits. If it is null, retain it as a boundary and narrow the claimed population. A null must not trigger relabeling cohorts or selecting a favorable search width after seeing results.

If real-stream repair improves cohort disparity while meeting the declared quality targets at competitive cost, report the full frontier and failed targets. If base, wider search or rebuild dominates, keep the measurement/mechanism paper and avoid proposing repair as the product default. The existing development controls already rule out a general advantage claim.

If the CleanANN artifact replay runs successfully, report the artifact, public-prefix identity and positive/null outcome precisely. It does not alone establish an arrival-cohort effect: retained native outputs are aggregate recall. Do not compare its costs directly against a different dataset, implementation or worker count. If the positive regime cannot be established, report the reproduction boundary instead of claiming competitor failure.

For the product, the completed collection persistence, compaction, stable IDs and local ingestion CLI address immediate reliability and usability. Keep repair opt-in until the real-stream gates justify it. Multi-process transactional service semantics, power-loss certification and optimized native exact-buffer serving are outside this product PR and its validation.

## Audit boundary

Primary pages establish titles, versions and the limited method descriptions in the linked reference register. They do not establish a theorem proof audit or independently reproduce published performance. The current draft still needs actual pending results and a final numerical-table-to-artifact audit before submission. The frozen A1 result package does not retain all per-query arrays needed for an independent local bootstrap reconstruction; disclose that limitation when intake occurs.
