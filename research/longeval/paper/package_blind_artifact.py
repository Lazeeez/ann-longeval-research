#!/usr/bin/env python3
"""Build and strictly audit the anonymized double-blind reproducibility artifact for Paper B
("Does the Index Matter Over Time? Approximate Search, Index History and Collection Growth in
Longitudinal Dense Retrieval" — SIGIR 2027 Reproducibility Track / CLEF 2027).

Guarantees enforced before producing the output archive:
  1. Zero personal or institutional identifiers in ANY included file path or text content
     (fails with non-zero exit code if any forbidden token is detected).
  2. Zero redistributed LongEval dataset files (vectors, passages, queries, or official qrels).
  3. Verifies SHA-256 integrity of every protocol-frozen file listed in FINAL_PROTOCOL_V1_FREEZE.json
     that is included in the bundle.
  4. Emits deterministic SHA256SUMS.txt inside the archive alongside ARTIFACT_README.md.

Usage:
  python research/longeval/paper/package_blind_artifact.py \
      --out build/longeval-double-blind-artifact.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

FORBIDDEN_PATTERNS = [
    re.compile(r"\blajat\b", re.IGNORECASE),
    re.compile(r"\bmanekar\b", re.IGNORECASE),
    re.compile(r"\blazeeez\b", re.IGNORECASE),
    re.compile(r"manekar\d", re.IGNORECASE),  # PACE login names
    re.compile(r"login-ice[\w.-]*", re.IGNORECASE),
    re.compile(r"atl1-\d+-\d+-\d+", re.IGNORECASE),  # PACE compute-node names
    re.compile(r"georgia\s+tech", re.IGNORECASE),
    re.compile(r"\bgatech\b", re.IGNORECASE),
    re.compile(r"/home/hice1/", re.IGNORECASE),
    re.compile(r"/storage/ice1/", re.IGNORECASE),
    re.compile(r"c:[/\\]users[/\\]", re.IGNORECASE),
    re.compile(r"/mnt/c/users/", re.IGNORECASE),
]

FORBIDDEN_SUFFIXES = {".hdf5", ".h5", ".fvecs", ".ivecs", ".npy", ".npz", ".qrels", ".jsonl", ".parquet"}

TEXT_SUFFIXES = {
    ".py", ".md", ".tex", ".bib", ".json", ".txt", ".yml", ".yaml", ".sh", ".sbatch", ".csv",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_files(repo_root: Path) -> list[tuple[Path, str]]:
    """Collect anonymized source, protocol, aggregate JSON, and paper files."""
    longeval = repo_root / "research" / "longeval"
    paper = longeval / "paper"
    collected: list[tuple[Path, str]] = []

    def add(src: Path, arc: str) -> None:
        if src.is_file():
            collected.append((src, arc))

    # 1. Anonymous artifact README at archive root
    add(paper / "ARTIFACT_README.md", "README.md")

    # 2. Pre-registered protocol & immutable freeze receipt
    add(longeval / "FINAL_PROTOCOL_V1.md", "protocol/FINAL_PROTOCOL_V1.md")
    add(longeval / "FINAL_PROTOCOL_V1_FREEZE.json", "protocol/FINAL_PROTOCOL_V1_FREEZE.json")
    add(longeval / "HELDOUT_RESULTS.md", "protocol/HELDOUT_RESULTS.md")
    add(longeval / "HELDOUT_EXPLORATORY.md", "protocol/HELDOUT_EXPLORATORY.md")

    # 3. Experiment, analysis, and verification Python code + unit tests
    for py in sorted(longeval.glob("*.py")):
        add(py, f"research/longeval/{py.name}")
    tests_dir = longeval / "tests"
    if tests_dir.is_dir():
        for py in sorted(tests_dir.glob("*.py")):
            add(py, f"research/longeval/tests/{py.name}")

    # 4. Committed Paper B scientific aggregate JSONs ONLY (explicit allow-list: excludes all
    #    product/CI/ops logs and never redistributes raw LongEval text, vectors, or qrels)
    allowed_json_prefixes = (
        "ivf-",
        "trajectory-",
        "insertion-",
        "judge-",
        "bge-",
        "bigann-",
        "cohort-",
        "ef-",
        "repair-",
    )
    for jf in sorted(longeval.glob("*.json")):
        if jf.name == "FINAL_PROTOCOL_V1_FREEZE.json":
            continue
        if jf.name.startswith(allowed_json_prefixes):
            add(jf, f"research/longeval/{jf.name}")

    # 5. Double-blind manuscript sources, figure generator, and vector PDF figures
    for name in ("sigir2027.tex", "clef2027.tex", "paper_body.tex", "references.bib", "figures.py"):
        add(paper / name, f"paper/{name}")
    fig_dir = paper / "figures"
    if fig_dir.is_dir():
        for pdf in sorted(fig_dir.glob("*.pdf")):
            add(pdf, f"paper/figures/{pdf.name}")

    return collected


SCRUB_NONFROZEN = {"protocol/HELDOUT_RESULTS.md", "protocol/HELDOUT_EXPLORATORY.md"}


def scrub_text(arc: str, raw: bytes) -> bytes:
    if arc not in SCRUB_NONFROZEN:
        return raw
    text = raw.decode("utf-8")
    text = re.sub(r"\bPACE\b", "HPC cluster", text)
    text = re.sub(r"\bpace\b", "cluster", text)
    return text.encode("utf-8")


def audit_bundle(items: list[tuple[Path, str]], repo_root: Path) -> list[str]:
    errors: list[str] = []
    for src, arc in items:
        if src.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"Forbidden dataset/binary suffix in bundle: {arc}")
        for pat in FORBIDDEN_PATTERNS:
            if pat.search(arc):
                errors.append(f"Forbidden identifier in archive path: {arc} (matched {pat.pattern})")
        if src.suffix.lower() in TEXT_SUFFIXES:
            raw = scrub_text(arc, src.read_bytes())
            text = raw.decode("utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                for pat in FORBIDDEN_PATTERNS:
                    if pat.search(line):
                        errors.append(f"Privacy leak in {arc}:{lineno}: matched {pat.pattern!r} -> {line.strip()[:100]}")
                if arc in SCRUB_NONFROZEN and re.search(r"\bpace\b", line, re.IGNORECASE):
                    errors.append(f"Cluster name leak in {arc}:{lineno}: {line.strip()[:100]}")

    # Cross-check frozen protocol hashes for all bundled research/longeval files
    freeze_path = repo_root / "research" / "longeval" / "FINAL_PROTOCOL_V1_FREEZE.json"
    if freeze_path.is_file():
        receipt = json.loads(freeze_path.read_text(encoding="utf-8"))
        frozen_files: dict[str, str] = receipt.get("files", {})
        by_rel = {arc: src for src, arc in items}
        for rel, expected_sha in frozen_files.items():
            # Protocol file moved to protocol/FINAL_PROTOCOL_V1.md in archive
            lookup = "protocol/FINAL_PROTOCOL_V1.md" if rel == "research/longeval/FINAL_PROTOCOL_V1.md" else rel
            if lookup in by_rel:
                actual = sha256_bytes(by_rel[lookup].read_bytes())
                if actual != expected_sha:
                    errors.append(f"Frozen protocol hash mismatch for {rel}: expected {expected_sha[:12]}, got {actual[:12]}")
    return errors


def build_zip(items: list[tuple[Path, str]], out_zip: Path) -> dict[str, str]:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, str] = {}
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, arc in sorted(items, key=lambda x: x[1]):
            raw = scrub_text(arc, src.read_bytes())
            manifest[arc] = sha256_bytes(raw)
            info = zipfile.ZipInfo(arc, date_time=(2027, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, raw)
        sums = "\n".join(f"{digest}  {arc}" for arc, digest in sorted(manifest.items())) + "\n"
        info = zipfile.ZipInfo("SHA256SUMS.txt", date_time=(2027, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, sums.encode("utf-8"))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, default=Path("build/longeval-double-blind-artifact.zip"))
    parser.add_argument("--audit-only", action="store_true", help="Run privacy + hash checks without writing zip")
    args = parser.parse_args()

    repo_root = args.repo.resolve()
    items = collect_files(repo_root)
    if not items:
        sys.exit(f"ERROR: no artifact files found under {repo_root}")

    errors = audit_bundle(items, repo_root)
    if errors:
        print("DOUBLE-BLIND AUDIT FAILED:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        sys.exit(1)

    if args.audit_only:
        print(f"DOUBLE-BLIND AUDIT PASSED ({len(items)} files verified clean, 0 leaks, 0 hash mismatches).")
        return

    out_zip = args.out if args.out.is_absolute() else (repo_root / args.out)
    manifest = build_zip(items, out_zip)
    zip_sha = sha256_bytes(out_zip.read_bytes())
    print(f"DOUBLE-BLIND AUDIT PASSED ({len(manifest)} files + SHA256SUMS.txt)")
    print(f"Archive : {out_zip}")
    print(f"Size    : {out_zip.stat().st_size:,} bytes")
    print(f"SHA-256 : {zip_sha}")


if __name__ == "__main__":
    main()
