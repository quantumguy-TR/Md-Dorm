"""Ürün teknik bilgisi (0.1.175).

Kaynak: ürün sahibi birimin teknik bilgi formları (TDS) ve güvenlik bilgi formları (GBF). İlk veri
Klor-Alkali'nin dört ürünüdür (Logo 702, K01 kodları; 24.12.2026 belgeleri).

Ürün Logo kart koduyla (firma içinde) anılır. Asıl ürün kaydı (``product``) açılmışsa ekranda bağ
gösterilir; açılmamışsa satırlar yine durur. Taşıma tehlikesi burada katalog satırıdır:
``product_hazard`` tablosuna yazılmaz, çünkü o yol onaylı ürün kaydı ve teyitli HAZARD_CLASS
kataloğu ister. KURAL satırları kural motorunda çalışmaz; tasarım önerisidir.

Tablo yalnız eklenir: bir satırın yeni hâli aynı anahtarla daha büyük sürüm olarak eklenir.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

VERI = Path(__file__).resolve().parent / "data" / "urun_teknik.json"

TURLER = (
    ("KIMLIK", "Kimyasal kimlik"),
    ("TEHLIKE", "Taşıma tehlikesi"),
    ("SPEK", "Spesifikasyon"),
    ("BELGE", "Belgeler"),
    ("KURAL", "Kural önerileri (kural motorunda çalışmaz)"),
)


def tohum() -> list[dict]:
    return json.loads(VERI.read_text(encoding="utf-8"))["satirlar"]


def _id(satir: dict, surum: int) -> str:
    return f"{satir['firma']}:{satir['urun_kodu']}:{satir['anahtar']}@{surum}"


def tohumla(session, now: datetime, kaydeden: str = "yerel-komut:urun-teknik") -> dict:
    """Eksik anahtarları 1. sürüm olarak ekler; var olana dokunmaz. Yeniden çalıştırmak güvenlidir."""
    var = {
        (r[0], r[1], r[2])
        for r in session.execute(text("SELECT DISTINCT firma, urun_kodu, anahtar FROM urun_teknik")).all()
    }
    eklenen = 0
    satirlar = tohum()
    for satir in satirlar:
        if (satir["firma"], satir["urun_kodu"], satir["anahtar"]) in var:
            continue
        session.execute(
            text(
                """
                INSERT INTO urun_teknik
                  (id, firma, urun_kodu, anahtar, surum, tur, sira, ad, ayrinti, kaynak, durum, kaydeden, kayit_zamani)
                VALUES (:id, :firma, :urun_kodu, :anahtar, 1, :tur, :sira, :ad, CAST(:ayrinti AS jsonb),
                        :kaynak, 'TASLAK', :kaydeden, :now)
                """
            ),
            {
                "id": _id(satir, 1),
                "firma": satir["firma"],
                "urun_kodu": satir["urun_kodu"],
                "anahtar": satir["anahtar"],
                "tur": satir["tur"],
                "sira": int(satir.get("sira", 0)),
                "ad": satir["ad"],
                "ayrinti": json.dumps(satir.get("ayrinti", {}), ensure_ascii=False),
                "kaynak": satir["kaynak"],
                "kaydeden": kaydeden,
                "now": now,
            },
        )
        eklenen += 1
    urunler = {(s["firma"], s["urun_kodu"]) for s in satirlar}
    return {"katalog": len(satirlar), "urun": len(urunler), "eklenen": eklenen, "zaten_var": len(var)}


def guncel(session) -> list[dict]:
    """Her anahtarın en büyük sürümü; kaldırılanlar hariç."""
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (firma, urun_kodu, anahtar)
                   firma, urun_kodu, anahtar, surum, tur, sira, ad, ayrinti, kaynak, durum
            FROM urun_teknik
            ORDER BY firma, urun_kodu, anahtar, surum DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows if r["durum"] != "KALDIRILDI"]


def _asil_kayit(session, kodlar: list[str]) -> dict[str, dict]:
    """Logo koduyla açılmış asıl ürün kaydı ve ona yazılmış taşıma tehlikeleri."""
    if not kodlar:
        return {}
    urunler = session.execute(
        text("SELECT id, code, status FROM product WHERE code = ANY(:kodlar) AND valid_to IS NULL"),
        {"kodlar": kodlar},
    ).mappings().all()
    sonuc = {u["code"]: {"id": u["id"], "durum": u["status"], "tehlike": []} for u in urunler}
    if sonuc:
        tehlikeler = session.execute(
            text("SELECT p.code, h.un_number FROM product_hazard h JOIN product p ON p.id = h.product_id WHERE p.code = ANY(:kodlar)"),
            {"kodlar": list(sonuc)},
        ).all()
        for kod, un in tehlikeler:
            sonuc[kod]["tehlike"].append(un)
    return sonuc


def urunler(session) -> list[dict]:
    """Ürün başına gruplanmış güncel satırlar; asıl kayıt bağıyla."""
    satirlar = guncel(session)
    gruplar: dict[tuple[str, str], dict] = {}
    for s in satirlar:
        g = gruplar.setdefault(
            (s["firma"], s["urun_kodu"]),
            {"firma": s["firma"], "urun_kodu": s["urun_kodu"], "ad": s["urun_kodu"], "ayrinti": {}, "durum": s["durum"], "turler": {}},
        )
        if s["tur"] == "URUN":
            g["ad"] = s["ad"]
            g["ayrinti"] = s["ayrinti"]
            g["durum"] = s["durum"]
        else:
            g["turler"].setdefault(s["tur"], []).append(s)
    asil = _asil_kayit(session, sorted({k for _, k in gruplar}))
    sonuc = []
    for (_firma, kod), g in sorted(gruplar.items()):
        g["asil"] = asil.get(kod)
        g["bolumler"] = [
            {"tur": tur, "baslik": baslik, "satirlar": sorted(g["turler"].get(tur, []), key=lambda s: (s["sira"], s["anahtar"]))}
            for tur, baslik in TURLER
            if g["turler"].get(tur)
        ]
        sonuc.append(g)
    return sonuc


def sayi(session) -> int:
    return len({(s["firma"], s["urun_kodu"]) for s in guncel(session)})
