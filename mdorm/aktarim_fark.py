"""Toplu aktarımda fark kipi (0.1.173). Kaynaktan yeni bir döküm geldiğinde bütün satırları
yeniden incelemeye sokmak yerine yalnız yeni ve değişen satırları ara tabloya yazar.

- Aynı satır daha önce yüklenmişse (aynı firma, aynı anahtar, aynı içerik) yazılmaz: önceki satırın
  durumu, düzeltmesi ve terfisi olduğu gibi kalır.
- Satır kaynakta değişmişse yeni satır yazılır. Önceki satır kimsenin dokunmadığı bir bekleyen
  satırsa (TEMIZ ya da SORUNLU, düzelten yok) ATLANDI olur, çünkü yerini yeni hâli alır. Önceki satır
  asıl kayda geçmişse ya da biri düzeltmişse ona dokunulmaz; yeni satıra KAYNAKTA_DEGISTI işareti
  konur ve ana veri birimi iki hâli karşılaştırır.
- Önceki yüklemede olup yeni dökümde olmayan satırlar yalnız sayılır, hiçbir şey silinmez.

Kimlik değerleri denetim izine ve çıktıya yazılmaz; yalnız sayılar yazılır."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

# Her dökümde kendiliğinden ilerleyen alanlar: yalnız bunlar değiştiyse satır "değişmiş" sayılmaz,
# önceki satırın bu alanları yerinde tazelenir (durum, düzeltme ve terfi korunur).
HAREKET_ALANLARI = frozenset({"son_hareket", "son_hareket_tarihi"})

FARK_SORUNLARI = {
    "KAYNAKTA_DEGISTI": "Kaynakta değişti; önceki hâli asıl kayda geçmiş ya da düzeltilmiş, iki hâli karşılaştırın",
}


def imza(deger: dict) -> str:
    return hashlib.sha256(json.dumps(deger, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


class Fark:
    """Bir yüklemenin fark kararlarını tutar. onceki: anahtar -> (satır id, imza, durum, düzelten var mı, kaç satır).
    İmza (kararlı, tam) çiftidir: kararlı imza HAREKET_ALANLARI'nı dışarıda bırakır."""

    def __init__(self, onceki: dict):
        self.onceki = onceki
        self.gorulen: set = set()
        self.eskiyen: list[str] = []
        self.tazelenen: list[tuple[str, dict]] = []
        self.sayac = {"ayni": 0, "hareket": 0, "degisen": 0, "yeni": 0}

    def karar(self, anahtar, satir_imza: tuple[str, str], ham: dict | None = None) -> str | None:
        """None: satır yazılmaz. '' : yazılır. 'KAYNAKTA_DEGISTI': yazılır ve işaretlenir."""
        if anahtar is None:
            self.sayac["yeni"] += 1
            return ""
        self.gorulen.add(anahtar)
        eski = self.onceki.get(anahtar)
        if eski is None:
            self.sayac["yeni"] += 1
            return ""
        satir_id, eski_imza, durum, dokunuldu, adet = eski
        if satir_imza[1] == eski_imza[1]:
            self.sayac["ayni"] += 1
            return None
        if satir_imza[0] == eski_imza[0]:
            self.sayac["hareket"] += 1
            self.tazelenen.append((satir_id, {str(k): v for k, v in (ham or {}).items()
                                              if k is not None and str(k).strip().lower() in HAREKET_ALANLARI}))
            return None
        self.sayac["degisen"] += 1
        if durum in ("TEMIZ", "SORUNLU") and not dokunuldu and adet == 1:
            self.eskiyen.append(satir_id)
            return ""
        if durum == "ATLANDI":
            return ""
        return "KAYNAKTA_DEGISTI"

    def ozet(self) -> dict:
        return {**self.sayac, "eskiyen": len(self.eskiyen), "kaynakta_yok": len(set(self.onceki) - self.gorulen)}


def is_ortagi_onceki(session: Session, firmalar: set[str], imzala) -> dict:
    """(firma_no, kaynak_anahtar) -> en son yüklenen satır. imzala(ham) satırın içerik imzasını verir."""
    if not firmalar:
        return {}
    satirlar = session.execute(
        text(
            """
            SELECT s.id, s.parti_id, s.firma_no, s.kaynak_anahtar, s.ham, s.durum, (s.guncelleyen IS NOT NULL) AS dokunuldu
            FROM aktarim_satir s JOIN aktarim_parti p ON p.id = s.parti_id
            WHERE s.kaynak_anahtar <> '' AND s.firma_no = ANY(:f)
            ORDER BY p.olusturma, s.sira
            """
        ),
        {"f": sorted(firmalar)},
    ).mappings()
    return _topla(((r["firma_no"], r["kaynak_anahtar"]), r, imzala(r["ham"])) for r in satirlar)


def kod_onceki(session: Session, veri_seti: str, firmalar: set[str], imzala) -> dict:
    """(firma_no, tur, kod, ust_kod) -> en son yüklenen satır, aynı veri setinde."""
    if not firmalar:
        return {}
    satirlar = session.execute(
        text(
            """
            SELECT k.id, k.parti_id, k.firma_no, k.tur, k.kod, k.ust_kod, k.ham, k.durum, (k.guncelleyen IS NOT NULL) AS dokunuldu
            FROM aktarim_kod k JOIN aktarim_parti p ON p.id = k.parti_id
            WHERE k.veri_seti = :s AND k.kod <> '' AND k.firma_no = ANY(:f)
            ORDER BY p.olusturma, k.sira
            """
        ),
        {"s": veri_seti, "f": sorted(firmalar)},
    ).mappings()
    return _topla(((r["firma_no"], r["tur"] or "", r["kod"], r["ust_kod"] or ""), r, imzala(r["ham"])) for r in satirlar)


def _topla(akis) -> dict:
    """Karşılaştırma anahtarın en son yüklenen hâliyle yapılır.
    adet: anahtarın en son partide kaç satırda geçtiği; birden çoksa satır eskitilmez (hangisi olduğu belli değil)."""
    sonuc: dict = {}
    for anahtar, r, im in akis:
        eski = sonuc.get(anahtar)
        adet = eski[4] + 1 if eski and eski[5] == r["parti_id"] else 1
        sonuc[anahtar] = (r["id"], im, r["durum"], bool(r["dokunuldu"]), adet, r["parti_id"])
    return {k: v[:5] for k, v in sonuc.items()}


def tazele(session: Session, tablo: str, tazelenen: list[tuple[str, dict]]) -> int:
    """Yalnız hareket alanları ilerlemiş satırlarda önceki satırın ham verisindeki bu alanları günceller."""
    if tablo not in ("aktarim_satir", "aktarim_kod"):
        raise ValueError(tablo)
    n = 0
    for satir_id, alanlar in tazelenen:
        if not alanlar:
            continue
        n += session.execute(
            text(f"UPDATE {tablo} SET ham = ham || CAST(:j AS jsonb) WHERE id = :id"),
            {"j": json.dumps(alanlar, ensure_ascii=False), "id": satir_id},
        ).rowcount
    return n


def eskit(session: Session, tablo: str, idler: list[str], kim: str, now: datetime) -> int:
    if not idler:
        return 0
    if tablo not in ("aktarim_satir", "aktarim_kod"):
        raise ValueError(tablo)
    n = 0
    for i in range(0, len(idler), 5_000):
        parca = idler[i : i + 5_000]
        n += session.execute(
            text(
                f"""
                UPDATE {tablo} SET durum = 'ATLANDI', guncelleyen = :kim, guncelleme = :now
                WHERE id = ANY(:ids) AND durum IN ('TEMIZ', 'SORUNLU') AND guncelleyen IS NULL
                """
            ),
            {"ids": parca, "kim": kim, "now": now},
        ).rowcount
    return n
