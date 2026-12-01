"""Exercise the production smoke CLI through real offline loopback HTTP."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "scripts" / "smoke_production.py"


@contextmanager
def offline_server(tmp_path, dist):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        "PATH": str(Path(sys.executable).parent),
        "PYTHONPATH": str(ROOT / "src"),
        "TINDALOS_DATA_DIR": str(tmp_path / "data"),
        "TINDALOS_SITE_DB": str(tmp_path / "data" / "site.db"),
        "TINDALOS_FRONTEND_DIST": str(dist),
        "TINDALOS_LLM_ENABLED": "0",
    }
    with (tmp_path / "server.log").open("a") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tindalos.web:create_app", "--factory",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
                raise AssertionError("loopback server exceeded its shutdown bound")


def frontend(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html><head><link rel="stylesheet" href="./assets/app.css">'
        '</head><body><div id="root"></div>'
        '<script type="module" src="./assets/app.js"></script></body></html>'
    )
    (dist / "assets" / "app.js").write_text('console.log("synthetic SPA");')
    (dist / "assets" / "app.css").write_text("body { color: #123; }")
    return dist


def run_smoke(base, receipt, *options, hard_timeout=25):
    return subprocess.run(
        [sys.executable, str(SMOKE), "--base-url", base, "--receipt", str(receipt),
         "--timeout", "20", *options],
        cwd=ROOT, capture_output=True, text=True, timeout=hard_timeout,
        env={"PATH": str(Path(sys.executable).parent)},
    )


def test_smoke_generates_offline_and_reads_same_campaign_after_restart(tmp_path):
    dist = frontend(tmp_path)
    receipt = tmp_path / "receipt.json"
    with offline_server(tmp_path, dist) as base:
        generated = run_smoke(base, receipt)
        assert generated.returncode == 0, generated.stdout + generated.stderr
        result = json.loads(generated.stdout)
        assert result["phase"] == "generate"
        assert result["asset_count"] == 2
        assert result["job_status"] == "completed"
        assert result["generation_mode"] == "deterministic"
        assert result["revision"] == 1
    with offline_server(tmp_path, dist) as base:
        persisted = run_smoke(base, receipt, "--verify-persisted")
        assert persisted.returncode == 0, persisted.stdout + persisted.stderr
        reloaded = json.loads(persisted.stdout)
        assert reloaded["phase"] == "verify-persisted"
        assert reloaded["job_id"] == result["job_id"]
        assert reloaded["campaign_id"] == result["campaign_id"]


def test_smoke_rejects_missing_asset_before_generating(tmp_path):
    dist = frontend(tmp_path)
    (dist / "assets" / "app.css").unlink()
    receipt = tmp_path / "receipt.json"
    with offline_server(tmp_path, dist) as base:
        result = run_smoke(base, receipt)
        assert result.returncode != 0
        assert "HTTP Error 404" in result.stderr
        assert not receipt.exists()


def test_smoke_bounds_wait_for_unavailable_server(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        started = time.monotonic()
        result = run_smoke(base, tmp_path / "receipt.json", "--timeout", "0.5")
        assert result.returncode != 0
        assert "deadline" in result.stderr or "health did not become ready" in result.stderr
        assert time.monotonic() - started < 3


@contextmanager
def synthetic_server(tmp_path, mode, *, upstream=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (tmp_path / "synthetic-server.log").open("w") as log:
        server = subprocess.Popen(
            [sys.executable, str(Path(__file__)), "--synthetic-server", str(port), mode,
             *([upstream] if upstream else [])],
            cwd=ROOT, env={"PATH": str(Path(sys.executable).parent)},
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            server.terminate()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=2)
                raise AssertionError("synthetic server exceeded its shutdown bound")


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_smoke_refuses_redirect_without_requesting_target(tmp_path, code):
    with synthetic_server(tmp_path, f"redirect-{code}") as base:
        result = run_smoke(base, tmp_path / "receipt.json", "--timeout", "1", hard_timeout=3)
        log = (tmp_path / "synthetic-server.log").read_text()
        assert "GET /redirect-target " not in log, log
        assert result.returncode != 0
        assert "redirects are forbidden" in result.stderr


@pytest.mark.parametrize("mode", ["slow-body", "slow-headers"])
def test_smoke_absolute_deadline_stops_continuous_stream(tmp_path, mode):
    with synthetic_server(tmp_path, mode) as base:
        started = time.monotonic()
        try:
            result = run_smoke(base, tmp_path / "receipt.json", "--timeout", "0.5", hard_timeout=2)
        except subprocess.TimeoutExpired:
            pytest.fail("CLI survived its 0.5-second phase deadline until the 2-second hard kill")
        elapsed = time.monotonic() - started
        assert result.returncode != 0
        assert "deadline" in result.stderr
        assert elapsed < 1.5
        assert "GET / " in (tmp_path / "synthetic-server.log").read_text()
        assert not (tmp_path / "receipt.json").exists()


@pytest.mark.parametrize("mode", ["oversized-length", "oversized-stream", "oversized-chunked"])
def test_smoke_refuses_oversized_body(tmp_path, mode):
    with synthetic_server(tmp_path, mode) as base:
        result = run_smoke(base, tmp_path / "receipt.json", "--timeout", "2", hard_timeout=4)
        assert result.returncode != 0
        assert "response body exceeds" in result.stderr
        assert not (tmp_path / "receipt.json").exists()


def test_smoke_rejects_truncated_asset_before_generating(tmp_path):
    dist = frontend(tmp_path)
    receipt = tmp_path / "receipt.json"
    with offline_server(tmp_path, dist) as upstream:
        with synthetic_server(tmp_path, "asset-truncated", upstream=upstream) as base:
            result = run_smoke(base, receipt)
            assert result.returncode != 0, result.stdout + result.stderr
            assert "response body truncated" in result.stderr
            log = (tmp_path / "synthetic-server.log").read_text()
            assert "GET /assets/app.js " in log
            assert "POST /api/jobs " not in log
            assert not receipt.exists()


@pytest.mark.parametrize("mode", ["asset-length", "asset-chunked", "asset-chunked-short-length",
                                 "asset-chunked-large-length"])
def test_smoke_accepts_complete_asset_framing(tmp_path, mode):
    dist = frontend(tmp_path)
    receipt = tmp_path / "receipt.json"
    with offline_server(tmp_path, dist) as upstream:
        with synthetic_server(tmp_path, mode, upstream=upstream) as base:
            result = run_smoke(base, receipt)
            assert result.returncode == 0, result.stdout + result.stderr
            response = json.loads(result.stdout)
            assert response["asset_count"] == 2
            assert response["job_status"] == "completed"
            assert response["generation_mode"] == "deterministic"
            assert json.loads(receipt.read_text())["job"]["status"] == "completed"


def test_smoke_rejects_chunked_asset_without_terminal_chunk(tmp_path):
    dist = frontend(tmp_path)
    receipt = tmp_path / "receipt.json"
    with offline_server(tmp_path, dist) as upstream:
        with synthetic_server(tmp_path, "asset-chunked-truncated", upstream=upstream) as base:
            result = run_smoke(base, receipt)
            assert result.returncode != 0
            assert "IncompleteRead" in result.stderr
            assert "POST /api/jobs " not in (tmp_path / "synthetic-server.log").read_text()
            assert not receipt.exists()


def serve_synthetic(port, mode, upstream=None):
    from http.client import HTTPConnection
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.parse import urlsplit

    class Handler(BaseHTTPRequestHandler):
        def forward(self):
            url = urlsplit(upstream)
            connection = HTTPConnection(url.hostname, url.port, timeout=5)
            try:
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                headers = {key: self.headers[key] for key in ("Content-Type", "Idempotency-Key")
                           if key in self.headers}
                connection.request(self.command, self.path, body=body or None, headers=headers)
                response = connection.getresponse()
                payload = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            finally:
                connection.close()

        def do_POST(self):
            self.forward()

        def do_GET(self):
            if upstream:
                if self.path != "/assets/app.js":
                    self.forward()
                    return
                payload = b'console.log("synthetic SPA");'
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                if mode.startswith("asset-chunked"):
                    self.send_header("Transfer-Encoding", "chunked")
                    if mode == "asset-chunked-short-length":
                        self.send_header("Content-Length", "1")
                    elif mode == "asset-chunked-large-length":
                        self.send_header("Content-Length", str(8 * 1024 * 1024 + 1))
                else:
                    self.send_header("Content-Length", "128" if mode == "asset-truncated" else str(len(payload)))
                self.end_headers()
                if mode.startswith("asset-chunked"):
                    for chunk in (payload[:10], payload[10:]):
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                    if mode != "asset-chunked-truncated":
                        self.wfile.write(b"0\r\n\r\n")
                else:
                    self.wfile.write(payload)
                return
            if self.path == "/api/health":
                body = json.dumps({"ok": True, "runtime": "single_process", "storage": "sqlite_wal",
                                   "job_workers": 2, "capacity": 16}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/" and mode.startswith("redirect-"):
                self.send_response(int(mode.split("-")[1]))
                self.send_header("Location", f"http://localhost:{port}/redirect-target")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if mode == "slow-headers":
                self.log_request(200)
                self.wfile.write(b"HTTP/1.1 200 OK\r\nX-Slow: ")
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                if mode == "oversized-length":
                    self.send_header("Content-Length", str(8 * 1024 * 1024 + 1))
                elif mode == "oversized-chunked":
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("Content-Length", "1")
                self.end_headers()
            try:
                if mode.startswith("slow-"):
                    for _ in range(500):
                        self.wfile.write(b"x")
                        self.wfile.flush()
                        time.sleep(0.02)
                elif mode in {"oversized-stream", "oversized-chunked"}:
                    for _ in range(129):
                        chunk = b"x" * 65536
                        self.wfile.write(b"10000\r\n" + chunk + b"\r\n" if mode == "oversized-chunked" else chunk)
                    if mode == "oversized-chunked":
                        self.wfile.write(b"0\r\n\r\n")
                else:
                    self.wfile.write(b"<html>synthetic response</html>")
            except (BrokenPipeError, ConnectionResetError):
                pass

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()


if __name__ == "__main__":
    assert sys.argv[1] == "--synthetic-server"
    serve_synthetic(int(sys.argv[2]), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
