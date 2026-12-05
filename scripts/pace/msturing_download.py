"""Fetch a bounded public MSTuring prefix; never fall back to the 400 GB full file.

Only a new output directory is accepted. Failed transfers have no completion receipt.
ETags protect consistency during download, not correspondence with authors' private copies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import urllib.request

URL = "https://comp21storage.z5.web.core.windows.net/comp21/MSFT-TURING-ANNS/"


def get_range(url, start, end, total, *, etag=None, opener=urllib.request.urlopen):
    headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
    if etag is not None:
        headers["If-Match"] = etag
    with opener(urllib.request.Request(url, headers=headers), timeout=60) as response:
        # Check BEFORE reading: a server ignoring Range must not download the whole corpus.
        if response.status != 206:
            raise ValueError("server did not honor byte range")
        if response.headers.get("Content-Range") != f"bytes {start}-{end}/{total}":
            raise ValueError("unexpected Content-Range")
        if response.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError("encoded byte range")
        observed = response.headers.get("ETag")
        if not observed or observed.startswith("W/") or (etag is not None and observed != etag):
            raise ValueError("missing, weak or changed ETag")
        length = end - start + 1
        if int(response.headers.get("Content-Length", "-1")) != length:
            raise ValueError("unexpected Content-Length")
        data = response.read(length + 1)
        if len(data) != length:
            raise ValueError("truncated or excess range payload")
    return data, observed


def download_file(url, target, source_rows, rows, *, dimensions=100, chunk_bytes=64*1024**2,
                  opener=urllib.request.urlopen):
    if not 1 <= rows <= source_rows or not 1 <= chunk_bytes <= 64*1024**2:
        raise ValueError("invalid row count or chunk size")
    target = Path(target)
    if target.exists():
        raise FileExistsError(target)
    total = 8 + source_rows * dimensions * 4
    header, etag = get_range(url, 0, 7, total, opener=opener)
    if struct.unpack("<II", header) != (source_rows, dimensions):
        raise ValueError("unexpected public file header")
    last = 8 + rows * dimensions * 4
    digest = hashlib.sha256()
    with target.open("xb") as stream:
        cropped = struct.pack("<II", rows, dimensions)
        stream.write(cropped)
        digest.update(cropped)
        for start in range(8, last, chunk_bytes):
            payload, _ = get_range(url, start, min(last, start + chunk_bytes)-1, total,
                                   etag=etag, opener=opener)
            stream.write(payload)
            digest.update(payload)
    return {"url": url, "etag": etag, "source_rows": source_rows, "rows": rows,
            "dimensions": dimensions, "source_bytes": total, "bytes": last,
            "sha256": digest.hexdigest(), "payload_source_range": [8, last-1],
            "header_rewritten": rows != source_rows}


def download(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    for name, remote, source_rows, rows in [
        ("base.fbin", "base1b.fbin", 1_000_000_000, 10_000_000),
        ("queries.fbin", "testQuery10K.fbin", 10_000, 10_000),
    ]:
        files[name] = download_file(URL + remote, output / name, source_rows, rows)
    report = {"status": "complete", "files": files,
              "limits": ["public file-order prefix, not clustered stream",
                         "author artifact has no dataset hashes; exact author-copy identity remains unverified"]}
    (output / "complete.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(download(parser.parse_args().output), indent=2))
