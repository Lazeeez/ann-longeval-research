"""Synthetic analysis fixtures; no experimental efficacy evidence."""
import copy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analyze_followup as analysis
import intake_followup as intake
sys.path.pop(0)


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


def fixtures(root):
    contract = intake.read(intake.CONTRACT)["realstream_cost"]
    paths = []
    for spec in contract["tasks"]:
        task, seed = spec["task"], spec["seed"]
        job = root / f"job-{task}"
        curves, decisions = [], []
        for arm in contract["settings"]["arms"]:
            for step in (1, 2, 3):
                costs = dict(initial_allocation_seconds=1 if step == 1 else 0,
                             update_seconds=2, insert_seconds=1, delete_seconds=.2,
                             maintenance_seconds=.8, peak_native_bytes_lower_bound=100,
                             process_memory={"peak_rss_bytes": 2**20})
                common = dict(seed=seed, order="chronological", arm=arm, step=step)
                for ef in contract["settings"]["efs"]:
                    curves.append(dict(**common, ef=ef, costs=costs, evaluation_recall=.9,
                                       evaluation_median_ms=ef/100))
                for target, selected, met in ((.9,100,True),(.95,200,False),(.99,None,None)):
                    decisions.append(dict(**common, target=target, selected_ef=selected,
                                          evaluation_met_target=met, evaluation_recall=.9 if selected else None,
                                          evaluation_median_ms=1 if selected else None))
        raw = dict(curves=curves, calibration_selected=decisions)
        dump(job / "budget/audit.json", raw)
        (job / "SHA256SUMS").write_text(f"{intake.digest(job/'budget/audit.json')}  budget/audit.json\n")
        result = dict(**raw, **spec, input_provenance=dict(source_sha256={},document_order_sha256="fixture",
                      query_permutation=[0,1],batch_ends=[1,2,3]))
        report = dict(status="passed_structural_validation",kind="realstream_cost",job=str(job.resolve()),
                      result=result,evidence_manifest_sha256=intake.digest(job/'SHA256SUMS'),
                      contract_sha256=intake.digest(intake.CONTRACT),validator_sha256=intake.digest(intake.__file__))
        path = root / f"report-{task}.json"
        dump(path, report); paths.append(path)
    return paths


def test_complete_analysis_retains_failures_and_counts_costs_once(tmp_path):
    paths = fixtures(tmp_path)
    output = tmp_path / "analysis"
    result = analysis.analyze(paths, output, fixture=True, figures=False)
    assert (result["cost_curves"], result["calibration_decisions"], result["unique_cost_cases"]) == (945,567,63)
    reports, _ = analysis.load_reports(paths, fixture=True)
    _, decisions, costs, _ = analysis.cost_tables(reports)
    assert {r["allocation_plus_updates_seconds"] for r in costs} == {7}
    assert {r["outcome"]:sum(d["outcome"]==r["outcome"] for d in decisions) for r in decisions} == {
        "calibration_unreachable":189,"evaluation_met":189,"evaluation_missed":189}
    assert "SYNTHETIC FIXTURE" in (output/'tables.md').read_text(encoding='utf-8')
    other = tmp_path / "repeat"
    analysis.analyze(paths[::-1], other, fixture=True, figures=False)
    for path in output.glob('*.csv'):
        assert path.read_bytes() == (other/path.name).read_bytes()
    with pytest.raises(FileExistsError):
        analysis.analyze(paths, output, fixture=True, figures=False)


@pytest.mark.parametrize("change", ["missing","duplicate","mapping","data","edited","evidence","stale"])
def test_invalid_inputs_rejected_before_output(tmp_path, change):
    paths = fixtures(tmp_path)
    if change == "missing": paths.pop()
    elif change == "duplicate": paths[-1] = paths[0]
    else:
        report = intake.read(paths[0])
        if change == "mapping": report["result"]["seed"] = -1
        if change == "data": report["result"]["input_provenance"]["batch_ends"] = [1,2,4]
        if change == "edited": report["result"]["curves"][0]["evaluation_recall"] = 1
        if change == "evidence": (Path(report["job"])/"budget/audit.json").write_text('{}')
        if change == "stale": report["validator_sha256"] = "wrong"
        dump(paths[0],report)
    output = tmp_path / "rejected"
    with pytest.raises(ValueError): analysis.analyze(paths,output,fixture=False,figures=False)
    assert not output.exists()


def test_scientific_figures_render(tmp_path):
    pytest.importorskip("matplotlib")
    reports, _ = analysis.load_reports(fixtures(tmp_path),fixture=True)
    output = tmp_path/'plots'; output.mkdir()
    clean = {"result":{"arms":[{"arm":"fixture", "search_l":w, "search_steps":[101,104],"recall":[.8,.9]} for w in (128,200)]}}
    analysis.plots(reports[:1],[clean],output,fixture=True)
    assert len(list(output.glob('*.svg'))) == len(list(output.glob('*.png'))) == 3
    for svg in output.glob('*.svg'):
        assert 'SYNTHETIC FIXTURE' in svg.read_text(encoding='utf-8')
