"""Geri döngü ve yasak port. Ölçüm ve SIEM aynı listeyi kullanır."""

from __future__ import annotations

from urllib.parse import urlparse

from mdorm.errors import MdormError

REFUSED_PORTS = frozenset({80, 443, 8000, 8800, 55432})


def require_loopback(url: str) -> int:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost"}:
        raise MdormError("AG", "Adres geri döngüde değil. İstek gönderilmedi.", 403)
    if parsed.port is None:
        raise MdormError("AG", "Port açık yazılmalıdır.", 403)
    if parsed.port in REFUSED_PORTS:
        raise MdormError("AG", "Bu port mevcut uygulamalara aittir. İstek gönderilmedi.", 403)
    return parsed.port


def require_configured_port(url: str, allowed_port: int | None) -> int:
    if allowed_port is None:
        raise MdormError("AG", "Sentetik SIEM portu yapılandırılmadı. Gönderilmedi.", 403)
    port = require_loopback(url)
    if port != int(allowed_port):
        raise MdormError("AG", "Port yapılandırılan sentetik uçla aynı değil.", 403)
    return port
