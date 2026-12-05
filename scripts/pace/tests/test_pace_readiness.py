import importlib.util
from pathlib import Path
import stat
import struct
import subprocess
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location("pace_readiness", Path(__file__).resolve().parents[1] / "pace_readiness.py")
ready = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ready)


@pytest.mark.parametrize("name,rows,dims,description", [
    ("base1b.fbin.crop_nb_10000000", 10_000_000, 100, "base shape compatible"),
    ("testQuery10K.fbin", 10_000, 100, "query shape compatible"),
    ("msturing-10M-clustered.fbin", 10_000_000, 100, "clustered workload"),
    ("base1b.fbin", 1_000_000_000, 100, "full base"),
    ("base.fbin", 10_000_000, 128, "shape differs"),
])
def test_header_classification_without_large_files(tmp_path, monkeypatch, name, rows, dims, description):
    path = tmp_path / name
    path.write_bytes(struct.pack("<II", rows, dims))
    original = Path.stat

    def sparse_stat(self, *args, **kwargs):
        if self == path:
            return SimpleNamespace(st_mode=stat.S_IFREG, st_size=8+rows*dims*4)
        return original(self, *args, **kwargs)

    # Simulate sparse-file metadata; the inspector is allowed to read only its header.
    monkeypatch.setattr(Path, "stat", sparse_stat)
    result = ready.header(path)
    assert result["classification"].startswith(description)
    assert result["identity_verified"] is False
    assert result["dimensions"] == dims


@pytest.mark.parametrize("data", [b"", b"1234567", struct.pack("<II", 0, 100)])
def test_malformed_header_is_reported(tmp_path, data):
    path = tmp_path / "base.fbin"
    path.write_bytes(data)
    assert "error" in ready.header(path)


def test_wrong_size_is_never_classified_as_compatible(tmp_path):
    path = tmp_path / "base.fbin"
    path.write_bytes(struct.pack("<II", 10_000_000, 100))
    assert ready.header(path)["classification"] == "not a complete float32 fbin"
    assert "error" in ready.header(tmp_path)


def test_collect_is_read_only_and_does_not_assume_job_success(tmp_path):
    job = tmp_path / "build/pace-independent/jobs/7473644"
    job.mkdir(parents=True)
    (job / "status.txt").write_text("exit_code=1 phase=budget\n")
    (job / "tests.xml").write_text("not validated by this metadata inspector")
    before = {str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    report = ready.collect(tmp_path)
    assert "phase=budget" in report["independent_job"]["status"]["text"]
    assert report["independent_job"]["files_present"]["tests.xml"]
    assert not report["independent_job"]["files_present"]["budget-audit.json"]
    assert "scheduler" not in report
    after = {str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after


def test_inventory_bounds_and_environment_exclusion(tmp_path):
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv/base.fbin").write_bytes(b"ignore")
    (tmp_path / "data").mkdir()
    (tmp_path / "data/testQuery10K.fbin").write_bytes(b"truncated")
    assert len(ready.inventory(tmp_path)["files"]) == 1
    assert ready.inventory(tmp_path, max_depth=0)["files"] == []
    assert ready.inventory(tmp_path, max_entries=1)["entry_or_candidate_limit_reached"]
    with pytest.raises(ValueError):
        ready.inventory(tmp_path, max_entries=0)


def test_small_status_text_is_bounded(tmp_path):
    path = tmp_path / "status.txt"
    path.write_bytes(b"a" * 6000)
    value = ready.small_text(path)
    assert value["truncated"] and len(value["text"]) == 4096


def test_scheduler_uses_only_read_commands_with_timeouts(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if command[0] == "squeue":
            raise subprocess.TimeoutExpired(command, 15)
        return SimpleNamespace(returncode=0, stdout="7473644|FAILED|1:0", stderr="")

    monkeypatch.setattr(ready.subprocess, "run", fake_run)
    result = ready.collect(tmp_path, scheduler=True)
    assert [c[0][0] for c in calls] == ["sacct", "squeue"]
    assert all(c[1]["timeout"] == 15 and "shell" not in c[1] for c in calls)
    assert result["scheduler"][0]["stdout"] == "7473644|FAILED|1:0"
    assert "error" in result["scheduler"][1]


def test_missing_root_and_missing_candidate(tmp_path):
    with pytest.raises(ValueError, match="existing"):
        ready.collect(tmp_path / "missing")
    report = ready.collect(tmp_path, candidates=[tmp_path / "missing.fbin"])
    assert "error" in report["explicit_candidates"][0]
    assert not report["independent_job"]["folder_exists"]
