"""Mükerrer eşleme eşikleri (0.1.160, 14 Aralık 2026 kullanıcı kararı).

Eşikler `esleme_esik` tablosundan okunur; tablo yalnız göçle büyür, uygulama yazmaz.
Ölçü pg_trgm similarity'dir (normalize unvan), 0.1.159 ölçümüyle aynı ölçek.
Tüzel kişide: benzerlik >= otomatik ise OTOMATIK_ONERI, >= inceleme ise INCELEME,
altı ESLESME_YOK. Otomatik öneri birleştirme değildir; kararı insan verir.
Gerçek kişide unvan benzerliği kullanılmaz: sonuç her zaman KIMLIK_GEREKIR.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.turkish import normalize_title

TURLER = ("TUZEL", "GERCEK")


def guncel(session: Session) -> dict[str, dict]:
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (tur) id, tur, olcu, otomatik, inceleme, yalniz_kimlik, karar_kaynagi, zaman
            FROM esleme_esik ORDER BY tur, zaman DESC, id DESC
            """
        )
    ).mappings()
    sonuc: dict[str, dict] = {}
    for row in rows:
        sonuc[row["tur"]] = {
            "kimlik": row["id"],
            "olcu": row["olcu"],
            "otomatik": float(row["otomatik"]) if row["otomatik"] is not None else None,
            "inceleme": float(row["inceleme"]) if row["inceleme"] is not None else None,
            "yalniz_kimlik": bool(row["yalniz_kimlik"]),
            "karar_kaynagi": row["karar_kaynagi"],
            "zaman": row["zaman"].isoformat(),
        }
    return sonuc


def _esik(session: Session, tur: str) -> dict:
    if tur not in TURLER:
        raise MdormError("BICIM", "Tür TUZEL ya da GERCEK olmalıdır.", 422)
    esik = guncel(session).get(tur)
    if esik is None:
        raise MdormError("PARAMETRE_KATALOGU_YOK", "Mükerrer eşikleri yapılandırılmadı. Otomatik karar yok.", 409)
    return esik


def siniflandir(esik: dict, benzerlik: float | None) -> str:
    if esik["yalniz_kimlik"]:
        return "KIMLIK_GEREKIR"
    if benzerlik is None:
        return "ESLESME_YOK"
    if benzerlik >= esik["otomatik"]:
        return "OTOMATIK_ONERI"
    if benzerlik >= esik["inceleme"]:
        return "INCELEME"
    return "ESLESME_YOK"


def benzerlik(session: Session, sol: str, sag: str) -> float:
    a, b = normalize_title(sol or ""), normalize_title(sag or "")
    if not a or not b:
        return 0.0
    deger = session.execute(text("SELECT similarity(CAST(:a AS text), CAST(:b AS text))"), {"a": a, "b": b}).scalar()
    return round(float(deger or 0.0), 4)


def karar(session: Session, tur: str, sol: str, sag: str) -> dict:
    esik = _esik(session, tur)
    if esik["yalniz_kimlik"]:
        return {"tur": tur, "benzerlik": None, "karar": "KIMLIK_GEREKIR", "esik_kimlik": esik["kimlik"]}
    puan = benzerlik(session, sol, sag)
    return {"tur": tur, "benzerlik": puan, "karar": siniflandir(esik, puan), "esik_kimlik": esik["kimlik"]}
