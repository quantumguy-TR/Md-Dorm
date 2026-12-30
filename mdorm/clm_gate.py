"""CLM servis belirteci. Varsayılan kapalıdır. Belirteç yazdırılmaz."""

from __future__ import annotations

import hmac
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from mdorm.clm_acl import acl_is_private, read_windows_acl
from mdorm.config import Settings
from mdorm.errors import ConfigError
from mdorm.security import Principal

CLM_ALLOWED_PREFIXES = ("/api/v1/taraf",)


def _same(left: str, right: str) -> bool:
    raw_left = left.encode()
    raw_right = right.encode()
    if len(raw_left) != len(raw_right):
        hmac.compare_digest(raw_left, raw_left)
        return False
    return hmac.compare_digest(raw_left, raw_right)


def aday_gonderen_yolu(method: str, path: str) -> bool:
    """CLM aday rolü yalnız altın aday kuyruğunu kullanır."""
    text = path.split("?", 1)[0].rstrip("/") or "/"
    root = "/api/v1/taraf/altin-aday"
    if text != root and not text.startswith(root + "/"):
        return False
    return method in {"GET", "POST"}


def clm_path_allowed(path: str) -> bool:
    text = path.split("?", 1)[0]
    return any(text == prefix or text.startswith(prefix + "/") for prefix in CLM_ALLOWED_PREFIXES)


def assert_secret_acl(path: Path, reader=None) -> None:
    """Windows ACL veya Linux kip. Uymayan dosya okunmaz."""
    if reader is not None:
        owner, aces = reader(path)
        from mdorm.dosya_acl import _current_user_sid

        try:
            oturum = _current_user_sid()
        except OSError:
            oturum = ""
        ok, message = acl_is_private(owner, aces, oturum if oturum.upper().startswith("S-1-") else None)
        if not ok:
            raise ConfigError(message)
        return
    if os.name == "nt":
        try:
            owner, aces = read_windows_acl(path)
        except OSError:
            raise ConfigError("CLM servis sır dosyasının ACL'i okunamadı. Süreç açılmadı.") from None
        from mdorm.dosya_acl import _current_user_sid

        ok, message = acl_is_private(owner, aces, _current_user_sid())
        if not ok:
            raise ConfigError(message)
        return
    mode = path.stat().st_mode & 0o077
    if mode:
        raise ConfigError("CLM servis sır dosyası yalnız sahibi tarafından okunabilir.")


def _load_service_token(settings: Settings, enabled: bool, file_name: str | None, acl_reader, message: str) -> tuple[str, dict[str, str]]:
    if not enabled:
        return "", {}
    if settings.env != "DEV":
        raise ConfigError(message + " yalnız DEV ortamında açılır.")
    if not file_name:
        raise ConfigError(message + " dosyası yok. Belirteç kapalıdır.")
    path = Path(file_name)
    if not path.is_file():
        raise ConfigError(message + " dosyası yok. Belirteç kapalıdır.")
    assert_secret_acl(path, acl_reader)
    parsed = _parse(path.read_text(encoding="utf-8"))
    token = parsed.get("token") or ""
    if len(token) < 16:
        raise ConfigError(message + " dosyası eksik. Belirteç kapalıdır.")
    return token, parsed


def _principal_from(parsed: dict[str, str], *, sub: str, position: str, title: str, role: str) -> Principal:
    return Principal(
        sub=sub,
        position_code=position,
        position_title=title,
        roles=(role,),
        sektor=tuple(part for part in parsed.get("sektor", "").split(",") if part),
        firma=tuple(part for part in parsed.get("firma", "").split(",") if part),
    )


class ClmServiceGate:
    """Dosyadaki belirteç yalnız DEV'te ve açıkça açılırsa okunur."""

    def __init__(self, settings: Settings, acl_reader=None):
        self.enabled = False
        self._token = ""
        self.principal: Principal | None = None
        token, parsed = _load_service_token(
            settings,
            settings.clm_service_token_enabled,
            settings.clm_service_token_file,
            acl_reader,
            "CLM servis belirteci",
        )
        if not token:
            return
        self._token = token
        self.principal = _principal_from(parsed, sub="svc-clm", position="POZ-SVC-CLM", title="CLM okuyucu", role="CLM_OKUYUCU")
        self.enabled = True

    def __repr__(self) -> str:
        return f"ClmServiceGate(enabled={self.enabled})"

    def match(self, token: str) -> Principal | None:
        if not self.enabled or self.principal is None:
            return None
        if _same(token, self._token):
            return self.principal
        return None

    def same_secret(self, other) -> bool:
        if not self.enabled or not other.enabled:
            return False
        return _same(self._token, other._token)


class ClmDogrulayiciGate:
    """Doğrulama belirteci okuyucudan ayrı dosyadadır. Değeri yazdırılmaz."""

    def __init__(self, settings: Settings, acl_reader=None):
        self.enabled = False
        self._token = ""
        self.principal: Principal | None = None
        token, parsed = _load_service_token(
            settings,
            settings.clm_dogrulayici_token_enabled,
            settings.clm_dogrulayici_token_file,
            acl_reader,
            "CLM doğrulayıcı belirteci",
        )
        if not token:
            return
        self._token = token
        self.principal = _principal_from(
            parsed,
            sub="svc-clm-dogrulayici",
            position="POZ-SVC-CLM-DOGRULAYICI",
            title="CLM doğrulayıcı",
            role="CLM_DOGRULAYICI",
        )
        self.enabled = True

    def __repr__(self) -> str:
        return f"ClmDogrulayiciGate(enabled={self.enabled})"

    def match(self, token: str) -> Principal | None:
        if not self.enabled or self.principal is None:
            return None
        if _same(token, self._token):
            return self.principal
        return None


class NexusOkuyucuGate:
    """Nexus kalite özeti okuyucusu. İki uç (kalite özeti, KYB özeti), yalnız GET. Belirteç ayrı dosyadadır, değeri yazdırılmaz."""

    YOL = "/api/v1/kalite-ozeti"
    # 0.1.182: aynı okuyucu iş ortağı huni ve KYB risk özetini de okur (firma adı içerir).
    YOLLAR = ("/api/v1/kalite-ozeti", "/api/v1/kyb-ozeti")
    ROL = "NEXUS_KALITE_OKUYUCU"

    def __init__(self, settings: Settings, acl_reader=None):
        self.enabled = False
        self._token = ""
        self.principal: Principal | None = None
        token, _parsed = _load_service_token(
            settings,
            getattr(settings, "nexus_okuyucu_token_enabled", False),
            getattr(settings, "nexus_okuyucu_token_file", None),
            acl_reader,
            "Nexus okuyucu belirteci",
        )
        if not token:
            return
        self._token = token
        self.principal = Principal(
            sub="svc-nexus-kalite", position_code="POZ-SVC-NEXUS-KALITE", position_title="Nexus kalite okuyucu",
            roles=(self.ROL,), sektor=(), firma=(),
        )
        self.enabled = True

    def __repr__(self) -> str:
        return f"NexusOkuyucuGate(enabled={self.enabled})"

    def match(self, token: str) -> Principal | None:
        if not self.enabled or self.principal is None:
            return None
        if _same(token, self._token):
            return self.principal
        return None

    def same_secret(self, other) -> bool:
        if not self.enabled or not getattr(other, "enabled", False):
            return False
        return _same(self._token, other._token)


def nexus_okuyucu_yolu(method: str, path: str) -> bool:
    text = path.split("?", 1)[0].rstrip("/")
    return method in {"GET", "HEAD"} and text in NexusOkuyucuGate.YOLLAR


def dogrulama_yolu(method: str, path: str) -> bool:
    text = path.split("?", 1)[0].rstrip("/")
    if not text.startswith("/api/v1/taraf/"):
        return False
    if method == "GET" and text.endswith("/dogrulama/son"):
        return True
    return method == "POST" and text.endswith("/dogrulama")


class DailyCap:
    """Belirteç başına UTC gün sınırı. Belirteç değeri anahtar değildir."""

    def __init__(self, limit: int):
        self.limit = limit
        self._hits: dict[tuple[str, str], int] = {}

    def allow(self, key: str) -> bool:
        day = datetime.now(timezone.utc).date().isoformat()
        slot = (key, day)
        count = self._hits.get(slot, 0)
        if count >= self.limit:
            return False
        self._hits[slot] = count + 1
        return True


def _parse(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        found[key.strip().lower()] = value.strip()
    return found


class RateGate:
    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        recent = [stamp for stamp in self._hits.get(key, []) if now - stamp < self.window]
        if len(recent) >= self.limit:
            self._hits[key] = recent
            return False
        recent.append(now)
        self._hits[key] = recent
        return True
