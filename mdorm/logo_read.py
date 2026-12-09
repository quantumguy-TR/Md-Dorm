"""Logo okuma sözleşmesi. Canlı veritabanı ve varsayılan kimlik bilgisi yoktur. MDM-I-003.

59b LDDS eki yok. Eşleme satırı gelmeden okuma yapılmaz.
"""

from __future__ import annotations

import re

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.party import _new_id
from mdorm.security import Principal

_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|truncate|grant|copy|execute|call)\b", re.IGNORECASE)


def save_mapping(session: Session, principal: Principal, source_object: str, source_field: str, mdorm_field: str) -> dict:
    if not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "Logo eşlemesini veri platformu yazar.", 403)
    if not source_object or not source_field or not mdorm_field:
        raise MdormError("LDDS", "Kaynak nesne, kaynak alan ve MDORM alanı zorunlu. 59b'den sütun uydurulmadı.", 422)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO logo_field_map (id, source_object, source_field, mdorm_field, example)
            VALUES (:id, :obj, :field, :target, true)
            """
        ),
        {"id": row_id, "obj": source_object, "field": source_field, "target": mdorm_field},
    )
    return {"id": row_id, "example": True}


def save_fixture(session: Session, principal: Principal, kind: str, name: str, payload: dict) -> dict:
    if not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "Sentetik Logo fixtürünü veri platformu yazar.", 403)
    if kind not in {"SQL", "REST"}:
        raise MdormError("LOGO", "Fixtür türü SQL veya REST olmalıdır.", 422)
    row_id = _new_id()
    session.execute(
        text("INSERT INTO logo_fixture (id, kind, name, payload, example) VALUES (:id, :kind, :name, :payload, true)"),
        {"id": row_id, "kind": kind, "name": name, "payload": Jsonb(payload)},
    )
    return {"id": row_id, "example": True}


def read_sql(session: Session, source_object: str, statement: str, fixture_name: str) -> dict:
    text_sql = re.sub(r"\s+", " ", (statement or "").strip())
    allowed = re.fullmatch(rf"select [A-Za-z0-9_,* ]+ from {re.escape(source_object)}", text_sql, flags=re.IGNORECASE)
    if not allowed or _FORBIDDEN.search(text_sql) or any(token in text_sql.lower() for token in (" into ", " openrowset", " with ", " exec", " xp_")):
        raise MdormError("LOGO_YAZMA", "İfade sabit SELECT kalıbında değil. Canlı SQL çalıştırılmaz.", 403)
    mapped = session.execute(
        text("SELECT source_field, mdorm_field FROM logo_field_map WHERE source_object = :obj"),
        {"obj": source_object},
    ).mappings().all()
    if not mapped:
        raise MdormError("KATALOG_YOK", "LDDS eşlemesi yok. Sütun adı uydurulmadı.", 409)
    fixture = session.execute(
        text("SELECT payload, example FROM logo_fixture WHERE kind = 'SQL' AND name = :name"),
        {"name": fixture_name},
    ).one_or_none()
    if fixture is None or not fixture.example:
        raise MdormError("FIXTUR_YOK", "Sentetik SQL fixtürü yok. Canlı Logo sorgusu yok.", 404)
    return {
        "satirlar": fixture.payload,
        "esleme": [dict(row) for row in mapped],
        "canli": False,
        "kimlik": None,
        "ornek": True,
    }


def read_rest(session: Session, fixture_name: str) -> dict:
    fixture = session.execute(
        text("SELECT payload, example FROM logo_fixture WHERE kind = 'REST' AND name = :name"),
        {"name": fixture_name},
    ).one_or_none()
    if fixture is None:
        raise MdormError("FIXTUR_YOK", "Sentetik REST fixtürü yok. Varsayılan adres ve parola yoktur.", 404)
    return {"govde": fixture.payload, "canli": False, "kimlik": None, "ornek": bool(fixture.example)}
