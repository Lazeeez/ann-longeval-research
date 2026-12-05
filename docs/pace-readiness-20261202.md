# PACE readiness and MSTuring data correction, 2026-12-02

Implementation and `build/` paths refer to the sibling Oryx checkout. (Note of 5 December 2026: these tools moved from the product repository's unpushed WIP branch into this repository's `scripts/pace/`; run them from this repository's root, with `build/` paths still pointing at the Oryx checkout's untracked `build` folder.)

The next step requires remote facts rather than another local synthetic run: the outcome and
evidence directory of independent CPU job 7473644, and availability of the unclustered MSTuring
files. Job 7458177 remains untouched. No remote completion or dataset availability is assumed.

## Corrected dimension assumption

The previous author-artifact receipt described MSTuring as `10M x 128`, following the CleanANN
paper's Table 2. That dimension was not verified against the data. It is corrected to **100** for
the public dataset named by the released configurations.

The [Big-ANN dataset loader](https://github.com/harsha-simhadri/big-ann-benchmarks/blob/main/benchmark/datasets.py)
declares 100 dimensions for both unclustered and clustered MSTuring. More directly, HTTP range
requests read only bytes 0–7 from each public source file and returned:

| File | Header rows | Header dimensions | Server total bytes |
| --- | ---: | ---: | ---: |
| `base1b.fbin` | 1,000,000,000 | 100 | 400,000,000,008 |
| `testQuery10K.fbin` | 10,000 | 100 | 4,000,008 |

Both responses were HTTP 206 with an eight-byte body. URLs, ETags, content ranges and raw header
bytes are saved in `build/msturing-public-headers-20261202/headers.json`. This verifies the public
headers, not the entire payload or the exact files used by the authors. The discrepancy with
the [paper's Table 2](https://jshun.csail.mit.edu/CleanANN.pdf) is preserved; do not pad, reshape,
or substitute another dataset to force agreement with the table.

A 10M-row float32 crop with a correctly updated header should occupy **4,000,000,008 bytes**.
A raw byte prefix retaining the billion-row header is not a valid 10M-row fbin. The clustered
10M file has the same shape and size but a different order; its metadata is not enough to make
it an unclustered replay input. Full-file hashes and source/crop provenance remain required.

The corrected artifact audit is `build/cleanann-author-artifacts-data-corrected/audit.json`.
Its replay configuration is byte-identical to the earlier one: dimensions were in the human
data-requirement metadata, not a runtime configuration field. Earlier evidence receipts remain
historical. The reference preparer reads dimensions from headers, so its implementation needs
no dimension change. Its earlier 128-dimensional tile estimate was hypothetical; at 100
dimensions the corresponding 4,096-row float64 tile is 3,276,800 bytes. Cache/ground-truth sizes
are unchanged because they depend on rows, queries and k, not vector dimension.

## Read-only remote snapshot

[`pace_readiness.py`](../../Oryx/scripts/pace/pace_readiness.py) is a standalone standard-library script.
It reports small status-file contents and expected evidence-file presence for job 7473644,
bounded searches for known MSTuring filenames, eight-byte fbin headers, and optional Slurm
accounting for both known job IDs. It prints JSON; it never downloads, submits, cancels, rewrites
data, loads native indexes, or executes experiment code. The filename scan is capped at 50,000
directory entries, depth seven and 50 candidate files. Truncation/errors are explicit; a missing
match is not proof of no data. Alternate filenames can be supplied with `--candidate PATH`.

File-header compatibility is not dataset identity. File presence and a successful scheduler
state do not validate numerical results. Filesystem free space is reported separately from quota;
the former cannot establish the user's quota allowance. The script has no dependency on NumPy,
PyYAML, the engine or a compute allocation.

Copy the script to the remote Epzero folder as `oryx-readiness-20261202.py`, then run on the login
node and return its JSON output:

```bash
cd ~/scratch/longeval-20261116/Epzero
python3 oryx-readiness-20261202.py "$PWD" --scheduler
```

If data are stored elsewhere, repeat with explicit `--candidate /actual/path/to/FILE` arguments.
There is no need to resubmit either existing job. Once the snapshot is available:

- A completed independent job proceeds to full evidence transfer and the existing intake auditor.
- A failed job is diagnosed from its reported phase/logs before any rerun is proposed.
- Verified compatible MSTuring candidates proceed to provenance/hash checks and ground-truth
  preparation on allocated compute; compatible headers alone do not authorize a paper claim.
- Missing data require a bounded acquisition/storage plan, rather than downloading the 400GB base
  or treating the clustered stream as equivalent.

## Validation

The readiness tests cover public-sized header classification without allocating large files,
wrong size/dimensions, clustered-data exclusion, malformed files, bounded scans/status reads,
read-only behavior, missing paths and scheduler timeouts. Fourteen tests passed on each OS;
the combined readiness/artifact suite passed 37 tests on Windows. A local bounded inventory
reported its scan cap explicitly and found no returned job directory. This local observation
does not describe PACE's current state.
