"""Pinned CleanANN readiness checks, not an arrival-bias or paper-result reproduction.

prepare creates a small independent synthetic stream and exact live-set ground truth.
package exports the pinned upstream Git objects (not a possibly modified checkout).
"""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import subprocess
import tarfile

UPSTREAM = "https://github.com/SylviaZiyuZhang/cleanann-rust"
COMMIT = "d7a194f9fbce6ab2103ff395dca7fa57ca624610"
BRANCH = "dynamic-concurrent-benchmark"
PACKAGE = "cleanann-readiness-01"
SEED = 20261202
PAPER_SHA256 = "32633601f4de76ed786f3273cda0cb1b04202050b7ba251df25466a381b50a74"


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def effective_depths(start_lower, start_upper, end_lower, end_upper):
    """Both half-open windows and the equal-depth predicate must hold."""
    bounds = (start_lower, start_upper, end_lower, end_upper)
    if any(type(v) is not int or v < 0 for v in bounds):
        raise ValueError("depth bounds must be non-negative integers")
    if start_lower > start_upper or end_lower > end_upper:
        raise ValueError("reversed depth window")
    return list(range(max(start_lower, end_lower), min(start_upper, end_upper)))


def paper_window(n):
    """Explicit floor(log2 N) convention for an experiment; upstream does not compute it.

    The PDF writes log2|D| without a rounding convention. This convention is recorded,
    not asserted to be what the authors used. N is the full supplied synthetic corpus.
    """
    if type(n) is not int or n < 2:
        raise ValueError("N must be an integer of at least two")
    middle = n.bit_length() - 1
    return middle - 1, middle + 2


def write_matrix(path, array):
    import numpy as np
    matrix = np.asarray(array, dtype="<f4", order="C")
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("matrix must be finite and two-dimensional")
    with Path(path).open("xb") as stream:
        np.asarray(matrix.shape, dtype="<u4").tofile(stream)
        matrix.tofile(stream)


def exact_neighbors(base, queries, active_ids, k):
    """Float64 squared L2, with ties ordered by original external ID."""
    import numpy as np
    ids = np.asarray(active_ids, dtype=np.int64)
    base, queries = np.asarray(base), np.asarray(queries)
    if (base.ndim != 2 or queries.ndim != 2 or base.shape[1] != queries.shape[1]
            or not np.isfinite(base).all() or not np.isfinite(queries).all()):
        raise ValueError("invalid vectors or queries")
    if (k <= 0 or len(ids) < k or len(np.unique(ids)) != len(ids)
            or np.any(ids < 0) or np.any(ids >= len(base))):
        raise ValueError("invalid live IDs or k")
    vectors = base[ids].astype(np.float64)
    labels, distances = [], []
    for query in queries.astype(np.float64):
        distance = ((vectors - query) ** 2).sum(axis=1)
        nearest = np.lexsort((ids, distance))[:k]
        labels.append(ids[nearest])
        distances.append(distance[nearest])
    return np.asarray(labels, dtype="<u4"), np.asarray(distances, dtype="<f4")


def write_groundtruth(path, labels, distances):
    import numpy as np
    with Path(path).open("xb") as stream:
        np.asarray(labels.shape, dtype="<u4").tofile(stream)
        labels.astype("<u4").tofile(stream)
        distances.astype("<f4").tofile(stream)


def prepare(output, n=1024, dim=32, nq=64):
    import numpy as np
    if n < 128 or n % 4 or dim < 2 or nq < 1:
        raise ValueError("need N >= 128 divisible by four, dimension >= 2, and positive query count")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(SEED)
    centers = rng.normal(size=(8, dim))
    base = (centers[rng.integers(0, 8, n)] + rng.normal(0, .3, (n, dim))).astype(np.float32)
    # Independent queries, not self-neighbor lookup. This is a plumbing check, not natural traffic.
    queries = (centers[rng.integers(0, 8, nq)] + rng.normal(0, .3, (nq, dim))).astype(np.float32)
    write_matrix(output / "base.fbin", base)
    write_matrix(output / "queries.fbin", queries)
    # Two insert batches, then deletion and insertion of unseen points. Truth uses current live IDs.
    stages = [
        {"operation": "insert", "start": 0, "end": n // 2},
        {"operation": "search"},
        {"operation": "insert", "start": n // 2, "end": 3 * n // 4},
        {"operation": "search"},
        {"operation": "delete", "start": 0, "end": n // 4},
        {"operation": "search"},
        {"operation": "insert", "start": 3 * n // 4, "end": n},
        {"operation": "search"},
    ]
    live = set()
    runbook = ["readiness:", f"  max_pts: {n}"]
    live_counts = {}
    (output / "gt").mkdir()
    for step, stage in enumerate(stages, 1):
        runbook.append(f"  {step}:")
        runbook.extend(f"    {key}: {value}" for key, value in stage.items())
        if stage["operation"] == "insert":
            live.update(range(stage["start"], stage["end"]))
        elif stage["operation"] == "delete":
            live.difference_update(range(stage["start"], stage["end"]))
        else:
            labels, distances = exact_neighbors(base, queries, sorted(live), 10)
            write_groundtruth(output / "gt" / f"step{step}.gt10", labels, distances)
            live_counts[str(step)] = len(live)
    (output / "runbook.yaml").write_text("\n".join(runbook) + "\n", encoding="utf-8")
    lower, upper = paper_window(n)
    streaming = dict(insert_cousin_edges=True, search_cousin_edges=False,
                     search_cousin_edges_probability=.05, enable_repairs=True,
                     cousin_start_lb=lower, cousin_start_hb=upper,
                     cousin_end_lb=lower, cousin_end_hb=upper, cousin_prob=.2,
                     max_cousin_edges_per_node=10, delete_mode="mark_only", release_after_repairs=7)
    arms = {}
    for arm in ("bridges-off", "insert-bridges", "service-bridges", "wide-window-control"):
        settings = copy.deepcopy(streaming)
        if arm == "bridges-off":
            settings["insert_cousin_edges"] = False
        elif arm == "service-bridges":
            settings["search_cousin_edges"] = True
        elif arm == "wide-window-control":
            settings.update(cousin_start_lb=0, cousin_start_hb=64, cousin_end_lb=0, cousin_end_hb=64)
        content = {
            "build": dict(data_type="float32", data="base.fbin", distance="squared_l2", max_degree=64,
                          start_point_strategy="medoid", l_build=128, alpha=1.2, backedge_ratio=1.0,
                          num_threads=1, streaming=settings),
            "search_phase": {"search-type": "topk", "queries": "queries.fbin", "groundtruth": "gt/step2.gt10",
                             "reps": 1, "num_threads": [1],
                             "runs": [dict(search_n=10, search_l=[128], recall_k=10)]},
            "runbook_params": dict(runbook_path="runbook.yaml", dataset_name="readiness", gt_directory="gt",
                                   ip_delete_method={"method": "visited_and_top_k", "params": {"k_value": 50, "l_value": 128}},
                                   ip_delete_num_to_replace=3, consolidate_threshold=.2),
        }
        config = {"search_directories": [str(output)],
                  "jobs": [{"type": "async-dynamic-index-run", "content": content}]}
        (output / f"{arm}.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        arms[arm] = settings
    report = {"kind": "READINESS ONLY; no paper reproduction or arrival-bias claim", "upstream": UPSTREAM,
              "commit": COMMIT, "seed": SEED, "n": n, "dim": dim, "queries": nq, "live_counts": live_counts,
              "depth_convention": "floor(log2 full supplied N), fixed across stream; interpretation, not verified author convention",
              "known_limits": ["all arms enable query-time repairs; evaluation is not a frozen-graph probe",
                               "service-bridges additionally enables stochastic query-time bridges",
                               "cousin_prob is declared but not read by the pinned graph implementation",
                               "wide-window-control is a mechanism exercise, not a published setting",
                               "bridge execution counts and per-query returned IDs are not exported by this driver"],
              "arms": arms}
    (output / "readiness.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def verify_package(root):
    root = Path(root).resolve()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("commit") != COMMIT or manifest.get("package") != PACKAGE:
        raise ValueError("unexpected package identity")
    for name, expected in manifest["files"].items():
        relative = PurePosixPath(name)
        path = (root / name).resolve()
        if relative.is_absolute() or ".." in relative.parts or not path.is_relative_to(root):
            raise ValueError("unsafe manifest path")
        if sha256(path) != expected:
            raise ValueError(f"checksum mismatch: {name}")
    return manifest


def summarize(inputs, results):
    """Validate complete native output; report observed recall without an efficacy claim."""
    inputs, results = Path(inputs), Path(results)
    report = json.loads((inputs / "readiness.json").read_text())
    summary = {"kind": "native execution readiness only", "commit": COMMIT, "arms": {}}

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def same_settings(actual, expected, label):
        for key, value in expected.items():
            observed = actual.get(key)
            if isinstance(value, float):
                valid = (type(observed) in (int, float) and math.isfinite(observed)
                         and math.isclose(observed, value, rel_tol=1e-6))
            else:
                valid = type(observed) is type(value) and observed == value
            require(valid, f"{label}: incorrect {key}")

    require(report["commit"] == COMMIT, "unexpected source identity")
    expected_arms = {"bridges-off", "insert-bridges", "service-bridges", "wide-window-control"}
    require(set(report["arms"]) == expected_arms, "incomplete arm specification")
    n, nq = report["n"], report["queries"]
    for arm, settings in report["arms"].items():
        raw = json.loads((results / f"{arm}.json").read_text())
        require(isinstance(raw, list) and len(raw) == 1, f"{arm}: expected exactly one job")
        job = raw[0]
        require(job["input"]["type"] == "async-dynamic-index-run", f"{arm}: wrong job type")
        build = job["input"]["content"]["build"]
        same_settings(build, dict(max_degree=64, l_build=128, num_threads=1,
                                  alpha=1.2, distance="squared_l2"), arm)
        same_settings(build["streaming"], settings, arm)
        stages = job["results"]
        require(len(stages) == 8, f"{arm}: incomplete stream")
        recalls = {}
        for step, (stage, kind) in enumerate(zip(stages, ["Insert", "Search", "Insert", "Search",
                                                         "Delete", "Search", "Insert", "Search"]), 1):
            require(set(stage) - {"manager_overhead"} == {kind}, f"{arm}: wrong stage {step}")
            payload = stage[kind]
            if kind == "Insert":
                require(payload["vectors_inserted"] == (n // 2 if step == 1 else n // 4),
                        f"{arm}: incorrect insert count")
            elif kind == "Delete":
                require(payload["vectors"] == n // 4, f"{arm}: incorrect delete count")
            else:
                require(isinstance(payload, list) and len(payload) == 1, f"{arm}: wrong search count")
                search = payload[0]
                same_settings(search, dict(search_l=128, search_n=10, num_tasks=1), arm)
                recall = search["recall"]
                same_settings(recall, dict(num_queries=nq, recall_k=10, recall_n=10), arm)
                average = recall["average"]
                require(type(average) in (int, float) and math.isfinite(average) and 0 <= average <= 1,
                        f"{arm}: invalid recall")
                minimum, maximum = recall["minimum"], recall["maximum"]
                require(type(minimum) is int and type(maximum) is int and 0 <= minimum <= maximum <= 10,
                        f"{arm}: invalid recall extrema")
                require(minimum / 10 - 1e-7 <= average <= maximum / 10 + 1e-7,
                        f"{arm}: inconsistent recall aggregate")
                recalls[str(step)] = average
        summary["arms"][arm] = {"recall_at_10_by_step": recalls, "queries_per_step": nq,
                                "result_sha256": sha256(results / f"{arm}.json")}
    return summary


def package(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    actual = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if actual != COMMIT:
        raise ValueError(f"expected {COMMIT}, found {actual}")
    archive = subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
                                       "-C", str(source), "archive", "--format=tar", COMMIT],
                                      env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as upstream:
        for member in upstream:
            # Missing upstream LFS objects cannot be silently represented as real test fixtures.
            # Benchmark build and generated-data smoke tests do not use upstream test_data.
            if not member.isfile() or member.name.startswith("test_data/"):
                continue
            if member.name.split("/", 1)[0].endswith("results"):
                continue
            raw = upstream.extractfile(member).read()
            if raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
                continue
            files["upstream/" + member.name] = raw
    here = Path(__file__).resolve().parent
    files["cleanann_reproduction.py"] = Path(__file__).read_bytes()
    files["cleanann-readiness.sbatch"] = (here / "cleanann-readiness.sbatch").read_bytes()
    tests = here / "tests/test_cleanann_reproduction.py"
    if not tests.exists():
        tests = here / "test_cleanann_reproduction.py"
    files["test_cleanann_reproduction.py"] = tests.read_bytes()
    files["cleanann-test-provider.patch"] = (here / "cleanann-test-provider.patch").read_bytes()
    # Windows checkouts must produce executable Linux shell files and applicable patches.
    for name in ("cleanann_reproduction.py", "cleanann-readiness.sbatch", "test_cleanann_reproduction.py",
                 "cleanann-test-provider.patch"):
        files[name] = files[name].replace(b"\r\n", b"\n")
    files["provenance.json"] = (json.dumps({"url": UPSTREAM, "branch": BRANCH, "commit": COMMIT,
        "paper": "https://jshun.csail.mit.edu/CleanANN.pdf", "toolchain": "1.92.0",
        "paper_sha256": PAPER_SHA256,
        "status": "source and readiness baseline; published-result reproduction pending",
        "excluded": ["upstream test_data (unavailable LFS objects)", "stored benchmark results"],
        "benchmark_source_modifications": [],
        "test_only_patch": "cleanann-test-provider.patch, applied only to a separate test source copy; adds the missing provider interface for compilation, not validation of repair semantics",
        "native_test_scope": "22 generated-data runbook tests; excludes file_based_error_tests and all graph algorithm tests",
        "numpy": "2.4.6", "pytest": "9.2.0"}, indent=2) + "\n").encode()
    manifest = {"package": PACKAGE, "commit": COMMIT,
                "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(files.items())}}
    files["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    files["SHA256SUMS"] = "".join(f"{hashlib.sha256(raw).hexdigest()}  {name}\n"
                                     for name, raw in sorted(files.items())).encode()
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{PACKAGE}.tar.gz"
    with target.open("xb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as compressed, \
            tarfile.open(fileobj=compressed, mode="w") as tar:
        for name, raw in sorted(files.items()):
            entry = tarfile.TarInfo(f"{PACKAGE}/{name}")
            entry.size = len(raw)
            entry.mode = 0o755 if name.endswith((".sh", ".sbatch")) else 0o644
            tar.addfile(entry, io.BytesIO(raw))
    receipt = {"archive": target.name, "bytes": target.stat().st_size, "sha256": sha256(target), "commit": COMMIT}
    (output / f"{PACKAGE}-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("output", type=Path)
    p.add_argument("--n", type=int, default=1024)
    p = commands.add_parser("verify")
    p.add_argument("root", type=Path)
    p = commands.add_parser("package")
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p = commands.add_parser("summarize")
    p.add_argument("inputs", type=Path)
    p.add_argument("results", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.output, args.n)
    elif args.command == "verify":
        manifest = verify_package(args.root)
        result = {"verified": len(manifest["files"]), "commit": manifest["commit"]}
    elif args.command == "summarize":
        result = summarize(args.inputs, args.results)
    else:
        result = package(args.source, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
