"""Yükleme sınırı ASGI katmanında. Geçici dosyaya sınırdan fazlası yazılmaz."""

from __future__ import annotations

import json

from mdorm.belge import MAX_BYTES, UPLOAD_FRAME

_LIMIT = MAX_BYTES + UPLOAD_FRAME


def _limited_path(scope: dict) -> bool:
    if scope.get("type") != "http" or scope.get("method") not in {"POST", "PUT", "PATCH"}:
        return False
    path = scope.get("path") or ""
    return path.endswith("/belgeler") or path.endswith("/belge")


def _content_length(scope: dict) -> int | None:
    for key, value in scope.get("headers") or []:
        if key.lower() == b"content-length":
            try:
                return int(value.decode())
            except ValueError:
                return -1
    return None


async def _send_json(send, status: int, kod: str, mesaj: str) -> None:
    body = json.dumps({"kod": kod, "mesaj": mesaj, "ayrintilar": {}}, ensure_ascii=True).encode("ascii")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body, "more_body": False})


class UploadLimitMiddleware:
    """Content-Length büyükse gövde okunmaz. Akış sınırı aşılırsa uygulama çağrılmaz."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if not _limited_path(scope):
            await self.app(scope, receive, send)
            return
        declared = _content_length(scope)
        if declared is not None and (declared < 0 or declared > _LIMIT):
            await _send_json(send, 413 if declared >= 0 else 400, "BELGE", "Belge boyutu sınırı dışında.")
            return
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                continue
            piece = message.get("body") or b""
            total += len(piece)
            if total > _LIMIT:
                await _send_json(send, 413, "BELGE", "Belge boyutu sınırı dışında.")
                return
            if piece:
                chunks.append(piece)
            if not message.get("more_body", False):
                break
        payload = b"".join(chunks)
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)
