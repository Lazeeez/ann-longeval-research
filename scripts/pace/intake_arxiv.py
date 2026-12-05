"""Audit aggregate-only A1 evidence. This cannot reconstruct query-level estimates or CIs.

Usage: python scripts/pace/intake_arxiv.py RETURNED RESEARCH_SOURCE OUTPUT.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from intake_independent import checksums, digest, member, read, require

SEEDS = (11, 29, 47)
BACKENDS = ('epzero', 'faiss_hnsw')
SETS = ('new-content', 'uniform')
ARMS = {f'{order}-{backend}-{seed}' for backend in BACKENDS for seed in SEEDS
        for order in ('appended', 'reversed', 'shuffled')}
ARMS |= {f'repaired-epzero-{seed}' for seed in SEEDS}


def close(actual, expected, label):
    require(math.isfinite(actual) and math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10),
            'inconsistent ' + label)


def fit(degrees):
    y = np.asarray(degrees, dtype=float)
    require(y.shape == (10,) and np.isfinite(y).all() and (y >= 0).all() and np.var(y) > 0,
            'invalid degree deciles')
    x = np.log(1 / ((np.arange(10) + .5) / 10))
    centered_x, centered_y = x - x.mean(), y - y.mean()
    slope = np.dot(centered_x, centered_y) / np.dot(centered_x, centered_x)
    intercept = y.mean() - slope * x.mean()
    r2 = 1 - np.sum((y - intercept - slope * x) ** 2) / np.dot(centered_y, centered_y)
    return dict(slope=float(slope), intercept=float(intercept), r2=float(r2))


def audit_aggregates(analysis, reports):
    require(set(reports) == ARMS and sorted(analysis['builds']) == sorted(ARMS), 'incomplete build grid')
    require(analysis['ef'] == 200 and set(analysis['by_set']) == set(SETS), 'analysis configuration')
    require(set(analysis['recall_at_100']) == ARMS, 'recall build grid')
    require(set(analysis['exposure']) == {f'{b}-{s}' for b in BACKENDS for s in SEEDS}, 'exposure grid')
    for name, report in reports.items():
        order, backend, seed = name.rsplit('-', 2)
        required = dict(backend=backend, seed=int(seed), M=16, ef_construction=100, count=3259971, metric='ip',
                        order='appended' if order == 'repaired' else order)
        if order == 'repaired':
            required.update(arm='repaired', extra_backlinks=8, refine_ef=100, refine_threads=2,
                            months=447, epzero_version='0.6.0')
        require(all(report.get(k) == v for k, v in required.items()), 'build configuration: ' + name)
        for query_set, widths in (('new-content', report['widths']), ('uniform', report['confirm']['widths'])):
            require(set(widths) == {'100', '200', '400', '800'}, 'search width grid')
            for row in widths.values():
                require(math.isfinite(row['recall_at_100']) and 0 <= row['recall_at_100'] <= 1, 'recall range')
                require(set(row['miss_rate']) == {'1', '2', '3'} and
                        all(math.isfinite(v) and 0 <= v <= 1 for v in row['miss_rate'].values()), 'miss-rate range')
            close(analysis['recall_at_100'][name][query_set], widths['200']['recall_at_100'], 'recall mapping')
        if order == 'appended':
            for key, value in fit(report['indegree_by_insertion_decile']).items():
                close(analysis['exposure'][f'{backend}-{seed}'][key], value, 'exposure ' + key)

    expected = {name: {} for name in ('1_appended_excess_above_1pp_interval_above_0',
                '2_reversal_below_minus_1pp_interval_below_0', '3_shuffled_position_positive',
                '4_repair', '5_exposure_r2_at_least_0.9')}
    summaries = []
    for query_set in SETS:
        require(set(analysis['by_set'][query_set]) == set(BACKENDS), 'backend grid')
        for backend in BACKENDS:
            block = analysis['by_set'][query_set][backend]
            required = {'appended_excess_pp', 'reversed_excess_pp', 'reversed_minus_appended_pp',
                        'shuffled_last_minus_first_tenth_pp'}
            if backend == 'epzero':
                required |= {'repaired_excess_pp', 'repaired_minus_appended_pp', 'repaired_oldest_miss_change_pp'}
            require(set(block) == required, 'contrast grid')
            for label, item in block.items():
                require(math.isfinite(item['value']) and -200 <= item['value'] <= 200, 'contrast range')
                if 'interval_95' in item:
                    lo, hi = item['interval_95']
                    require(math.isfinite(lo) and math.isfinite(hi) and -200 <= lo <= hi <= 200, 'invalid interval')
                else:
                    require(label == 'repaired_oldest_miss_change_pp' and math.isfinite(item['upper_95'])
                            and -100 <= item['upper_95'] <= 100, 'invalid upper bound')
            app, rev = block['appended_excess_pp'], block['reversed_minus_appended_pp']
            close(rev['value'], block['reversed_excess_pp']['value'] - app['value'], 'reversal contrast')
            cell = f'{query_set}/{backend}'
            expected['1_appended_excess_above_1pp_interval_above_0'][cell] = app['value'] > 1 and app['interval_95'][0] > 0
            expected['2_reversal_below_minus_1pp_interval_below_0'][cell] = rev['value'] < -1 and rev['interval_95'][1] < 0
            expected['3_shuffled_position_positive'][cell] = block['shuffled_last_minus_first_tenth_pp']['interval_95'][0] > 0
            summary = dict(query_set=query_set, backend=backend, appended_excess_pp=app,
                           reversal_change_pp=rev)
            if backend == 'epzero':
                rep = block['repaired_excess_pp']
                close(block['repaired_minus_appended_pp']['value'], rep['value'] - app['value'], 'repair contrast')
                means = {order: float(np.mean([analysis['recall_at_100'][f'{order}-epzero-{s}'][query_set]
                                               for s in SEEDS])) for order in ('appended', 'repaired')}
                expected['4_repair'][query_set] = {'removes_at_least_half': rep['value'] <= .5 * app['value'],
                    'oldest_rise_at_most_0.75pp': block['repaired_oldest_miss_change_pp']['upper_95'] <= .75,
                    'recall_not_lower': means['repaired'] >= means['appended']}
                summary.update(repaired_excess_pp=rep, recall_mean=means,
                               recall_gain_pp=100 * (means['repaired'] - means['appended']),
                               excess_reduction_percent=100 * (1 - rep['value'] / app['value']) if app['value'] else None)
            summaries.append(summary)
    expected['5_exposure_r2_at_least_0.9'] = {k: v['r2'] >= .9 for k, v in analysis['exposure'].items()}
    require(analysis['predictions'] == expected, 'prediction flags disagree with reported numbers')
    require(set(analysis['age_curve']) == set(BACKENDS), 'age curve backends')
    for backend, years in analysis['age_curve'].items():
        require(bool(years) and all(1986 <= int(year) <= 2026 and isinstance(v['targets'], int)
                and v['targets'] > 0 and math.isfinite(v['miss_rate']) and 0 <= v['miss_rate'] <= 1
                for year, v in years.items()), 'invalid age curve')
        require(sum(v['targets'] for v in years.values()) == 500000, 'age curve target count')
        pooled_misses = sum(v['targets'] * v['miss_rate'] for v in years.values()) / 500000
        close(1 - pooled_misses, reports[f'appended-{backend}-11']['widths']['200']['recall_at_100'], 'age recall')
    return dict(summaries=summaries, prediction_flags=expected)


def audit_metadata(sample, encoding, manifest):
    required = dict(count=3259971, dimension=768, queries=5000, confirm_queries=5000,
                    queries_role='new-content', confirm_role='uniform', metric='ip', months=447,
                    cohort_sizes={str(i): 1086657 for i in (1, 2, 3)})
    require(all(sample.get(k) == v for k, v in required.items()), 'sample configuration')
    required = dict(status='completed', model='BAAI/bge-base-en-v1.5',
                    revision='a5beb1e3e68b9ab74eb54cfd186867f64f240e1a', pooling='CLS',
                    normalisation='float32 L2', instruction=None, max_length=512, truncation='right',
                    rows={'corpus': 3259971, 'queries-new': 5000, 'queries-uniform': 5000})
    require(all(encoding.get(k) == v for k, v in required.items()), 'encoding configuration')
    require(encoding['source_sha256'] == manifest['files']['research/arxiv_stream/encode.py'], 'encoder source')
    require(encoding['prepared_manifest_sha256'] == manifest['prepared_manifest_sha256'] ==
            manifest['files']['inputs/manifest.json'], 'prepared manifest identity')
    verification = encoding['verification']
    require(verification['abstracts'] == 1000 and verification['second_setting'] == 'cpu' and
            verification['batch_size'] == 1 and verification['required'] == .9999 and
            .9999 <= verification['min_cosine'] <= 1.000001, 'encoder verification')


def validate(root, source):
    root, source = Path(root), Path(source)
    hashes = checksums(root, 'EVIDENCE-SHA256SUMS', exact=False)
    required = {f'builds/{arm}/{name}' for arm in ARMS for name in ('arm.txt', 'report.json', 'build.log', 'resources.txt')}
    required |= {'a1-analysis.json', 'encode-resources.txt', 'gpu.txt', 'gpu-usage.csv', 'hardware.txt', 'manifest.json',
                 'model-identity.json', 'packages.txt', 'sample-resources.txt', 'tests-encoder.xml', 'tests-stream.xml'}
    require(set(hashes) == required, 'evidence manifest coverage')
    manifest = read(root / 'manifest.json')
    require(manifest['package'] == 'arxiv-stream-03', 'wrong package')
    matched, changed, missing = [], [], []
    for name, expected in manifest['files'].items():
        path = member(source, name)
        if not path.is_file():
            missing.append(name)
        elif digest(path) != expected:
            changed.append(name)
        else:
            matched.append(name)
    require(not any(n.startswith(('research/', 'scripts/')) for n in changed + missing
                    if n != 'scripts/pace/ARXIV_STREAM.md'), 'analysis/execution source mismatch')
    sample, encoding = read(root / 'sample.json'), read(root / 'encoding-report.json')
    audit_metadata(sample, encoding, manifest)
    require(sample['encoding_report_sha256'] == digest(root / 'encoding-report.json'), 'encoding report identity')
    # The downloader wrote progress JSON followed by the formatted identity object.
    stream = (root / 'model-identity.json').read_text(encoding='utf-8').strip()
    objects, decoder = [], json.JSONDecoder()
    while stream:
        item, end = decoder.raw_decode(stream)
        objects.append(item)
        stream = stream[end:].strip()
    require(objects[-1] == encoding['model_identity'] and
            all(x.get('stage') == 'download' for x in objects[:-1]), 'model identity stream')
    require(objects[-1]['revision'] == encoding['revision'] and objects[-1]['model'] == encoding['model'], 'model revision')
    statuses = [line.split() for line in (root / 'build-status.txt').read_text().splitlines()]
    require(len(statuses) == 21 and {tuple(row) for row in statuses} == {(a, '0') for a in ARMS}, 'build exits')
    require((root / 'exit-code.txt').read_text().strip() == '0', 'job exit')
    packages = set((root / 'packages.txt').read_text(encoding='utf-8').splitlines())
    require({'epzero==0.6.0', 'faiss-cpu==1.16.0', 'numpy==2.4.6'} <= packages, 'build package versions')
    tests, identities, skipped_identities = {}, [], set()
    for name, count, skip in (('tests-encoder.xml', 10, 1), ('tests-stream.xml', 8, 0)):
        xml = ET.parse(root / name).getroot()
        cases = list(xml.iter('testcase'))
        skipped = [c.get('name') for c in cases if list(c.iter('skipped'))]
        require(len(cases) == count and len({(c.get('classname'), c.get('name')) for c in cases}) == count
                and len(skipped) == skip and not list(xml.iter('failure')) and not list(xml.iter('error')), 'test status')
        require(not skip or skipped == ['test_encoder_end_to_end_on_the_pinned_model'], 'unexpected skipped test')
        identities.extend((c.get('classname'), c.get('name')) for c in cases)
        skipped_identities.update((c.get('classname'), c.get('name')) for c in cases if list(c.iter('skipped')))
        tests[name] = dict(passed=count - skip, skipped=skipped)
    require(len(set(identities)) == 14, 'unexpected unique remote test count')
    require({p.name for p in (root / 'builds').iterdir() if p.is_dir()} == ARMS, 'returned build directories')
    reports = {}
    for arm in sorted(ARMS):
        folder = root / 'builds' / arm
        require((folder / 'arm.txt').read_text().strip() == 'arm=' + arm, 'arm identity')
        reports[arm] = read(folder / 'report.json')
    result = audit_aggregates(read(root / 'a1-analysis.json'), reports)
    return dict(status='passed_aggregate_consistency_with_qualifications', job=7458177,
                validator_sha256=digest(__file__), evidence_files_verified=len(hashes),
                evidence_manifest_sha256=digest(root / 'EVIDENCE-SHA256SUMS'),
                package_manifest_sha256=digest(root / 'manifest.json'),
                unlisted_files_locally_hashed={n: digest(root / n) for n in
                    ('sample.json', 'encoding-report.json', 'build-status.txt', 'exit-code.txt')},
                local_source_comparison=dict(exact_matches=matched, changed=changed, missing=missing),
                tests=tests, test_totals=dict(passed_executions=17, skipped_executions=1,
                    unique_tests=14, unique_passed=13, unique_skipped=len(skipped_identities), repeated_executions=4),
                result=result, limits=[
                    'Checksums establish internal consistency, not authenticated execution provenance.',
                    'Four supplementary files lack entries in the returned checksum manifest.',
                    'Query tables, labels, vectors and exact targets were not returned: estimates and bootstrap CIs are not independently recomputed.',
                    'Query bootstrap holds three build seeds fixed; it does not estimate unseen-seed variability.',
                    'Age curve is pooled new-content seed 11, a deviation from the planned within-query relative curve.',
                    'Exposure R2 is an in-sample descriptive decile fit, not causal or out-of-sample validation.',
                    'Encoder unit integration test skipped; production report separately records 1000-abstract CPU verification.',
                    'Concurrent builds do not support cross-arm timing comparisons.',
                    'Ground truth rescored float32 top-200 candidates in float64, not exhaustive float64 ranking.'
                ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('returned', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = validate(args.returned, args.source)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'evidence_files_verified': result['evidence_files_verified'],
                      'tests': result['tests'], 'summaries': result['result']['summaries']}, indent=2))


if __name__ == '__main__':
    main()
