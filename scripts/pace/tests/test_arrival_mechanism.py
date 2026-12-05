from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
try:
    import arrival_mechanism as mechanism
finally:
    sys.path.pop(0)


def test_exposure_expectation_matches_explicit_later_choice_sum():
    choices = np.array([0, 1, 2, 1, 3])
    expected = [sum(choices[j] / j for j in range(i + 1, len(choices))) for i in range(len(choices))]
    np.testing.assert_allclose(mechanism.exposure_expectation(choices), expected)
    assert np.isclose(sum(expected), choices.sum())


def test_conditional_gap_requires_both_ages_and_controls_rank_and_density():
    found = np.array([[0, 1], [4, 5]])
    targets = np.array([[0, 5], [1, 4]])
    result = mechanism.conditional_gap(found, targets, np.arange(6), np.zeros(6, dtype=int))
    assert result["eligible_queries"] == 2 and result["mean_newest_minus_oldest_miss"] == 0
    result = mechanism.conditional_gap(found[:1], targets[:1], np.arange(6), np.array([0, 0, 1, 1, 2, 2]))
    assert result["eligible_queries"] == 0 and result["mean_newest_minus_oldest_miss"] is None


def test_saved_graph_accounting_and_shared_live_set(tmp_path):
    rng = np.random.default_rng(91)
    data = tmp_path / "data.npz"
    np.savez(data, vectors=rng.normal(size=(128, 8)).astype(np.float32), queries=rng.normal(size=(8, 8)).astype(np.float32))
    out = tmp_path / "result"
    mechanism.run(data, out, seeds=[17], degrees=[4], ef=8, k=4)
    deleted = None
    for path in out.glob("*-deleted.npz"):
        with np.load(path) as evidence:
            if deleted is None:
                deleted = evidence["live"].copy()
            np.testing.assert_array_equal(evidence["live"], deleted)
            np.testing.assert_array_equal(evidence["indegree"], evidence["earlier"] + evidence["later"])
            assert evidence["indegree"].sum() == len(evidence["edges"])
            assert evidence["choices"].sum() == evidence["chosen"].sum()
            assert np.isin(evidence["labels"], evidence["live"]).all()
