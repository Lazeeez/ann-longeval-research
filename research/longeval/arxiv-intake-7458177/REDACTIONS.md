# Redactions in this evidence copy

Three returned files had the PACE compute node's hostname replaced with `pace-compute-node`
before publication (5 December 2026). Nothing else in them changed. Their hashes therefore no
longer match `EVIDENCE-SHA256SUMS`, which is kept exactly as returned by job 7458177.

| File | Hash in EVIDENCE-SHA256SUMS (as returned) | Hash of this redacted copy |
| --- | --- | --- |
| hardware.txt | 4f29dac3ac2e177f1101b4b39ede9b470c7f43af1a6c5f17dd346a8a6eb9d59b | 79f48665c4a236fed856c38f0a4e07752118ffcc5c96e3405ac33c95260d467a |
| tests-encoder.xml | 55a7e3ffd83ee3fdf1011e6f1fa31592a46ccdd2f32938cd1f27020120c03a40 | f4296a1c1992bfde58b88d71dbbe316357a0d77d4d02a86006dd53987d8cb302 |
| tests-stream.xml | 312118fad8bc4417c4586c96b7a0fb59b391c40948272cac447ac3d14618392e | 8fb2c3d241634796b2d140c79447131f732a7b8e2bdcae12a6ebd11d20f20790 |

The unredacted originals remain in the private local intake folder (`build/pace-incoming/` of the
product checkout), where the intake audit was run against the returned hashes.
