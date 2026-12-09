"""Canlı uvicorn yüklemesi geçici dosyaya sınırdan fazlasını yazmaz."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _largest(folder: Path) -> int:
    biggest = 0
    if not folder.exists():
        return 0
    for path in folder.rglob("*"):
        if path.is_file():
            biggest = max(biggest, path.stat().st_size)
    return biggest


def test_uvicorn_content_length_erken_413(tmp_path: Path):
    port = _free_port()
    sink = tmp_path / "sink.bin"
    env = os.environ.copy()
    env["TMPDIR"] = str(tmp_path)
    env["TEMP"] = str(tmp_path)
    env["TMP"] = str(tmp_path)
    env["MDORM_UPLOAD_SINK"] = str(sink)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.upload_app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.time() + 8
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError(proc.stderr.read()[-400:] if proc.stderr else "sunucu kalkmadı")
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        size = 48 * 1024 * 1024
        header = (
            "POST /v1/sozlesmeler/x/belgeler HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            f"Content-Length: {size}\r\n"
            "Content-Type: application/pdf\r\n"
            "Connection: close\r\n\r\n"
        ).encode()
        sock.sendall(header)
        sock.sendall(b"%PDF-" + b"x" * 1024)
        sock.settimeout(5)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 20000:
            piece = sock.recv(4096)
            if not piece:
                break
            data += piece
        sock.close()
        status = data.split(b"\r\n", 1)[0]
        assert b" 413 " in status, data[:300]
        assert not sink.exists()
        assert _largest(tmp_path) < 8 * 1024 * 1024
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
