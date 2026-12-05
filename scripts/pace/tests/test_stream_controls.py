import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location("stream_controls", Path(__file__).resolve().parents[1] / "stream_controls.py")
controls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controls)


def test_exhaustive_targets_ties_and_block_boundary():
    vectors = np.arange(1100, dtype=np.float32)[:, None]
    queries = np.array([[1024.5], [0.5]], dtype=np.float32)
    live = np.arange(len(vectors))[::-1]
    got = controls.exact(vectors, queries, live, 3)
    assert got.tolist() == [[1024, 1025, 1023], [0, 1, 2]]


def test_buffer_merge_excludes_padding_deduplicates_and_uses_exact_scores():
    vectors = np.array([[0], [2], [1], [4]], dtype=np.float32)
    got = controls.merge(vectors, np.array([1], dtype=np.float32), [-1, 1, 1, 3], np.array([0, 2]), 3)
    assert got.tolist() == [2, 0, 1]
    with pytest.raises(ValueError, match="outside"):
        controls.merge(vectors, np.array([1]), [99], np.array([0]), 1)


def test_per_query_miss_cohorts_use_arrival_position_and_exact_rank():
    targets = np.array([[5, 4, 3, 2]])
    found = np.array([[5, 4, 0, 1]])
    recall, counts = controls.score(found, targets, np.arange(6), np.arange(6)[::-1], 4)
    assert recall.tolist() == [.5]
    assert counts[0, 0, 0].tolist() == [2, 0]
    assert counts[0, 1, 0].tolist() == [1, 1]
    assert counts[0, 1, 1].tolist() == [1, 1]
    with pytest.raises(ValueError, match="duplicate"):
        controls.score(np.array([[5, 4, 0, 0]]), targets, np.arange(6), np.arange(6), 4)
    with pytest.raises(ValueError, match="inactive"):
        controls.score(np.array([[5, 4, 0, 6]]), targets, np.arange(6), np.arange(6), 4)


def test_paired_interval_preserves_pairing():
    result = controls.paired_interval([.2, .8, .4], [.1, .7, .3])
    assert result["mean"] == pytest.approx(.1)
    assert result["query_bootstrap_95_percent"] == pytest.approx([.1, .1])


def test_queries_cannot_reuse_corpus_or_each_other():
    x = np.arange(80, dtype=np.float32).reshape(40, 2)
    with pytest.raises(ValueError, match="copied"):
        controls.validate(x, x[:2], 5)
    with pytest.raises(ValueError, match="distinct"):
        controls.validate(x, np.array([[.5, .5], [.5, .5]], dtype=np.float32), 5)


def test_complete_native_pilot_has_all_arms_and_consistent_evidence(tmp_path):
    data, out = tmp_path / "data.npz", tmp_path / "result"
    controls.prepare(data, n=128, dim=8, nq=8)
    result = controls.run(data, out, seeds=(17,), orders=("appended",), k=5)
    assert result["rows"] == 24
    plan = json.loads((out / "plan.json").read_text())
    assert plan["input_sha256"] == controls.digest(data)
    rows = json.loads((out / "results.json").read_text())
    assert {r["arm"] for r in rows} == set(controls.ARMS)
    for row in rows:
        assert controls.digest(out / row["evidence"]) == row["evidence_sha256"]
        with np.load(out / row["evidence"]) as evidence:
            assert evidence["cohort_rank_counts"][..., 0].sum() == 8 * 5
            assert evidence["recall"].mean() == row["recall"]
        if row["arm"] == "exact-buffer":
            assert row["buffer_bytes"] == 32 * (8 * 4 + 8)
            if row["step"] == 1:
                assert row["recall"] == 1
        if row["arm"] == "rebuild":
            assert row["peak_native_bytes_lower_bound"] > row["native_bytes"]
    with pytest.raises(FileExistsError):
        controls.run(data, out, seeds=(17,), orders=("appended",), k=5)
