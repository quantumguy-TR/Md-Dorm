"""Toplu aktarım: finans ana verisi (14.12.2026). Logo'dan yalnız okunarak çıkarılan banka, banka
hesabı (POS dahil), kasa, çek/senet ve teminat listeleri ara tabloya (aktarim_kod) olduğu gibi
yazılır, sorunlar işaretlenir. Asıl tablolara (bank_master, collection_channel, cash_position,
finance_instrument) geçiş bu sürümde yoktur.

Dosya biçimi docs/LOGO-FINANS-CSV.md'dedir. Kategori (banka hesabında HESAP/POS, çek/senette
CEK/SENET, teminatta MEKTUP/IPOTEK/DIGER) çıkarımı yapan betik tarafından verilir; aktarim_kod.tur
sütununa yazılır. Çek/senette cari kimlik numarası alınmaz, yalnız Logo cari kodu."""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title

FINANS_SETLERI = {
    "banka": "Banka",
    "banka_hesabi": "Banka hesabı",
    "kasa": "Kasa",
    "cek_senet": "Çek ve senet",
    "teminat": "Teminat",
}
KATEGORILER = {
    "banka_hesabi": {"HESAP", "POS", "KREDI"},
    "cek_senet": {"CEK", "SENET"},
    "teminat": {"MEKTUP", "IPOTEK", "DIGER"},
}
CEK_DURUMLARI = {"PORTFOY", "TAHSILDE", "CIRO", "KAPALI", "IADE", "KARSILIKSIZ", "DIGER"}
FINANS_SORUNLARI = {
    "KATEGORI_GECERSIZ": "Kategori boş ya da tanımlı değil",
    "IBAN_BOS": "Kullanımdaki ticari hesapta IBAN boş",
    "IBAN_GECERSIZ": "IBAN biçimi ya da denetim hanesi geçersiz",
    "IBAN_TEKRAR": "Aynı IBAN aynı firmada birden çok hesapta",
    "BANKA_YOK": "Hesabın ya da teminatın bağlı olduğu banka kartı yüklenen listede yok",
    "HAREKETSIZ": "Kullanımda görünüyor ama 24 aydır hareket yok",
    "DOVIZ_GECERSIZ": "Döviz kodu üç harf değil",
    "VADE_GECMIS_PORTFOY": "Vadesi 90 günden fazla geçmiş ama hâlâ portföyde",
    "BANKA_ADI_BOS": "Müşteri çekinde banka adı boş",
    "TUTAR_GECERSIZ": "Tutar boş, sayı değil ya da sıfırdan büyük değil",
    "BITIS_BOS": "Teminatın bitiş tarihi boş",
    "SURESI_GECMIS_ACIK": "Bitiş tarihi geçmiş ama teminat açık",
    "TARIH_GECERSIZ": "Tarih okunamadı (YYYY-AA-GG beklenir)",
    "BANKA_BOS": "Teminat mektubunda banka bağı boş",
}
_ESKI_DOVIZ = {"XEU", "DEM", "FRF", "ITL", "NLG", "ATS", "BEF", "ESP", "TRL"}
# Ana veri > Finans ekranındaki öğe -> (veri seti, kategori; boş = hepsi)
OGE_SETI = {
    "Bankalar": ("banka", ""),
    "Şirketin tahsilat kanalları": ("banka_hesabi", "HESAP"),
    "POSlar": ("banka_hesabi", "POS"),
    "Nakit": ("kasa", ""),
    "Teminat Mektupları": ("teminat", "MEKTUP"),
    "İpotek": ("teminat", "IPOTEK"),
    "Çekler": ("cek_senet", "CEK"),
    "Senetler": ("cek_senet", "SENET"),
}
_AZAMI_SATIR = 500_000
_DILIM = 5_000


def _k(kucuk: dict, *adlar) -> str:
    return next((kucuk[a] for a in adlar if kucuk.get(a)), "")


def _tarih(deger: str) -> date | None | str:
    """Boşsa None, okunamazsa 'HATA'."""
    deger = (deger or "").strip()
    if not deger:
        return None
    for bicim in ("%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(deger[:19], bicim).date()
        except ValueError:
            continue
    return "HATA"


def iban_gecerli(iban: str) -> bool:
    iban = iban.replace(" ", "").upper()
    if len(iban) < 15 or len(iban) > 34 or not iban[:2].isalpha() or not iban[2:4].isdigit() or not iban.isalnum():
        return False
    if iban.startswith("TR") and len(iban) != 26:
        return False
    duzen = iban[4:] + iban[:4]
    sayi = "".join(str(int(c, 36)) for c in duzen)
    return int(sayi) % 97 == 1


def _coz(veri_seti: str, ham: dict) -> dict:
    kucuk = {str(k).strip().lower(): (v or "").strip() for k, v in ham.items() if k is not None}
    aktif_ham = (kucuk.get("aktif") or "").lower()
    alan = {
        "firma_no": _k(kucuk, "firma_no", "firma"),
        "kod": _k(kucuk, "kod", "portfoy_no"),
        "ad": _k(kucuk, "ad"),
        "tur": _k(kucuk, "kategori").upper(),
        "ust_kod": _k(kucuk, "banka_kodu", "cari_kodu"),
        "aktif": None if not aktif_ham else aktif_ham in {"1", "true", "evet", "e", "aktif"},
        "k": kucuk,
    }
    if veri_seti in ("banka", "kasa"):
        alan["tur"] = ""
    if veri_seti == "cek_senet" and not alan["ad"]:
        alan["ad"] = " ".join(p for p in (alan["tur"], kucuk.get("durum", ""), kucuk.get("vade", "")) if p)
    return alan


def _sorun(veri_seti: str, alan: dict, firmalar: set, bugun: date) -> list[str]:
    k = alan["k"]
    sorun = []
    if not alan["kod"]:
        sorun.append("KOD_BOS")
    if veri_seti in ("banka", "banka_hesabi", "kasa", "teminat") and not alan["ad"]:
        sorun.append("AD_BOS")
    if alan["firma_no"] not in firmalar:
        sorun.append("FIRMA_YOK")
    if veri_seti in KATEGORILER and alan["tur"] not in KATEGORILER[veri_seti]:
        sorun.append("KATEGORI_GECERSIZ")
    doviz = k.get("doviz", "")
    if doviz and (not (len(doviz) == 3 and doviz.isalpha()) or doviz.upper() in _ESKI_DOVIZ):
        sorun.append("DOVIZ_GECERSIZ")
    tarihler = {ad: _tarih(k.get(ad, "")) for ad in ("son_hareket", "vade", "baslangic", "bitis")}
    if any(v == "HATA" for v in tarihler.values()):
        sorun.append("TARIH_GECERSIZ")
    son = tarihler["son_hareket"] if tarihler["son_hareket"] != "HATA" else None
    if veri_seti in ("banka_hesabi", "kasa") and alan["aktif"] and "son_hareket" in k and (son is None or son < bugun - timedelta(days=730)):
        sorun.append("HAREKETSIZ")
    if veri_seti == "banka_hesabi":
        iban = k.get("iban", "").replace(" ", "")
        if iban and not iban_gecerli(iban):
            sorun.append("IBAN_GECERSIZ")
        if not iban and alan["aktif"] and k.get("ticari", "") in {"1", "evet", "true"}:
            sorun.append("IBAN_BOS")
    if veri_seti in ("cek_senet", "teminat"):
        tutar = k.get("tutar", "")
        try:
            if Decimal(tutar.replace(",", ".")) <= 0:
                sorun.append("TUTAR_GECERSIZ")
        except (InvalidOperation, ValueError):
            sorun.append("TUTAR_GECERSIZ")
    if veri_seti == "cek_senet":
        vade = tarihler["vade"] if tarihler["vade"] != "HATA" else None
        if k.get("durum", "").upper() == "PORTFOY" and vade is not None and vade < bugun - timedelta(days=90):
            sorun.append("VADE_GECMIS_PORTFOY")
        if alan["tur"] == "CEK" and k.get("yon", "").upper() == "ALINAN" and not k.get("banka_adi", ""):
            sorun.append("BANKA_ADI_BOS")
    if veri_seti == "teminat":
        bitis = tarihler["bitis"]
        acik = k.get("acik", "") in {"1", "evet", "true"}
        if alan["tur"] == "MEKTUP" and not alan["ust_kod"]:
            sorun.append("BANKA_BOS")
        if bitis is None:
            sorun.append("BITIS_BOS")
        elif bitis != "HATA" and acik and bitis < bugun:
            sorun.append("SURESI_GECMIS_ACIK")
    return sorun


_CAPRAZ_KODLARI = ("KOD_TEKRAR", "IBAN_TEKRAR", "BANKA_YOK")


def _capraz(session: Session, parti: str, veri_seti: str) -> None:
    for kod in _CAPRAZ_KODLARI:
        session.execute(
            text("UPDATE aktarim_kod SET sorunlar = array_remove(sorunlar, :k) WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND :k = ANY (sorunlar)"),
            {"k": kod, "p": parti},
        )
    # Logo'da çek/senet portföy numarası kategori + yön ile, teminat kodu yön ile birlikte tekildir.
    anahtar = "firma_no, tur, coalesce(ham->>'yon', ''), kod" if veri_seti in ("cek_senet", "teminat") else "firma_no, tur, kod"
    kurallar = {
        "KOD_TEKRAR": f"({anahtar}) IN (SELECT {anahtar} FROM aktarim_kod WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND kod <> '' GROUP BY 1, 2, 3{', 4' if veri_seti in ('cek_senet', 'teminat') else ''} HAVING count(*) > 1)",
    }
    if veri_seti == "banka_hesabi":
        kurallar["IBAN_TEKRAR"] = (
            "coalesce(ham->>'iban', '') <> '' AND (firma_no, replace(ham->>'iban', ' ', '')) IN (SELECT firma_no, replace(ham->>'iban', ' ', '') FROM aktarim_kod "
            "WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND coalesce(ham->>'iban', '') <> '' GROUP BY 1, 2 HAVING count(*) > 1)"
        )
    if veri_seti in ("banka_hesabi", "teminat") and session.execute(text("SELECT 1 FROM aktarim_kod WHERE veri_seti = 'banka' LIMIT 1")).first():
        ek = " AND tur = 'MEKTUP'" if veri_seti == "teminat" else ""
        kurallar["BANKA_YOK"] = (
            "ust_kod <> ''" + ek + " AND NOT EXISTS (SELECT 1 FROM aktarim_kod b WHERE b.veri_seti = 'banka' AND b.durum <> 'ATLANDI' "
            "AND b.firma_no = aktarim_kod.firma_no AND b.kod = aktarim_kod.ust_kod)"
        )
    for kod, kosul in kurallar.items():
        session.execute(
            text(f"UPDATE aktarim_kod SET sorunlar = array_append(sorunlar, '{kod}') WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI') AND {kosul}"),
            {"p": parti},
        )
    session.execute(
        text("UPDATE aktarim_kod SET durum = CASE WHEN cardinality(sorunlar) = 0 THEN 'TEMIZ' ELSE 'SORUNLU' END WHERE parti_id = :p AND durum NOT IN ('ATLANDI', 'TERFI')"),
        {"p": parti},
    )


def yukle(session: Session, principal: Principal, yol: Path, veri_seti: str, kaynak: str, now: datetime, *, firma_no: str = "", fark: bool = False) -> dict:
    from mdorm.aktarim import _kodlar, _new_id, _yukleme_yetki, kod_ozet

    _yukleme_yetki(principal)
    if veri_seti not in FINANS_SETLERI:
        raise MdormError("VERI_SETI", "Veri seti şunlardan biri olmalıdır: " + ", ".join(FINANS_SETLERI) + ".", 422)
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
    bugun = now.date()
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
        sorun = _sorun(veri_seti, alan, firmalar, bugun)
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
             "ham": Jsonb({str(k).strip().lower(): v for k, v in ham.items() if k is not None}), "sorun": sorun, "durum": "SORUNLU" if sorun else "TEMIZ"}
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
    """aktarim.duzelt_kod finans satırını buraya yönlendirir; yetki orada denetlenmiştir."""
    from mdorm.aktarim import _kodlar

    veri_seti = row["veri_seti"]
    if row["durum"] == "TERFI":
        raise MdormError("TERFI_EDILDI", "Asıl kayda geçmiş satır ara tabloda düzeltilmez.", 409)
    ham = dict(row["ham"] or {})
    alan = _coz(veri_seti, ham)
    alan.update({"kod": row["kod"], "ad": row["ad"], "firma_no": row["firma_no"]})
    degisen = []
    for k in ("kod", "ad", "firma_no"):
        if degisim.get(k) is not None and str(degisim[k]).strip() != alan[k]:
            alan[k] = str(degisim[k]).strip()
            degisen.append(k)
    atla = bool(degisim.get("atla"))
    sorun = _sorun(veri_seti, alan, _kodlar(session)[0], now.date())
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
    """Ana veri > Finans öğesi başına ara tablodaki satır sayısı (atlananlar hariç) ve temiz satır sayısı."""
    rows = session.execute(
        text(
            "SELECT veri_seti, tur, count(*), count(*) FILTER (WHERE durum = 'TEMIZ') FROM aktarim_kod "
            "WHERE durum <> 'ATLANDI' AND veri_seti = ANY (:s) GROUP BY 1, 2"
        ),
        {"s": list(FINANS_SETLERI)},
    ).all()
    sonuc = {}
    for oge, (seti, kategori) in OGE_SETI.items():
        uyan = [r for r in rows if r[0] == seti and (not kategori or r[1] == kategori)]
        sonuc[oge] = {"toplam": sum(r[2] for r in uyan), "temiz": sum(r[3] for r in uyan), "asil": 0}
    return sonuc
