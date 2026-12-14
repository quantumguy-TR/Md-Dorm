"""Maliyet tasarımı kataloğu (0.1.172).

Kaynak: "Grup Maliyet Tekniği ve Kontrol Yapısı Tasarımı: Canlı + Öngörücü Maliyet" (not 71, 5 Kasım 2026)
ve Satış Fiyat Bileşenleri formülü. Katalog yapıyı tanımlar, tutar taşımaz. R-MAL kuralları burada
katalog satırıdır; kural motorunda çalışmazlar (eşikler Finans teyidi bekler, DMN tasarımı yoktur).

Tablo yalnız eklenir: bir öğenin yeni hâli aynı kodla daha büyük sürüm olarak eklenir.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

VERI = Path(__file__).resolve().parent / "data" / "maliyet_tasarim.json"

TURLER = (
    ("KATMAN", "Maliyet katmanları"),
    ("SAPMA", "Canlı maliyet: sapma türleri ve dönem kilidi"),
    ("FIYAT", "Fiyatlama ağacı"),
    ("ANA_VERI", "Maliyet ana verisi ve sahipleri"),
    ("KURAL", "R-MAL kuralları (katalog, kural motorunda çalışmaz)"),
    ("IS_KOLU", "İş kollarına göre maliyet nesnesi ve yöntem"),
    ("KPI", "Göstergeler"),
    ("GEREKSINIM", "ERP maliyet gereksinimleri"),
    ("KARAR", "Karar bekleyenler (DDK / ERP Komitesi)"),
)

# Ana veri > Maliyet ekranındaki öğe -> o öğede sayılan tasarım türleri
OGE_TURU = {
    "Canlı Maliyet": ("KATMAN", "SAPMA", "ANA_VERI", "KURAL"),
    "Fiyatlama Ağacı": ("FIYAT",),
}


def tohum() -> list[dict]:
    return json.loads(VERI.read_text(encoding="utf-8"))["satirlar"]


def tohumla(session, now: datetime, kaydeden: str = "yerel-komut:maliyet-tasarim") -> dict:
    """Eksik kodları 1. sürüm olarak ekler; var olana dokunmaz. Yeniden çalıştırmak güvenlidir."""
    var = {r[0] for r in session.execute(text("SELECT DISTINCT kod FROM maliyet_tasarim")).all()}
    eklenen = 0
    for satir in tohum():
        if satir["kod"] in var:
            continue
        session.execute(
            text(
                """
                INSERT INTO maliyet_tasarim
                  (id, kod, surum, tur, ust_kod, sira, ad, aciklama, sahip, ayrinti, kaynak, durum, kaydeden, kayit_zamani)
                VALUES (:id, :kod, 1, :tur, :ust_kod, :sira, :ad, :aciklama, :sahip, CAST(:ayrinti AS jsonb),
                        :kaynak, 'TASLAK', :kaydeden, :now)
                """
            ),
            {
                "id": f"{satir['kod']}@1",
                "kod": satir["kod"],
                "tur": satir["tur"],
                "ust_kod": satir.get("ust_kod", ""),
                "sira": int(satir.get("sira", 0)),
                "ad": satir["ad"],
                "aciklama": satir.get("aciklama", ""),
                "sahip": satir.get("sahip", ""),
                "ayrinti": json.dumps(satir.get("ayrinti", {}), ensure_ascii=False),
                "kaynak": satir["kaynak"],
                "kaydeden": kaydeden,
                "now": now,
            },
        )
        eklenen += 1
    return {"katalog": len(tohum()), "eklenen": eklenen, "zaten_var": len(var)}


def guncel(session) -> list[dict]:
    """Her kodun en büyük sürümü; kaldırılanlar hariç."""
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (kod) kod, surum, tur, ust_kod, sira, ad, aciklama, sahip, ayrinti, kaynak, durum
            FROM maliyet_tasarim
            ORDER BY kod, surum DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows if r["durum"] != "KALDIRILDI"]


def sayilar(session) -> dict[str, int]:
    sayi: dict[str, int] = {}
    for satir in guncel(session):
        sayi[satir["tur"]] = sayi.get(satir["tur"], 0) + 1
    return sayi


def oge_sayilari(session) -> dict[str, int]:
    sayi = sayilar(session)
    return {oge: sum(sayi.get(t, 0) for t in turler) for oge, turler in OGE_TURU.items()}


def gruplar(session) -> list[dict]:
    satirlar = guncel(session)
    sonuc = []
    for tur, baslik in TURLER:
        grup = sorted((s for s in satirlar if s["tur"] == tur), key=lambda s: (s["sira"], s["kod"]))
        if tur == "FIYAT":
            grup = _agac(grup)
        sonuc.append({"tur": tur, "baslik": baslik, "satirlar": grup})
    return sonuc


def _agac(satirlar: list[dict]) -> list[dict]:
    """Fiyat bileşenlerini kökten yaprağa sıralar ve derinlik ekler."""
    cocuk: dict[str, list[dict]] = {}
    kodlar = {s["kod"] for s in satirlar}
    for s in satirlar:
        ust = s["ust_kod"] if s["ust_kod"] in kodlar else ""
        cocuk.setdefault(ust, []).append(s)
    sonuc: list[dict] = []

    def gez(ust: str, derinlik: int) -> None:
        for s in cocuk.get(ust, []):
            sonuc.append({**s, "derinlik": derinlik})
            gez(s["kod"], derinlik + 1)

    gez("", 0)
    return sonuc
