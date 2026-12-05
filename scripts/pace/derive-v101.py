"""Derive the Epzero 1.0.1 version of a frozen LongEval / Big-ANN PACE package (docs/rerun-v101.md).

    python scripts/pace/derive-v101.py ORIGINAL.tar.gz ORYX_CHECKOUT BUILD_DIR [--baselines HELDOUT_V101_JOBS]

Packages that carry held-out baselines (`inputs/baselines/BACKEND-SEED.json`, the incremental HNSW reports of the
held-out run) are stage 2: pass `--baselines` with the folder of the 1.0.1 held-out run's jobs
(`build/pace-longeval-heldout-v101/jobs`), and the six baselines are replaced by that run's reports, each checked to be
completed, an evaluation run, incremental, and made with Epzero 1.0.1.

Only the library changes. The derived package NAME-v101 is the original with:
- every job script pointed at the twin environment `build/pace-longeval/venv-v101` (Epzero 1.0.1, everything else as
  the frozen `research/longeval/requirements.txt`; made by `scripts/pace/longeval-v101-env.sh`) instead of the shared
  `build/pace-longeval/venv` (Epzero 0.5.0);
- the job's own result folder (its `OUTPUT=` line, `build/pace-X/`) renamed `build/pace-X-v101/`, so no original
  evidence is touched. Inputs under `build/` (for example the BGE vectors of encoding job 7290861) are read unchanged:
  they do not depend on Epzero. A package whose inputs are Epzero results checked against the running binary (the
  held-out latency follow-up's packaged baselines) cannot be derived; it is repackaged from the 1.0.1 run instead;
- job names and logs suffixed `-v101`;
- a packaged `engine/` (source built on the node) replaced by the released v1.0.1 tree from ORYX_CHECKOUT's tag;
- SHA256SUMS regenerated and the manifest recording what was derived.
Every original file is first checked against the original SHA256SUMS; every other file is copied byte for byte.
Refuses to write a package in which an old interpreter path, an underived output folder or the old package name
remains, or that carries baselines with a recorded Epzero binary.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

TAG = 'v1.0.1'
SUFFIX = '-v101'
OLD_VENV = 'build/pace-longeval/venv/bin/python'
NEW_VENV = 'build/pace-longeval/venv-v101/bin/python'
SCRIPTS = ('.sbatch', '.sh')
RESULT_DIR = re.compile(r'build/pace-(?!longeval/)([A-Za-z0-9_.-]+?)/')
OUTPUT_LINE = re.compile(r'\s*OUTPUT=')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(oryx: Path, *args: str) -> bytes:
    return subprocess.run(['git', '-C', str(oryx), *args], capture_output=True, check=True).stdout


def derive_output(line: str) -> str:
    return RESULT_DIR.sub(lambda m: m.group(0) if m.group(1).endswith(SUFFIX)
                          else f'build/pace-{m.group(1)}{SUFFIX}/', line)


def rewrite_script(text: str, name: str) -> str:
    text = text.replace(OLD_VENV, NEW_VENV)
    text = ''.join(derive_output(line) if OUTPUT_LINE.match(line) else line for line in text.splitlines(keepends=True))
    text = re.sub(r'(#SBATCH --job-name=)(\S+)', lambda m: m.group(1) + m.group(2) + SUFFIX, text)
    text = re.sub(r'(#SBATCH --output=)(\S+?)(-%[jA])', lambda m: m.group(1) + m.group(2) + SUFFIX + m.group(3), text)
    return re.sub(rf'(?<![\w-]){re.escape(name)}(?![\w-])', name + SUFFIX, text)


def check_script(path: str, text: str, name: str) -> None:
    for bad, why in ((OLD_VENV, 'old interpreter'), (f'$ROOT/{name}"', 'old package name')):
        if bad in text:
            raise SystemExit(f'{path}: {why} left')
    for line in text.splitlines():
        if OUTPUT_LINE.match(line):
            for m in RESULT_DIR.finditer(line):
                if not m.group(1).endswith(SUFFIX):
                    raise SystemExit(f'{path}: output folder build/pace-{m.group(1)}/ not derived')
    if '\r' in text:
        raise SystemExit(f'{path}: CRLF line endings')


def heldout_baselines(jobs: Path) -> dict[str, tuple[str, bytes]]:
    """{BACKEND-SEED.json: (job, report bytes)} from the 1.0.1 held-out run, as package-longeval-heldout-ext.py selects them."""
    found = {}
    for path in sorted(jobs.glob('*/trajectory/report.json')):
        report = json.loads(path.read_text())
        if report['mode'] != 'incremental':
            continue
        name = f"{report['backend']}-{report['seed']}.json"
        if name in found or report['status'] != 'completed' or report.get('evaluation_role') != 'evaluation':
            raise SystemExit(f'unexpected baseline: {path}')
        version = report.get('provenance', {}).get('packages', {}).get('epzero')
        if version != '1.0.1':
            raise SystemExit(f'{path}: made with Epzero {version}, not 1.0.1')
        found[name] = (path.parent.parent.name, path.read_bytes())
    return found


def derive(original: Path, oryx: Path, build: Path, baselines: Path | None = None) -> dict:
    with tarfile.open(original) as tar:
        members = [m for m in tar if m.isfile()]
        name = members[0].name.split('/', 1)[0]
        payload = {}
        for m in members:
            if not m.name.startswith(name + '/'):
                raise SystemExit(f'{m.name}: outside the package folder')
            payload[m.name[len(name) + 1:]] = tar.extractfile(m).read()
    sums = {}
    for line in payload.pop('SHA256SUMS').decode().splitlines():
        digest, path = line.split('  ', 1)
        sums[path] = digest
    for path, raw in payload.items():
        if sums.get(path) != sha(raw):
            raise SystemExit(f'{path}: differs from the original SHA256SUMS')
    carried = sorted(p for p, raw in payload.items()
                     if p.startswith('inputs/baselines/') and p.endswith('.json') and b'epzero_binary_sha256' in raw)
    baseline_jobs = None
    if carried and baselines is None:
        raise SystemExit(f'{carried[0]}: a baseline with a recorded Epzero binary; pass --baselines with the 1.0.1 '
                         'held-out run (stage 2)')
    if carried:
        fresh = heldout_baselines(baselines)
        if sorted('inputs/baselines/' + n for n in fresh) != carried:
            raise SystemExit(f'the 1.0.1 run has baselines {sorted(fresh)}, the package needs {carried}')
        for file_name, (_, raw) in fresh.items():
            payload['inputs/baselines/' + file_name] = raw
        baseline_jobs = {file_name: job for file_name, (job, _) in fresh.items()}
    original_sha = sha(original.read_bytes())
    new_name = name + SUFFIX
    changed = []
    for path in sorted(payload):
        if path.endswith(SCRIPTS):
            text = payload[path].decode()
            new = rewrite_script(text, name)
            if new != text:
                check_script(path, new, name)
                payload[path] = new.encode()
                changed.append(path)
    if not any(p.endswith('.sbatch') and NEW_VENV in payload[p].decode() for p in payload):
        raise SystemExit('no job script uses the shared environment: nothing to move to Epzero 1.0.1')
    engine = sorted(p for p in payload if p.startswith('engine/'))
    commit = None
    if engine:
        commit = git(oryx, 'rev-list', '-n', '1', TAG).decode().strip()
        for p in engine:
            del payload[p]
        for p in git(oryx, 'ls-tree', '-r', '--name-only', TAG, 'engine').decode().split():
            payload[p] = git(oryx, 'show', f'{TAG}:{p}')
    manifest = json.loads(payload['manifest.json']) if 'manifest.json' in payload else {}
    if 'package' in manifest:
        manifest['package'] = new_name
    if baseline_jobs is not None and 'baseline_jobs' in manifest:
        manifest['baseline_jobs'] = baseline_jobs
    manifest['derived_v101'] = {'from_package': name, 'from_sha256': original_sha, 'epzero': '1.0.1',
                                'environment': NEW_VENV, 'engine_tag': TAG if engine else None, 'engine_commit': commit,
                                'scripts_rewritten': changed, 'baselines_from_v101_jobs': baseline_jobs}
    if isinstance(manifest.get('files'), dict):
        # The file table describes this package, not the original one.
        manifest['files'] = {p: sha(r) for p, r in sorted(payload.items()) if p not in ('manifest.json', 'SHA256SUMS')}
    payload['manifest.json'] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    payload['SHA256SUMS'] = ''.join(f'{sha(r)}  {p}\n' for p, r in sorted(payload.items())).encode()
    out = build / (new_name + '.tar.gz')
    with out.open('xb') as target, gzip.GzipFile(filename='', fileobj=target, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as tar:
            for p, raw in sorted(payload.items()):
                info = tarfile.TarInfo(new_name + '/' + p)
                info.size, info.mode = len(raw), 0o755 if p.endswith(SCRIPTS) else 0o644
                tar.addfile(info, io.BytesIO(raw))
    receipt = {'archive': out.name, 'sha256': sha(out.read_bytes()), 'bytes': out.stat().st_size, 'files': len(payload),
               'derived_from': name, 'derived_from_sha256': original_sha, 'scripts_rewritten': changed,
               'engine_replaced': bool(engine), 'engine_commit': commit, 'baselines_from_v101_jobs': baseline_jobs}
    (build / (new_name + '-receipt.json')).write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('original', type=Path)
    parser.add_argument('oryx', type=Path)
    parser.add_argument('build', type=Path)
    parser.add_argument('--baselines', type=Path, help='jobs folder of the 1.0.1 held-out run (stage-2 packages)')
    a = parser.parse_args()
    receipt = derive(a.original.resolve(), a.oryx.resolve(), a.build.resolve(),
                     a.baselines.resolve() if a.baselines else None)
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
