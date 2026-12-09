"""Sentetik süre kaydı. MDM-N-007. Üretim kapasitesi veya SLA kabulü değildir."""

from __future__ import annotations

import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.dis_kapi import kapat
from mdorm.errors import MdormError


def arama_olc(session: Session, sorgu: str) -> dict:
    metin = (sorgu or "").strip()
    if len(metin) < 2 or len(metin) > 80:
        raise MdormError("BICIM", "Arama ölçümü için kısa bir metin gerekir.", 422)
    bas = time.perf_counter()
    adet = session.execute(
        text("SELECT count(*) FROM party WHERE title_norm LIKE :q"),
        {"q": f"%{metin.casefold()}%"},
    ).scalar()
    ms = max(0, int((time.perf_counter() - bas) * 1000))
    session.execute(
        text(
            """
            INSERT INTO olcum_kaydi (id, tur, adet, ms, sentetik, olusturma)
            VALUES (md5(clock_timestamp()::text || :tur), :tur, :adet, :ms, true, clock_timestamp())
            """
        ),
        {"tur": "arama", "adet": int(adet or 0), "ms": ms},
    )
    return {"tur": "arama", "adet": int(adet or 0), "ms": ms, "sentetik": True}


def kapasite_kabulu() -> None:
    kapat("kapasite")
