"""GS1 GTIN sağlama hanesi. Önek kodda yoktur. STD-038 atıfı tasarım paketi §3.2 F-005."""

from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.party import _new_id
from mdorm.security import Principal

_LENGTHS = {8, 12, 13, 14}


def gtin_check_digit(body: str) -> str:
    if not body.isdigit():
        raise MdormError("GTIN", "GTIN gövdesi rakam olmalıdır.", 422)
    total = 0
    for index, char in enumerate(reversed(body)):
        total += int(char) * (3 if index % 2 == 0 else 1)
    return str((10 - (total % 10)) % 10)


def gtin_gecerli(value: str) -> bool:
    if not re.fullmatch(r"\d{8}|\d{12}|\d{13}|\d{14}", value or ""):
        return False
    return value[-1] == gtin_check_digit(value[:-1])


def validate_gtin(value: str) -> dict:
    if not re.fullmatch(r"\d+", value or ""):
        raise MdormError("GTIN", "GTIN rakam olmalıdır.", 422)
    if len(value) not in _LENGTHS:
        raise MdormError("GTIN", "GTIN uzunluğu 8, 12, 13 veya 14 olmalıdır. Başka uzunluk için değer uydurulmadı.", 422)
    if not gtin_gecerli(value):
        raise MdormError("GTIN", "GTIN sağlama hanesi tutmuyor.", 422)
    return {"gtin": value, "gecerli": True}


def configure_prefix(session: Session, principal: Principal, prefix: str, item_width: int, note: str) -> dict:
    if not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "GTIN önekini veri platformu yazar.", 403)
    if not re.fullmatch(r"\d{3,10}", prefix or ""):
        raise MdormError("GTIN", "Önek 3 ile 10 rakamdır. GS1 şirket öneki bu pakette yok.", 422)
    if not isinstance(item_width, int) or isinstance(item_width, bool):
        raise MdormError("GTIN", "Öğe genişliği açık tamsayı olmalıdır.", 422)
    if len(prefix) + item_width + 1 not in _LENGTHS:
        raise MdormError("GTIN", "Önek ve öğe genişliği standart GTIN uzunluğuna oturmuyor.", 422)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO gtin_prefix (id, prefix, item_width, example, note)
            VALUES (:id, :prefix, :width, true, :note)
            """
        ),
        {"id": row_id, "prefix": prefix, "width": item_width, "note": note or "ÖRNEK önek. GS1 şirket öneki verilmedi."},
    )
    return {"id": row_id, "example": True}


def assign_gtin(session: Session, principal: Principal, product_id: str, prefix: str, now) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "GTIN atamasını veri sorumlusu ister.", 403)
    row = session.execute(
        text("SELECT item_width, example FROM gtin_prefix WHERE prefix = :prefix"),
        {"prefix": prefix},
    ).one_or_none()
    if row is None:
        raise MdormError("PARAMETRE_YAPILANDIRILMADI", "GTIN öneki yapılandırılmadı. Önek uydurulmadı.", 409)
    from mdorm.anaveri import require_approved

    require_approved(session, "product", product_id, frozenset({"ONAYLI"}))
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:prefix))"), {"prefix": "gtin:" + prefix})
    current = session.execute(
        text("SELECT COUNT(*) FROM gtin_assignment WHERE prefix = :prefix"),
        {"prefix": prefix},
    ).scalar()
    serial_number = int(current)
    width = int(row.item_width)
    if serial_number >= 10**width:
        raise MdormError("GTIN", "Örnek önek aralığı doldu. Yeni aralık uydurulmadı.", 409)
    serial = str(serial_number).zfill(width)
    body = prefix + serial
    gtin = body + gtin_check_digit(body)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO gtin_assignment (id, product_id, gtin, prefix, serial, example, created_at)
            VALUES (:id, :product, :gtin, :prefix, :serial, :example, :now)
            """
        ),
        {"id": row_id, "product": product_id, "gtin": gtin, "prefix": prefix, "serial": serial, "example": bool(row.example), "now": now},
    )
    return {"id": row_id, "gtin": gtin, "example": True, "gecerli": gtin_gecerli(gtin)}
