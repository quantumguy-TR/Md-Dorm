"""Tüzel kişi ticaret sicili kaydı ve yetkilileri (12 Aralık 2026 kararı).

Kaynak: TOBB Şirket Kartı web servisi (mdorm.tobb; KTO yönlendirmesi, 12.12.2026), yedek
olarak Apivom Atlas (aynı TOBB kartlarının aracı satıcısı). Her sorgu tarihli ve değiştirilemez bir
party_sicil satırıdır; güncel kayıt son sorgudur. Yetkili ve ortak kimlik numarası
yalnız maskeli tutulur. Sicil, iş ortağı altın kaydını değiştirmez.

Alan adları TOBB "Şirket Kartı Web Servisleri" (01.10.2024) belgesindeki adlarla eşlendi;
kök yapı ve hata alanları belgede yazmadığından ayıklama aday
anahtar adlarıyla yapılır ve sorgunun açık hâli `ham` sütununda saklanır (kimlik
numaraları maskeli). İlk gerçek sorgulardan sonra aday listeleri daraltılmalıdır.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import apivom
from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.present import mask
from mdorm.security import Principal
from mdorm.validators import tckn_gecerli, vkn_gecerli

_TR = str.maketrans("çğıöşüÇĞİÖŞÜı", "cgiosuCGIOSUi")


def _anahtar(ad: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(ad).translate(_TR).lower())


_MERKEZ = {
    "unvan": ("unvani", "unvan", "ticaretunvani", "firmaunvani"),
    "mersis_no": ("mersisno", "mersisnumarasi"),
    "vergi_no": ("vergino", "verginumarasi", "vkn"),
    "sicil_no": ("sicilno", "ticaretsicilno", "sicilnumarasi"),
    "sicil_mudurlugu": ("tsm", "ticaretsicilmudurlugu", "sicilmudurlugu", "ticaretsicilimudurlugu", "mudurluk", "mudurlukadi", "sicilmudurlukadi"),
    "isletme_turu": ("firmanevigrup", "ticariisletmesirketturu", "isletmeturu", "sirketturu", "sirkettipi"),
    "firma_nevi": ("firmanevi", "nevi"),
    "firma_nevi_alt": ("firmanevialtgrubu", "firmanevialt", "nevialtgrubu"),
    "merkez_sube": ("merkezsube", "merkezsubebilgisi", "merkezmi"),
    "sube_merkez_mersis": ("subeninmerkezininmersisnumarasi", "merkezmersisno", "bagliolduguMerkezMersisNo".lower()),
    "kurulus_tescil": ("kurulustesciltarihi", "kurulustarihi", "tesciltarihi", "kuruluscesciltarihi"),
    "terkin_tescil": ("terkintesciltarihi", "terkintarihi", "kapanistarihi"),
    "durum": ("durumu", "durum", "firmadurumu"),
    "adres": ("adres", "adresi", "tamadres", "acikadres"),
    "vergi_dairesi": ("vergidairesi", "vergidairesiadi"),
    "ise_baslama": ("isebaslamatarihi",),
    "faaliyet_konusu": ("amackonuicerik", "amackonu", "faaliyetkonusu"),
    "internet_sitesi": ("internetsitesi", "websitesi"),
    "sermaye": ("sirketintoplamsermayesi", "sermaye", "toplamsermaye"),
}
_KISI = {
    "kimlik": ("tckimliknomersisno", "tckimlikno", "mersisno", "tckn", "kimlikno", "tcpasaportvergino", "pasaportno", "vergino", "kimliknumarasi"),
    "ad_unvan": ("adisoyadiunvani", "adisoyadi", "adsoyad", "adsoyadunvan", "unvani", "unvan", "ad"),
    "adi": ("adi",),
    "soyadi": ("soyadi",),
    "gorev": ("gorevi", "gorev", "gorevadi", "unvantipi"),
    "temsil_sekli": ("temsilsekli", "temsilyetkisekli", "temsilsekliaciklama", "yetkisekli", "temsilturu", "ortakliktipi"),
    "yetki_baslangic": ("yetkibaslangictarihi", "baslangictarihi", "gorevbaslangictarihi", "faaliyetdonemibaslangictarihi"),
    "yetki_suresi": ("yetkisuresi", "suresi", "gorevsuresi", "yetkibitistarihi", "bitistarihi", "faaliyetdonemibitistarihi"),
    "musterek": ("mustereklistesi", "musterekler", "musterek"),
    "pay": ("ortagintoplamsermayesi", "paytutari", "pay", "sermayepayi", "hissetutari", "payadedi", "paysayisi"),
    "pay_yuzde": ("ortagintoplamsermayedekiyuzdesi", "payyuzdesi", "hisseorani"),
    "yetki_bitis": ("yetkibitistarihi", "bitistarihi", "gorevbitistarihi", "faaliyetdonemibitistarihi"),
    "yetki_kapsami": ("yetkikapsami", "temsilyetkisikapsami", "yetkiaciklamasi", "temsilkapsami", "kisitlama", "yetkisiniri"),
    "kisi_turu": ("kisituru", "gercektuzel", "ortakturu", "temsilcituru"),
}

# Kart 04 şerh grupları ve türleri. Grup adları belgede yazmadığından aday adlarla aranır;
# tür, satırdaki talep/şerh türü metninden çıkarılır (anahtar kelime).
_SERH_GRUPLARI = ("IflasKonkordato", "Iflas", "Konkordato", "Tasfiye", "Kayyim", "Kayyum", "Tedbir", "Serhler",
                  "Şerhler", "Rehin", "Haciz", "HukukiDurum", "Kisitlamalar", "EhliyetSerhleri", "Kisitliliklar",
                  "Velayet", "Vesayet", "YasalDanismanlik")
_SERH_TUR = (("KONKORDATO", ("konkordato",)), ("IFLAS", ("iflas",)), ("TASFIYE", ("tasfiye",)),
             ("KAYYIM", ("kayyim", "kayyum")), ("TEDBIR", ("tedbir",)), ("REHIN", ("rehin",)), ("HACIZ", ("haciz",)),
             ("VELAYET", ("velayet",)), ("VESAYET", ("vesayet", "vasi")), ("YASAL_DANISMANLIK", ("yasaldanisman",)))
_MUMESSIL_GRUPLARI = ("TicariMumessiller", "Mumessiller", "TicariVekiller", "Vekiller")
# Şahıs işletmesi (gerçek kişi tacir) işareti: işletme türü metninde aranır.
_SAHIS = ("ticariisletme", "gercekkisi", "sahisisletmesi", "sahis")
_SUBE_GRUPLARI = ("Subeler", "Şubeler", "AktifSubeler")
_TANIMSIZ = ("tanimsiz", "belirsiz", "tanimlanmamis")
_KIMLIK_ANAHTAR = re.compile(r"kimlik|tckn|pasaport|tcno", re.IGNORECASE)
_ONBIR = re.compile(r"(?<!\d)\d{11}(?!\d)")


def _sozluk(satir: Any) -> dict[str, Any]:
    return {_anahtar(k): v for k, v in satir.items()} if isinstance(satir, dict) else {}


def _metin(v: Any) -> str:
    if isinstance(v, list):
        return ", ".join(x for x in (_metin(i) for i in v) if x)
    if isinstance(v, dict):
        return " ".join(x for x in (_metin(i) for i in v.values()) if x)
    return str(v).strip()


def _al(s: dict[str, Any], adaylar: tuple[str, ...]) -> str:
    for a in adaylar:
        v = s.get(a)
        if v not in (None, "", [], {}):
            return _metin(v)
    return ""


def tarih(deger: str) -> date | None:
    d = (deger or "").strip()
    if not d or d == "-":
        return None
    for kalip in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(d[: len(datetime(2000, 1, 1).strftime(kalip))], kalip).date()
        except ValueError:
            continue
    return None


def sayi(deger: str) -> Decimal | None:
    """"1.250.000,50 TL" ya da "1250000.50" biçimindeki tutarı sayıya çevirir; olmazsa boş."""
    d = re.sub(r"[^0-9,.\-]", "", deger or "")
    if not d:
        return None
    if "," in d and "." in d:
        d = d.replace(".", "").replace(",", ".") if d.rfind(",") > d.rfind(".") else d.replace(",", "")
    elif "," in d:
        d = d.replace(",", ".")
    elif d.count(".") > 1:
        d = d.replace(".", "")
    try:
        return Decimal(d)
    except Exception:
        return None


def _para_birimi(deger: str) -> str:
    u = (deger or "").upper()
    for kod, isaretler in (("TRY", ("TL", "TRY", "₺")), ("USD", ("USD", "$")), ("EUR", ("EUR", "€"))):
        if any(i in u for i in isaretler):
            return kod
    return ""


def _maskeli(deger: str) -> str:
    d = (deger or "").strip()
    if not d or "*" in d:
        return d
    return mask(d) or "****"


def kimlik_temizle(veri: Any, *, anahtar: str = "") -> Any:
    """Açık yanıttaki kişisel kimlik numaralarını maskeler; diğer metin açık kalır."""
    if isinstance(veri, dict):
        return {k: kimlik_temizle(v, anahtar=str(k)) for k, v in veri.items()}
    if isinstance(veri, list):
        return [kimlik_temizle(v, anahtar=anahtar) for v in veri]
    if isinstance(veri, str):
        if _KIMLIK_ANAHTAR.search(anahtar):
            return _maskeli(veri)
        return _ONBIR.sub(lambda m: _maskeli(m.group(0)) if tckn_gecerli(m.group(0)) else m.group(0), veri)
    return veri


def _kisi_turu(beyan: str, kimlik: str, ad: str) -> str:
    b = _anahtar(beyan)
    if "tuzel" in b:
        return "TUZEL"
    if "gercek" in b:
        return "GERCEK"
    rakam = re.sub(r"\D", "", kimlik or "")
    if len(rakam) == 11 or ("*" in (kimlik or "") and len(kimlik) == 11):
        return "GERCEK"
    if len(rakam) in (10, 16):
        return "TUZEL"
    if re.search(r"\b(A\.?Ş|LTD|ŞTİ|ANONİM|LİMİTED|KOOPERATİF)\b", (ad or "").upper()):
        return "TUZEL"
    return ""


def _grup_satirlari(gruplar: dict, adlar: tuple[str, ...]) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    anahtarlar = {_anahtar(a) for a in adlar}
    for ad, grup in gruplar.items():
        if _anahtar(ad) in anahtarlar and isinstance(grup, dict):
            out.extend((ad, _sozluk(r)) for r in grup.get("rows") or [] if _sozluk(r))
    return out


def _serhler(gruplar: dict) -> list[dict]:
    out = []
    for sira, (grup, s) in enumerate(_grup_satirlari(gruplar, _SERH_GRUPLARI), start=1):
        metin = " ".join(x for x in (_al(s, ("talepturu", "serhturu", "turu", "tur", "konkordatoturu", "kararturu")),
                                     _al(s, ("aciklama", "serhaciklama", "karar")), grup) if x)
        anahtar = _anahtar(metin)
        tur = next((kod for kod, kelimeler in _SERH_TUR if any(k in anahtar for k in kelimeler)), "DIGER")
        out.append({
            "sira": sira, "tur": tur, "aciklama": metin[:500],
            "karar_tarihi": tarih(_al(s, ("karartarihi", "tesciltarihi", "serhtarihi", "tarih"))),
            "muhlet_bitis": tarih(_al(s, ("muhletbitistarihi", "kesinmuhletbitis", "gecicimuhletbitis", "bitistarihi"))),
            "mahkeme": _al(s, ("mahkeme", "mahkemeadi", "kararverenmahkeme", "icradairesi")),
            "durum": _al(s, ("durum", "durumu", "sonuc")),
        })
    return out


def _subeler(gruplar: dict) -> list[dict]:
    out = []
    for sira, (_, s) in enumerate(_grup_satirlari(gruplar, _SUBE_GRUPLARI), start=1):
        out.append({
            "sira": sira,
            "mersis_no": _al(s, _MERKEZ["mersis_no"]), "unvan": _al(s, _MERKEZ["unvan"]),
            "sicil_no": _al(s, _MERKEZ["sicil_no"]), "sicil_mudurlugu": _al(s, _MERKEZ["sicil_mudurlugu"]),
            "adres": _al(s, _MERKEZ["adres"]), "il": _al(s, ("il", "iladi")), "ilce": _al(s, ("ilce", "ilceadi")),
            "durum": _al(s, _MERKEZ["durum"]),
            "kurulus_tescil": tarih(_al(s, _MERKEZ["kurulus_tescil"])), "terkin_tescil": tarih(_al(s, _MERKEZ["terkin_tescil"])),
        })
    return out


def _kisiler(gruplar: dict, ad: str, tur: str) -> list[dict]:
    out = []
    for sira, satir in enumerate(gruplar.get(ad, {}).get("rows") or [], start=1):
        s = _sozluk(satir)
        if not s:
            continue
        ad_unvan = _al(s, _KISI["ad_unvan"]) or " ".join(x for x in (_al(s, _KISI["adi"]), _al(s, _KISI["soyadi"])) if x)
        out.append({
            "tur": tur, "sira": sira,
            "kimlik_maskeli": _maskeli(_al(s, _KISI["kimlik"])),
            "ad_unvan": ad_unvan,
            "gorev": _al(s, _KISI["gorev"]),
            "temsil_sekli": _al(s, _KISI["temsil_sekli"]),
            "yetki_baslangic": tarih(_al(s, _KISI["yetki_baslangic"])),
            "yetki_suresi": _al(s, _KISI["yetki_suresi"]),
            "musterek": _al(s, _KISI["musterek"]),
            "pay": " ".join(x for x in (_al(s, _KISI["pay"]), ("%" + _al(s, _KISI["pay_yuzde"])) if _al(s, _KISI["pay_yuzde"]) else "") if x),
            "pay_tutar": sayi(_al(s, _KISI["pay"])) if tur == "ORTAK" else None,
            "pay_yuzde": sayi(_al(s, _KISI["pay_yuzde"])) if tur == "ORTAK" else None,
            "yetki_bitis": tarih(_al(s, _KISI["yetki_bitis"])),
            "yetki_kapsami": _al(s, _KISI["yetki_kapsami"]),
            "kisi_turu": _kisi_turu(_al(s, _KISI["kisi_turu"]), _al(s, _KISI["kimlik"]), ad_unvan),
            # Temsil şekli "tanımsız" ya da boş gelen yetkili, imza sirküleri / TTSG ilanıyla teyit ister.
            "teyit_gerekir": tur == "YETKILI" and (
                not _al(s, _KISI["temsil_sekli"]) or any(t in _anahtar(_al(s, _KISI["temsil_sekli"])) for t in _TANIMSIZ)),
        })
    return out


def ayikla(govde: dict, gorunum: dict | None = None) -> dict:
    """Sicil alanlarını ve kişileri çıkarır (TOBB görünümü ya da Apivom zarfı). Bulunamayan alan boş kalır."""
    if gorunum is None:
        gorunum = apivom.extract_view(govde if isinstance(govde, dict) else {})
    merkez = gorunum.get("merkez") or []
    if not merkez and isinstance(govde.get("data"), dict):
        merkez = [govde["data"]]
    m = _sozluk(merkez[0]) if merkez else {}
    alan = {k: _al(m, v) for k, v in _MERKEZ.items()}
    alan["kurulus_tescil"] = tarih(alan["kurulus_tescil"])
    alan["terkin_tescil"] = tarih(alan["terkin_tescil"])
    alan["ise_baslama"] = tarih(alan["ise_baslama"])
    gruplar = dict(gorunum.get("gruplar") or {})
    # Kart 04 şerh, şube ve mümessil grupları belgede adlandırılmadığından yanıtın içindeki
    # diğer satır listeleri de grup olarak alınır (merkez nesnesi ve data kökü).
    kaplar = [merkez[0] if merkez and isinstance(merkez[0], dict) else None,
              govde if isinstance(govde, dict) else None,
              govde.get("data") if isinstance(govde, dict) and isinstance(govde.get("data"), dict) else None]
    bilinen = {_anahtar(g) for g in gruplar}
    for kap in kaplar:
        for k, v in (kap or {}).items():
            if _anahtar(k) in bilinen:
                continue
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                gruplar[k] = {"rows": v}
                bilinen.add(_anahtar(k))
    adres = gruplar.get("AdresDetay", {}).get("rows") or []
    a = _sozluk(adres[0]) if adres else {}
    alan["il"] = _al(a, ("il", "iladi"))
    alan["ilce"] = _al(a, ("ilce", "ilceadi"))
    alan["mahalle"] = _al(a, ("mahalle", "mahalleadi", "koymahalle"))
    alan["posta_kodu"] = _al(a, ("postakodu",))
    alan["uavt_kodu"] = _al(a, ("uavtkodu", "adreskodu", "uavtadreskodu", "binakodu")) or _al(m, ("uavtkodu", "adreskodu"))
    if not alan["adres"]:
        alan["adres"] = _al(a, ("adres", "acikadres", "tamadres"))
    sermaye = gruplar.get("SermayeDetay", {}).get("rows") or []
    if not alan["sermaye"] and sermaye:
        alan["sermaye"] = _al(_sozluk(sermaye[0]), ("sermaye", "taahhutedilensermaye", "sermayetutari", "tutar"))
    ana = ""
    nace: list[str] = []
    for n in gruplar.get("Naceler", {}).get("rows") or []:
        s = _sozluk(n)
        kod = _al(s, ("nacekodu", "nace"))
        if kod and kod not in nace:
            nace.append(kod)
        if not ana and str(s.get("anafaaliyetmi") or s.get("anafaliyetmi") or "").lower() == "true":
            ana = kod
    alan["nace_ana"] = ana
    alan["nace_kodlari"] = nace
    alan["sermaye_tutar"] = sayi(alan["sermaye"])
    alan["sermaye_para_birimi"] = _para_birimi(alan["sermaye"]) or ("TRY" if alan["sermaye_tutar"] is not None else "")
    # Anonim şirkette pay devri sicile tescil edilmez: ortaklık yalnız tescilli (kuruluş) yapıyı gösterir.
    tur_metni = _anahtar(alan.get("isletme_turu", "") + " " + alan.get("firma_nevi", ""))
    alan["ortaklik_notu"] = ("Anonim şirket: ortaklık yalnız sicile tescilli yapıdır; güncel pay sahipliği pay defterinden teyit edilir."
                             if "anonim" in tur_metni else "")
    mumessil_grup = next((g for g in gruplar if _anahtar(g) in {_anahtar(a) for a in _MUMESSIL_GRUPLARI}), "")
    alan["kisiler"] = (_kisiler(gruplar, "AktifTemsilciler", "YETKILI") + _kisiler(gruplar, "Ortaklar", "ORTAK")
                       + _kisiler(gruplar, "Denetciler", "DENETCI")
                       + (_kisiler(gruplar, mumessil_grup, "MUMESSIL") if mumessil_grup else []))
    iflas = gruplar.get("IflasKonkordato", {}).get("rows") or []
    alan["iflas_konkordato"] = "; ".join(
        x for x in (" ".join(y for y in (_al(_sozluk(i), ("talepturu",)), _al(_sozluk(i), ("konkordatoturu",)),
                                         _al(_sozluk(i), ("karartarihi",))) if y) for i in iflas) if x)
    alan["serhler"] = _serhler(gruplar)
    alan["subeler"] = _subeler(gruplar)
    alan["sube_sayisi"] = len(alan["subeler"]) if alan["subeler"] else None
    alan["bulunamadi"] = not m
    tur_ad = _anahtar(alan.get("isletme_turu", "") + " " + alan.get("firma_nevi", ""))
    alan["kayit_turu"] = "" if not m else ("SAHIS_ISLETMESI" if any(k in tur_ad for k in _SAHIS) and "sirket" not in tur_ad else "SIRKET")
    if alan["kayit_turu"] == "SAHIS_ISLETMESI":
        alan["ortaklik_notu"] = ""
    return alan


def kaydet(session: Session, party_id: str, alan: dict, *, kaynak: str, kart: str, evidence_id: str | None,
           ham: dict, kaydeden: str, now: datetime) -> str:
    from ulid import ULID

    sicil_id = str(ULID())
    sutun = ("unvan", "mersis_no", "vergi_no", "sicil_no", "sicil_mudurlugu", "isletme_turu", "firma_nevi", "firma_nevi_alt",
             "merkez_sube", "sube_merkez_mersis", "kurulus_tescil", "terkin_tescil", "durum", "adres", "il", "ilce", "sermaye", "nace_ana",
             "vergi_dairesi", "ise_baslama", "faaliyet_konusu", "internet_sitesi", "iflas_konkordato", "sube_sayisi",
             "uavt_kodu", "mahalle", "posta_kodu", "sermaye_tutar", "sermaye_para_birimi", "nace_kodlari", "ortaklik_notu", "kayit_turu")
    bos_olabilir = ("kurulus_tescil", "terkin_tescil", "ise_baslama", "sube_sayisi", "sermaye_tutar")
    deger = {k: alan.get(k) if k in bos_olabilir else (alan.get(k) or "") for k in sutun}
    deger["nace_kodlari"] = list(alan.get("nace_kodlari") or [])
    session.execute(
        text(
            f"""
            INSERT INTO party_sicil (id, party_id, kaynak, kart, evidence_id, sorgu_zamani, {", ".join(sutun)}, ham, bulunamadi, kaydeden)
            VALUES (:id, :party, :kaynak, :kart, :ev, :now, {", ".join(":" + k for k in sutun)}, :ham, :yok, :kim)
            """
        ),
        {"id": sicil_id, "party": party_id, "kaynak": kaynak, "kart": kart, "ev": evidence_id, "now": now,
         "ham": Jsonb(kimlik_temizle(ham)), "yok": bool(alan.get("bulunamadi")), "kim": kaydeden, **deger},
    )
    for k in alan.get("kisiler") or []:
        session.execute(
            text(
                """
                INSERT INTO party_sicil_kisi (id, sicil_id, tur, sira, kimlik_maskeli, ad_unvan, gorev, temsil_sekli,
                                              yetki_baslangic, yetki_suresi, musterek, pay,
                                              kisi_turu, yetki_bitis, yetki_kapsami, teyit_gerekir, pay_tutar, pay_yuzde)
                VALUES (:id, :sicil, :tur, :sira, :kimlik, :ad, :gorev, :temsil, :bas, :sure, :musterek, :pay,
                        :kturu, :bitis, :kapsam, :teyit, :ptutar, :pyuzde)
                """
            ),
            {"id": str(ULID()), "sicil": sicil_id, "tur": k["tur"], "sira": k["sira"], "kimlik": k["kimlik_maskeli"],
             "ad": k["ad_unvan"], "gorev": k["gorev"], "temsil": k["temsil_sekli"], "bas": k["yetki_baslangic"],
             "sure": k["yetki_suresi"], "musterek": k["musterek"], "pay": k["pay"],
             "kturu": k.get("kisi_turu") or "", "bitis": k.get("yetki_bitis"), "kapsam": k.get("yetki_kapsami") or "",
             "teyit": bool(k.get("teyit_gerekir")), "ptutar": k.get("pay_tutar"), "pyuzde": k.get("pay_yuzde")},
        )
    for r in alan.get("serhler") or []:
        session.execute(
            text(
                """
                INSERT INTO party_sicil_serh (id, sicil_id, sira, tur, aciklama, karar_tarihi, muhlet_bitis, mahkeme, durum)
                VALUES (:id, :sicil, :sira, :tur, :aciklama, :karar, :muhlet, :mahkeme, :durum)
                """
            ),
            {"id": str(ULID()), "sicil": sicil_id, "sira": r["sira"], "tur": r["tur"], "aciklama": r["aciklama"],
             "karar": r["karar_tarihi"], "muhlet": r["muhlet_bitis"], "mahkeme": r["mahkeme"], "durum": r["durum"]},
        )
    for r in alan.get("subeler") or []:
        session.execute(
            text(
                """
                INSERT INTO party_sicil_sube (id, sicil_id, sira, mersis_no, unvan, sicil_no, sicil_mudurlugu, adres, il, ilce,
                                              durum, kurulus_tescil, terkin_tescil)
                VALUES (:id, :sicil, :sira, :mersis, :unvan, :sicil_no, :mud, :adres, :il, :ilce, :durum, :kurulus, :terkin)
                """
            ),
            {"id": str(ULID()), "sicil": sicil_id, "sira": r["sira"], "mersis": r["mersis_no"], "unvan": r["unvan"],
             "sicil_no": r["sicil_no"], "mud": r["sicil_mudurlugu"], "adres": r["adres"], "il": r["il"], "ilce": r["ilce"],
             "durum": r["durum"], "kurulus": r["kurulus_tescil"], "terkin": r["terkin_tescil"]},
        )
    return sicil_id


def guncel(session: Session, party_id: str) -> dict | None:
    s = session.execute(
        text("SELECT * FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1"), {"p": party_id}
    ).mappings().one_or_none()
    if s is None:
        return None
    kisiler = session.execute(
        text("SELECT * FROM party_sicil_kisi WHERE sicil_id = :s ORDER BY tur DESC, sira"), {"s": s["id"]}
    ).mappings().all()
    serhler = session.execute(
        text("SELECT * FROM party_sicil_serh WHERE sicil_id = :s ORDER BY sira"), {"s": s["id"]}
    ).mappings().all()
    subeler = session.execute(
        text("SELECT * FROM party_sicil_sube WHERE sicil_id = :s ORDER BY sira"), {"s": s["id"]}
    ).mappings().all()
    adet = session.execute(text("SELECT count(*) FROM party_sicil WHERE party_id = :p"), {"p": party_id}).scalar()
    return {**{k: v for k, v in s.items() if k != "ham"}, "kisiler": [dict(k) for k in kisiler],
            "serhler": [dict(r) for r in serhler], "subeler": [dict(r) for r in subeler], "sorgu_sayisi": adet}


class HttpTransport:
    """Canlı Apivom taşıması. Anahtar yalnız başlıkta gider; hata gövdesi yazılmaz."""

    def __init__(self) -> None:
        import httpx

        self._client = httpx.Client(follow_redirects=False)

    def request(self, method: str, url: str, headers: dict, body: dict | None, timeout: float) -> dict:
        import httpx

        try:
            r = self._client.request(method, url, headers=headers, json=body, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise TimeoutError("zaman aşımı") from exc
        try:
            govde = r.json()
        except ValueError:
            govde = {}
        return {"status": r.status_code, "body": govde if isinstance(govde, dict) else {"data": govde}}

    def close(self) -> None:
        self._client.close()


_DUR = {"ANAHTAR", "BUTCE", "KAPALI", "ROTA", "ANAHTAR_YOK"}


def _harcanan(session: Session, gun: date) -> Decimal:
    v = session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :d"), {"d": gun}).scalar()
    return Decimal(str(v)) if v is not None else Decimal("0")


def _harca(session: Session, gun: date, tutar: Decimal) -> None:
    session.execute(
        text(
            """
            INSERT INTO apivom_budget_day (day, spent_usd) VALUES (:d, :t)
            ON CONFLICT (day) DO UPDATE SET spent_usd = apivom_budget_day.spent_usd + EXCLUDED.spent_usd
            """
        ),
        {"d": gun, "t": tutar},
    )


def adaylar(session: Session, *, yenile_gun: int | None = None, party_ids: list[str] | None = None, azami: int = 10) -> list[dict]:
    """Geçerli VKN'li aktif tüzel kişiler ve VKN'si olan gerçek kişiler (şahıs işletmesi adayı);
    sicil kaydı olmayanlar (ya da yenile_gun'den eski olanlar). TOBB sorgusu VKN ile yapılır."""
    kosul = "NOT EXISTS (SELECT 1 FROM party_sicil s WHERE s.party_id = p.id)"
    if yenile_gun is not None:
        kosul = f"NOT EXISTS (SELECT 1 FROM party_sicil s WHERE s.party_id = p.id AND s.sorgu_zamani > now() - make_interval(days => {int(yenile_gun)}))"
    ek = "AND p.id = ANY(:ids)" if party_ids else ""
    satirlar = session.execute(
        text(
            f"""
            SELECT p.id, i.id_value AS vkn FROM party p
            JOIN party_identifier i ON i.party_id = p.id AND i.id_type = 'VKN' AND i.active
            WHERE p.party_type IN ('TUZEL', 'GERCEK') AND p.status = 'AKTIF' AND {kosul} {ek}
            ORDER BY (p.party_type <> 'TUZEL'), p.code LIMIT :n
            """
        ),
        {"n": azami, "ids": party_ids or []},
    ).mappings().all()
    return [dict(r) for r in satirlar if vkn_gecerli(r["vkn"])]


def _butce_harcanan(session: Session, kaynak: str, gun: date) -> Decimal:
    v = session.execute(text("SELECT harcanan FROM sicil_butce_gun WHERE kaynak = :k AND gun = :g"), {"k": kaynak, "g": gun}).scalar()
    return Decimal(str(v)) if v is not None else Decimal("0")


def _butce_yaz(session: Session, kaynak: str, gun: date, tutar: Decimal) -> None:
    session.execute(
        text(
            """
            INSERT INTO sicil_butce_gun (kaynak, gun, harcanan, sorgu) VALUES (:k, :g, :t, 1)
            ON CONFLICT (kaynak, gun) DO UPDATE SET harcanan = sicil_butce_gun.harcanan + EXCLUDED.harcanan,
                                                    sorgu = sicil_butce_gun.sorgu + 1
            """
        ),
        {"k": kaynak, "g": gun, "t": tutar},
    )


def _tobb_toplu(session: Session, principal: Principal, now: datetime, *, kart: str, azami: int,
                party_ids: list[str] | None, yenile_gun: int | None, transport: Any, ayar: Any, bekle: float | None) -> dict:
    from mdorm import tobb

    ayar = ayar or tobb.ayar_oku()
    if not ayar.etkin:
        return {"durum": "KAPALI", "kaynak": "TOBB", "sorgulanan": 0}
    if not ayar.hazir():
        return {"durum": "ANAHTAR_YOK", "kaynak": "TOBB", "sorgulanan": 0}
    if kart not in ("KART01", "KART02", "KART03", "KART04"):
        raise MdormError("KART", "Kart KART01-KART04 olmalı.", 400)
    fiyat = ayar.fiyat[kart]
    aralik = ayar.aralik_sn if bekle is None else bekle
    tasima = transport or tobb.HttpTasima()
    sayac = {"sorgulanan": 0, "kaydedilen": 0, "bulunamadi": 0, "hata": 0, "maliyet_tl": Decimal("0")}
    neden = ""
    try:
        for i, aday in enumerate(adaylar(session, yenile_gun=yenile_gun, party_ids=party_ids, azami=azami)):
            gun = now.date()
            if ayar.gunluk_butce_tl is not None and _butce_harcanan(session, "TOBB", gun) + fiyat > ayar.gunluk_butce_tl:
                neden = "BUTCE"
                break
            if i and aralik:
                time.sleep(aralik)
            y = tobb.kart_sorgu(ayar, aday["vkn"], kart, tasima)
            sayac["sorgulanan"] += 1
            if y["durum"] in ("ANAHTAR", "BAKIYE"):
                neden = y["durum"]
                sayac["hata"] += 1
                break
            if y["durum"] == "HATA":
                sayac["hata"] += 1
                if y["status"] != 200:
                    continue
            # Yanıt geldiyse ücret düşmüş sayılır (bulunamayan dahil; belge aksini söylemiyor).
            _butce_yaz(session, "TOBB", gun, fiyat)
            sayac["maliyet_tl"] += fiyat
            if y["durum"] == "HATA":
                session.commit()
                continue
            ham = tobb.gazete_ayikla(y["govde"] if isinstance(y["govde"], (dict, list)) else {})
            ham = ham if isinstance(ham, dict) else {"data": ham}
            alan = ayikla(ham, tobb.gorunum(ham))
            kaydet(session, aday["id"], alan, kaynak="TOBB_SIRKET_KARTI", kart=kart, evidence_id=None,
                   ham=ham, kaydeden=principal.sub, now=now)
            sayac["bulunamadi"] += int(bool(alan.get("bulunamadi")))
            sayac["kaydedilen"] += 1
            session.commit()
    finally:
        if transport is None:
            tasima.close()
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SICIL_SORGU",
                 object_ref="sicil:toplu", detail={**{k: str(v) for k, v in sayac.items()}, "kaynak": "TOBB", "kart": kart, "neden": neden})
    session.commit()
    return {"durum": neden or "TAMAM", "kaynak": "TOBB", **{k: (str(v) if isinstance(v, Decimal) else v) for k, v in sayac.items()}}


def toplu_sorgu(session: Session, principal: Principal, now: datetime, *, kart: str = "KART04", azami: int = 10,
                party_ids: list[str] | None = None, yenile_gun: int | None = None, transport: Any = None,
                settings: Any = None, bekle: float | None = None, kaynak: str | None = None) -> dict:
    """Seçilen tüzel kişileri sorgular ve sicil kaydı yazar. Her kayıt kendi işleminde kalıcılaşır.
    Çıktıda yalnız sayılar vardır. Kimlik, bakiye, bütçe ya da yetki hatasında durur.
    kaynak: TOBB (varsayılan, MDORM_SICIL_KAYNAK) ya da APIVOM."""
    if not ({"ANA_VERI_BIRIMI", "BT_YONETICISI"} & set(principal.roles)):
        raise MdormError("YETKI", "Sicil sorgusu yetkisi yok.", 403)
    import os

    if kaynak is None and isinstance(settings, apivom.ApivomSettings):
        kaynak = "APIVOM"
    kaynak = (kaynak or os.environ.get("MDORM_SICIL_KAYNAK") or "TOBB").strip().upper()
    if kaynak == "TOBB":
        return _tobb_toplu(session, principal, now, kart=kart, azami=azami, party_ids=party_ids, yenile_gun=yenile_gun,
                           transport=transport, ayar=settings, bekle=bekle)
    if kaynak != "APIVOM":
        raise MdormError("KAYNAK", "Kaynak TOBB ya da APIVOM olmalı.", 400)
    bekle = bekle or 0.0
    ayar = settings or apivom.load_settings()
    if not ayar.enabled:
        return {"durum": "KAPALI", "sorgulanan": 0}
    if not ayar.plain_key():
        return {"durum": "ANAHTAR_YOK", "sorgulanan": 0}
    if kart not in apivom._DEFAULT_ROUTES or kart in {"BALANCE", "SUBE"}:
        raise MdormError("KART", "Kart KART01-KART04 olmalı.", 400)
    tasima = transport or HttpTransport()
    sayac = {"sorgulanan": 0, "kaydedilen": 0, "bulunamadi": 0, "onbellek": 0, "ucretli": 0, "hata": 0, "maliyet_usd": Decimal("0")}
    neden = ""
    try:
        for aday in adaylar(session, yenile_gun=yenile_gun, party_ids=party_ids, azami=azami):
            gun = now.date()
            sonuc = apivom.query_card(ayar, "SICIL", {"VergiNo": aday["vkn"]}, transport=tasima, kart_kodu=kart,
                                      spent_usd=_harcanan(session, gun), now=now, ham_dondur=True)
            sayac["sorgulanan"] += 1
            if sonuc.get("gerekce") in _DUR or sonuc.get("durum") in {"NOT_CONFIGURED"}:
                neden = str(sonuc.get("gerekce") or sonuc.get("durum"))
                sayac["hata"] += 1
                break
            if sonuc.get("durum") == "UNAVAILABLE":
                sayac["hata"] += 1
                if sonuc.get("gerekce") == "BUTCE":
                    neden = "BUTCE"
                    break
                continue
            ham = sonuc.pop("ham_govde", {}) or {}
            kanit = apivom.store_evidence(session, sonuc, party_id=aday["id"], actor=principal.sub, now=now)
            alan = ayikla(ham)
            kaydet(session, aday["id"], alan, kaynak="APIVOM_ATLAS_MERSIS", kart=kart, evidence_id=kanit["evidence_id"],
                   ham=ham, kaydeden=principal.sub, now=now)
            maliyet = Decimal(str(sonuc.get("maliyet_usd") or "0"))
            if maliyet:
                _harca(session, gun, maliyet)
                sayac["ucretli"] += 1
            sayac["maliyet_usd"] += maliyet
            sayac["onbellek"] += int(bool(sonuc.get("cached")))
            sayac["bulunamadi"] += int(bool(alan.get("bulunamadi")))
            sayac["kaydedilen"] += 1
            session.commit()
            if bekle:
                time.sleep(bekle)
    finally:
        if transport is None:
            tasima.close()
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SICIL_SORGU",
                 object_ref="sicil:toplu", detail={**{k: str(v) for k, v in sayac.items()}, "kart": kart, "neden": neden})
    session.commit()
    return {"durum": neden or "TAMAM", **{k: (str(v) if isinstance(v, Decimal) else v) for k, v in sayac.items()}}
