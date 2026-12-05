from pathlib import Path
import sys

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import cleanann_groundtruth as gt
    from cleanann_reproduction import write_matrix
finally:
    sys.path.pop(0)


def fixture(tmp_path, vectors=None, queries=None):
    rng = np.random.default_rng(29)
    if vectors is None:
        vectors = rng.normal(size=(24, 5)).astype(np.float32)
    if queries is None:
        queries = rng.normal(size=(5, vectors.shape[1])).astype(np.float32)
    write_matrix(tmp_path / "base.fbin", vectors)
    write_matrix(tmp_path / "queries.fbin", queries)
    book = {"fixture": {"max_pts": 12,
        1: {"operation": "insert", "start": 0, "end": 6},
        2: {"operation": "insert", "start": 6, "end": 12},
        3: {"operation": "search"},
        4: {"operation": "delete", "start": 0, "end": 6},
        5: {"operation": "insert", "start": 12, "end": 18},
        6: {"operation": "search"},
        7: {"operation": "delete", "start": 6, "end": 12},
        8: {"operation": "insert", "start": 18, "end": 24}}}
    (tmp_path / "runbook.yaml").write_text(yaml.safe_dump(book, sort_keys=False))
    return vectors, queries, book


def prepare(tmp_path, k=7, chunk_rows=4):
    return gt.prepare(tmp_path / "base.fbin", tmp_path / "queries.fbin",
                      tmp_path / "runbook.yaml", "fixture", tmp_path / "output", k=k, chunk_rows=chunk_rows)


def read_truth(path):
    with path.open("rb") as stream:
        shape = np.fromfile(stream, dtype="<u4", count=2)
        ids = np.fromfile(stream, dtype="<u4", count=int(shape.prod())).reshape(shape)
        ds = np.fromfile(stream, dtype="<f4").reshape(shape)
    return ids, ds


@pytest.mark.parametrize("k,chunk", [(1, 1), (7, 4), (12, 100)])
def test_all_checkpoint_labels_and_distances_match_bruteforce(tmp_path, k, chunk):
    vectors, queries, _ = fixture(tmp_path)
    receipt = prepare(tmp_path, k, chunk)
    assert receipt["checkpoints"] == 2
    assert not (tmp_path / "output/gt/step8.gt7").exists()
    for step, live in [(3, list(range(12))), (6, list(range(6, 18)))]:
        ids, ds = read_truth(tmp_path / f"output/gt/step{step}.gt{k}")
        for qi, query in enumerate(queries):
            # Independent scalar oracle: no shared top-k, block or schedule implementation.
            ranked = sorted((sum((float(x) - float(y)) ** 2 for x, y in zip(vectors[i], query)), i) for i in live)
            assert ids[qi].tolist() == [i for _, i in ranked[:k]]
            np.testing.assert_array_equal(ds[qi], np.array([d for d, _ in ranked[:k]], dtype=np.float32))
    for name, digest in receipt["files_sha256"].items():
        assert gt.sha256(tmp_path / "output" / name) == digest
    assert (tmp_path / "output/runbook.yaml").read_bytes() == (tmp_path / "runbook.yaml").read_bytes()
    with pytest.raises(FileExistsError):
        prepare(tmp_path)


def test_exact_ties_are_ordered_by_original_id_after_deletion(tmp_path):
    fixture(tmp_path, np.zeros((24, 2), dtype=np.float32), np.zeros((2, 2), dtype=np.float32))
    prepare(tmp_path)
    ids, ds = read_truth(tmp_path / "output/gt/step6.gt7")
    np.testing.assert_array_equal(ids, np.tile(np.arange(6, 13), (2, 1)))
    assert not ds.any()


def test_noncontiguous_live_blocks_match_independent_oracle(tmp_path):
    vectors, queries, book = fixture(tmp_path)
    book["fixture"][4] = {"operation": "delete", "start": 6, "end": 12}
    book["fixture"][7] = {"operation": "delete", "start": 0, "end": 6}
    (tmp_path / "runbook.yaml").write_text(yaml.safe_dump(book, sort_keys=False))
    prepare(tmp_path)
    ids, _ = read_truth(tmp_path / "output/gt/step6.gt7")
    live = list(range(6)) + list(range(12, 18))
    for qi, query in enumerate(queries):
        expected = sorted(live, key=lambda i: (sum((float(x)-float(y))**2
                          for x, y in zip(vectors[i], query)), i))[:7]
        assert ids[qi].tolist() == expected


def test_float64_ranking_survives_float32_distance_ties(tmp_path):
    vectors = np.full((24, 2), 10, dtype=np.float32)
    vectors[0], vectors[1] = [1, .0002], [1, 0]
    fixture(tmp_path, vectors, np.zeros((1, 2), dtype=np.float32))
    prepare(tmp_path, k=2)
    ids, ds = read_truth(tmp_path / "output/gt/step3.gt2")
    assert ids.tolist() == [[1, 0]]
    assert ds.tolist() == [[1, 1]]


def test_spawned_workers_match_serial_with_ties(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    rng = np.random.default_rng(103)
    vectors = rng.integers(-2, 3, size=(24, 5)).astype(np.float32)
    fixture(tmp_path, vectors, np.zeros((3, 5), dtype=np.float32))
    prepare(tmp_path)
    gt.prepare(tmp_path / "base.fbin", tmp_path / "queries.fbin", tmp_path / "runbook.yaml",
               "fixture", tmp_path / "parallel", k=7, chunk_rows=4, workers=2)
    for name in ["block-labels.npy", "block-distances.npy", "gt/step3.gt7", "gt/step6.gt7"]:
        assert (tmp_path / "output" / name).read_bytes() == (tmp_path / "parallel" / name).read_bytes()


@pytest.mark.parametrize("workers", [0, -1, True, 257, 1.5])
def test_invalid_workers_fail_before_output(tmp_path, workers):
    fixture(tmp_path)
    with pytest.raises(ValueError, match="workers"):
        gt.prepare(tmp_path / "base.fbin", tmp_path / "queries.fbin", tmp_path / "runbook.yaml",
                   "fixture", tmp_path / "invalid", k=7, workers=workers)
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize("change,match", [
    ({4: {"operation": "delete", "start": 12, "end": 18}}, "non-live"),
    ({5: {"operation": "insert", "start": 0, "end": 6}}, "reinsertion"),
    ({3: {"operation": "replace", "start": 0, "end": 6}}, "sequential"),
    ({"max_pts": 6}, "max_pts"),
    ({1: {"operation": "insert", "start": -1, "end": 6}}, "range"),
    ({1: {"operation": "insert", "start": 0, "end": 25}}, "range"),
    ({1: {"operation": "search"}}, "fewer"),
    ({9: {"operation": "search"}, 10: {"operation": "search", "extra": 1}}, "sequential"),
])
def test_invalid_live_histories_and_schema_fail_before_output(tmp_path, change, match):
    _, _, book = fixture(tmp_path)
    book["fixture"].update(change)
    (tmp_path / "runbook.yaml").write_text(yaml.safe_dump(book, sort_keys=False))
    with pytest.raises(ValueError, match=match):
        prepare(tmp_path)
    assert not (tmp_path / "output").exists()


def test_duplicate_yaml_keys_and_missing_stages_rejected(tmp_path):
    _, _, book = fixture(tmp_path)
    path = tmp_path / "runbook.yaml"
    path.write_text(path.read_text() + "  max_pts: 12\n")
    with pytest.raises(ValueError, match="duplicate"):
        prepare(tmp_path)
    del book["fixture"][4]
    path.write_text(yaml.safe_dump(book, sort_keys=False))
    with pytest.raises(ValueError, match="consecutive"):
        prepare(tmp_path)


@pytest.mark.parametrize("payload", [b"", b"1234567", np.array([24, 5], dtype="<u4").tobytes(),
                                      np.array([0, 5], dtype="<u4").tobytes()])
def test_invalid_fbin_headers_and_truncation(tmp_path, payload):
    path = tmp_path / "bad.fbin"
    path.write_bytes(payload)
    with pytest.raises(ValueError, match="fbin"):
        gt.read_fbin(path)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_nonfinite_values_never_get_completion_receipt(tmp_path, bad):
    fixture(tmp_path)
    with (tmp_path / "base.fbin").open("r+b") as stream:
        stream.seek(8)
        stream.write(np.float32(bad).tobytes())
    with pytest.raises(ValueError, match="non-finite"):
        prepare(tmp_path)
    assert not (tmp_path / "output/complete.json").exists()


def test_inspection_estimates_without_materializing_matrices(tmp_path, monkeypatch):
    # Zero-stride views test arithmetic at paper scale; fbin parsing is tested separately.
    monkeypatch.setattr(gt, "read_fbin", lambda path: np.broadcast_to(np.zeros((1, 128)),
        (10_000_000 if Path(path).stem == "base" else 10_000, 128)))
    stages = {i + 1: {"operation": "insert", "start": i * 50_000, "end": (i + 1) * 50_000} for i in range(100)}
    for i in range(100):
        stages.update({101 + 3*i: {"operation": "search"},
                       102 + 3*i: {"operation": "delete", "start": i*50_000, "end": (i+1)*50_000},
                       103 + 3*i: {"operation": "insert", "start": (100+i)*50_000, "end": (101+i)*50_000}})
    (tmp_path / "runbook.yaml").write_text(yaml.safe_dump({"fixture": {"max_pts": 5_000_000, **stages}}))
    plan = gt.inspect(tmp_path / "base.fbin", tmp_path / "queries.fbin", tmp_path / "runbook.yaml", "fixture")
    assert plan["cache_payload_bytes"] == 1_200_000_000
    assert plan["groundtruth_bytes"] == 400_000_800
    assert plan["independent_checkpoint_distance_evaluations"] == 50 * plan["distance_evaluations"]
    assert [c["step"] for c in plan["schedule"]["checkpoints"]] == list(range(101, 399, 3))


def test_distance_overflow_rejected_without_receipt(tmp_path):
    fixture(tmp_path, np.full((24, 2), 1e30, dtype=np.float32), np.zeros((1, 2), dtype=np.float32))
    with pytest.raises(ValueError, match="representable"):
        prepare(tmp_path)
    assert not (tmp_path / "output/complete.json").exists()


def test_changed_input_never_gets_completion_receipt(tmp_path, monkeypatch):
    fixture(tmp_path)
    write = gt.write_groundtruth

    def change_input(*args):
        write(*args)
        with (tmp_path / "runbook.yaml").open("a") as stream:
            stream.write("\n# changed during computation\n")

    monkeypatch.setattr(gt, "write_groundtruth", change_input)
    with pytest.raises(ValueError, match="changed during"):
        prepare(tmp_path)
    assert not (tmp_path / "output/complete.json").exists()


def test_dimension_mismatch_and_trailing_bytes_fail_before_output(tmp_path):
    fixture(tmp_path)
    (tmp_path / "queries.fbin").unlink()
    write_matrix(tmp_path / "queries.fbin", np.zeros((2, 3)))
    with pytest.raises(ValueError, match="dimensions"):
        prepare(tmp_path)
    with (tmp_path / "base.fbin").open("ab") as stream:
        stream.write(b"extra")
    with pytest.raises(ValueError, match="size"):
        prepare(tmp_path)
    assert not (tmp_path / "output").exists()
