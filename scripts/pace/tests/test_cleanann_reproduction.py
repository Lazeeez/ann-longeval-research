import importlib.util
import copy
import json
from pathlib import Path
import io
import tarfile

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "cleanann_reproduction.py"
if not SOURCE.exists():
    SOURCE = HERE.parent / "cleanann_reproduction.py"
spec = importlib.util.spec_from_file_location("cleanann_readiness", SOURCE)
readiness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readiness)


def test_equal_depth_windows_require_intersection():
    assert readiness.effective_depths(3, 5, 9, 64) == []
    assert readiness.effective_depths(19, 22, 20, 30) == [20, 21]
    assert readiness.effective_depths(17, 20, 17, 20) == [17, 18, 19]


@pytest.mark.parametrize("bounds", [(5, 3, 0, 2), (-1, 3, 1, 2), (1.5, 3, 1, 2)])
def test_invalid_depth_windows(bounds):
    with pytest.raises(ValueError):
        readiness.effective_depths(*bounds)


@pytest.mark.parametrize("n,expected", [(1024, (9, 12)), (300000, (17, 20)), (10000000, (22, 25))])
def test_recorded_floor_convention(n, expected):
    assert readiness.paper_window(n) == expected


def test_exact_groundtruth_preserves_external_ids_and_breaks_ties():
    base = np.array([[0, 0], [1, 0], [-1, 0], [10, 10]], dtype=np.float32)
    labels, distances = readiness.exact_neighbors(base, np.array([[0, 0]]), [3, 2, 1], 2)
    assert labels.tolist() == [[1, 2]]
    assert distances.tolist() == [[1, 1]]


@pytest.mark.parametrize("ids,k", [([0, 0], 1), ([-1, 0], 1), ([0, 4], 1), ([0], 2), ([0], 0)])
def test_invalid_live_ids(ids, k):
    with pytest.raises(ValueError):
        readiness.exact_neighbors(np.eye(4), np.eye(4)[:1], ids, k)


def read_matrix(path):
    raw = path.read_bytes()
    n, dim = np.frombuffer(raw[:8], dtype="<u4")
    return np.frombuffer(raw[8:], dtype="<f4").reshape(n, dim)


def test_stream_groundtruth_matches_independent_brute_force(tmp_path):
    output = tmp_path / "stream"
    report = readiness.prepare(output, n=128, dim=4, nq=5)
    base, queries = read_matrix(output / "base.fbin"), read_matrix(output / "queries.fbin")
    live_sets = {2: range(64), 4: range(96), 6: range(32, 96), 8: range(32, 128)}
    for step, active in live_sets.items():
        raw = (output / "gt" / f"step{step}.gt10").read_bytes()
        assert len(raw) == 8 + 5 * 10 * 8
        assert np.frombuffer(raw[:8], dtype="<u4").tolist() == [5, 10]
        labels = np.frombuffer(raw[8:208], dtype="<u4").reshape(5, 10)
        distances = np.frombuffer(raw[208:], dtype="<f4").reshape(5, 10)
        for q, query in enumerate(queries):
            expected = sorted((sum((float(a) - float(b)) ** 2 for a, b in zip(base[i], query)), i)
                              for i in active)[:10]
            assert labels[q].tolist() == [i for _, i in expected]
            np.testing.assert_allclose(distances[q], [d for d, _ in expected], rtol=1e-6)
    assert report["live_counts"] == {"2": 64, "4": 96, "6": 64, "8": 96}
    assert "no paper reproduction" in report["kind"]


def test_arm_configuration_does_not_use_unused_probability_to_disable_bridges(tmp_path):
    report = readiness.prepare(tmp_path / "stream", n=128, nq=2)
    arms = report["arms"]
    assert not arms["bridges-off"]["insert_cousin_edges"]
    assert arms["insert-bridges"]["insert_cousin_edges"]
    assert not arms["insert-bridges"]["search_cousin_edges"]
    assert arms["service-bridges"]["search_cousin_edges_probability"] == .05
    assert all(arm["enable_repairs"] for arm in arms.values())
    for path in (tmp_path / "stream").glob("*.json"):
        if path.name == "readiness.json":
            continue
        config = json.loads(path.read_text())
        build = config["jobs"][0]["content"]["build"]
        assert build["l_build"] == 128 and build["max_degree"] == 64
        assert build["num_threads"] == 1


def test_prepare_refuses_overwrite(tmp_path):
    readiness.prepare(tmp_path / "stream", n=128, nq=2)
    with pytest.raises(FileExistsError):
        readiness.prepare(tmp_path / "stream", n=128, nq=2)


def test_checksum_and_path_validation(tmp_path):
    payload = tmp_path / "data"
    payload.write_bytes(b"known input")
    manifest = {"commit": readiness.COMMIT, "package": readiness.PACKAGE,
                "files": {"data": readiness.sha256(payload)}}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    assert readiness.verify_package(tmp_path) == manifest
    payload.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        readiness.verify_package(tmp_path)
    manifest["files"] = {"../escape": "0" * 64}
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        readiness.verify_package(tmp_path)


def test_wrong_source_revision_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(readiness.subprocess, "check_output", lambda *a, **kw: "wrong-commit\n")
    with pytest.raises(ValueError, match="expected"):
        readiness.package(tmp_path, tmp_path / "package")


def test_package_is_repeatable_and_excludes_unavailable_data(tmp_path, monkeypatch):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        for name, raw in {"src/lib.rs": b"// pinned source\n", "test_data/vector.bin": b"fixture",
                          "spacev-results/old.json": b"{}",
                          "other.bin": b"version https://git-lfs.github.com/spec/v1\n"}.items():
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            tar.addfile(member, io.BytesIO(raw))

    def git(command, **kwargs):
        if "rev-parse" in command:
            return readiness.COMMIT + "\n"
        assert "core.autocrlf=false" in command and "core.eol=lf" in command
        assert kwargs["env"]["GIT_LFS_SKIP_SMUDGE"] == "1"
        return archive.getvalue()

    monkeypatch.setattr(readiness.subprocess, "check_output", git)
    first = readiness.package(tmp_path, tmp_path / "first")
    second = readiness.package(tmp_path, tmp_path / "second")
    assert first["sha256"] == second["sha256"]
    with tarfile.open(tmp_path / "first" / first["archive"]) as tar:
        names = tar.getnames()
        assert readiness.PACKAGE + "/upstream/src/lib.rs" in names
        assert not any("vector.bin" in name or "other.bin" in name or "old.json" in name for name in names)
        for member in tar:
            if member.isfile():
                path = tmp_path / "unpacked" / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(member).read())
    manifest = readiness.verify_package(tmp_path / "unpacked" / readiness.PACKAGE)
    assert "cleanann-test-provider.patch" in manifest["files"]


@pytest.fixture
def native_outputs(tmp_path):
    inputs, results = tmp_path / "inputs", tmp_path / "results"
    report = readiness.prepare(inputs, n=128, nq=2)
    results.mkdir()
    for arm in report["arms"]:
        config = json.loads((inputs / f"{arm}.json").read_text())
        search = {"Search": [{"search_l": 128, "search_n": 10, "num_tasks": 1,
                              "recall": {"average": .95, "minimum": 9, "maximum": 10,
                                         "num_queries": 2, "recall_k": 10, "recall_n": 10}}]}
        stages = [{"Insert": {"vectors_inserted": 64}}, search,
                  {"Insert": {"vectors_inserted": 32}}, search,
                  {"Delete": {"vectors": 32}}, search,
                  {"Insert": {"vectors_inserted": 32}}, search]
        output = [{"input": config["jobs"][0], "results": copy.deepcopy(stages)}]
        (results / f"{arm}.json").write_text(json.dumps(output))
    return inputs, results


def test_valid_native_output(native_outputs):
    summary = readiness.summarize(*native_outputs)
    assert len(summary["arms"]) == 4
    assert summary["arms"]["bridges-off"]["recall_at_10_by_step"] == dict.fromkeys(["2", "4", "6", "8"], .95)


@pytest.mark.parametrize("fault", ["missing-arm", "missing-stage", "extra-job", "wrong-count",
                                     "nan-recall", "bad-recall", "wrong-settings", "wrong-delete",
                                     "wrong-extrema", "wrong-order"])
def test_incomplete_or_incorrect_native_output_fails(native_outputs, fault):
    inputs, results = native_outputs
    path = results / "bridges-off.json"
    raw = json.loads(path.read_text())
    job = raw[0]
    if fault == "missing-arm":
        path.unlink()
    elif fault == "missing-stage":
        job["results"].pop()
    elif fault == "extra-job":
        raw.append(copy.deepcopy(job))
    elif fault == "wrong-count":
        job["results"][1]["Search"][0]["recall"]["num_queries"] = 1
    elif fault == "nan-recall":
        job["results"][1]["Search"][0]["recall"]["average"] = float("nan")
    elif fault == "bad-recall":
        job["results"][1]["Search"][0]["recall"]["average"] = 1.1
    elif fault == "wrong-settings":
        job["input"]["content"]["build"]["streaming"]["insert_cousin_edges"] = True
    elif fault == "wrong-delete":
        job["results"][4]["Delete"]["vectors"] = 0
    elif fault == "wrong-extrema":
        job["results"][1]["Search"][0]["recall"]["minimum"] = 10
    elif fault == "wrong-order":
        job["results"][0], job["results"][4] = job["results"][4], job["results"][0]
    if fault != "missing-arm":
        path.write_text(json.dumps(raw))
    with pytest.raises((ValueError, FileNotFoundError)):
        readiness.summarize(inputs, results)
