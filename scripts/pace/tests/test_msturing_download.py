import hashlib
import io
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import msturing_download as download
sys.path.pop(0)


def server(change=None):
    payload = struct.pack("<II", 8, 2) + bytes(range(64))
    calls = []
    def open_url(request, timeout):
        start, end = map(int, request.headers["Range"][6:].split("-"))
        calls.append((start, end))
        response = io.BytesIO(payload[start:end+1])
        response.status = 206
        response.headers = {"Content-Range": f"bytes {start}-{end}/{len(payload)}",
                            "Content-Length": str(end-start+1), "ETag": '"fixture"'}
        if len(calls) > 1:
            assert request.headers["If-match"] == '"fixture"'
        if change:
            change(response, len(calls))
        return response
    return open_url, calls, payload


def test_prefix_has_correct_header_payload_and_provenance(tmp_path):
    opener, calls, payload = server()
    result = download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                    dimensions=2, chunk_bytes=10, opener=opener)
    expected = struct.pack("<II", 3, 2) + payload[8:32]
    assert (tmp_path / "base").read_bytes() == expected
    assert result["sha256"] == hashlib.sha256(expected).hexdigest()
    assert result["header_rewritten"] and result["payload_source_range"] == [8, 31]
    assert calls == [(0, 7), (8, 17), (18, 27), (28, 31)]
    with pytest.raises(FileExistsError):
        download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                dimensions=2, opener=opener)


def test_ignored_range_rejected_before_read(tmp_path):
    def change(response, _):
        response.status = 200
        response.read = lambda *_: pytest.fail("must not consume a full-file response")
    opener, _, _ = server(change)
    with pytest.raises(ValueError, match="honor"):
        download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                dimensions=2, opener=opener)
    assert not (tmp_path / "base").exists()


@pytest.mark.parametrize("field,value", [("Content-Range", "bytes 0-7/99"),
    ("Content-Length", "100"), ("Content-Encoding", "gzip"), ("ETag", 'W/"weak"')])
def test_bad_metadata_rejected(tmp_path, field, value):
    opener, _, _ = server(lambda response, _: response.headers.update({field: value}))
    with pytest.raises(ValueError):
        download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                dimensions=2, opener=opener)


def test_object_changes_between_requests(tmp_path):
    opener, _, _ = server(lambda response, call: response.headers.update(
        {"ETag": '"changed"'} if call > 1 else {}))
    with pytest.raises(ValueError, match="ETag"):
        download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                dimensions=2, opener=opener)


def test_truncated_payload_rejected(tmp_path):
    def change(response, _):
        response.truncate(2)
    opener, _, _ = server(change)
    with pytest.raises(ValueError, match="payload"):
        download.download_file("https://example.test/base", tmp_path / "base", 8, 3,
                                dimensions=2, opener=opener)
