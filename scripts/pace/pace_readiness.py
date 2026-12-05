"""Read-only PACE job/data inventory. Standard library only; no downloads or submissions.

Prints JSON to stdout. Reads eight bytes per candidate vector file, small status files,
and optionally Slurm accounting. Header compatibility does not establish data identity.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess

NAMES = {"base1b.fbin", "base1b.fbin.crop_nb_10000000", "msturing-10M-clustered.fbin",
         "testQuery10K.fbin"}
SKIP = {".git", ".cache", ".pytest_cache", "__pycache__", "node_modules", "venv", ".venv",
        "site-packages", "collection-venv", "longeval-linux-venv", "target"}


def header(path):
    path = Path(path)
    result = {"path": str(path), "identity_verified": False}
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        with path.open("rb") as stream:
            data = stream.read(8)
        if len(data) != 8:
            raise ValueError("truncated header")
        rows, dimensions = struct.unpack("<II", data)
        if not rows or not dimensions:
            raise ValueError("empty shape")
        expected = 8 + rows * dimensions * 4
        result.update(rows=rows, dimensions=dimensions, bytes=info.st_size,
                      float32_size_matches=info.st_size == expected,
                      resolved_path=str(path.resolve()))
        if info.st_size != expected:
            result["classification"] = "not a complete float32 fbin"
        elif "clustered" in path.name.lower():
            result["classification"] = "clustered workload; unsuitable for unclustered replay"
        elif (rows, dimensions) == (10_000_000, 100):
            result["classification"] = "base shape compatible; provenance still required"
        elif (rows, dimensions) == (10_000, 100):
            result["classification"] = "query shape compatible; provenance still required"
        elif (rows, dimensions) == (1_000_000_000, 100):
            result["classification"] = "full base; replay requires a verified 10M-row prefix"
        else:
            result["classification"] = "shape differs from public MSTuring replay inputs"
    except (OSError, ValueError) as error:
        result["error"] = str(error)
    return result


def inventory(root, *, max_entries=50000, max_depth=7, max_candidates=50):
    if max_entries < 1 or max_depth < 0 or max_candidates < 1:
        raise ValueError("invalid scan bounds")
    stack, visited, candidates, errors = [(Path(root), 0)], 0, [], []
    truncated = False
    while stack:
        directory, depth = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if visited >= max_entries or len(candidates) >= max_candidates:
                        truncated = True
                        break
                    visited += 1
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in SKIP and depth < max_depth:
                            stack.append((Path(entry.path), depth + 1))
                    elif entry.name in NAMES:
                        candidates.append(header(entry.path))
        except OSError as error:
            errors.append({"path": str(directory), "error": str(error)})
        if truncated:
            break
    return {"files": sorted(candidates, key=lambda x: x["path"]), "entries_examined": visited,
            "entry_or_candidate_limit_reached": truncated, "depth_limit": max_depth,
            "scan_errors": errors, "scope": str(root),
            "limits": "bounded filename search; skips environment/cache directories and directory symlinks; absence is not proof of no data"}


def small_text(path, limit=4096):
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(limit + 1)
        return {"text": data[:limit].decode("utf-8", errors="replace"), "truncated": len(data) > limit}
    except OSError as error:
        return {"error": str(error)}


def collect(root, *, candidates=(), scheduler=False, max_entries=50000, max_depth=7):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("root must be an existing project directory")
    job = root / "build/pace-independent/jobs/7473644"
    required = ["SHA256SUMS", "package-SHA256SUMS", "tests.xml", "packages.txt", "hardware.txt",
                "budget-audit.json", "mechanism-audit.json", "sustained/complete.json", "recovery/complete.json"]
    report = {"kind": "read-only readiness snapshot; not numerical result intake",
              "observed_at_utc": datetime.now(timezone.utc).isoformat(), "root": str(root),
              "independent_job": {"id": 7473644, "folder": str(job), "folder_exists": job.is_dir(),
                                  "status": small_text(job / "status.txt"),
                                  "files_present": {name: (job / name).is_file() for name in required}},
              "inventory": inventory(root, max_entries=max_entries, max_depth=max_depth),
              "explicit_candidates": [header(path) for path in candidates],
              "filesystem_free_bytes": shutil.disk_usage(root).free,
              "limits": ["filesystem free space is not the user's quota",
                         "no full-file hashes, payload checks, or dataset provenance verification",
                         "completed scheduler state alone does not validate experiment results",
                         "MSTuring public data use 100 dimensions; paper lists 128; do not reshape or pad to reconcile"]}
    if scheduler:
        report["scheduler"] = []
        commands = [["sacct", "-X", "-j", "7473644,7458177", "--format=JobID,JobName,State,ExitCode,Elapsed", "-P"],
                    ["squeue", "-j", "7473644,7458177", "-o", "%.18i %.24j %.12T %.12M %R"]]
        for command in commands:
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
                report["scheduler"].append({"command": command, "returncode": result.returncode,
                                             "stdout": result.stdout, "stderr": result.stderr})
            except (OSError, subprocess.TimeoutExpired) as error:
                report["scheduler"].append({"command": command, "error": str(error)})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--candidate", type=Path, action="append", default=[])
    parser.add_argument("--scheduler", action="store_true")
    parser.add_argument("--max-entries", type=int, default=50000)
    parser.add_argument("--max-depth", type=int, default=7)
    args = parser.parse_args()
    print(json.dumps(collect(args.root, candidates=args.candidate, scheduler=args.scheduler,
                             max_entries=args.max_entries, max_depth=args.max_depth), indent=2))
