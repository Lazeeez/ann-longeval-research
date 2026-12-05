import importlib.util
import json
from pathlib import Path
import sys
import shutil

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stream_churn", HERE / "stream_churn.py")
churn = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(HERE))
try:
    spec.loader.exec_module(churn)
finally:
    sys.path.pop(0)
audit_spec = importlib.util.spec_from_file_location("audit_stream_churn", HERE / "audit_stream_churn.py")
auditor = importlib.util.module_from_spec(audit_spec)
audit_spec.loader.exec_module(auditor)


def test_metric_targets_and_ties_are_independent_of_label_order():
    vectors = np.array([[3, 0], [1, 1], [0, 2]], dtype=np.float32)
    queries = np.array([[1, 1]], dtype=np.float32)
    for metric, wanted in (("l2", [1, 2, 0]), ("ip", [0, 1, 2]), ("cosine", [1, 0, 2])):
        assert churn.exact(vectors, queries, [2, 1, 0], 3, metric).tolist() == [wanted]
    with pytest.raises(ValueError, match="nonzero"):
        churn.distances(np.zeros((1, 2)), queries[0], "cosine")
    with pytest.raises(ValueError, match="invalid live"):
        churn.exact(vectors, queries, [0, 0], 1, "l2")


def test_schedule_preserves_live_sets_and_never_reinserts_deleted_ids():
    records = churn.schedule(128, fraction=.3, workload_seed=123)
    for order in churn.ORDERS:
        live, dead = set(), set()
        batches = churn.insertion_order(records, order, 17)
        for batch, record in zip(batches, records):
            assert not set(batch) & dead
            live.update(batch)
            assert set(record["delete"]) <= live
            live.difference_update(record["delete"])
            dead.update(record["delete"])
            assert live == set(record["live"])


def test_deletion_does_not_renumber_arrival_history_or_fixed_content():
    # Only late records survive. Dividing their rank by the live count would misclassify them.
    found = targets = np.array([[4, 5]])
    recall, age, content = churn.score(found, targets, [4, 5], np.arange(6)[::-1], 6, 6)
    assert recall.tolist() == [1]
    assert age[0, 0, 0, 0] == 2
    assert content[0, 2, 0, 0] == 2
    with pytest.raises(ValueError, match="inactive"):
        churn.score(np.array([[4, 1]]), targets, [4, 5], np.arange(6), 6, 6)


def test_refine_offsets_and_buffer_deletions_follow_native_physical_slots():
    rng = np.random.default_rng(31)
    vectors = rng.normal(size=(48, 8)).astype(np.float32)
    repair = churn.Arm(vectors, "l2", 17, "repair")
    repair.update(np.arange(16), np.arange(8), np.arange(8, 16), 1)
    state = repair.update(np.arange(16, 32), np.array([8]), np.arange(9, 32), 2)
    assert state["refine_first_slot"] == 16  # Not eight surviving original documents.
    assert state["native_tombstones"] == 9 and state["refined_nodes"] == 16
    buffer = churn.Arm(vectors, "l2", 17, "exact-buffer")
    first = buffer.update(np.arange(16), np.array([0, 2]), np.array([i for i in range(16) if i not in (0, 2)]), 1)
    assert first["buffer_deletes"] == 2 and first["graph_deletes"] == 0
    live = np.array([i for i in range(32) if i not in (0, 2, 1, 17)])
    second = buffer.update(np.arange(16, 32), np.array([1, 17]), live, 2)
    assert second["buffer_deletes"] == second["graph_deletes"] == 1
    assert not {0, 1, 2, 17} & (buffer.graph_live | set(buffer.buffer))
    q = vectors[17]
    assert buffer.search(q, 5, 64).tolist() == churn.exact(vectors, q[None, :], live, 5, "l2")[0].tolist()


@pytest.mark.parametrize("metric", ["l2", "ip", "cosine"])
def test_all_native_arms_with_deletion_and_search_grid(tmp_path, metric):
    data, out = tmp_path / "data.npz", tmp_path / "result"
    churn.common.prepare(data, n=128, dim=8, nq=8)
    result = churn.run(data, out, metric=metric, seeds=(17,), orders=("reverse-within-batch",), efs=(8, 32), k=5)
    assert result["rows"] == 56
    rows = json.loads((out / "results.json").read_text())
    with np.load(data) as source:
        x, q = source["vectors"].astype(np.float64), source["queries"].astype(np.float64)
    for row in rows:
        with np.load(out / row["evidence"]) as evidence:
            live = evidence["live_ids"]
            if metric == "l2":
                costs = ((q[:, None, :] - x[live][None, :, :]) ** 2).sum(axis=2)
            elif metric == "ip":
                costs = -(q @ x[live].T)
            else:
                costs = 1 - ((q / np.linalg.norm(q, axis=1)[:, None]) @
                             (x[live] / np.linalg.norm(x[live], axis=1)[:, None]).T)
            expected = np.array([live[np.lexsort((live, distance))[:5]] for distance in costs])
            np.testing.assert_array_equal(expected, evidence["exact"])
            assert evidence["arrival_rank_counts"][..., 0].sum() == 8 * 5
            assert evidence["content_rank_counts"][..., 0].sum() == 8 * 5
        if row["arm"] in ("compact", "compact-repair", "rebuild"):
            assert row["costs"]["native_tombstones"] == 0
        if row["arm"] == "compact-repair" and row["step"] > 1:
            assert row["costs"]["refined_nodes"] == row["live"]
    assert churn.common.digest(out / "results.json") == json.loads((out / "complete.json").read_text())["results_sha256"]
    assert auditor.audit(data, out)["query_records"] == 56 * 8


def test_invalid_workload_rejected_before_output_directory(tmp_path):
    data, out = tmp_path / "data.npz", tmp_path / "result"
    churn.common.prepare(data, n=128, dim=8, nq=8)
    with pytest.raises(ValueError, match="fewer than k"):
        churn.run(data, out, fraction=.99)
    assert not out.exists()


@pytest.fixture(scope="module")
def audit_evidence(tmp_path_factory):
    root = tmp_path_factory.mktemp("churn-audit")
    data, out = root / "data.npz", root / "result"
    churn.common.prepare(data, n=64, dim=4, nq=4)
    churn.run(data, out, seeds=(17,), orders=("chronological",), efs=(8,), k=5)
    return data, out


@pytest.mark.parametrize("fault,message", [("input", "input hash"), ("missing", "result cells"),
    ("targets", "exact mismatch"), ("inactive", "inactive returned"), ("cohort", "content_rank_counts"),
    ("delta", "paired delta")])
def test_independent_auditor_rejects_corrupted_results(audit_evidence, tmp_path, fault, message):
    data, original = audit_evidence
    out = tmp_path / "result"
    shutil.copytree(original, out)
    data_copy = tmp_path / "data.npz"
    shutil.copyfile(data, data_copy)
    rows = json.loads((out / "results.json").read_text())
    if fault == "input":
        with data_copy.open("ab") as stream:
            stream.write(b"tampered")
    elif fault == "missing":
        rows.pop()
    elif fault == "delta":
        rows[0]["delta_vs_base"]["mean"] = .9
    else:
        path = out / rows[0]["evidence"]
        with np.load(path) as archive:
            values = dict(archive)
        if fault == "targets":
            values["exact"][0] = values["exact"][0][::-1]
        elif fault == "inactive":
            values["labels"][0, 0] = 999
        else:
            values["content_rank_counts"][0, 0, 0, 0] += 1
        np.savez_compressed(path, **values)
        rows[0]["evidence_sha256"] = auditor.digest(path)
    # Update transport hashes: semantic corruption must be caught even with valid checksums.
    churn.common.dump(out / "results.json", rows)
    completion = json.loads((out / "complete.json").read_text())
    completion.update(rows=len(rows), results_sha256=auditor.digest(out / "results.json"))
    churn.common.dump(out / "complete.json", completion)
    with pytest.raises(ValueError, match=message):
        auditor.audit(data_copy, out)
