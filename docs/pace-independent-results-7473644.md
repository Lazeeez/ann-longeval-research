# PACE independent CPU results, job 7473644

Raw `build/` paths refer to the sibling Oryx checkout. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.) Descriptive exports are also in `research/longeval/pace-independent-7473644`.

The user-supplied scheduler snapshot reports successful completion on 2 December 2026, elapsed 9 minutes 48 seconds. The returned evidence has passed a qualified local intake. This is a reused Fashion development workload, not an untouched research confirmation set.

## Validation

Transport hashes and exact file coverage passed for 1,557 evidence files. PACE reported 250 tests passed and one skipped: the optional TREC reference was unavailable. The original strict no-skip gate therefore failed. A separate local Linux run of the exact submitted test and Python metric source passed with pytrec-eval-terrier 0.5.11 installed. That supplemental check does not turn the remote skip into a remote pass. Source, version, native-binary identity and workload settings matched the submitted package. The numerical audit recomputed all exact targets and recalls for 1,260 budget rows / 80,640 query records and 54 mechanism rows / 3,456 query records.

The job script requests an exclusive Gold 6226 CPU node and runs workloads sequentially. Hardware details are retained in `build/pace-intake-7473644/7473644/hardware.txt`. These checks do not independently measure CPU frequency, throttling or OS interference, nor authenticate remote provenance.

## Update cost and sampled memory

Each row summarizes nine seed/order configurations. Update time includes all four checkpoints and initial allocation once. Maintenance is a component of update time; do not add it again. RSS is each worker's maximum recorded high-water value, sampled before query sweeps.

| Arm | Median allocation + updates (s) | Range (s) | Median maintenance (s) | Median sampled peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| base | 1.1505 | 1.1260–1.1649 | 0.0000 | 103.44 |
| more-links | 1.1821 | 1.1447–1.1906 | 0.0000 | 105.44 |
| repair | 2.1041 | 2.0465–2.1467 | 0.8672 | 103.46 |
| compact | 1.5973 | 1.5788–1.6487 | 0.8237 | 124.01 |
| compact-repair | 2.6047 | 2.5769–2.7008 | 1.7718 | 124.03 |
| rebuild | 0.8458 | 0.8378–0.8767 | 0.8399 | 137.77 |
| exact-buffer | 0.4716 | 0.4677–0.4862 | 0.0000 | 116.21 |

## Final-checkpoint calibrated query results

Widths were chosen using 32 calibration queries only. Evaluation uses the other 32 queries. All three prescribed targets and all nine seed/order configurations are retained. Latency is the median of configuration-level evaluation medians, including target failures where a width was selected. The recall column is likewise a descriptive median across selected configurations, not a pooled guarantee. Ranges and every checkpoint are preserved in the JSON/CSV outputs.

| Target | Arm | Unreachable calibration | Evaluation met / selected | Median evaluation recall | Median query latency (ms) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.90 | base | 0 | 9 / 9 | 0.975000 | 0.059207 |
| 0.90 | more-links | 0 | 9 / 9 | 0.975000 | 0.063770 |
| 0.90 | repair | 0 | 9 / 9 | 0.993750 | 0.064668 |
| 0.90 | compact | 0 | 9 / 9 | 0.965625 | 0.028711 |
| 0.90 | compact-repair | 0 | 9 / 9 | 0.990625 | 0.031763 |
| 0.90 | rebuild | 0 | 9 / 9 | 0.968750 | 0.028630 |
| 0.90 | exact-buffer | 0 | 9 / 9 | 0.996875 | 6.436283 |
| 0.95 | base | 0 | 9 / 9 | 0.975000 | 0.059207 |
| 0.95 | more-links | 0 | 9 / 9 | 0.975000 | 0.063770 |
| 0.95 | repair | 0 | 9 / 9 | 0.993750 | 0.064668 |
| 0.95 | compact | 0 | 9 / 9 | 0.965625 | 0.028711 |
| 0.95 | compact-repair | 0 | 9 / 9 | 0.990625 | 0.031763 |
| 0.95 | rebuild | 0 | 9 / 9 | 0.968750 | 0.028630 |
| 0.95 | exact-buffer | 0 | 9 / 9 | 0.996875 | 6.436283 |
| 0.99 | base | 0 | 9 / 9 | 0.996875 | 0.077690 |
| 0.99 | more-links | 0 | 4 / 9 | 0.978125 | 0.065069 |
| 0.99 | repair | 0 | 8 / 9 | 0.996875 | 0.085986 |
| 0.99 | compact | 0 | 4 / 9 | 0.987500 | 0.035674 |
| 0.99 | compact-repair | 0 | 8 / 9 | 0.996875 | 0.038828 |
| 0.99 | rebuild | 0 | 6 / 9 | 0.996875 | 0.049231 |
| 0.99 | exact-buffer | 0 | 6 / 9 | 0.996875 | 6.436283 |

Across all 756 decisions and four checkpoints: 0 calibration-unreachable, 73 selected but evaluation target missed, and 683 evaluation successes. Successes at different targets/checkpoints reuse queries and are not independent observations.

## Mechanism and product checks

The 54 eligible mechanism cells have conditional newest-minus-oldest miss gaps from -0.8197 to 2.8846 percentage points. Signs: 33 positive, 4 negative, 17 exactly zero. Eligibility and matched strata vary; this range is descriptive and does not establish or refute a general causal mechanism.

The sustained workload completed 200 cycles and 12,800 replacements with 486 reader checks. Final graph capacity: 2,048; final text vocabulary: 4,098 terms, all live. The recovery workload completed 48 cycles, 16 deliberate process exits and 1,816 reader checks. Intake verifies the completion evidence and hashes; it does not replay the native snapshots or certify power-loss/network-filesystem behavior.

## Research and product decisions

At the 0.95 final-checkpoint target, base and repair both meet the evaluation target in all nine
configurations. Repair has higher median recall (0.99375 versus 0.975), but its median stream
update cost is 2.1041 seconds versus 1.1505 seconds, and query latency is 0.064668 ms versus
0.059207 ms. At target 0.99, the base arm's calibrated wider search meets all nine evaluation
targets, while repair meets eight. These observations do not support making repair the product
default or treating a generic repair advantage as the paper's main contribution.

Compaction and rebuilding have attractive latency observations, but the operating point matters:
at target 0.99, compact meets four of nine evaluation targets and rebuild six of nine. Their
median sampled peak RSS also exceeds the base arm's. Compact-repair meets eight of nine while
paying the largest update cost. Keep compaction an explicit maintenance action; this experiment
does not fit an automatic threshold or establish a service-level guarantee.

The Python exact-buffer control reduces update cost but takes about 6.44 ms per evaluated query
at the final checkpoint, compared with roughly 0.03–0.09 ms for the graph configurations here.
That is an implementation-specific trade-off, not evidence against an optimized native buffer.
Do not promote this prototype as a consumer default based only on its update speed.

For research, prioritize the untouched real-stream cohort question and require joint quality,
latency, update-cost and memory evidence before proposing a new remedy. Preserve calibration
failures as outcomes: an aggregate calibration target does not guarantee evaluation quality.
Query-adaptive calibration and recovery already have relevant prior work in the literature review,
so these failures alone are not a novelty claim. The CleanANN replay and arXiv A1 gates remain.

## Evidence and interpretation limits

The original returned files remain unchanged. `build/pace-intake-7473644/intake-report.json` records intake; `analysis/summary.json`, `analysis/all-curves.csv`, `analysis/all-calibration-decisions.csv` and `analysis/update-cost-cases.csv` preserve all descriptive results. The summary deduplicates 1,260 width rows into 252 update checkpoints and 63 whole-stream cost cases.

No confidence interval or method-selection claim is derived from nine configurations on one small reused corpus. Query timing includes Python; the exact-buffer control includes Python scan/merge work. Sampled RSS is not a certified total service-memory peak. The real-stream confirmation, validated CleanANN replay and arXiv A1 outcome remain separate gates.
