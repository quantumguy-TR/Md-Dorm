"""SIEM dışa aktarımı. Sentetik uç. Sır ve kimlik değeri taşınmaz. MDM-N-013."""

from __future__ import annotations

import json

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.present import mask

_SECRET_KEYS = {"password", "secret", "token", "authorization", "iban", "tckn", "email", "id_value", "client_secret"}


def redact(value):
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in _SECRET_KEYS:
                cleaned[key] = mask(str(item)) if item is not None else None
            else:
                cleaned[key] = redact(item)
        return cleaned
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return value
    return value


def export_audit(session: Session, limit: int = 50) -> dict:
    if limit < 1 or limit > 200:
        raise MdormError("SIEM", "Aktarım sınırı 1 ile 200 arasındadır.", 422)
    rows = session.execute(
        text(
            """
            SELECT seq, at, actor, actor_position_code, action, object_ref, detail
            FROM audit_log ORDER BY seq DESC LIMIT :limit
            """
        ),
        {"limit": limit},
    ).mappings()
    events = []
    for row in rows:
        detail = redact(row["detail"]) if isinstance(row["detail"], dict) else {}
        events.append(
            {
                "seq": row["seq"],
                "at": row["at"].isoformat(),
                "actor": row["actor"],
                "position": row["actor_position_code"],
                "action": row["action"],
                "object_ref": row["object_ref"],
                "detail": detail,
            }
        )
    return {"olaylar": events, "sayi": len(events), "hedef": "sentetik"}


def deliver(session: Session, payload: dict, endpoint: str | None, now, allowed_port: int | None) -> dict:
    """Yalnız yapılandırılan geri döngü portu. 2xx dışında teslim sayılmaz. Yönlendirme izlenmez."""
    from mdorm.netguard import require_configured_port

    safe = redact(payload)
    blob = json.dumps(safe, ensure_ascii=False).encode("utf-8")
    if endpoint is None:
        return {"durum": "YEREL", "bayt": len(blob), "canli": False}
    require_configured_port(endpoint, allowed_port)
    try:
        response = httpx.post(
            endpoint,
            content=blob,
            headers={"content-type": "application/json"},
            timeout=3,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError as exc:
        _retry(session, len(safe.get("olaylar") or []), now)
        return {"durum": "YENIDEN", "deneme": 1, "canli": False, "neden": type(exc).__name__}
    if response.status_code < 200 or response.status_code >= 300:
        _retry(session, len(safe.get("olaylar") or []), now)
        return {"durum": "YENIDEN", "http": response.status_code, "deneme": 1, "canli": False}
    return {"durum": "GONDERILDI", "http": response.status_code, "canli": False}


def _retry(session: Session, count: int, now) -> None:
    from mdorm.party import _outbox

    _outbox(session, "siem.export.retry", "audit", {"sayi": count}, "siem", now)
