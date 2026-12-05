import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
try:
    import stream_budget as budget
    import audit_stream_budget as auditor
finally:
    sys.path.pop(0)


@pytest.fixture
def measured(tmp_path):
    data = tmp_path / "data.npz"
    rng = np.random.default_rng(531)
    np.savez(data, vectors=rng.normal(size=(128, 8)).astype(np.float32), queries=rng.normal(size=(8, 8)).astype(np.float32))
    output = tmp_path / "results"
    budget.run(data, output, seeds=[17], orders=["chronological"], arms=["base", "exact-buffer"],
               efs=[4, 16], k=4, repetitions=2)
    return data, output


def test_isolated_worker_curves_are_independently_audited(measured):
    data, output = measured
    report = auditor.audit(data, output)
    assert report["status"] == "passed" and report["rows"] == 16
    assert report["query_records"] == 128
    assert len(report["calibration_selected"]) == 24
    for row in report["curves"]:
        assert row["costs"]["update_seconds"] >= row["costs"]["maintenance_seconds"] >= 0


def test_semantic_result_corruption_fails_even_with_repaired_hashes(measured):
    data, output = measured
    case = output / "17-chronological-base"
    path = case / "step1-ef4.npz"
    with np.load(path) as saved:
        arrays = {key: saved[key] for key in saved.files}
    arrays["labels"][0, 0] = 9999
    np.savez_compressed(path, **arrays)
    rows = json.loads((case / "rows.json").read_text())
    rows[0]["evidence_sha256"] = auditor.digest(path)
    (case / "rows.json").write_text(json.dumps(rows))
    receipt = json.loads((case / "complete.json").read_text())
    receipt["rows_sha256"] = auditor.digest(case / "rows.json")
    (case / "complete.json").write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="inactive"):
        auditor.audit(data, output)


def test_query_split_overlap_rejected(tmp_path):
    data = tmp_path / "bad.npz"
    np.savez(data, vectors=np.ones((128, 8), np.float32), queries=np.ones((8, 8), np.float32))
    with pytest.raises(ValueError, match="distinct|overlap"):
        budget.run(data, tmp_path / "result", k=4)


def test_real_arrival_boundaries_preserved_and_independently_audited(tmp_path):
    data = tmp_path / "data.npz"
    rng = np.random.default_rng(62)
    np.savez(data, vectors=rng.normal(size=(128, 8)).astype(np.float32), queries=rng.normal(size=(8, 8)).astype(np.float32))
    output = tmp_path / "results"
    budget.run(data, output, seeds=[17], orders=["chronological"], arms=["base"],
               efs=[4, 16], k=4, repetitions=2, batch_ends=[61, 97, 128], fraction=0)
    report = auditor.audit(data, output)
    assert report["rows"] == 6
    for step, end in enumerate([61, 97, 128], 1):
        with np.load(output / f"17-chronological-base/step{step}-ef4.npz") as raw:
            assert raw["live"].tolist() == list(range(end))


@pytest.mark.parametrize("ends", [[0, 128], [64, 64, 128], [64, 127], [True, 128]])
def test_bad_arrival_boundaries_rejected_before_output(tmp_path, ends):
    data = tmp_path / "data.npz"
    rng = np.random.default_rng(62)
    np.savez(data, vectors=rng.normal(size=(128, 8)).astype(np.float32), queries=rng.normal(size=(8, 8)).astype(np.float32))
    with pytest.raises(ValueError, match="batch ends"):
        budget.run(data, tmp_path / "bad", k=4, batch_ends=ends)
    assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize('key,value', [
    ('maintenance_seconds', -1), ('update_seconds', 0), ('insert_seconds', float('nan')),
    ('native_live', 999), ('native_tombstones', 999), ('native_capacity', 0),
    ('buffer_bytes', 100), ('graph_deletes', 999), ('peak_native_bytes_lower_bound', 0),
    ('process_memory', {'rss_bytes': 1000, 'peak_rss_bytes': 100}),
])
def test_false_cost_and_storage_records_are_rejected(measured, key, value):
    data, output = measured
    case = output / '17-chronological-base'
    rows = json.loads((case / 'rows.json').read_text())
    for row in rows:
        if row['step'] == 1:
            row['costs'][key] = value
    (case / 'rows.json').write_text(json.dumps(rows))
    receipt = json.loads((case / 'complete.json').read_text())
    receipt['rows_sha256'] = auditor.digest(case / 'rows.json')
    (case / 'complete.json').write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        auditor.audit(data, output)
