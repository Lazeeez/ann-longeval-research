# Real-stream cost grid on the released engine (Epzero 1.0.1)

Recorded 5 December 2026, before any run of this package. The cost grid (job 7478692, package
`realstream-cost-20261202`) compiles the engine source it carries: a 0.7.0.dev0 snapshot of 2 December 2026, taken
before the 1.0 release. Between that snapshot and 1.0.1 came fixes on exactly the paths the grid measures (deleted-node
search, lock striping and memory ordering on concurrent writes, compaction) and the 1.0.1 SIMD and allocation work.
Cost and recall numbers from the snapshot therefore describe an engine nobody can install.

`scripts/pace/package-realstream-cost-v101.py` derives `realstream-cost-v101` from the frozen package: the same
protocol, seeds (17, 29, 43), deletion fractions (0, 0.1, 0.3), arms, widths, queries, inputs and job script, with
only `engine/` replaced by the v1.0.1 tree (commit b02811853d5088c658dd8ca7be916556f6921226), the protocol recording the
engine, and the job writing to `build/pace-realstream-cost-v101/` under the name `oryx-real-cost-v101`. Every other
file is byte-identical, checked against the original's SHA256SUMS.

Built package: 9,778,547 bytes, 225 files, SHA-256 `a73608db55b74f1a6f5f63b193ea46bfeb602d00dcd36627bc22786a8b700a56`.
Checked locally: every checksum verifies after unpacking; the job script parses; the engine builds from the package
with the job's pins and reports 1.0.1; the package's 35 tests pass against it. The measurement itself needs the
LongEval data on PACE and was not run locally.

**Use.** Paper A's cost claims about the released library come from this package. Cells of job 7478692 that have
already returned stay on record as the pre-release engine's measurement (named as such), and where both exist for a
cell, the difference between engines is reported, not hidden. Both arrays use the same Gold 6226 constraint and
`--array=0-8%1`; do not run them at the same time (they share the bench environment).
