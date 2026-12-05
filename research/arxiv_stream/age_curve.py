"""Screen A1, measure 3 as specified: in `appended`, the within-query miss rate by arrival year, relative to the
overall rate (docs/screen-a1-arxiv-stream.md; the replication's operational definition is fixed in
docs/screen-a1-replication.md before any replication run).

    python -m research.arxiv_stream.age_curve SAMPLE JOBS OUT.json

For each implementation and query set, the appended builds' seeds are summed within query (their exact targets are
identical). For query q and arrival year y, with n_qy targets of year y, m_qy of them missed, and the query's overall
miss rate r_q = m_q / n_q:

    excess_y = sum_q (m_qy - n_qy * r_q) / sum_q n_qy          (points, primary)
    ratio_y  = sum_q m_qy / sum_q (n_qy * r_q)                 (observed / expected, secondary)

Each query is its own stratum, so a year is compared only with its own query's other targets: query difficulty cancels.
Intervals resample queries with the analysis's draws (5,000, seed 20261128). Years with fewer than 100 targets (one
seed's count) are marked sparse. This replaces the earlier pooled, seed-11-only curve, which is kept unchanged in
`analyze` for comparison.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from research.arxiv_stream.analyze import DRAWS, EF, RNG, SETS, collect

SPARSE = 100


def counts(exact, month, labels_per_seed):
    """(years, n[q, y], m[q, y]): targets and misses per query and arrival year, seeds summed."""
    year = month[exact] // 100                                   # [q, 100] arrival year of each target
    years = np.unique(year)
    index = np.searchsorted(years, year)
    n = np.zeros((len(exact), len(years)), dtype=np.int64)
    m = np.zeros_like(n)
    for labels in labels_per_seed:
        missed = np.array([~np.isin(exact[q], labels[q]) for q in range(len(exact))])
        for q in range(len(exact)):
            np.add.at(n[q], index[q], 1)
            np.add.at(m[q], index[q], missed[q].astype(np.int64))
    return years, n, m


def curve(n, m):
    """excess (points) and observed/expected ratio per year, from per-query counts."""
    rate = m.sum(1) / np.maximum(n.sum(1), 1)                    # r_q
    expected = n * rate[:, None]
    denom = n.sum(0)
    excess = 100 * (m - expected).sum(0) / np.maximum(denom, 1)
    ratio = m.sum(0) / np.maximum(expected.sum(0), 1e-12)
    return excess, ratio


def age_curve(sample, jobs):
    sample = Path(sample)
    builds = collect(jobs)
    backends = sorted({b for o, b, _ in builds if o == 'appended'})
    month = np.load(sample / 'month.npy')
    out = {'kind': 'screen A1 measure 3 as specified (within-query, relative to the overall rate)', 'ef': EF,
           'draws': DRAWS, 'sparse_below_targets_per_seed': SPARSE, 'by_set': {}}
    for set_name, prefix in SETS.items():
        exact = np.load(sample / f'{prefix}exact-top100.npy')
        draws = np.random.default_rng(RNG).integers(0, len(exact), (DRAWS, len(exact)))
        block = {}
        for b in backends:
            seeds = sorted(s for o, bb, s in builds if (o, bb) == ('appended', b))
            labels = [np.load(builds[('appended', b, s)] / f'{prefix}labels-ef{EF}.npy') for s in seeds]
            years, n, m = counts(exact, month, labels)
            excess, ratio = curve(n, m)
            boot = np.array([curve(n[r], m[r])[0] for r in draws])
            lo, hi = np.quantile(boot, [.025, .975], axis=0)
            per_seed_targets = n.sum(0) // max(len(seeds), 1)
            block[b] = {'seeds': seeds, 'years': {
                str(int(y)): {'targets_per_seed': int(per_seed_targets[i]), 'excess_pp': float(excess[i]),
                              'interval_95': [float(lo[i]), float(hi[i])], 'observed_over_expected': float(ratio[i]),
                              'sparse': bool(per_seed_targets[i] < SPARSE)}
                for i, y in enumerate(years)}}
        out['by_set'][set_name] = block
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('sample', type=Path)
    parser.add_argument('jobs', type=Path)
    parser.add_argument('output', type=Path)
    a = parser.parse_args()
    a.output.write_text(json.dumps(age_curve(a.sample, a.jobs), indent=2) + '\n')
    print(a.output)


if __name__ == '__main__':
    main()
