# CleanANN revision history and author-artifact audit, 2026-12-02

Implementation and `build/` paths refer to the sibling Oryx checkout. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.)

This follow-up resolves the origin of the cleanup discrepancy and narrows the configuration
uncertainty. It audits released author results, not a new execution of CleanANN. Neither PACE
job nor the original submitted packages were changed.

Data-readiness correction: the earlier receipt's `10M x 128` requirement followed the paper
without checking actual files. Public headers establish 100-dimensional MSTuring. The
[readiness follow-up](pace-readiness-20261202.md) records this discrepancy and corrected metadata;
the generated replay configuration is unchanged.

## What the history establishes

The public `dynamic-concurrent-benchmark` branch still points to
`d7a194f9fbce6ab2103ff395dca7fa57ca624610`. A separate bare repository under
`build/cleanann-history-01.git` was used to inspect its history without changing the verified
source export used by the earlier experiments.

Commit [`4a4e534`, “rebuttal fixes”](https://github.com/SylviaZiyuZhang/cleanann-rust/commit/4a4e534e225c1526e908f9c856985e90ade2b7e4),
dated April 30, 2026, removes the wrapper's 10% extra-search implementation and replaces it with
the direct delete call. It also changes search dispatch so the configured probability chooses
the bridge-building path, with other eligible searches using the repair path. The old wrapper
comment survives the removal. The earlier implementation sampled deletions at fixed probability;
that wrapper did not implement the paper's stated bloat-trigger condition either.

Therefore, restoring that deleted code is **not** a correction to our checkout. It would be a
different experimental variant. The current source remains the candidate for reproducing the
released post-fix artifacts. Mapping those artifacts to the exact final-paper executions remains
unresolved; upload dates and commit messages do not identify the executed binary.

Commit [`709c413`](https://github.com/SylviaZiyuZhang/cleanann-rust/commit/709c413576e3e6d3992974f71e14451e35061fc0)
adds results described as run during the rebuttal phase, and
[`7e46da5`](https://github.com/SylviaZiyuZhang/cleanann-rust/commit/7e46da573d9f028d77cad799b95c22b638a4ff5a)
adds benchmark fixtures. These provide a stronger configuration anchor than the earlier example
inspection alone. The final paper's cleanup description still needs reconciliation; this history
does not establish that any published result is invalid.

## What was checked

[`audit_cleanann_artifacts.py`](../../Oryx/scripts/pace/audit_cleanann_artifacts.py) reads nine pinned Git
blobs: three result files, three sequential runbooks and three corresponding example fixtures.
It does not execute upstream scripts or binaries. The result files are
`rebuttal_results/{msturing,spacev,redcaps}-cleanann-k50.json`.

For all nine jobs it verifies complete stage order and update counts, the sequential live-set
schedule, bridge-only ablation differences, query counts, metrics/types, search widths/workers,
recall bounds, and consistency between search QPS and reported wall time. All **1,812 search
rows** pass. This checks reported aggregate data; no per-query neighbor results or independent
ground-truth calculation are available in these artifacts.

| Released artifact | Query count | Search checkpoints per arm | Recorded data type / metric |
| --- | ---: | ---: | --- |
| MSTuring | 10,000 | 100 | float32 / squared L2 |
| SpaceV | 29,316 | 101 | int8 / squared L2 |
| RedCaps | 800 | 101 | float32 / cosine |

All three runbooks consume ten million rows despite the SpaceV filename containing `30m`.
SpaceV and RedCaps include a final search at stage 401; MSTuring ends with insertion at 400.
The float32/L2 ground-truth preparer is directly suitable only for the MSTuring input format.
Do not infer a file's dtype from its `.fbin` suffix or silently feed SpaceV/RedCaps to that tool.

The recorded jobs use R=64, insertion width 128, alpha approximately 1.2, 64 workers, cap 10,
release count 7 and half-open bridge depth windows [19,22). They run widths [128,200] in that
order on the same evolving graph. The three arms enable bridges on insertion and search,
on insertion only, or on neither; other recorded settings match within each dataset.
These settings are now anchored to released results. They do not resolve the general logarithmic
depth formula's rounding convention, nor justify changing that formula to fit favorable outcomes.

MSTuring and RedCaps fixtures match all recorded configurations after normal path expansion,
float32 rounding and known null defaults. The SpaceV fixture has only the first and third arms
and specifies [51,64,128,200], whereas the result file records three arms and [128,200]. The auditor
reports these differences explicitly and checks the remaining fields; it does not call them exact
fixture matches. Because queries can modify the graph, extra search widths can affect later state.

## Descriptive results, not new efficacy evidence

For L=200, equal-weight means across the reported checkpoints are:

| Dataset | Insertion + search bridges | Bridges off | Difference, percentage points |
| --- | ---: | ---: | ---: |
| MSTuring | 92.3023% | 92.0522% | +0.2502 |
| SpaceV | 97.0122% | 96.8260% | +0.1861 |
| RedCaps | 93.8049% | 93.6085% | +0.1964 |

These are descriptive summaries of author-supplied traces, including each initial checkpoint.
Sources: [MSTuring results](https://github.com/SylviaZiyuZhang/cleanann-rust/blob/d7a194f9fbce6ab2103ff395dca7fa57ca624610/rebuttal_results/msturing-cleanann-k50.json),
[SpaceV results](https://github.com/SylviaZiyuZhang/cleanann-rust/blob/d7a194f9fbce6ab2103ff395dca7fa57ca624610/rebuttal_results/spacev-cleanann-k50.json),
and [RedCaps results](https://github.com/SylviaZiyuZhang/cleanann-rust/blob/d7a194f9fbce6ab2103ff395dca7fa57ca624610/rebuttal_results/redcaps-cleanann-k50.json).
Repeated checkpoints are not independent replicates. No significance test, confidence interval,
Oryx comparison or new throughput conclusion follows. Do not substitute these means for the
[paper's Table 3](https://jshun.csail.mit.edu/CleanANN.pdf): the exact run/aggregation correspondence
has not been established. The results supply a useful target signal for reproduction, unlike our
saturated Fashion execution check.

## Concrete next execution target

`build/cleanann-author-artifacts-final/msturing-replay.json` preserves the three recorded jobs,
all numerical settings and the ordered width sweep. Only five input paths per job are replaced:
base, queries, initial truth, runbook and truth directory. An independent comparison verified
that those are the only changes. This is a candidate replay configuration, not a completed run.

Run from a directory containing `base.fbin`, `queries.fbin`, the released
`msturing-10M_slidingwindow_runbook.yaml`, and `gt/step101.gt50` through the last applicable
checkpoint. Use verified unclustered MSTuring data, the pinned executable and a suitable
64-worker allocation. The existing clustered MSTuring workload cannot silently substitute for it.
Before spending compute, verify dataset identity/size and ground-truth receipt hashes.

Preserve the ordered-width replay as the reproduction track. A separate comparison that isolates
widths into fresh processes is a disclosed sensitivity experiment: it changes query exposure and
graph state. Charge calibration, warm-up and repair work consistently when comparing against
Oryx; do not give a query-adaptive method unrecorded preconditioning.

Local reproduction of this audit:

```bash
python scripts/pace/audit_cleanann_artifacts.py PATH_TO_BARE_UPSTREAM_REPOSITORY NEW_OUTPUT
```

NumPy and PyYAML are needed by the shared runbook validator. Evidence under
`build/cleanann-author-artifacts-final` includes original source blobs and hashes, the full audit,
replay configuration, relevant upstream patch and independent export validation. The auditor's
regression suite covers corrupt timing/recall, mismatched populations, missing stages, duplicate
arms and changes beyond bridge flags. This work does not change the frozen A1 research protocol.
All 63 tests across this auditor and its shared ground-truth/sliding helpers passed on Windows
and Linux. The final Windows auditor-only rerun passed all 23 tests. XML reports and a research
receipt retain the exact counts and hashes.
