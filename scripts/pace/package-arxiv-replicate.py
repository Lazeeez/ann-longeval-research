"""Package screen A1's replication (docs/screen-a1-replication.md).

Usage, from the repository root:
    python scripts/pace/package-arxiv-replicate.py ORIGINAL_PACKAGE BUILD_DIR

ORIGINAL_PACKAGE is job 7458177's `arxiv-stream-03.tar.gz`. Its SHA-256 must be the recorded one; its inputs (the
CC0 arXiv metadata, queries and manifest) are copied byte for byte after checking each against that package's own
manifest, so the replication encodes exactly the same abstracts. The code is this checkout's: the frozen A1 modules
unchanged, plus `retain` and `age_curve` and their tests; the job builds with Epzero 1.0.1. Writes
`arxiv-replicate-02.tar.gz` and its receipt to BUILD_DIR.
"""
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
NAME = 'arxiv-replicate-02'
ORIGINAL = 'arxiv-stream-03'
ORIGINAL_SHA256 = '797b7bd912d227435cb004da99e01afb47f1e7cfde585178ab7125529fc865cb'
CODE = ('research/__init__.py', 'research/longeval/encoder-requirements.txt',
        'research/longeval/tests/test_bge_encoder.py', 'research/arxiv_stream/__init__.py',
        'research/arxiv_stream/prepare.py', 'research/arxiv_stream/encode.py', 'research/arxiv_stream/stream.py',
        'research/arxiv_stream/analyze.py', 'research/arxiv_stream/retain.py', 'research/arxiv_stream/age_curve.py',
        'research/arxiv_stream/tests/test_prepare.py', 'research/arxiv_stream/tests/test_stream.py',
        'research/arxiv_stream/tests/test_retain_age.py',
        'docs/screen-a1-arxiv-stream.md', 'docs/screen-a1-replication.md', 'scripts/pace/longeval-node-env.sh',
        'scripts/pace/arxiv-replicate.sbatch', 'scripts/pace/ARXIV_REPLICATE.md', 'scripts/pace/package-arxiv-replicate.py')
INPUTS = ('manifest.json', 'corpus.jsonl.gz', 'queries-new.jsonl.gz', 'queries-uniform.jsonl.gz')
# Modules whose bytes must equal the original package's: the replication changes what is kept, not what is measured.
FROZEN = ('research/arxiv_stream/encode.py', 'research/arxiv_stream/stream.py', 'research/arxiv_stream/analyze.py',
          'research/arxiv_stream/prepare.py', 'docs/screen-a1-arxiv-stream.md')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    original, build = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if file_sha(original) != ORIGINAL_SHA256:
        raise ValueError(f'{original}: not the package job 7458177 ran (SHA-256 differs)')
    with tarfile.open(original) as tar:
        old_manifest = json.loads(tar.extractfile(f'{ORIGINAL}/manifest.json').read())
        inputs = {}
        for name in INPUTS:
            raw = tar.extractfile(f'{ORIGINAL}/inputs/{name}').read()
            if sha(raw) != old_manifest['files'][f'inputs/{name}']:
                raise ValueError(f'inputs/{name}: differs from the original manifest')
            inputs[name] = raw
        old_files = old_manifest['files']
    payload = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in sorted((ROOT / 'research/longeval').glob('*.py'))}
    payload.update({name: (ROOT / name).read_bytes() for name in CODE})
    for name in FROZEN:
        # The A1 screen document gained a dated result-intake note after the run; everything else must be identical.
        if name != 'docs/screen-a1-arxiv-stream.md' and sha(payload[name]) != old_files[name]:
            raise ValueError(f'{name}: differs from the code job 7458177 ran')
    changed = sorted(n for n in payload if n.startswith('research/longeval/') and n in old_files and sha(payload[n]) != old_files[n])
    payload.update({'inputs/' + name: raw for name, raw in inputs.items()})
    for name, raw in payload.items():
        if name.endswith(('.sh', '.sbatch')) and b'\r' in raw:
            raise ValueError(f'CRLF line endings in {name}')
    if f'PACKAGE="$ROOT/{NAME}"' not in payload['scripts/pace/arxiv-replicate.sbatch'].decode():
        raise ValueError('job script does not reference this package')
    package_manifest = {'package': NAME, 'purpose': 'screen A1 on Epzero 1.0.1: job 7458177 rerun on the released library, retaining query-level data',
                        'original_package_sha256': ORIGINAL_SHA256, 'longeval_modules_changed_since_original': changed,
                        'prepared_manifest_sha256': sha(payload['inputs/manifest.json']),
                        'files': {n: sha(r) for n, r in sorted(payload.items())}}
    payload['manifest.json'] = (json.dumps(package_manifest, indent=2, sort_keys=True) + '\n').encode()
    payload['SHA256SUMS'] = ''.join(f'{sha(r)}  {n}\n' for n, r in sorted(payload.items())).encode()
    output = build / (NAME + '.tar.gz')
    with output.open('xb') as target, gzip.GzipFile(filename='', fileobj=target, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as tar:
            for name, raw in sorted(payload.items()):
                entry = tarfile.TarInfo(NAME + '/' + name)
                entry.size, entry.mode = len(raw), 0o755 if name.endswith(('.sh', '.sbatch')) else 0o644
                tar.addfile(entry, io.BytesIO(raw))
    with tarfile.open(output) as tar:
        if {m.name for m in tar} != {NAME + '/' + n for n in payload}:
            raise ValueError('package member inventory differs')
    receipt = {'archive': output.name, 'sha256': file_sha(output), 'bytes': output.stat().st_size,
               'files': len(payload), 'original_package_sha256': ORIGINAL_SHA256,
               'longeval_modules_changed_since_original': changed}
    (build / (NAME + '-receipt.json')).write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
