"""Boş kapsamlı lokasyon ve organizasyon birimine sektör/firma ataması.

Atama dört göz ister. Kayıt kodu dışında kişisel veri taşınmaz.
Yalnız BT veya tum/tum açar ve onaylar. Açan kendi talebini onaylayamaz.
"""

from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.hesap import scope_pair
from mdorm.party import _new_id, submit_change_request
from mdorm.scope import has_tum
from mdorm.security import Principal

_TABLE = {"lokasyon": "location", "org": "org_unit"}


def envanter_oku(session: Session) -> dict:
    """Kapsamı boş kalan kodlar. Unvan ve kişi alanı seçilmez."""
    places = session.execute(
        text(
            """
            SELECT code FROM location
            WHERE cardinality(scope_sektor) = 0 AND cardinality(scope_firma) = 0
            ORDER BY code
            """
        )
    ).scalars()
    units = session.execute(
        text(
            """
            SELECT code FROM org_unit
            WHERE cardinality(scope_sektor) = 0 AND cardinality(scope_firma) = 0
            ORDER BY code
            """
        )
    ).scalars()
    location_codes = [str(code) for code in places]
    org_codes = [str(code) for code in units]
    return {
        "lokasyon_sayisi": len(location_codes),
        "lokasyon_kodlari": location_codes,
        "org_sayisi": len(org_codes),
        "org_kodlari": org_codes,
    }


def iste_bos_kapsam(session: Session, principal: Principal, tur: str, row_id: str, sektor: str, firma: str, now: datetime) -> dict:
    if not (principal.has("BT_YONETICISI") or has_tum(principal)):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    table = _TABLE.get(tur)
    if table is None:
        raise MdormError("KAPSAM", "Tür lokasyon veya org olmalıdır.", 422)
    sector, firm = scope_pair(sektor, firma)
    if sector == "tum":
        raise MdormError("KAPSAM", "Boş kayda tum atanmaz. Tek bir sektör ve firma verilir.", 422)
    row = session.execute(
        text(f"SELECT id, code, scope_sektor, scope_firma FROM {table} WHERE id = :id"),
        {"id": row_id},
    ).first()
    if row is None or list(row.scope_sektor or []) or list(row.scope_firma or []):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    request_id = _new_id()
    payload = {"bos_kapsam": True, "tur": tur, "kod": str(row.code), "sektor": sector, "firma": firm}
    session.execute(
        text(
            """
            INSERT INTO change_request (
              id, entity_type, entity_id, change_type, critical, payload, channel,
              requested_by, requested_by_position, last_modified_by, status,
              source, created_at, updated_at
            ) VALUES (
              :id, 'bos_kapsam', :entity, 2, false, :payload, 'UYGULAMA',
              :actor, :position, :actor, 'TASLAK',
              'KULLANICI', :now, :now
            )
            """
        ),
        {
            "id": request_id,
            "entity": row.id,
            "payload": Jsonb(payload),
            "actor": principal.sub,
            "position": principal.position_code,
            "now": now,
        },
    )
    submitted = submit_change_request(session, principal, request_id, now)
    return {"talep": request_id, "gorev": submitted["gorev"], "kod": str(row.code), "tur": tur}


def uygula_bos_kapsam(session: Session, request) -> dict:
    payload = request["payload"] or {}
    table = _TABLE.get(str(payload.get("tur") or ""))
    if table is None or not payload.get("sektor") or not payload.get("firma"):
        raise MdormError("KAPSAM", "Atama gövdesi eksik.", 422)
    row = session.execute(
        text(f"SELECT id, code, scope_sektor, scope_firma FROM {table} WHERE id = :id"),
        {"id": request["entity_id"]},
    ).first()
    if row is None or list(row.scope_sektor or []) or list(row.scope_firma or []):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    session.execute(
        text(
            f"""
            UPDATE {table}
               SET scope_sektor = :sektor, scope_firma = :firma
             WHERE id = :id
            """
        ),
        {"id": row.id, "sektor": [str(payload["sektor"])], "firma": [str(payload["firma"])]},
    )
    return {"durum": "ONAYLI", "entity_id": row.id, "code": str(row.code)}
