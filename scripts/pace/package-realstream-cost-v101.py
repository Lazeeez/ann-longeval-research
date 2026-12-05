"""Derive the real-stream cost grid's Epzero 1.0.1 package from the frozen 2 December package.

    python scripts/pace/package-realstream-cost-v101.py ORIGINAL.tar.gz ORYX_CHECKOUT BUILD_DIR

The original (`realstream-cost-20261202`, SHA-256 below) compiles the engine source it carries: a 0.7.0.dev0 snapshot
of 2 December 2026, before the 1.0 release. This package is identical except that `engine/` is the released v1.0.1
tree (read with `git archive`-equivalent `git show` from ORYX_CHECKOUT's tag `v1.0.1`), the protocol records the
engine, and the job writes to its own folder under its own name. Every other file is copied byte for byte after
checking it against the original's SHA256SUMS. Writes `realstream-cost-v101.tar.gz` and its receipt to BUILD_DIR.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ORIGINAL = 'realstream-cost-20261202'
ORIGINAL_SHA256 = 'c388f9eae94c2592170e385b1c16049a670077110aa7862029e8ff8dbe53faa4'
NAME = 'realstream-cost-v101'
TAG = 'v1.0.1'
SCRIPT = 'scripts/pace/realstream-cost.sbatch'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(oryx: Path, *args: str) -> bytes:
    return subprocess.run(['git', '-C', str(oryx), *args], capture_output=True, check=True).stdout


def main():
    original, oryx, build = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    if sha(original.read_bytes()) != ORIGINAL_SHA256:
        raise SystemExit(f'{original}: not the frozen cost-grid package')
    payload = {}
    with tarfile.open(original) as tar:
        for member in tar:
            if not member.isfile():
                continue
            assert member.name.startswith(ORIGINAL + '/'), member.name
            payload[member.name[len(ORIGINAL) + 1:]] = tar.extractfile(member).read()
    sums = dict(reversed(line.split('  ', 1)) for line in payload.pop('SHA256SUMS').decode().splitlines())
    for name, raw in payload.items():
        if sums.get(name) != sha(raw):
            raise SystemExit(f'{name}: differs from the original SHA256SUMS')
    old_engine = sorted(n for n in payload if n.startswith('engine/'))
    commit = git(oryx, 'rev-list', '-n', '1', TAG).decode().strip()
    new_engine = sorted(git(oryx, 'ls-tree', '-r', '--name-only', TAG, 'engine').decode().split())
    if {n.split('/')[1] for n in old_engine} != {n.split('/')[1] for n in new_engine}:
        raise SystemExit('the v1.0.1 engine tree does not have the original layout')
    for name in old_engine:
        del payload[name]
    for name in new_engine:
        payload[name] = git(oryx, 'show', f'{TAG}:{name}')
    script = payload[SCRIPT].decode()
    for old, new in ((f'PACKAGE="$ROOT/{ORIGINAL}"', f'PACKAGE="$ROOT/{NAME}"'),
                     ('#SBATCH --job-name=oryx-real-cost', '#SBATCH --job-name=oryx-real-cost-v101'),
                     ('#SBATCH --output=oryx-real-cost-%A_%a.log', '#SBATCH --output=oryx-real-cost-v101-%A_%a.log'),
                     ('build/pace-realstream-cost/jobs/', 'build/pace-realstream-cost-v101/jobs/')):
        if script.count(old) != 1:
            raise SystemExit(f'job script: expected one {old!r}')
        script = script.replace(old, new)
    payload[SCRIPT] = script.encode()
    protocol = json.loads(payload['protocol.json'])
    protocol['engine'] = {'version': '1.0.1', 'tag': TAG, 'commit': commit,
                          'replaces': '0.7.0.dev0 snapshot of 2 December 2026 in ' + ORIGINAL}
    protocol['derived_from_sha256'] = ORIGINAL_SHA256
    payload['protocol.json'] = (json.dumps(protocol, indent=2) + '\n').encode()
    if any(b'\r' in raw for n, raw in payload.items() if n.endswith(('.sh', '.sbatch'))):
        raise SystemExit('CRLF line endings in a script')
    payload['SHA256SUMS'] = ''.join(f'{sha(r)}  {n}\n' for n, r in sorted(payload.items())).encode()
    out = build / (NAME + '.tar.gz')
    with out.open('xb') as target, gzip.GzipFile(filename='', fileobj=target, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as tar:
            for name, raw in sorted(payload.items()):
                info = tarfile.TarInfo(NAME + '/' + name)
                info.size, info.mode = len(raw), 0o755 if name.endswith(('.sh', '.sbatch')) else 0o644
                tar.addfile(info, io.BytesIO(raw))
    changed = sorted(set(new_engine) | set(old_engine))
    receipt = {'archive': out.name, 'sha256': sha(out.read_bytes()), 'bytes': out.stat().st_size, 'files': len(payload),
               'derived_from': ORIGINAL, 'derived_from_sha256': ORIGINAL_SHA256, 'engine_commit': commit,
               'engine_files_replaced': len(changed)}
    (build / (NAME + '-receipt.json')).write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
