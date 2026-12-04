"""
    HunterGround Toolkit
    Test for a handout above the form-upload limit, sent to the bucket in parts
"""

from http.server    import BaseHTTPRequestHandler, ThreadingHTTPServer
from hg.api         import Client, put_part
from hg.errors      import ToolError
from hg.remote      import push_material
import json
import threading
import zipfile
import pytest


ORIGIN = "https://api.example"
BASE   = "/api/v1/admin/challenges/forensic-disk-01/attachment/uploads"


class Platform:
    """Answer the platform calls of one upload and record them in order."""

    def __init__(self, part_size, *, fail_complete=False):
        self.part_size     = part_size
        self.fail_complete = fail_complete
        self.calls         = []
        self.signed        = 0

    def __call__(self, method, url, headers, body):
        path = url.removeprefix(ORIGIN)
        payload = json.loads(body) if body else None
        self.calls.append((method, path, payload, dict(headers)))

        if method == "GET":
            return self._ok({"id": "uuid", "slug": "forensic-disk-01"})
        if method == "POST" and path == BASE:
            self.size = payload["size"]
            return self._ok(
                {
                    "upload_id":  "up-1",
                    "part_size":  self.part_size,
                    "part_count": -(-self.size // self.part_size),
                },
                status=201,
            )
        if method == "POST" and path == f"{BASE}/up-1/parts":
            self.signed += 1
            number = payload["part_number"]
            return self._ok({"part_number": number, "url": f"https://bucket.example/k?partNumber={number}&sig={self.signed}"})
        if method == "POST" and path == f"{BASE}/up-1/complete":
            if self.fail_complete:
                return 400, json.dumps(
                    {"success": False, "error": {"code": "INVALID_INPUT", "message": "size mismatch"}}
                ).encode()
            return self._ok({"filename": "disk.img", "size": self.size, "content_type": "application/octet-stream"})
        if method == "DELETE" and path == f"{BASE}/up-1":
            return self._ok({"aborted": True})
        raise AssertionError(f"unexpected call {method} {path}")

    @staticmethod
    def _ok(data, status=200):
        return status, json.dumps({"success": True, "data": data}).encode()

    def paths(self):
        return [(method, path) for method, path, _payload, _headers in self.calls]


def _tree(tmp_path, files):
    root = tmp_path / "chall"
    (root / "dist").mkdir(parents=True)
    listed = "\n".join(f"    - name: {name}\n      source: build" for name in files)
    (root / "challenge.yaml").write_text(
        "apiVersion: hunterground/v1\n"
        "kind: Challenge\n"
        "metadata:\n"
        "  id: forensic-disk-01\n"
        "  title: Disk\n"
        "  category: forensics\n"
        "  difficulty: easy\n"
        "spec:\n"
        "  runtime: static\n"
        "  flags:\n"
        "    - id: flag\n"
        "      type: static\n"
        "      content: flag{demo}\n"
        "  files:\n"
        f"{listed}\n",
        encoding="utf-8",
    )
    for name, data in files.items():
        (root / "dist" / name).write_bytes(data)
    return root


@pytest.fixture(autouse=True)
def _small_limits(monkeypatch):
    """Shrink the thresholds so a few bytes stand in for a few gigabytes."""
    monkeypatch.setattr("hg.remote.MAX_UPLOAD_BYTES", 8)
    monkeypatch.setattr("hg.remote.PART_BACKOFF", 0)


def test_large_handout_goes_to_the_bucket_in_parts(tmp_path, monkeypatch):
    data = b"0123456789abcdefghijklmnopqrstuvwxyz"  # 36 bytes, 10 per part
    root = _tree(tmp_path, {"disk.img": data})
    platform = Platform(part_size=10)
    sent = []

    def fake_put(url, body):
        sent.append((url, body))
        return f'"etag-{len(sent)}"'

    monkeypatch.setattr("hg.remote.put_part", fake_put)
    seen = []
    name, size = push_material(
        Client(ORIGIN, "token", transport=platform),
        root,
        progress = lambda done, total: seen.append((done, total)),
    )

    assert (name, size) == ("disk.img", 36)
    assert b"".join(body for _url, body in sent) == data
    assert [len(body) for _url, body in sent] == [10, 10, 10, 6]
    assert seen == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert platform.calls[1][2] == {
        "filename":     "disk.img",
        "size":         36,
        "content_type": "application/octet-stream",
    }
    assert platform.calls[-1][1] == f"{BASE}/up-1/complete"
    assert platform.calls[-1][2] == {
        "parts": [{"part_number": number, "etag": f'"etag-{number}"'} for number in range(1, 5)]
    }
    # The form endpoint is not used, and nothing is aborted.
    assert ("POST", "/api/v1/admin/challenges/forensic-disk-01/attachment") not in platform.paths()
    assert "DELETE" not in [method for method, _path in platform.paths()]


def test_small_handout_keeps_the_form_upload(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"note.txt": b"12345678"})  # exactly the limit
    calls = []

    def transport(method, url, headers, body):
        calls.append((method, url.removeprefix(ORIGIN), headers))
        return 200, json.dumps({"success": True, "data": {"id": "uuid"}}).encode()

    monkeypatch.setattr("hg.remote.put_part", lambda url, body: pytest.fail("a small handout was sent in parts"))
    name, size = push_material(Client(ORIGIN, "token", transport=transport), root)

    assert (name, size) == ("note.txt", 8)
    assert [(method, path) for method, path, _headers in calls] == [
        ("GET", "/api/v1/admin/challenges/forensic-disk-01"),
        ("POST", "/api/v1/admin/challenges/forensic-disk-01/attachment"),
    ]
    assert calls[1][2]["Content-Type"].startswith("multipart/form-data")


def test_failed_part_is_sent_again_on_a_fresh_url(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    platform = Platform(part_size=10)
    attempts = []

    def flaky_put(url, body):
        attempts.append(url)
        # Part 2 fails twice before it goes through.
        if "partNumber=2" in url and sum("partNumber=2" in item for item in attempts) < 3:
            raise ToolError("could not reach storage: reset")
        return '"ok"'

    monkeypatch.setattr("hg.remote.put_part", flaky_put)
    push_material(Client(ORIGIN, "token", transport=platform), root)

    numbers = [url.split("partNumber=")[1].split("&")[0] for url in attempts]
    assert numbers == ["1", "2", "2", "2", "3"]
    # Each attempt asked the platform for its own URL.
    assert len(set(attempts)) == 5
    assert platform.paths()[-1] == ("POST", f"{BASE}/up-1/complete")


def test_part_that_keeps_failing_aborts_the_upload(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    platform = Platform(part_size=10)
    attempts = []

    def dead_put(url, body):
        attempts.append(url)
        if "partNumber=2" in url:
            raise ToolError("storage answered HTTP 503")
        return '"ok"'

    monkeypatch.setattr("hg.remote.put_part", dead_put)
    with pytest.raises(ToolError, match="part 2 failed after 4 attempts: storage answered HTTP 503"):
        push_material(Client(ORIGIN, "token", transport=platform), root)

    assert len(attempts) == 1 + 4
    assert platform.paths()[-1] == ("DELETE", f"{BASE}/up-1")
    assert ("POST", f"{BASE}/up-1/complete") not in platform.paths()


def test_refused_completion_aborts_the_upload(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    platform = Platform(part_size=10, fail_complete=True)
    monkeypatch.setattr("hg.remote.put_part", lambda url, body: '"ok"')

    with pytest.raises(ToolError, match="size mismatch"):
        push_material(Client(ORIGIN, "token", transport=platform), root)
    assert platform.paths()[-2:] == [("POST", f"{BASE}/up-1/complete"), ("DELETE", f"{BASE}/up-1")]


def test_interrupt_aborts_the_upload(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    platform = Platform(part_size=10)

    def interrupted(url, body):
        raise KeyboardInterrupt

    monkeypatch.setattr("hg.remote.put_part", interrupted)
    with pytest.raises(KeyboardInterrupt):
        push_material(Client(ORIGIN, "token", transport=platform), root)
    assert platform.paths()[-1] == ("DELETE", f"{BASE}/up-1")


def test_handout_above_the_large_limit_is_refused_before_any_request(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    monkeypatch.setattr("hg.remote.MAX_LARGE_BYTES", 24)

    def transport(method, url, headers, body):
        pytest.fail("an oversize handout reached the platform")

    with pytest.raises(ToolError, match="handout is 25 bytes; the platform limit is 24 bytes"):
        push_material(Client(ORIGIN, "token", transport=transport), root)


def test_empty_handout_is_refused(tmp_path):
    root = _tree(tmp_path, {"disk.img": b""})

    def transport(method, url, headers, body):
        pytest.fail("an empty handout reached the platform")

    with pytest.raises(ToolError, match="handout is empty"):
        push_material(Client(ORIGIN, "token", transport=transport), root)


def test_several_large_files_are_zipped_on_disk_and_the_zip_is_removed(tmp_path, monkeypatch):
    files = {"a.bin": bytes(range(256)) * 4, "b.bin": bytes(reversed(range(256))) * 4}
    root = _tree(tmp_path, files)
    platform = Platform(part_size=64)
    sent = []
    temp = tmp_path / "tmp"
    temp.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(temp))
    monkeypatch.setattr("hg.remote.put_part", lambda url, body: sent.append(body) or '"ok"')

    name, size = push_material(Client(ORIGIN, "token", transport=platform), root)

    assert name == "forensic-disk-01-handout.zip"
    assert platform.calls[1][2]["content_type"] == "application/zip"
    archive_path = tmp_path / "sent.zip"
    archive_path.write_bytes(b"".join(sent))
    assert archive_path.stat().st_size == size
    with zipfile.ZipFile(archive_path) as archive:
        assert {item: archive.read(item) for item in archive.namelist()} == files
    assert list(temp.iterdir()) == []


def test_mismatched_part_count_is_refused_and_aborted(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"disk.img": b"x" * 25})
    platform = Platform(part_size=10)
    original = platform.__call__

    def lying(method, url, headers, body):
        status, raw = original(method, url, headers, body)
        if method == "POST" and url.endswith("/attachment/uploads"):
            payload = json.loads(raw)
            payload["data"]["part_count"] = 2
            raw = json.dumps(payload).encode()
        return status, raw

    monkeypatch.setattr("hg.remote.put_part", lambda url, body: pytest.fail("a part was sent"))
    with pytest.raises(ToolError, match="part_count"):
        push_material(Client(ORIGIN, "token", transport=lying), root)


def test_put_part_sends_the_bytes_without_the_platform_token():
    seen = {}

    class Bucket(BaseHTTPRequestHandler):
        def do_PUT(self):
            seen["path"]    = self.path
            seen["headers"] = {key.lower(): value for key, value in self.headers.items()}
            seen["body"]    = self.rfile.read(int(self.headers["Content-Length"]))
            status = 503 if "fail" in self.path else 200
            self.send_response(status)
            if "noetag" not in self.path:
                self.send_header("ETag", '"abc123"')
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Bucket)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        origin = f"http://127.0.0.1:{server.server_address[1]}"
        assert put_part(f"{origin}/bucket/key?partNumber=1&X-Amz-Signature=s", b"part bytes") == '"abc123"'
        assert seen["path"] == "/bucket/key?partNumber=1&X-Amz-Signature=s"
        assert seen["body"] == b"part bytes"
        assert "authorization" not in seen["headers"]

        with pytest.raises(ToolError, match="storage answered HTTP 503"):
            put_part(f"{origin}/fail", b"x")
        with pytest.raises(ToolError, match="without an ETag"):
            put_part(f"{origin}/noetag", b"x")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    with pytest.raises(ToolError, match="could not reach storage"):
        put_part(f"http://127.0.0.1:{server.server_address[1]}/gone", b"x")
