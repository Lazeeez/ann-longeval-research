import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cleanann_execution as execution
import cleanann_groundtruth as gt
from cleanann_reproduction import sha256
sys.path.pop(0)
from test_cleanann_groundtruth import fixture


def test_independent_truth_scan_and_corruption(tmp_path):
    fixture(tmp_path)
    files = {name: {"sha256": sha256(tmp_path / name)} for name in ["base.fbin", "queries.fbin"]}
    (tmp_path / "complete.json").write_text(json.dumps({"status": "complete", "files": files}))
    truth = tmp_path / "truth"
    gt.prepare(tmp_path / "base.fbin", tmp_path / "queries.fbin", tmp_path / "runbook.yaml",
               "fixture", truth, k=7, chunk_rows=4)
    report = execution.audit_truth(tmp_path, truth, tmp_path / "audit.json")
    assert report["query_checkpoints"] == 10
    assert report["steps"] == [3, 6]
    assert set(report["replay_inputs_sha256"]) == {
        "base.fbin", "queries.fbin", "msturing-10M_slidingwindow_runbook.yaml", "gt/step3.gt7", "gt/step6.gt7"}
    # Even if transport hashes are recomputed, wrong numeric labels must fail independent scanning.
    target = truth / "gt/step3.gt7"
    data = bytearray(target.read_bytes())
    data[8:12] = np.array([23], dtype="<u4").tobytes()
    target.write_bytes(data)
    completion = json.loads((truth / "complete.json").read_text())
    completion["files_sha256"]["gt/step3.gt7"] = sha256(target)
    (truth / "complete.json").write_text(json.dumps(completion))
    with pytest.raises(ValueError, match="full-live truth mismatch"):
        execution.audit_truth(tmp_path, truth, tmp_path / "bad-audit.json")
    assert not (tmp_path / "bad-audit.json").exists()


@pytest.mark.parametrize("name", ["../outside", "/outside", "a\\b"])
def test_manifest_path_escape_rejected(tmp_path, name):
    with pytest.raises(ValueError, match="unsafe"):
        execution.check_files(tmp_path, {name: "0"*64})


def test_manifest_corruption_rejected(tmp_path):
    (tmp_path / "data").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        execution.check_files(tmp_path, {"data": hashlib.sha256(b"original").hexdigest()})
