# Source-release validation, 2 December 2026

The corrected development source distribution builds into an installable Linux CPython 3.12
wheel without depending on the original checkout. The complete packaged Python suite passes
**260 tests with no skips**, including LangChain and Haystack conformance tests, LlamaIndex,
Collection/ingestion behavior and the optional TREC retrieval-metric reference. The archive
verifier passes **11 tests** on Linux and Windows. `pip check` reports no broken requirements.

The first source archive omitted the repository license file. `engine/LICENSE` now contains
the unchanged repository text and package metadata references that file. The corrected archive
has 108 members; its wheel includes the license under its dist-info/licenses directory. The
packaged license was compared byte-for-byte with the repository copy. Earlier private experiment
archives are retained unchanged; they are not replaced by this release candidate.

The archive verifier rejects missing collection code/compatibility fixtures, missing license,
unsafe member paths, links, duplicates, generated build content and inconsistent package identity.
Its optional release-tag check requires an exact match with the package version. It checks source
completeness and identity; compilation and runtime validation remain separate steps.

The wheels workflow now has an sdist-test job: download the built source archive, validate it,
install it with all adapter test dependencies and the TREC reference, and run the packaged tests.
Adapter/conformance imports must succeed rather than silently skipping missing frameworks.
Publishing depends on this job and downloads only wheel/source artifacts, excluding validation
reports. Locally, the YAML parses and its embedded Python scripts compile. GitHub Actions and
the full supported OS/architecture/Python matrix have not been executed in this session.

Final artifacts are under Oryx `build/full-release-02/dist` and `build/full-release-02/wheels`;
final runtime reports and resolved dependencies are in `build/full-release-04`. The first
Windows-mounted temporary environment was stopped during slow dependency installation. A first
native-Linux full test run passed 259 tests with one missing optional evaluator; the final run
included that evaluator and passed all 260. These intermediate observations remain in the logs.

Adapter tests use deterministic/mock embeddings and establish API behavior, not semantic quality.
No source change in this batch establishes ANN novelty or closes a published-competitor research
gate. No package was published, no author contacted and neither PACE job was changed.
The latest user-supplied snapshot showed CPU job 7473644 running and arXiv 7458177 pending for
Priority. Completion evidence is still required before analyzing either job.

Hashes, class-level test counts and limitations are recorded in the sibling research aggregate
`research/longeval/release-validation-20261202.json`. Current candidate version: `0.7.0.dev0`.


## Full platform CI completed — 2 December 2026

The corrected [workflow run 46859406416](https://github.com/Lazeeez/Epzero/actions/runs/46859406416)
passed at commit `3ead98883826b4a03a5940e9fb9dc5c0b6a9d1cf` on the isolated branch
`codex/collection-release-20261202`. It produced 20 CPython 3.10–3.13 wheels across Linux
x86-64/ARM64, macOS Intel/Apple Silicon and Windows x86-64. The source-distribution job passed
260 tests with zero skips. Wheel jobs retain ordinary optional-reference skips; do not claim
zero skips for every wheel. Publishing was skipped; no main merge or release tag was created.

The first CI run caught Git conversion of line endings in a hashed compatibility fixture.
`.gitattributes` now preserves original bytes, and the full corrected matrix passed. The
fixture's original hashes remain intact. Downloaded artifacts and SHA-256 records are in
`build/release-ci-artifacts-20261202` and `build/release-ci-receipt-20261202.json`.
This supersedes earlier statements that remote platform validation is outstanding.
See [the execution handoff](execution-handoff-20261202.md) for the remaining scientific gates.
