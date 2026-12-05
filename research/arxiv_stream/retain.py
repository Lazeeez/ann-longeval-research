"""Screen A1 replication: keep what job 7458177 discarded, small enough for scratch.

    python -m research.arxiv_stream.retain SAMPLE JOBS RETAINED

Copies, into RETAINED, a mirror of the node's layout that `analyze` and `age_curve` read unchanged:

    RETAINED/sample/   exact-top100.npy, confirm-exact-top100.npy, cohort.npy, month.npy, sample.json, the query
                       vectors (queries.npy, confirm-queries.npy: 5,000 x 768 floats each, which analyze counts),
                       and query-ids.json / confirm-query-ids.json when present
    RETAINED/jobs/ARM/arm.txt and build/report.json (recall, exposure: analyze reads them)
    RETAINED/jobs/ARM/build/   every per-query table (per-query-ef*.npy, per-query-position-ef*.npy, both query
                               sets) as int16, and the returned top-100 at the primary width (labels-ef200.npy,
                               confirm-labels-ef200.npy) as int32

No document vectors are kept. Counts per (query, group, rank band) are at most 100, so int16 holds them and the sums of three
seeds exactly; `check` proves the analysis is unchanged by the narrower type. Writes RETAINED/retained.json listing
every file with its size and SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np

PRIMARY_EF = 200
SAMPLE_FILES = ('exact-top100.npy', 'confirm-exact-top100.npy', 'cohort.npy', 'month.npy', 'sample.json',
                'queries.npy', 'confirm-queries.npy', 'query-ids.json', 'confirm-query-ids.json')
TABLE_PATTERNS = ('per-query-ef*.npy', 'per-query-position-ef*.npy', 'confirm-per-query-ef*.npy',
                  'confirm-per-query-position-ef*.npy')
LABEL_FILES = (f'labels-ef{PRIMARY_EF}.npy', f'confirm-labels-ef{PRIMARY_EF}.npy')


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def _narrow_table(src: Path, dst: Path) -> None:
    table = np.load(src)
    if table.size and (table.min() < 0 or table.max() > 255):
        raise ValueError(f'{src}: counts outside 0..255 (min {table.min()}, max {table.max()})')
    np.save(dst, table.astype(np.int16))


def retain(sample: Path, jobs: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f'{out} exists: retention never overwrites')
    (out / 'sample').mkdir(parents=True)
    for name in SAMPLE_FILES:
        if (sample / name).is_file():
            shutil.copy2(sample / name, out / 'sample' / name)
    for required in ('exact-top100.npy', 'confirm-exact-top100.npy', 'cohort.npy', 'month.npy', 'queries.npy'):
        if not (out / 'sample' / required).is_file():
            raise FileNotFoundError(f'sample lacks {required}')
    builds = 0
    for job in sorted(p for p in jobs.iterdir() if (p / 'arm.txt').is_file()):
        dst = out / 'jobs' / job.name
        (dst / 'build').mkdir(parents=True)
        shutil.copy2(job / 'arm.txt', dst / 'arm.txt')
        if not (job / 'build' / 'report.json').is_file():
            raise FileNotFoundError(f'{job}: no build/report.json')
        shutil.copy2(job / 'build' / 'report.json', dst / 'build' / 'report.json')
        tables = sorted({t for pattern in TABLE_PATTERNS for t in (job / 'build').glob(pattern)})
        if not tables:
            raise FileNotFoundError(f'{job}: no per-query tables')
        for table in tables:
            _narrow_table(table, dst / 'build' / table.name)
        for name in LABEL_FILES:
            src = job / 'build' / name
            if not src.is_file():
                raise FileNotFoundError(f'{job}: no {name}')
            np.save(dst / 'build' / name, np.load(src).astype(np.int32))
        builds += 1
    files = sorted(p for p in out.rglob('*') if p.is_file())
    listing = {str(p.relative_to(out)).replace('\\', '/'): {'bytes': p.stat().st_size, 'sha256': _sha256(p)} for p in files}
    summary = {'builds': builds, 'files': len(listing), 'bytes': sum(v['bytes'] for v in listing.values()),
               'primary_ef': PRIMARY_EF, 'listing': listing}
    (out / 'retained.json').write_text(json.dumps(summary, indent=1) + '\n')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('sample', type=Path)
    parser.add_argument('jobs', type=Path)
    parser.add_argument('retained', type=Path)
    a = parser.parse_args()
    s = retain(a.sample, a.jobs, a.retained)
    print(json.dumps({k: s[k] for k in ('builds', 'files', 'bytes')}))


if __name__ == '__main__':
    main()
