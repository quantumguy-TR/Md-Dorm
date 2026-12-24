"""Toplu aktarım: üretim ana verisi. Kaynak sistemden (Logo) gelen malzeme kartı, ürün ağacı,
rota, iş istasyonu ve sabit kıymet listeleri ara tabloya (aktarim_kod) olduğu gibi yazılır,
sorunlar işaretlenir, temizlik ekrandan yapılır.

Asıl tablolara (product, bom_header, routing_header, fixed_asset) terfi bu sürümde yoktur:
Logo kodları firma içinde tekildir, asıl tablolarda kod grup genelinde tekildir; firmalar arası
tekilleştirme kuralı kararlaştırılınca eklenir. Sabit kıymette tutar ve amortisman alınmaz."""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title

URETIM_SETLERI = {
    "malzeme": "Malzeme kartı",
    "urun_agaci": "Ürün ağacı",
    "urun_agaci_satir": "Ürün ağacı satırı",
    "rota": "Rota",
    "rota_satir": "Rota satırı",
    "is_istasyonu": "İş istasyonu",
    "sabit_kiymet": "Sabit kıymet",
}
URETIM_SORUNLARI = {
    "MIKTAR_GECERSIZ": "Miktar boş, sayı değil ya da sıfırdan büyük değil",
    "UST_YOK": "Satırın bağlı olduğu ürün ağacı ya da rota yüklenen listede yok",
    "BILESEN_KARTSIZ": "Bileşenin aynı firmada malzeme kartı yok",
    "ANA_URUN_KARTSIZ": "Ürün ağacının ana ürününün aynı firmada malzeme kartı yok",
    "ANA_URUN_BOS": "Ürün ağacının ana ürünü boş",
    "KOD_CAKISMA": "Aynı kod asıl kayıtta başka bir adla var; hangisinin geçerli olduğuna karar verilmeli",
}
# Ana veri > Üretim ekranındaki öğe -> ara tablodaki veri seti
OGE_SETI = {
    "Ürün Ağacı": "urun_agaci",
    "Malzeme Kartı": "malzeme",
    "Rota": "rota",
    "Ürün Yaşam Döngüsü": "malzeme",
    "Duran Varlıklar": "sabit_kiymet",
}

# veri seti -> (kod, ad, tür parçaları, üst kod) için kabul edilen başlıklar
_ESLEME = {
    "malzeme": (("kart_kodu", "code", "kod"), ("ad", "name", "definition_"), (("kart_turu", "cardtype"),), ()),
    "urun_agaci": (("recete_kodu", "code", "kod"), ("ad", "name", "definition_"), (("revizyon",),), ("ana_urun_kodu",)),
    "urun_agaci_satir": (("bilesen_kodu", "kod"), ("bilesen_adi", "ad"), (("revizyon",), ("satir_no", "lineno_")), ("recete_kodu",)),
    "rota": (("rota_kodu", "code", "kod"), ("ad", "name", "definition_"), (), ()),
    "rota_satir": (("operasyon_kodu", "kod"), ("operasyon_adi", "ad"), (("sira", "lineno_"),), ("rota_kodu",)),
    "is_istasyonu": (("kod", "code"), ("ad", "name", "definition_"), (), ()),
    "sabit_kiymet": (("kart_kodu", "code", "kod"), ("ad", "name", "definition_"), (("kayit_kodu",),), ()),
}
_AD_ZORUNLU = {"malzeme", "urun_agaci", "rota", "is_istasyonu", "sabit_kiymet"}
_AZAMI_SATIR = 1_000_000
_DILIM = 5_000


def _ilk(kucuk: dict, adlar) -> str:
    return next((kucuk[a] for a in adlar if kucuk.get(a)), "")


def _coz(veri_seti: str, ham: dict) -> dict:
    kucuk = {str(k).strip().lower(): (v or "").strip() for k, v in ham.items() if k is not None}
    kod_ad, ad_ad, tur_ad, ust_ad = _ESLEME[veri_seti]
    aktif_ham = (kucuk.get("aktif") or kucuk.get("active") or "").lower()
    return {
        "kod": _ilk(kucuk, kod_ad),
        "ad": _ilk(kucuk, ad_ad),
        "tur": "/".join(_ilk(kucuk, parca) for parca in tur_ad).strip("/"),
        "ust_kod": _ilk(kucuk, ust_ad),
        "firma_no": kucuk.get("firma_no") or kucuk.get("firma") or "",
        "aktif": None if not aktif_ham else aktif_ham in {"1", "true", "evet", "e", "aktif"},
        "miktar": kucuk.get("miktar", ""),
    }


def _miktar_gecerli(deger: str) -> bool:
    try:
        return Decimal(deger.replace(",", ".")) > 0
    except (InvalidOperation, ValueError):
        return False


def _sorun(veri_seti: str, alan: dict, firmalar: set) -> list[str]:
    sorun = []
    if not alan["kod"]:
        sorun.append("KOD_BOS")
    if veri_seti in _AD_ZORUNLU and not alan["ad"]:
        sorun.append("AD_BOS")
    if alan["firma_no"] not in firmalar:
        sorun.append("FIRMA_YOK")
    if veri_seti == "urun_agaci" and not alan["ust_kod"]:
        sorun.append("ANA_URUN_BOS")
    if veri_seti == "urun_agaci_satir" and not _miktar_gecerli(alan["miktar"]):
        sorun.append("MIKTAR_GECERSIZ")
    return sorun


_CAPRAZ_KODLARI = ("KOD_TEKRAR", "AD_COK_KOD", "UST_YOK", "BILESEN_KARTSIZ", "ANA_URUN_KARTSIZ")


def _var(session: Session, veri_seti: str) -> bool:
    return session.execute(text("SELECT 1 FROM aktarim_kod WHERE veri_seti = :s LIMIT 1"), {"s": veri_seti}).first() is not None


def _capraz(session: Session, parti: str, veri_seti: str) -> None:
    """Çapraz denetimler. Başka veri setine bakan denetim, o veri seti hiç yüklenmemişse yapılmaz:
    yükleme sırası malzeme, ürün ağacı, ürün ağacı satırı, rota, rota satırıdır."""
    for kod in _CAPRAZ_KODLARI:
        session.execute(
            text("UPDATE aktarim_kod SET sorunlar = array_remove(sorunlar, :k) WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND :k = ANY (sorunlar)"),
            {"k": kod, "p": parti},
        )
    kurallar = {
        "KOD_TEKRAR": "(firma_no, ust_kod, tur, kod) IN (SELECT firma_no, ust_kod, tur, kod FROM aktarim_kod WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND kod <> '' GROUP BY 1, 2, 3, 4 HAVING count(*) > 1)",
    }
    if veri_seti in ("malzeme", "is_istasyonu"):
        kurallar["AD_COK_KOD"] = "(firma_no, ad_norm) IN (SELECT firma_no, ad_norm FROM aktarim_kod WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND ad_norm <> '' GROUP BY 1, 2 HAVING count(DISTINCT kod) > 1)"
    kartli = "EXISTS (SELECT 1 FROM aktarim_kod m WHERE m.veri_seti = 'malzeme' AND m.durum <> 'ATLANDI' AND m.firma_no = aktarim_kod.firma_no AND m.kod = aktarim_kod.{sutun})"
    if veri_seti == "urun_agaci" and _var(session, "malzeme"):
        kurallar["ANA_URUN_KARTSIZ"] = "ust_kod <> '' AND NOT " + kartli.format(sutun="ust_kod")
    if veri_seti == "urun_agaci_satir":
        if _var(session, "malzeme"):
            kurallar["BILESEN_KARTSIZ"] = "kod <> '' AND NOT " + kartli.format(sutun="kod")
        if _var(session, "urun_agaci"):
            kurallar["UST_YOK"] = "NOT EXISTS (SELECT 1 FROM aktarim_kod u WHERE u.veri_seti = 'urun_agaci' AND u.durum <> 'ATLANDI' AND u.firma_no = aktarim_kod.firma_no AND u.kod = aktarim_kod.ust_kod)"
    if veri_seti == "rota_satir" and _var(session, "rota"):
        kurallar["UST_YOK"] = "NOT EXISTS (SELECT 1 FROM aktarim_kod u WHERE u.veri_seti = 'rota' AND u.durum <> 'ATLANDI' AND u.firma_no = aktarim_kod.firma_no AND u.kod = aktarim_kod.ust_kod)"
    for kod, kosul in kurallar.items():
        session.execute(
            text(f"UPDATE aktarim_kod SET sorunlar = array_append(sorunlar, '{kod}') WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND {kosul}"), {"p": parti}
        )
    session.execute(
        text("UPDATE aktarim_kod SET durum = CASE WHEN cardinality(sorunlar) = 0 THEN 'TEMIZ' ELSE 'SORUNLU' END WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI')"),
        {"p": parti},
    )


def yukle(session: Session, principal: Principal, yol: Path, veri_seti: str, kaynak: str, now: datetime, *, firma_no: str = "", fark: bool = False) -> dict:
    from mdorm.aktarim import _kodlar, _new_id, _yukleme_yetki, kod_ozet

    _yukleme_yetki(principal)
    if veri_seti not in URETIM_SETLERI:
        raise MdormError("VERI_SETI", "Veri seti şunlardan biri olmalıdır: " + ", ".join(URETIM_SETLERI) + ".", 422)
    veri = Path(yol).read_bytes()
    ozet = hashlib.sha256(veri).hexdigest()
    if session.execute(text("SELECT 1 FROM aktarim_parti WHERE dosya_ozet = :o"), {"o": ozet}).first():
        raise MdormError("TEKRAR", "Bu dosya daha önce yüklendi.", 409)
    metin = veri.decode("utf-8-sig")
    ilk = metin.splitlines()[0] if metin.strip() else ""
    ayirac = ";" if ilk.count(";") > ilk.count(",") else ("\t" if ilk.count("\t") > ilk.count(",") else ",")
    satirlar = list(csv.DictReader(io.StringIO(metin, newline=""), delimiter=ayirac))
    if not satirlar:
        raise MdormError("BOS", "Dosyada satır yok.", 422)
    if len(satirlar) > _AZAMI_SATIR:
        raise MdormError("BUYUK", "Dosya çok büyük; parçalara bölün.", 422)
    firmalar = _kodlar(session)[0]
    fk = None
    if fark:
        from mdorm.aktarim import ham_imza
        from mdorm.aktarim_fark import Fark, kod_onceki

        fk = Fark(kod_onceki(session, veri_seti, {(_coz(veri_seti, h)["firma_no"] or firma_no) for h in satirlar}, ham_imza))
    parti = _new_id()
    session.execute(
        text(
            """
            INSERT INTO aktarim_parti (id, kaynak, dosya, dosya_ozet, satir_sayisi, yukleyen, durum, olusturma, veri_seti)
            VALUES (:id, :kaynak, :dosya, :ozet, :n, :kim, 'YUKLENDI', :now, :set)
            """
        ),
        {"id": parti, "kaynak": kaynak.strip()[:64] or "bilinmiyor", "dosya": Path(yol).name[:200], "ozet": ozet, "n": len(satirlar),
         "kim": principal.sub, "now": now, "set": veri_seti},
    )
    ekle = text(
        """
        INSERT INTO aktarim_kod (id, parti_id, veri_seti, sira, firma_no, tur, kod, ust_kod, ad, ad_norm, aktif, ham, sorunlar, durum)
        VALUES (:id, :p, :set, :sira, :firma, :tur, :kod, :ust, :ad, :norm, :aktif, :ham, :sorun, :durum)
        """
    )
    dilim = []
    for sira, ham in enumerate(satirlar, start=2):
        alan = _coz(veri_seti, ham)
        alan["firma_no"] = alan["firma_no"] or firma_no
        sorun = _sorun(veri_seti, alan, firmalar)
        if fk is not None:
            anahtar = (alan["firma_no"], alan["tur"] or "", alan["kod"], alan.get("ust_kod") or "") if alan["kod"] else None
            karar = fk.karar(anahtar, ham_imza(ham), ham)
            if karar is None:
                continue
            if karar:
                sorun.append(karar)
        dilim.append(
            {"id": _new_id(), "p": parti, "set": veri_seti, "sira": sira, "firma": alan["firma_no"], "tur": alan["tur"], "kod": alan["kod"],
             "ust": alan["ust_kod"], "ad": alan["ad"], "norm": normalize_title(alan["ad"]) if alan["ad"] else "", "aktif": alan["aktif"],
             "ham": Jsonb({str(k): v for k, v in ham.items() if k is not None}), "sorun": sorun, "durum": "SORUNLU" if sorun else "TEMIZ"}
        )
        if len(dilim) >= _DILIM:
            session.execute(ekle, dilim)
            dilim = []
    if dilim:
        session.execute(ekle, dilim)
    _capraz(session, parti, veri_seti)
    detay = {"kaynak": kaynak, "veri_seti": veri_seti, "satir": len(satirlar)}
    if fk is not None:
        from mdorm.aktarim_fark import eskit

        from mdorm.aktarim_fark import tazele

        eskit(session, "aktarim_kod", fk.eskiyen, principal.sub, now)
        tazele(session, "aktarim_kod", fk.tazelenen)
        detay["fark"] = fk.ozet()
    sonuc = kod_ozet(session, parti)
    detay["sorunlu"] = sonuc["durum"].get("SORUNLU", 0)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_YUKLENDI",
                 object_ref=f"aktarim:{parti}", detail=detay)
    if fk is not None:
        sonuc["fark"] = detay["fark"]
    return sonuc


def duzelt(session: Session, principal: Principal, row, degisim: dict, now: datetime) -> dict:
    """aktarim.duzelt_kod üretim satırını buraya yönlendirir; yetki orada denetlenmiştir."""
    from mdorm.aktarim import _kodlar

    veri_seti = row["veri_seti"]
    if row["durum"] == "TERFI":
        raise MdormError("TERFI_EDILDI", "Asıl kayda geçmiş satır ara tabloda düzeltilmez.", 409)
    alan = {"kod": row["kod"], "ad": row["ad"], "firma_no": row["firma_no"], "ust_kod": row["ust_kod"], "miktar": (row["ham"] or {}).get("miktar", "")}
    degisen = []
    for k in ("kod", "ad", "firma_no"):
        if degisim.get(k) is not None and str(degisim[k]).strip() != alan[k]:
            alan[k] = str(degisim[k]).strip()
            degisen.append(k)
    atla = bool(degisim.get("atla"))
    sorun = _sorun(veri_seti, alan, _kodlar(session)[0])
    session.execute(
        text(
            """
            UPDATE aktarim_kod SET kod = :kod, ad = :ad, ad_norm = :norm, firma_no = :firma_no, sorunlar = :sorun, durum = :durum,
                   guncelleyen = :kim, guncelleme = :now WHERE id = :id
            """
        ),
        {"kod": alan["kod"], "ad": alan["ad"], "norm": normalize_title(alan["ad"]) if alan["ad"] else "", "firma_no": alan["firma_no"],
         "sorun": sorun, "durum": "ATLANDI" if atla else ("SORUNLU" if sorun else "TEMIZ"), "kim": principal.sub, "now": now, "id": row["id"]},
    )
    _capraz(session, row["parti_id"], veri_seti)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_DUZELTILDI",
                 object_ref=f"aktarim_kod:{row['id']}", detail={"alanlar": degisen, "atlandi": atla, "veri_seti": veri_seti})
    son = session.execute(text("SELECT durum, sorunlar FROM aktarim_kod WHERE id = :id"), {"id": row["id"]}).mappings().one()
    return {"id": row["id"], "durum": son["durum"], "sorunlar": list(son["sorunlar"])}


def sayilar(session: Session) -> dict:
    """Veri seti başına ara tablodaki satır sayısı (atlananlar hariç) ve temiz satır sayısı."""
    rows = session.execute(
        text("SELECT veri_seti, count(*), count(*) FILTER (WHERE durum = 'TEMIZ') FROM aktarim_kod WHERE durum <> 'ATLANDI' AND veri_seti = ANY (:s) GROUP BY 1"),
        {"s": list(URETIM_SETLERI)},
    ).all()
    return {r[0]: {"toplam": r[1], "temiz": r[2]} for r in rows}
