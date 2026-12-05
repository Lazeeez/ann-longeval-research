"""Paper A's archival artifact (for the PVLDB artifact-availability block): one zip for Zenodo or a similar archive.

    python paper-a/package_artifact.py OUT.zip

Takes the files tracked at the current commit (never untracked or build output) that paper A's claims rest on: the
experiment and analysis code with its tests, the PACE job scripts and runbooks, the design records and result intakes
in `docs/`, the aggregate JSON results, and paper A's manuscript, bibliography and venue builder. It leaves out paper B
(`research/longeval/paper/`, `reports/`: paper B is under double-anonymous review and a public deposit under the
author's name must not reveal it), the research notes, and anything that is data rather than aggregates.

Refuses to write the archive if a kept file has a forbidden suffix (vectors, qrels, document lists), exceeds the size
cap, or contains a forbidden string (PACE login or node names, local user paths). PVLDB is single-blind, so the
author's name is allowed. Writes ARTIFACT.md (what is inside, how to test it), SHA256SUMS and the commit it came from.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEEP = (re.compile(r'^(LICENSE|README\.md|REPRODUCE\.md|TESTING\.md)$'),
        re.compile(r'^research/(__init__\.py|requirements-current\.txt)$'),
        re.compile(r'^research/arxiv_stream/'),
        # Not paper B's manuscript, and not the Epzero 1.0 release receipts archived here (product, not paper A).
        re.compile(r'^research/longeval/(?!paper/|collection-metadata-|release-validation-|stable-|launch-status-'
                   r'|followup-product-)'),
        re.compile(r'^scripts/'),
        re.compile(r'^docs/'),
        re.compile(r'^paper-a/(manuscript\.md|references\.bib|references\.md|build_venues\.py|package_artifact\.py|venues/[^/]+/main\.tex|tests/[^/]+\.py)$'))
FORBIDDEN_SUFFIXES = ('.npy', '.npz', '.hdf5', '.h5', '.fvecs', '.ivecs', '.fbin', '.ibin', '.parquet', '.jsonl', '.qrels',
                      '.tar', '.gz', '.zip', '.pdf')
# Assembled from pieces so this file does not match its own audit.
_ICE = 'ice' + '1'
FORBIDDEN_TEXT = (re.compile('manekar' + r'\d', re.I), re.compile('login-' + r'ice[\w.-]*', re.I),
                  re.compile('atl1-' + r'\d+-\d+-\d+'), re.compile('/home/h' + _ICE + '/', re.I),
                  re.compile('/storage/' + _ICE + '/', re.I), re.compile('c:' + r'[/\\]users[/\\]', re.I),
                  re.compile('/mnt/' + 'c/users/', re.I))
MAX_FILE_BYTES = 8 * 1024 * 1024


def tracked() -> list[str]:
    out = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout
    return sorted(p for p in out.decode().split('\0') if p)


def select(paths: list[str]) -> list[str]:
    return [p for p in paths if any(k.search(p) for k in KEEP)]


def audit(paths: list[str]) -> list[str]:
    problems = []
    for p in paths:
        f = ROOT / p
        if p.lower().endswith(FORBIDDEN_SUFFIXES):
            problems.append(f'{p}: forbidden file type')
            continue
        if f.stat().st_size > MAX_FILE_BYTES:
            problems.append(f'{p}: {f.stat().st_size:,} bytes, over the cap')
        text = f.read_bytes().decode('utf-8', errors='ignore')
        for pattern in FORBIDDEN_TEXT:
            if pattern.search(text) or pattern.search(p):
                problems.append(f'{p}: matches {pattern.pattern}')
    return problems


def readme(commit: str, count: int) -> str:
    return f"""# Artifact: Arrival-Cohort Retrievability in Incrementally Built Graph Indexes

Code, job scripts, design records and aggregate results behind the paper, from commit {commit} of the research
repository ({count} files). MIT licence (LICENSE).

- `research/arxiv_stream/`: the arXiv-in-submission-order screen (A1): preparation, encoding, sampling, builds,
  analysis, query-level retention and the age curve.
- `research/longeval/`: the insertion-order, mechanism, repair, deletion and comparison screens, with their tests and
  aggregate results (`*.json`; `arxiv-intake-7458177/` holds A1's returned evidence and audit).
- `scripts/pace/`: the cluster jobs, packagers, intake auditors and runbooks (`*.md`) that produced the results.
- `docs/`: designs recorded before each run, amendments, intakes, the evidence map and the venue plan.
- `paper-a/`: manuscript, bibliography and the script that builds each venue's LaTeX.

Not included: input data. The LongEval collection is distributed by its organisers under their terms; arXiv metadata
(CC0) is fetched by `research/arxiv_stream/harvest.py`; public ANN datasets are downloaded by the job scripts. No
vectors, indexes or document lists are redistributed. Each result's provenance: `docs/paper-a-evidence-map.md`.

Tests (environments and versions: TESTING.md). The LongEval runner records the git commit of every run, so make the
unpacked folder a repository first:

    git init -q && git add -A && git commit -qm artifact
    pip install -r research/requirements-current.txt
    pytest research scripts paper-a

Checked on the archive itself: 689 passed; the 4 skips need the BGE model, a DiskANN environment or a packaged
LongEval NGFix run (TESTING.md says how to run them).
"""


def main():
    out = Path(sys.argv[1]).resolve()
    if out.exists():
        raise SystemExit(f'{out} exists: the artifact is never overwritten')
    dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.strip()
    if dirty:
        raise SystemExit('commit or stash tracked changes first: the artifact must match a commit')
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    files = select(tracked())
    problems = audit(files)
    if problems:
        raise SystemExit('artifact audit failed:\n  ' + '\n  '.join(problems[:50]))
    payload = {p: (ROOT / p).read_bytes() for p in files}
    payload['ARTIFACT.md'] = readme(commit, len(files)).encode()
    payload['COMMIT'] = (commit + '\n').encode()
    sums = ''.join(f'{hashlib.sha256(r).hexdigest()}  {n}\n' for n, r in sorted(payload.items()))
    with zipfile.ZipFile(out, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, raw in sorted(payload.items()):
            info = zipfile.ZipInfo('paper-a-artifact/' + name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, raw)
        z.writestr(zipfile.ZipInfo('paper-a-artifact/SHA256SUMS', date_time=(2026, 1, 1, 0, 0, 0)), sums)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f'{out.name}: {len(payload) + 1} files, {out.stat().st_size:,} bytes, commit {commit[:12]}, SHA-256 {digest}')


if __name__ == '__main__':
    main()
