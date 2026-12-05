import json

import numpy as np
import pytest

from research.arxiv_stream import stream
from research.arxiv_stream.tests.test_stream import fake_encoding


def small_run(tmp_path, seeds=(11, 29)):
    """A complete miniature A1: sample, the six order arms and the repair, each over `seeds`."""
    from research.longeval import insertion_pilot
    vectors, prepared = fake_encoding(tmp_path)
    stream.sample(vectors, prepared, tmp_path / "sample")
    jobs = tmp_path / "jobs"
    job = 0
    for seed in seeds:
        for backend in ("epzero", "faiss_hnsw"):
            for order in ("appended", "reversed", "shuffled"):
                job += 1
                (jobs / str(job)).mkdir(parents=True)
                (jobs / str(job) / "arm.txt").write_text(f"arm={order}-{backend}-{seed}\n")
                insertion_pilot.run(tmp_path / "sample", jobs / str(job) / "build", order=order, seed=seed,
                                    backend=backend, efs=(100, 200))
        job += 1
        (jobs / str(job)).mkdir()
        (jobs / str(job) / "arm.txt").write_text(f"arm=repaired-epzero-{seed}\n")
        stream.repaired(tmp_path / "sample", jobs / str(job) / "build", seed=seed, threads=2, widths=(100, 200))
    return tmp_path / "sample", jobs


def test_retained_copy_reproduces_the_analysis_exactly(tmp_path):
    pytest.importorskip("faiss")
    pytest.importorskip("epzero")
    from research.arxiv_stream import analyze, retain
    sample, jobs = small_run(tmp_path)
    original = analyze.analyze(sample, jobs)
    summary = retain.retain(sample, jobs, tmp_path / "retained")
    assert summary["builds"] == 14
    assert not list((tmp_path / "retained").rglob("vectors.npy"))          # no document vectors kept
    again = analyze.analyze(tmp_path / "retained" / "sample", tmp_path / "retained" / "jobs")
    assert json.dumps(again, sort_keys=True, default=bool) == json.dumps(original, sort_keys=True, default=bool)
    listing = json.loads((tmp_path / "retained" / "retained.json").read_text())["listing"]
    assert all(len(v["sha256"]) == 64 for v in listing.values())
    with pytest.raises(FileExistsError):
        retain.retain(sample, jobs, tmp_path / "retained")


def test_retention_refuses_counts_that_do_not_fit(tmp_path):
    from research.arxiv_stream import retain
    bad = tmp_path / "t.npy"
    np.save(bad, np.array([[300]]))
    with pytest.raises(ValueError, match="outside"):
        retain._narrow_table(bad, tmp_path / "out.npy")


def test_age_curve_matches_a_direct_computation(tmp_path):
    pytest.importorskip("faiss")
    pytest.importorskip("epzero")
    from research.arxiv_stream import age_curve
    sample, jobs = small_run(tmp_path)
    out = age_curve.age_curve(sample, jobs)
    month = np.load(sample / "month.npy")
    for set_name, prefix in (("new-content", ""), ("uniform", "confirm-")):
        exact = np.load(sample / f"{prefix}exact-top100.npy")
        for backend in ("epzero", "faiss_hnsw"):
            got = out["by_set"][set_name][backend]
            assert got["seeds"] == [11, 29]
            builds = sorted(p.parent for p in jobs.glob("*/arm.txt")
                            if p.read_text().strip() in (f"arm=appended-{backend}-11", f"arm=appended-{backend}-29"))
            labels = [np.load(b / "build" / f"{prefix}labels-ef200.npy") for b in builds]
            # Direct: loop over queries, targets and seeds.
            year = month[exact] // 100
            num, den = {}, {}
            for q in range(len(exact)):
                missed = [~np.isin(exact[q], lab[q]) for lab in labels]
                rate = np.mean(np.concatenate(missed))
                for y in np.unique(year[q]):
                    sel = year[q] == y
                    m = sum(int(mm[sel].sum()) for mm in missed)
                    n = len(labels) * int(sel.sum())
                    num[y] = num.get(y, 0.0) + (m - n * rate)
                    den[y] = den.get(y, 0) + n
            for y, value in got["years"].items():
                assert value["excess_pp"] == pytest.approx(100 * num[int(y)] / den[int(y)], abs=1e-9)
                lo, hi = value["interval_95"]
                assert lo <= value["excess_pp"] + 1e-9 and value["excess_pp"] - 1e-9 <= hi
            # Weighted by targets, the year excesses cancel: each query's rate is its own average.
            total = sum(den[y] * got["years"][str(int(y))]["excess_pp"] for y in den)
            assert total == pytest.approx(0.0, abs=1e-6)
