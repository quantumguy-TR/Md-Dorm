"""Nexus salt okuma. Yazma yoktur. Kimlik `X-Nexus-Key` başlığındadır.

Sır URL'ye, günlük satırına ve hata metnine yazılmaz. OAuth2 ve mTLS yoktur.
Port 8800 kullanılmaz. Canlı Nexus çağrılmaz. Zaman aşımı 3 saniyedir.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from mdorm.constants import NEXUS_SURUM
from mdorm.errors import MdormError

_KARAR = re.compile(r"^[0-9a-f]{12}$")
_SABIT = frozenset(
    {
        "/health",
        "/api/decisions",
        "/api/rules/katalog",
        "/api/rules/actions",
        "/api/rules/dynamic",
    }
)
_YAZMA = ("/write", "/delete", "/update", "/publish")


def nexus_yolunu_dogrula(path: str) -> str:
    """`..` ve boş parça yolu reddedilir. Allowlist'ten önce çağrılır."""
    if not isinstance(path, str) or not path.startswith("/") or "\\" in path or "\x00" in path:
        raise MdormError("NEXUS", "Nexus yolu normal değil.", 403)
    if any(ord(char) < 32 for char in path):
        raise MdormError("NEXUS", "Nexus yolu normal değil.", 403)
    parts = path.split("/")
    if any(part in {"..", "."} for part in parts):
        raise MdormError("NEXUS", "Nexus yolu normal değil.", 403)
    return path


def nexus_yolu_izinli(path: str) -> bool:
    if path in _SABIT:
        return True
    if path.startswith("/api/decisions/"):
        return _KARAR.fullmatch(path.rsplit("/", 1)[-1]) is not None
    return False


def karar_kimligi(value: str) -> str:
    text = str(value or "").strip()
    if _KARAR.fullmatch(text) is None:
        raise MdormError("BICIM", "Nexus karar kimliği 12 onaltılık karakterdir.", 422)
    return text


class NexusClient:
    surum = NEXUS_SURUM

    def __init__(self, base_url: str, ttl_seconds: int | None = None, *, key: str = "", correlation_id: str = ""):
        parsed = urlparse(base_url)
        if parsed.username or parsed.password or parsed.query:
            raise MdormError("NEXUS", "Nexus adresi sır veya sorgu taşımaz.", 403)
        if parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise MdormError("NEXUS", "Nexus istemcisi bu pakette yalnız geri döngü fixtürüne gider.", 403)
        if parsed.port == 8800:
            raise MdormError("NEXUS", "8800 çalışan Nexus portudur. İstemci oraya gitmez.", 403)
        self.base_url = base_url.rstrip("/")
        self.ttl_seconds = ttl_seconds
        self._key = key
        self.correlation_id = correlation_id
        self._cache: dict[str, tuple[float, dict]] = {}
        self.kayitlar: list[dict] = []

    def _anahtar(self) -> str:
        if self._key:
            return self._key
        from mdorm.config import get_settings
        from mdorm.clm_gate import assert_secret_acl

        settings = get_settings()
        secret = settings.nexus_key.get_secret_value() if settings.nexus_key is not None else ""
        if secret:
            return secret
        file_name = settings.nexus_key_file
        if not file_name:
            raise MdormError("NEXUS", "Nexus anahtarı yok. Başlık gönderilmedi.", 403)
        path = Path(file_name)
        if not path.is_file():
            raise MdormError("NEXUS", "Nexus anahtarı yok. Başlık gönderilmedi.", 403)
        assert_secret_acl(path)
        raw = path.read_text(encoding="utf-8").strip()
        token = ""
        for line in raw.splitlines():
            if line.startswith("token="):
                token = line.split("=", 1)[1].strip()
        value = token or raw
        if not value or "\n" in value:
            raise MdormError("NEXUS", "Nexus anahtarı yok. Başlık gönderilmedi.", 403)
        return value

    def read(self, path: str) -> dict:
        path = nexus_yolunu_dogrula(path)
        if path.startswith("/v1") or any(token in path.lower() for token in _YAZMA):
            raise MdormError("NEXUS_YAZMA", "Nexus yazma yolu kapalıdır. /v1 öneki yoktur.", 403)
        if path.startswith("/api/decisions/") and not nexus_yolu_izinli(path):
            raise MdormError("BICIM", "Nexus karar kimliği 12 onaltılık karakterdir.", 422)
        if not nexus_yolu_izinli(path):
            raise MdormError("NEXUS", "Bu Nexus ucu kullanılan listede yok.", 403)
        key = self._anahtar()
        now = time.monotonic()
        if self.ttl_seconds is not None and path in self._cache:
            stored, payload = self._cache[path]
            if now - stored <= self.ttl_seconds:
                self.kayitlar.append({"yol": path, "onbellek": True})
                return {**payload, "onbellek": True}
        headers = {"X-Nexus-Key": key}
        if self.correlation_id:
            headers["X-Correlation-Id"] = self.correlation_id
        response = httpx.get(self.base_url + path, headers=headers, timeout=3)
        self.kayitlar.append({"yol": path, "durum": response.status_code, "onbellek": False})
        if response.status_code >= 400:
            raise MdormError("NEXUS", "Nexus fixtürü okunamadı.", response.status_code)
        payload = response.json()
        if self.ttl_seconds is not None:
            self._cache[path] = (now, payload)
        return {**payload, "onbellek": False, "yazma": False}

    def write(self, path: str, body: dict) -> None:
        raise MdormError("NEXUS_YAZMA", "Nexus yazma ucu çağrılmaz.", 403)
