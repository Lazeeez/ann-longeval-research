import copy
import json
from pathlib import Path
import sys

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
try:
    import cleanann_sliding as sliding
finally:
    sys.path.pop(0)


def prepared(tmp_path):
    rng = np.random.default_rng(16)
    vectors, queries = rng.normal(size=(200, 4)).astype(np.float32), rng.normal(size=(4, 4)).astype(np.float32)
    data = tmp_path / "data.npz"
    np.savez(data, vectors=vectors, queries=queries)
    inputs = tmp_path / "inputs"
    plan = sliding.prepare(data, inputs, rounds=2, k=4, efs=[8])
    return vectors, queries, inputs, plan


def test_sliding_exact_targets_use_only_current_live_ids(tmp_path):
    vectors, queries, inputs, plan = prepared(tmp_path)
    live = set()
    for step, stage in enumerate(plan["stages"], 1):
        if stage["operation"] == "insert":
            live.update(range(stage["start"], stage["end"]))
        elif stage["operation"] == "delete":
            live.difference_update(range(stage["start"], stage["end"]))
        else:
            ids = np.array(sorted(live))
            with (inputs / "gt" / f"step{step}.gt4").open("rb") as stream:
                shape = np.fromfile(stream, dtype="<u4", count=2)
                labels = np.fromfile(stream, dtype="<u4", count=int(shape.prod())).reshape(shape)
            assert tuple(shape) == (4, 4)
            for query, found in zip(queries, labels):
                distances = np.linalg.norm(vectors[ids].astype(float)-query.astype(float), axis=1)
                np.testing.assert_array_equal(found, ids[np.lexsort((ids, distances))[:4]])
    assert [row["live"] for row in plan["search_steps"]] == [100, 100, 100]


@pytest.fixture
def completed(tmp_path):
    _, _, inputs, plan = prepared(tmp_path)
    results = tmp_path / "results"
    results.mkdir()
    for name, settings in plan["cases"].items():
        config = json.loads((inputs / f"{name}.json").read_text())
        stages = []
        for stage in plan["stages"]:
            kind = stage["operation"].title()
            if kind == "Search":
                value = [{"search_l": settings["ef"], "search_n": 4, "num_tasks": 1,
                    "recall": {"num_queries": 4, "recall_k": 4, "recall_n": 4, "minimum": 4, "maximum": 4, "average": 1.0}}]
            else:
                value = {"vectors_inserted" if kind == "Insert" else "vectors": stage["end"]-stage["start"]}
            stages.append({kind: value})
        (results / f"{name}.json").write_text(json.dumps([{"input": config["jobs"][0], "results": stages}]))
    return inputs, results


def test_output_audit_rejects_wrong_query_settings_and_missing_stages(completed):
    inputs, results = completed
    assert sliding.analyze(inputs, results)["status"] == "passed"
    path = results / "bridges-off-L8.json"
    original = json.loads(path.read_text())
    changed = copy.deepcopy(original)
    changed[0]["results"][1]["Search"][0]["recall"]["num_queries"] = 3
    path.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="query count"):
        sliding.analyze(inputs, results)
    original[0]["results"].pop()
    path.write_text(json.dumps(original))
    with pytest.raises(ValueError, match="incomplete"):
        sliding.analyze(inputs, results)


@pytest.mark.parametrize('section,key,value', [
    ('build', 'max_degree', 32), ('build', 'alpha', 1.3),
    ('build', 'l_build', 64), ('build', 'num_threads', 2),
    ('build', 'distance', 'cosine'), ('build', 'start_point_strategy', 'random'),
    ('search_phase', 'reps', 2), ('runbook_params', 'ip_delete_num_to_replace', 4),
    ('build', 'data', '/some/other/base.fbin'), ('build', 'multi_insert', True),
])
def test_reported_configuration_changes_are_rejected(completed, section, key, value):
    inputs, results = completed
    path = results / 'bridges-off-L8.json'
    raw = json.loads(path.read_text())
    raw[0]['input']['content'][section][key] = value
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match='configuration'):
        sliding.analyze(inputs, results)


def test_upstream_absolute_paths_float32_and_null_defaults_are_accepted(completed):
    inputs, results = completed
    path = results / 'bridges-off-L8.json'
    raw = json.loads(path.read_text())
    build = raw[0]['input']['content']['build']
    build.update(alpha=float(np.float32(1.2)), data=inputs.as_posix() + '/base.fbin',
                 insert_retry=None, multi_insert=None, save_path=None)
    path.write_text(json.dumps(raw))
    assert sliding.analyze(inputs, results)['status'] == 'passed'


def test_changed_inputs_rejected_before_execution(tmp_path, monkeypatch):
    _, _, inputs, _ = prepared(tmp_path)
    (inputs / 'base.fbin').write_bytes(b'changed')
    def unexpected(*a, **kw):
        pytest.fail('must not launch a benchmark with changed inputs')
    monkeypatch.setattr(sliding.subprocess, 'run', unexpected)
    output = tmp_path / 'output'
    with pytest.raises(ValueError, match='changed input'):
        sliding.execute(tmp_path / 'unused-binary', inputs, output)
    assert not output.exists()
