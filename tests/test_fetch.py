import hashlib
import io
import zipfile

import pytest

from errorbudget import fetch

BODY = bytes(range(256)) * 40


class Reply(io.BytesIO):
    status = 206


def source(body=BODY):
    return fetch.Source("d", "f.bin", "http://x", len(BODY), hashlib.md5(body).hexdigest())


def serve(monkeypatch, cut):
    """A server that drops every connection after `cut` bytes and honours ranges."""
    asked = []

    def urlopen(request, timeout):
        start = int(request.get_header("Range", "bytes=0-")[6:-1])
        asked.append(start)
        return Reply(BODY[start : start + cut])

    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    return asked


def test_a_dropped_connection_is_resumed(monkeypatch, tmp_path):
    asked = serve(monkeypatch, 4000)
    assert fetch.download(source(), tmp_path).read_bytes() == BODY
    assert asked == [0, 4000, 8000]


def test_a_changed_file_is_refused(monkeypatch, tmp_path):
    serve(monkeypatch, len(BODY))
    with pytest.raises(OSError, match="differs"):
        fetch.download(source(b"something else"), tmp_path)
    assert not (tmp_path / "f.bin").exists()


def test_an_archive_cannot_write_outside_its_folder(tmp_path):
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../escaped.txt", "x")
    with pytest.raises(ValueError, match="unsafe"):
        fetch.unpack(archive, tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()
