"""Synthetic audit inputs: these are not scientific experiment results."""
import copy
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import intake_arxiv as audit


@pytest.fixture
def payload():
    degrees = (10 + 4 * np.log(1 / ((np.arange(10) + .5) / 10))).tolist()
    reports, recalls = {}, {}
    for name in audit.ARMS:
        order, backend, seed = name.rsplit('-', 2)
        recall = .98 if order == 'repaired' else .97
        widths = {str(ef): {'recall_at_100': recall, 'miss_rate': dict.fromkeys(('1', '2', '3'), 1 - recall)}
                  for ef in (100, 200, 400, 800)}
        report = dict(backend=backend, seed=int(seed), M=16, ef_construction=100, count=3259971, metric='ip',
                      order='appended' if order == 'repaired' else order, widths=widths,
                      confirm={'widths': copy.deepcopy(widths)}, indegree_by_insertion_decile=degrees)
        if order == 'repaired':
            report.update(arm='repaired', extra_backlinks=8, refine_ef=100, refine_threads=2,
                          months=447, epzero_version='0.6.0')
        reports[name] = report
        recalls[name] = dict.fromkeys(audit.SETS, recall)
    def estimate(value):
        return {'value': value, 'interval_95': [value - .1, value + .1]}
    block = {'appended_excess_pp': estimate(2), 'reversed_excess_pp': estimate(-1),
             'reversed_minus_appended_pp': estimate(-3), 'shuffled_last_minus_first_tenth_pp': estimate(1)}
    by_set = {s: {b: copy.deepcopy(block) for b in audit.BACKENDS} for s in audit.SETS}
    for value in by_set.values():
        value['epzero'].update(repaired_excess_pp=estimate(.5), repaired_minus_appended_pp=estimate(-1.5),
                              repaired_oldest_miss_change_pp={'value': .05, 'upper_95': .1})
    exposure = {f'{b}-{s}': {'slope': 4., 'intercept': 10., 'r2': 1.}
                for b in audit.BACKENDS for s in audit.SEEDS}
    flags = {name: {f'{s}/{b}': True for s in audit.SETS for b in audit.BACKENDS} for name in
             ('1_appended_excess_above_1pp_interval_above_0', '2_reversal_below_minus_1pp_interval_below_0',
              '3_shuffled_position_positive')}
    flags['4_repair'] = {s: {'removes_at_least_half': True, 'oldest_rise_at_most_0.75pp': True,
                            'recall_not_lower': True} for s in audit.SETS}
    flags['5_exposure_r2_at_least_0.9'] = dict.fromkeys(exposure, True)
    return dict(ef=200, builds=sorted(audit.ARMS), by_set=by_set, exposure=exposure,
                recall_at_100=recalls, predictions=flags,
                age_curve={b: {'2020': {'targets': 500000, 'miss_rate': .03}} for b in audit.BACKENDS}), reports


def test_consistent_aggregates(payload):
    result = audit.audit_aggregates(*payload)
    assert len(result['summaries']) == 4
    assert result['summaries'][0]['excess_reduction_percent'] == 75


@pytest.mark.parametrize('mutation', ['missing_arm', 'duplicate_arm', 'config', 'width', 'recall', 'contrast',
                                     'interval', 'nonfinite', 'exposure', 'prediction', 'age_count', 'age_recall'])
def test_detects_corrupt_aggregate(payload, mutation):
    analysis, reports = payload
    block = analysis['by_set']['new-content']['epzero']
    if mutation == 'missing_arm':
        del reports['appended-epzero-11']
    elif mutation == 'duplicate_arm':
        analysis['builds'].append(analysis['builds'][0])
    elif mutation == 'config':
        reports['appended-epzero-11']['M'] = 32
    elif mutation == 'width':
        del reports['appended-epzero-11']['widths']['800']
    elif mutation == 'recall':
        analysis['recall_at_100']['appended-epzero-11']['uniform'] = .9
    elif mutation == 'contrast':
        block['reversed_minus_appended_pp']['value'] = -2.5
    elif mutation == 'interval':
        block['appended_excess_pp']['interval_95'] = [3, 1]
    elif mutation == 'nonfinite':
        block['appended_excess_pp']['value'] = float('nan')
    elif mutation == 'exposure':
        analysis['exposure']['epzero-11']['r2'] = .8
    elif mutation == 'prediction':
        analysis['predictions']['4_repair']['uniform']['removes_at_least_half'] = False
    elif mutation == 'age_count':
        analysis['age_curve']['epzero']['2020']['targets'] = 499999
    elif mutation == 'age_recall':
        analysis['age_curve']['epzero']['2020']['miss_rate'] = .1
    with pytest.raises(ValueError):
        audit.audit_aggregates(analysis, reports)


def test_positive_effect_does_not_imply_one_point_prediction(payload):
    analysis, reports = payload
    block = analysis['by_set']['uniform']['faiss_hnsw']
    block['appended_excess_pp'] = {'value': .9, 'interval_95': [.8, 1.1]}
    block['reversed_minus_appended_pp'] = {'value': -1.9, 'interval_95': [-2.1, -1.7]}
    analysis['predictions']['1_appended_excess_above_1pp_interval_above_0']['uniform/faiss_hnsw'] = False
    assert not audit.audit_aggregates(analysis, reports)['prediction_flags'][
        '1_appended_excess_above_1pp_interval_above_0']['uniform/faiss_hnsw']
