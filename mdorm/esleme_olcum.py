"""Mükerrer eşleme eşiklerinin gerçek veriyle ölçümü (Eksikler 1. grup, 13 Aralık 2026).

Yalnız okur, hiçbir şey yazmaz; çıktı yalnız sayıdır (unvan ve numara dönmez).

Doğru eşler (aynı varlık): ara tablodaki aynı vergi/kimlik numarasının farklı
yazılmış unvanları. Zor yanlış eşler (farklı varlık): her örnek kaydın, farklı
kimlik numaralı en yakın unvan komşusu. Her eşik için doğru eşlerin ne kadarının
yakalandığı ve zor yanlış eşlerin ne kadarının eşiği geçtiği raporlanır.
Öneri: otomatik öneri eşiği = yanlış eş oranı en çok %1 olan en düşük eşik;
inceleme eşiği = doğru eşlerin en az %95'ini yakalayan en yüksek eşik.
Bunlar öneridir; kararı Veri Konseyi verir.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

ESIKLER = tuple(round(0.30 + 0.05 * i, 2) for i in range(14))  # 0.30 ... 0.95
YANLIS_TAVAN = 0.01
YAKALAMA_TABANI = 0.95


def _dogru_esler(session: Session, tur: str, azami: int) -> list[float]:
    alan = "vkn" if tur == "TUZEL" else "tckn"
    rows = session.execute(
        text(
            f"""
            WITH ayri AS (
              SELECT DISTINCT {alan} AS kimlik, unvan_norm
              FROM aktarim_satir
              WHERE {alan} <> '' AND unvan_norm <> '' AND (tur = :tur OR tur = '')
            ), cift AS (
              SELECT a.kimlik, a.unvan_norm AS sol, b.unvan_norm AS sag,
                     row_number() OVER (PARTITION BY a.kimlik ORDER BY a.unvan_norm, b.unvan_norm) AS sira
              FROM ayri a JOIN ayri b ON a.kimlik = b.kimlik AND a.unvan_norm < b.unvan_norm
            )
            SELECT similarity(sol, sag) FROM cift WHERE sira = 1 ORDER BY kimlik LIMIT :n
            """
        ),
        {"tur": tur, "n": azami},
    ).all()
    return [float(r[0]) for r in rows]


def _zor_yanlis_esler(session: Session, tur: str, azami: int) -> list[float]:
    alan = "VKN" if tur == "TUZEL" else "TCKN"
    rows = session.execute(
        text(
            """
            WITH ornek AS (
              SELECT p.id, p.title_norm, i.id_value
              FROM party p JOIN party_identifier i ON i.party_id = p.id AND i.active AND i.id_type = :alan
              WHERE p.party_type = :tur AND p.title_norm <> ''
              ORDER BY md5(p.id) LIMIT :n
            )
            SELECT (
              SELECT similarity(o.title_norm, q.title_norm)
              FROM party q JOIN party_identifier j ON j.party_id = q.id AND j.active AND j.id_type = :alan
              WHERE q.party_type = :tur AND q.id <> o.id AND j.id_value <> o.id_value
              ORDER BY q.title_norm <-> o.title_norm
              LIMIT 1
            ) FROM ornek o
            """
        ),
        {"tur": tur, "alan": alan, "n": azami},
    ).all()
    return [float(r[0]) for r in rows if r[0] is not None]


def _oran(degerler: list[float], esik: float) -> float:
    return round(sum(1 for d in degerler if d >= esik) / len(degerler), 4) if degerler else 0.0


def tablo(dogru: list[float], yanlis: list[float]) -> dict:
    satirlar = [{"esik": e, "yakalanan_dogru": _oran(dogru, e), "gecen_yanlis": _oran(yanlis, e)} for e in ESIKLER]
    oto = next((s["esik"] for s in satirlar if s["gecen_yanlis"] <= YANLIS_TAVAN), None)
    inceleme = max((s["esik"] for s in satirlar if s["yakalanan_dogru"] >= YAKALAMA_TABANI), default=None)
    return {
        "dogru_es": len(dogru),
        "zor_yanlis_es": len(yanlis),
        "satirlar": satirlar,
        "oneri": {"otomatik_oneri_esigi": oto, "inceleme_esigi": inceleme,
                  "kural": f"otomatik: geçen yanlış <= {YANLIS_TAVAN}; inceleme: yakalanan doğru >= {YAKALAMA_TABANI}"},
    }


def olc(session: Session, *, azami: int = 5000) -> dict:
    session.execute(text("SET TRANSACTION READ ONLY"))
    sonuc = {}
    for tur in ("TUZEL", "GERCEK"):
        sonuc[tur] = tablo(_dogru_esler(session, tur, azami), _zor_yanlis_esler(session, tur, azami))
    session.rollback()
    return sonuc
