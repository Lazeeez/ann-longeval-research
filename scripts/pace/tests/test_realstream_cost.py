import json
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import realstream_cost as cost
sys.path.pop(0)


def fixture(path):
    path.mkdir()
    np.save(path / "vectors.npy", np.arange(24).reshape(8, 3).astype(np.float32))
    np.save(path / "queries.npy", np.arange(18).reshape(6, 3).astype(np.float32))
    np.save(path / "cohort.npy", [2, 1, 3, 1, 2, 1, 1, 3])
    np.save(path / "lexical-rank.npy", [7, 6, 5, 4, 3, 2, 1, 0])
    (path / "sample.json").write_text('{}')


def test_cohorts_tiebreak_and_query_split_preserved(tmp_path):
    sample = tmp_path / "sample"
    fixture(sample)
    report = cost.prepare(sample, tmp_path / "output")
    assert report["batch_ends"] == [4, 6, 8]
    with np.load(tmp_path / "output/data.npz") as saved:
        assert saved["vectors"][:, 0].tolist() == [18, 15, 9, 3, 12, 0, 21, 6]
        assert saved["queries"][:, 0].tolist() == [3*i for i in report["query_permutation"]]
    assert sorted(report["query_permutation"]) == list(range(6))


@pytest.mark.parametrize("name,data", [("cohort.npy", [1]*8), ("lexical-rank.npy", [0]*8)])
def test_invalid_arrival_identity_rejected(tmp_path, name, data):
    sample = tmp_path / "sample"
    fixture(sample)
    np.save(sample / name, data)
    with pytest.raises(ValueError, match="sample"):
        cost.prepare(sample, tmp_path / "output")
    assert not (tmp_path / "output").exists()
