"""Yabancı iş ortağı doğrulama: ülke sicilleri ve KDV servisleri (0.1.187, 2 Ocak 2027 kullanıcı isteği).

Kimya'nın ihracat yaptığı ülkelerde müşteri kartındaki vergi / sicil numarası, ücretsiz ve resmî kaynaklara
sistemden sisteme sorulur. Her sorgu `dis_dogrulama` tablosuna tarihli, değiştirilemez bir satır olarak yazılır.
Sonuç iş ortağı altın kaydını DEĞİŞTİRMEZ: karttaki düzeltme Muhasebe / Ana Veri Birimi kararıdır.

Kaynaklar (anahtar istemeyenler varsayılan olarak hazırdır, anahtar isteyenler anahtar dosyası verilince açılır):

    VIES          AB Komisyonu KDV numarası doğrulama (AB 27 + Kuzey İrlanda)
    ANAF          Romanya Maliyesi KDV ve faal mükellef sorgusu
    FR_RNE        Fransa Annuaire des Entreprises (SIREN, faal mi)
    CZ_ARES       Çekya ARES sicili (IČO)
    PL_WL         Polonya Maliye "beyaz liste" KDV mükellef sorgusu (NIP)
    FI_PRH        Finlandiya PRH / YTJ sicili (Y-tunnus)
    NO_BRREG      Norveç Brønnøysund sicili (kuruluş no)
    CH_UID        İsviçre UID sicili (UID / KDV)
    GLEIF         Dünya çapında tüzel kişi kimlik numarası (LEI)
    GB_HMRC       İngiltere KDV numarası (HMRC; uygulama kaydı ve istemci sırrı gerekir)
    GB_CH         İngiltere Companies House (ücretsiz API anahtarı gerekir)
    ACIK_VERI     Ülkenin indirilebilir sicil dosyası (Ukrayna, Moldova, İsrail, Letonya, Brezilya...); ağ yok

Dışarı yalnız ülke kodu ve numara gider; unvan, adres, kart kodu gönderilmez.
İstek atmak için MDORM_DIS_DOGRULAMA_ENABLED=1 gerekir; kapalıyken komut yalnız sayar.
"""

from __future__ import annotations

import csv
import difflib
import io
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable
from xml.etree import ElementTree as ET

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.security import Principal
from mdorm.turkish import normalize_title

# --- Kaynak tanımları ---------------------------------------------------------------------------

VIES_UYE = frozenset("AT BE BG CY CZ DE DK EE EL ES FI FR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK XI".split())
# ISO 3166 → VIES kodu (Yunanistan EL, Kuzey İrlanda XI ayrı yazılır).
_ISO_VIES = {"GR": "EL"}


@dataclass(frozen=True)
class Kaynak:
    kod: str
    ad: str
    ulkeler: tuple[str, ...]
    numara: str  # ne sorulur
    dogrular: str  # ne döner
    adres: str  # resmî sayfa
    anahtar: str = ""  # gerekiyorsa ortam değişkeni


KAYNAKLAR: dict[str, Kaynak] = {k.kod: k for k in (
    Kaynak("VIES", "AB Komisyonu VIES KDV doğrulama", tuple(sorted(VIES_UYE)), "KDV numarası",
           "KDV kaydı geçerli mi, çoğu ülkede unvan ve adres", "https://ec.europa.eu/taxation_customs/vies/"),
    Kaynak("ANAF", "Romanya Maliyesi ANAF", ("RO",), "CUI (RO öneksiz)",
           "KDV kaydı, faal mi (inactiv), unvan, adres", "https://webservicesp.anaf.ro"),
    Kaynak("FR_RNE", "Fransa Annuaire des Entreprises", ("FR",), "SIREN (KDV numarasının son 9 hanesi)",
           "Faal mi, unvan, merkez adresi, kuruluş / kapanış tarihi", "https://annuaire-entreprises.data.gouv.fr"),
    Kaynak("CZ_ARES", "Çekya ARES sicili", ("CZ",), "IČO (8 hane)",
           "Unvan, adres, kuruluş / kapanış tarihi, DIČ", "https://ares.gov.cz"),
    Kaynak("PL_WL", "Polonya Maliye beyaz liste", ("PL",), "NIP (10 hane)",
           "KDV durumu (Czynny / Zwolniony / kayıtsız), unvan, adres, KRS, REGON", "https://www.podatki.gov.pl/wykaz-podatnikow-vat-wyszukiwarka"),
    Kaynak("FI_PRH", "Finlandiya PRH / YTJ sicili", ("FI",), "Y-tunnus (1234567-8)",
           "Unvan, adres, kayıt / bitiş tarihi, sicil durumu", "https://www.ytj.fi"),
    Kaynak("NO_BRREG", "Norveç Brønnøysund sicili", ("NO",), "Kuruluş no (9 hane)",
           "Unvan, adres, KDV kaydı, iflas / tasfiye / silinme", "https://data.brreg.no/enhetsregisteret/"),
    Kaynak("CH_UID", "İsviçre UID sicili", ("CH", "LI"), "UID (CHE-123.456.789)",
           "Unvan, adres, UID durumu, KDV kaydı", "https://www.uid.admin.ch"),
    Kaynak("GLEIF", "GLEIF tüzel kişi kimlik numarası (LEI)", ("*",), "LEI (20 karakter)",
           "Resmî unvan, adres, LEI ve şirket durumu", "https://www.gleif.org/en/lei-data/gleif-api"),
    Kaynak("GB_HMRC", "İngiltere HMRC KDV numarası", ("GB",), "VRN (9 ya da 12 hane)",
           "KDV kaydı, unvan, adres", "https://www.tax.service.gov.uk/check-vat-number/enter-vat-details",
           anahtar="MDORM_HMRC_ANAHTAR_DOSYASI"),
    Kaynak("GB_CH", "İngiltere Companies House", ("GB",), "Şirket no (8 karakter)",
           "Faal mi, unvan, kayıtlı adres, kuruluş / kapanış", "https://find-and-update.company-information.service.gov.uk",
           anahtar="MDORM_COMPANIES_HOUSE_ANAHTAR_DOSYASI"),
    Kaynak("ACIK_VERI", "Ülke sicilinin açık veri dosyası", ("*",), "Dosyadaki sicil / vergi numarası",
           "Dosyada var mı, unvan, faal mi (dosyanın sütununa göre)", "Ülkenin açık veri portalı"),
)}

SONUCLAR = ("GECERLI", "GECERSIZ", "BULUNAMADI", "FAAL_DEGIL", "SERVIS_YOK", "HATA")
SONUC_AD = {"GECERLI": "Geçerli / faal", "GECERSIZ": "Numara geçersiz", "BULUNAMADI": "Sicilde yok",
            "FAAL_DEGIL": "Kayıtlı ama faal değil", "SERVIS_YOK": "Servis cevap vermedi", "HATA": "Hata"}

# Kart ve listelerde ülke adı Türkçe yazılır (Logo CLCARD, Shipments klasörü).
ULKE_AD = {
    "ALMANYA": "DE", "AVUSTURYA": "AT", "BELÇIKA": "BE", "BULGARISTAN": "BG", "KIBRIS": "CY", "GÜNEY KIBRIS": "CY",
    "ÇEKYA": "CZ", "ÇEK CUMHURIYETI": "CZ", "DANIMARKA": "DK", "ESTONYA": "EE", "YUNANISTAN": "GR", "İSPANYA": "ES",
    "ISPANYA": "ES", "FINLANDIYA": "FI", "FRANSA": "FR", "HIRVATISTAN": "HR", "MACARISTAN": "HU", "İRLANDA": "IE",
    "IRLANDA": "IE", "İTALYA": "IT", "ITALYA": "IT", "LITVANYA": "LT", "LÜKSEMBURG": "LU", "LETONYA": "LV", "MALTA": "MT",
    "HOLLANDA": "NL", "POLONYA": "PL", "PORTEKIZ": "PT", "ROMANYA": "RO", "İSVEÇ": "SE", "ISVEÇ": "SE", "SLOVENYA": "SI",
    "SLOVAKYA": "SK", "İNGILTERE": "GB", "INGILTERE": "GB", "BIRLEŞIK KRALLIK": "GB", "İSVIÇRE": "CH", "ISVIÇRE": "CH",
    "NORVEÇ": "NO", "LIHTENŞTAYN": "LI", "UKRAYNA": "UA", "MOLDOVA": "MD", "İSRAIL": "IL", "ISRAIL": "IL",
    "BREZILYA": "BR", "ABD": "US", "AMERIKA BIRLEŞIK DEVLETLERI": "US", "JAPONYA": "JP", "YENI ZELANDA": "NZ",
    "KANADA": "CA", "RUSYA": "RU", "SIRBISTAN": "RS", "GÜRCISTAN": "GE", "BIRLEŞIK ARAP EMIRLIKLERI": "AE", "BAE": "AE",
    "TÜRKIYE": "TR", "TURKIYE": "TR",
}


def _katla(ad: str) -> str:
    from mdorm.turkish import tr_upper

    return re.sub(r"\s+", " ", tr_upper(ad).replace("İ", "I")).strip()


_ULKE_AD_KATLI = {_katla(k): v for k, v in ULKE_AD.items()}


def ulke_kodu(deger: str | None) -> str:
    """ISO iki harf ya da Türkçe ülke adı → ISO kodu (EL → GR). Tanınmazsa boş."""
    d = (deger or "").strip()
    if not d:
        return ""
    if re.fullmatch(r"[A-Za-z]{2}", d):
        k = d.upper()
        return "GR" if k == "EL" else k
    return _ULKE_AD_KATLI.get(_katla(d), "")


# --- Numara biçimi ------------------------------------------------------------------------------

def _sade(numara: str) -> str:
    return re.sub(r"[\s.\-/_,]", "", (numara or "").upper())


def vies_kodu(ulke: str) -> str:
    return _ISO_VIES.get(ulke, ulke)


def kdv_govde(ulke: str, numara: str) -> str:
    """Ülke öneki (ISO ya da VIES) ve ülkeye özgü ek (MVA, MWST, TVA, IVA) atılmış numara."""
    n = _sade(numara)
    for onek in sorted({ulke, vies_kodu(ulke), "CHE" if ulke in ("CH", "LI") else ""} - {""}, key=len, reverse=True):
        if n.startswith(onek) and len(n) > len(onek) + 1:
            n = n[len(onek):]
            break
    for ek in ("MVA", "MWST", "TVA", "IVA", "HR"):
        if ulke in ("NO", "CH", "LI") and n.endswith(ek):
            n = n[: -len(ek)]
    return n


def lei_gecerli(n: str) -> bool:
    """ISO 17442: 20 karakter, ISO 7064 mod 97-10 denetimi."""
    if not re.fullmatch(r"[0-9A-Z]{18}[0-9]{2}", n or ""):
        return False
    sayi = "".join(str(int(c, 36)) for c in n)
    return int(sayi) % 97 == 1


def sorgu_plani(ulke: str, numara: str, numara_turu: str = "") -> list[tuple[str, str]]:
    """Bu numara için sorulacak (kaynak, kaynağa giden numara) çiftleri. Boşsa otomatik kaynak yok."""
    ulke = ulke_kodu(ulke)
    n = _sade(numara)
    tur = (numara_turu or "").upper()
    if not n or not ulke:
        return []
    if lei_gecerli(n) or tur == "LEI":
        return [("GLEIF", n)] if lei_gecerli(n) else []
    plan: list[tuple[str, str]] = []
    g = kdv_govde(ulke, n)
    if vies_kodu(ulke) in VIES_UYE and tur in ("", "KDV") and re.fullmatch(r"[0-9A-Z+*]{2,12}", g):
        plan.append(("VIES", g))
    if ulke == "RO" and re.fullmatch(r"\d{2,10}", g):
        plan.append(("ANAF", g))
    elif ulke == "FR":
        if re.fullmatch(r"[0-9A-Z]{2}\d{9}", g):
            plan.append(("FR_RNE", g[2:]))
        elif re.fullmatch(r"\d{9}|\d{14}", g):
            plan.append(("FR_RNE", g[:9]))
    elif ulke == "CZ" and re.fullmatch(r"\d{8}", g):
        plan.append(("CZ_ARES", g))
    elif ulke == "PL" and re.fullmatch(r"\d{10}", g):
        plan.append(("PL_WL", g))
    elif ulke == "FI" and re.fullmatch(r"\d{8}", g):
        plan.append(("FI_PRH", f"{g[:7]}-{g[7]}"))
    elif ulke == "NO" and re.fullmatch(r"\d{9}", g):
        plan.append(("NO_BRREG", g))
    elif ulke in ("CH", "LI") and re.fullmatch(r"\d{9}", g):
        plan.append(("CH_UID", g))
    elif ulke == "GB":
        if tur in ("", "KDV") and re.fullmatch(r"\d{9}|\d{12}", g):
            plan.append(("GB_HMRC", g))
        elif tur in ("", "SICIL") and re.fullmatch(r"(\d{8}|[A-Z]{2}\d{6})", g):
            plan.append(("GB_CH", g))
    return plan


# --- Ayar ve taşıma ----------------------------------------------------------------------------

def _flag(v: str | None) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "evet", "yes"}


def _sir_oku(yol: str) -> dict[str, str]:
    """ad=deger satırlı sır dosyası; tek satırsa {"anahtar": satır}. Dosya ACL'i kapalı olmalı."""
    if not yol or not Path(yol).is_file():
        return {}
    from mdorm.clm_gate import assert_secret_acl
    from mdorm.errors import ConfigError

    try:
        assert_secret_acl(Path(yol))
    except OSError:
        raise ConfigError("Doğrulama anahtar dosyası okunamadı. Bağlantı kapalıdır.") from None
    cikti: dict[str, str] = {}
    for satir in Path(yol).read_text(encoding="utf-8-sig").splitlines():
        s = satir.strip()
        if not s or s.startswith("#"):
            continue
        ad, esit, deger = s.partition("=")
        if esit:
            cikti[ad.strip().lower()] = deger.strip()
        else:
            cikti.setdefault("anahtar", s)
    return cikti


@dataclass
class Ayar:
    etkin: bool = False
    aralik_sn: float = 1.2
    zaman_asimi: float = 30.0
    azami_deneme: int = 4
    companies_house: str = field(default="", repr=False)
    hmrc_id: str = field(default="", repr=False)
    hmrc_sir: str = field(default="", repr=False)
    hmrc_taban: str = "https://api.service.hmrc.gov.uk"

    def hazir(self, kaynak: str) -> bool:
        if kaynak == "GB_CH":
            return bool(self.companies_house)
        if kaynak == "GB_HMRC":
            return bool(self.hmrc_id and self.hmrc_sir)
        return kaynak in KAYNAKLAR

    def acik(self) -> dict:
        return {"etkin": self.etkin, "aralik_sn": self.aralik_sn,
                "kaynaklar": {k: self.hazir(k) for k in KAYNAKLAR if k != "ACIK_VERI"}}


def ayar_oku(environ: dict[str, str] | None = None) -> Ayar:
    env = environ if environ is not None else os.environ
    ch = _sir_oku((env.get("MDORM_COMPANIES_HOUSE_ANAHTAR_DOSYASI") or "").strip())
    hm = _sir_oku((env.get("MDORM_HMRC_ANAHTAR_DOSYASI") or "").strip())
    return Ayar(
        etkin=_flag(env.get("MDORM_DIS_DOGRULAMA_ENABLED")),
        aralik_sn=float((env.get("MDORM_DIS_DOGRULAMA_ARALIK_SN") or "1.2").strip() or "1.2"),
        zaman_asimi=float((env.get("MDORM_DIS_DOGRULAMA_ZAMAN_ASIMI_SN") or "30").strip() or "30"),
        companies_house=ch.get("anahtar", "") or ch.get("api_key", ""),
        hmrc_id=hm.get("client_id", ""), hmrc_sir=hm.get("client_secret", ""),
        hmrc_taban=(hm.get("taban") or "https://api.service.hmrc.gov.uk").rstrip("/"),
    )


class HttpTasima:
    """Canlı taşıma. Anahtar ve hata gövdesi yazılmaz; yönlendirme izlenmez."""

    def __init__(self) -> None:
        import httpx

        self._c = httpx.Client(follow_redirects=False, headers={"User-Agent": "MDORM-dis-dogrulama/1"})

    def istek(self, yontem: str, url: str, *, params: dict | None = None, headers: dict | None = None,
              json_govde: Any = None, form: dict | None = None, icerik: bytes | None = None,
              auth: tuple[str, str] | None = None, timeout: float = 30.0) -> dict:
        import httpx

        try:
            r = self._c.request(yontem, url, params=params, headers=headers, json=json_govde, data=form, content=icerik,
                                auth=auth, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise TimeoutError("zaman aşımı") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError(type(exc).__name__) from exc
        try:
            govde = r.json()
        except ValueError:
            govde = None
        return {"status": r.status_code, "body": govde, "text": r.text if govde is None else "",
                "retry_after": r.headers.get("Retry-After")}

    def close(self) -> None:
        self._c.close()


_GECICI = (429, 500, 502, 503, 504)


def _iste(ayar: Ayar, tasima: Any, uyu: Callable[[float], None], yontem: str, url: str, **kw) -> dict:
    """429 / 5xx / ağ hatasında bekleyip yeniden dener. Son yanıtı (ya da status 0) döner."""
    son = {"status": 0, "body": None, "text": "", "retry_after": None}
    for deneme in range(ayar.azami_deneme):
        try:
            y = tasima.istek(yontem, url, timeout=ayar.zaman_asimi, **kw)
        except (TimeoutError, ConnectionError):
            uyu(min(60.0, 5.0 * (deneme + 1)))
            continue
        if y["status"] in _GECICI:
            try:
                bekle = float(y.get("retry_after") or 0)
            except ValueError:
                bekle = 0.0
            uyu(max(bekle, 5.0 * (deneme + 1)))
            son = y
            continue
        return y
    return son


def _sonuc(sonuc: str, *, faal: bool | None = None, unvan: str = "", adres: str = "", durum: str = "",
           resmi_no: str = "", ham: Any = None, status: int = 0) -> dict:
    return {"sonuc": sonuc, "faal": faal, "unvan": (unvan or "").strip(), "adres": re.sub(r"\s+", " ", adres or "").strip(),
            "durum_metni": (durum or "").strip(), "resmi_no": resmi_no, "ham": ham if ham is not None else {}, "status": status}


def _servis_yok(y: dict) -> dict | None:
    if y["status"] == 0 or y["status"] in _GECICI:
        return _sonuc("SERVIS_YOK", status=y["status"])
    return None


# --- Bağlayıcılar ------------------------------------------------------------------------------

VIES_TABAN = "https://ec.europa.eu/taxation_customs/vies/rest-api"
_VIES_MESGUL = {"MS_UNAVAILABLE", "TIMEOUT", "MS_MAX_CONCURRENT_REQ", "GLOBAL_MAX_CONCURRENT_REQ", "SERVICE_UNAVAILABLE",
                "MS_MAX_CONCURRENT_REQ_TIME", "GLOBAL_MAX_CONCURRENT_REQ_TIME"}


def vies(ayar: Ayar, ulke: str, no: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    kod = vies_kodu(ulke)
    for deneme in range(ayar.azami_deneme):
        y = _iste(ayar, tasima, uyu, "GET", f"{VIES_TABAN}/ms/{kod}/vat/{no}", headers={"Accept": "application/json"})
        if (s := _servis_yok(y)) is not None:
            return s
        b = y["body"] if isinstance(y["body"], dict) else {}
        hata = str(b.get("userError") or "")
        if hata in _VIES_MESGUL:
            uyu(min(60.0, 10.0 * (deneme + 1)))
            continue
        if y["status"] != 200 or hata == "INVALID_INPUT":
            return _sonuc("GECERSIZ" if hata == "INVALID_INPUT" else "HATA", durum=hata, status=y["status"],
                          ham={"userError": hata})
        gecerli = bool(b.get("isValid", b.get("valid")))
        ad = str(b.get("name") or "")
        adr = str(b.get("address") or "")
        ad, adr = ("" if ad.strip("- ") == "" else ad), ("" if adr.strip("- ") == "" else adr)
        ham = {k: b.get(k) for k in ("isValid", "valid", "requestDate", "userError", "name", "address", "vatNumber")
               if k in b}
        return _sonuc("GECERLI" if gecerli else "GECERSIZ", faal=True if gecerli else None, unvan=ad, adres=adr,
                      durum="KDV kaydı geçerli" if gecerli else "KDV kaydı yok", resmi_no=f"{kod}{no}", ham=ham, status=200)
    return _sonuc("SERVIS_YOK", durum="VIES ülke servisi meşgul", status=200)


ANAF_URL = "https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva"


def anaf(ayar: Ayar, no: str, tasima: Any, uyu: Callable[[float], None], *, bugun: str) -> dict:
    y = _iste(ayar, tasima, uyu, "POST", ANAF_URL, json_govde=[{"cui": int(no), "data": bugun}],
              headers={"Content-Type": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    b = y["body"] if isinstance(y["body"], dict) else {}
    bulunan = [f for f in (b.get("found") or []) if isinstance(f, dict)]
    if y["status"] != 200:
        return _sonuc("HATA", status=y["status"])
    if not bulunan:
        return _sonuc("BULUNAMADI", status=200, ham={"notFound": b.get("notFound")})
    f = bulunan[0]
    gen = f.get("date_generale") or {}
    tva = f.get("inregistrare_scop_Tva") or {}
    inaktif = bool((f.get("stare_inactiv") or {}).get("statusInactivi"))
    stare = str(gen.get("stare_inregistrare") or "")
    kapali = inaktif or "RADI" in stare.upper()
    kdv = bool(tva.get("scpTVA"))
    durum = "; ".join(x for x in (stare, "KDV kayıtlı" if kdv else "KDV kaydı yok", "inaktif mükellef" if inaktif else "") if x)
    return _sonuc("FAAL_DEGIL" if kapali else "GECERLI", faal=not kapali, unvan=str(gen.get("denumire") or ""),
                  adres=str(gen.get("adresa") or ""), durum=durum, resmi_no=str(gen.get("cui") or no),
                  ham={"date_generale": gen, "scpTVA": kdv, "statusInactivi": inaktif}, status=200)


FR_URL = "https://recherche-entreprises.api.gouv.fr/search"


def fr_rne(ayar: Ayar, siren: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", FR_URL, params={"q": siren, "page": 1, "per_page": 5},
              headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    r = next((x for x in (y["body"].get("results") or []) if isinstance(x, dict) and str(x.get("siren")) == siren), None)
    if r is None:
        return _sonuc("BULUNAMADI", status=200)
    etat = str(r.get("etat_administratif") or "")
    siege = r.get("siege") or {}
    faal = etat != "C"
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str(r.get("nom_complet") or r.get("nom_raison_sociale") or ""),
                  adres=str(siege.get("adresse") or ""), durum="faal" if faal else f"kapalı {r.get('date_fermeture') or ''}".strip(),
                  resmi_no=siren,
                  ham={k: r.get(k) for k in ("siren", "nom_complet", "etat_administratif", "date_creation", "date_fermeture",
                                             "nature_juridique", "activite_principale")}, status=200)


ARES_URL = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty"


def cz_ares(ayar: Ayar, ico: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", f"{ARES_URL}/{ico}", headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] == 404:
        return _sonuc("BULUNAMADI", status=404)
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    b = y["body"]
    zanik = b.get("datumZaniku")
    reg = b.get("seznamRegistraci") or {}
    # Temel sicil (ROS) her kurumda vardır; ticaret sicili (VR) kamu kurumunda NEEXISTUJICI olabilir, bu kapanış değildir.
    ros, vr, dph = (str(reg.get(k) or "").upper() for k in ("stavZdrojeRos", "stavZdrojeVr", "stavZdrojeDph"))
    faal = not zanik and ros not in ("ZANIKLY", "HISTORICKY") and vr not in ("ZANIKLY", "HISTORICKY")
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str(b.get("obchodniJmeno") or ""),
                  adres=str((b.get("sidlo") or {}).get("textovaAdresa") or ""),
                  durum="; ".join(x for x in (f"temel sicil {ros}" if ros else "", f"ticaret sicili {vr}" if vr else "",
                                              "KDV kayıtlı" if dph == "AKTIVNI" else "", f"kapanış {zanik}" if zanik else "") if x),
                  resmi_no=str(b.get("ico") or ico),
                  ham={k: b.get(k) for k in ("ico", "obchodniJmeno", "dic", "datumVzniku", "datumZaniku", "pravniForma",
                                             "seznamRegistraci")}, status=200)


PL_URL = "https://wl-api.mf.gov.pl/api/search/nip"


def pl_wl(ayar: Ayar, nip: str, tasima: Any, uyu: Callable[[float], None], *, bugun: str) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", f"{PL_URL}/{nip}", params={"date": bugun}, headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    b = y["body"] if isinstance(y["body"], dict) else {}
    if y["status"] == 400:
        return _sonuc("GECERSIZ", durum=str(b.get("code") or ""), status=400)
    if y["status"] != 200:
        return _sonuc("HATA", status=y["status"])
    s = (b.get("result") or {}).get("subject")
    if not isinstance(s, dict):
        return _sonuc("BULUNAMADI", status=200)
    st = str(s.get("statusVat") or "")
    faal = st in ("Czynny", "Zwolniony")
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str(s.get("name") or ""),
                  adres=str(s.get("workingAddress") or s.get("residenceAddress") or ""),
                  durum=f"KDV durumu {st}" + (f"; silinme {s['removalDate']}" if s.get("removalDate") else ""),
                  resmi_no=str(s.get("nip") or nip),
                  ham={k: s.get(k) for k in ("nip", "name", "statusVat", "regon", "krs", "registrationLegalDate",
                                             "removalDate", "restorationDate")}, status=200)


PRH_URL = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"


def fi_prh(ayar: Ayar, ytunnus: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", PRH_URL, params={"businessId": ytunnus}, headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] == 400:
        return _sonuc("GECERSIZ", status=400)
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    c = next((x for x in (y["body"].get("companies") or []) if isinstance(x, dict)
              and str((x.get("businessId") or {}).get("value") or "") == ytunnus), None)
    if c is None:
        return _sonuc("BULUNAMADI", status=200)
    adlar = [n for n in (c.get("names") or []) if isinstance(n, dict) and not n.get("endDate")]
    ad = str((sorted(adlar, key=lambda n: n.get("version") or 99)[0] if adlar else {}).get("name") or "")
    adr = next((a for a in (c.get("addresses") or []) if isinstance(a, dict) and a.get("type") == 1), None) or {}
    posta = next((p.get("city") for p in (adr.get("postOffices") or []) if isinstance(p, dict) and p.get("city")), "")
    adres = " ".join(str(x) for x in (adr.get("street"), adr.get("buildingNumber"), adr.get("postCode"), posta) if x)
    bitis = c.get("endDate")
    faal = not bitis
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=ad, adres=adres,
                  durum="; ".join(x for x in (f"sicil durumu {c.get('tradeRegisterStatus')}" if c.get("tradeRegisterStatus") else "",
                                              f"bitiş {bitis}" if bitis else "") if x),
                  resmi_no=ytunnus, ham={k: c.get(k) for k in ("tradeRegisterStatus", "status", "registrationDate", "endDate",
                                                              "lastModified")}, status=200)


BRREG_URL = "https://data.brreg.no/enhetsregisteret/api/enheter"


def no_brreg(ayar: Ayar, orgnr: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", f"{BRREG_URL}/{orgnr}", headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] in (404, 410):
        return _sonuc("BULUNAMADI", status=y["status"])
    if y["status"] == 400:
        return _sonuc("GECERSIZ", status=400)
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    b = y["body"]
    isaret = [ad for ad, k in (("iflas", "konkurs"), ("tasfiye", "underAvvikling"),
                               ("zorunlu tasfiye", "underTvangsavviklingEllerTvangsopplosning")) if b.get(k)]
    if b.get("slettedato"):
        isaret.append(f"silindi {b['slettedato']}")
    fa = b.get("forretningsadresse") or {}
    adres = " ".join(str(x) for x in (*(fa.get("adresse") or []), fa.get("postnummer"), fa.get("poststed")) if x)
    faal = not isaret
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str(b.get("navn") or ""), adres=adres,
                  durum="; ".join(isaret + (["KDV kayıtlı"] if b.get("registrertIMvaregisteret") else ["KDV kaydı yok"])),
                  resmi_no=str(b.get("organisasjonsnummer") or orgnr),
                  ham={k: b.get(k) for k in ("organisasjonsnummer", "navn", "registrertIMvaregisteret", "konkurs",
                                             "underAvvikling", "underTvangsavviklingEllerTvangsopplosning", "slettedato",
                                             "registreringsdatoEnhetsregisteret")}, status=200)


UID_URL = "https://www.uid-wse.admin.ch/V5.0/PublicServices.svc"
_UID_NS = "http://www.uid.admin.ch/xmlns/uid-wse"
_ECH97 = "http://www.ech.ch/xmlns/eCH-0097/5"
# uidregStatusEnterpriseDetail: 1 mutasyonda, 2 geçici, 3 kesin (faal), 4 yeniden etkinleştirmede, 5 silindi, 6 iptal,
# 7 kesin silindi. vatStatus: 1 geçici, 2 faal, 3 silindi (eCH-0108).
_UID_FAAL = {"1", "2", "3", "4"}


def _yerel(el) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _ilk(kok, ad: str) -> str:
    for el in kok.iter():
        if _yerel(el) == ad and (el.text or "").strip():
            return el.text.strip()
    return ""


def ch_uid(ayar: Ayar, uid: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    zarf = (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        f'<s:Body><GetByUID xmlns="{_UID_NS}"><uid>'
        f'<uidOrganisationIdCategorie xmlns="{_ECH97}">CHE</uidOrganisationIdCategorie>'
        f'<uidOrganisationId xmlns="{_ECH97}">{int(uid)}</uidOrganisationId>'
        "</uid></GetByUID></s:Body></s:Envelope>"
    ).encode("utf-8")
    y = _iste(ayar, tasima, uyu, "POST", UID_URL, icerik=zarf,
              headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"{_UID_NS}/IPublicServices/GetByUID"'})
    if y["status"] == 0 or y["status"] in (429, 502, 503, 504):
        return _sonuc("SERVIS_YOK", status=y["status"])
    metin = y.get("text") or ""
    try:
        kok = ET.fromstring(metin.encode("utf-8")) if metin else None
    except ET.ParseError:
        kok = None
    if kok is None:
        return _sonuc("HATA", status=y["status"])
    hata = _ilk(kok, "faultstring") or _ilk(kok, "Error")
    ad = _ilk(kok, "organisationName")
    if y["status"] == 500 or hata or not ad:
        # Bilinmeyen numarada servis boş sonuç ya da "Data_validation_failed" hatası döner.
        return _sonuc("BULUNAMADI" if (not hata or "valid" in hata.lower() or "not" in hata.lower()) else "HATA",
                      durum=hata[:200], status=y["status"])
    uid_durum = _ilk(kok, "uidregStatusEnterpriseDetail")
    kdv = _ilk(kok, "vatStatus")
    faal = uid_durum in _UID_FAAL if uid_durum else None
    adres = " ".join(x for x in (_ilk(kok, "street"), _ilk(kok, "houseNumber"), _ilk(kok, "swissZipCode"), _ilk(kok, "town")) if x)
    return _sonuc("FAAL_DEGIL" if faal is False else "GECERLI", faal=faal, unvan=ad, adres=adres,
                  durum="; ".join(x for x in (f"UID durumu {uid_durum}" if uid_durum else "",
                                              {"2": "KDV kayıtlı", "3": "KDV kaydı silindi"}.get(kdv, f"KDV durumu {kdv}" if kdv else "")) if x),
                  resmi_no=f"CHE{uid}", ham={"uidregStatusEnterpriseDetail": uid_durum, "vatStatus": kdv,
                                             "legalForm": _ilk(kok, "legalForm")}, status=y["status"])


GLEIF_URL = "https://api.gleif.org/api/v1/lei-records"


def gleif(ayar: Ayar, lei: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", f"{GLEIF_URL}/{lei}", headers={"Accept": "application/vnd.api+json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] == 404:
        return _sonuc("BULUNAMADI", status=404)
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    a = (y["body"].get("data") or {}).get("attributes") or {}
    e = a.get("entity") or {}
    reg = a.get("registration") or {}
    la = e.get("legalAddress") or {}
    faal = str(e.get("status") or "").upper() == "ACTIVE"
    adres = " ".join(str(x) for x in (*(la.get("addressLines") or []), la.get("postalCode"), la.get("city"), la.get("country")) if x)
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str((e.get("legalName") or {}).get("name") or ""),
                  adres=adres, durum=f"şirket {e.get('status') or '-'}; LEI {reg.get('status') or '-'}", resmi_no=lei,
                  ham={"entity_status": e.get("status"), "registration_status": reg.get("status"),
                       "registeredAs": e.get("registeredAs"), "jurisdiction": e.get("jurisdiction"),
                       "nextRenewalDate": reg.get("nextRenewalDate")}, status=200)


CH_URL = "https://api.company-information.service.gov.uk/company"
_CH_KAPALI = {"dissolved", "liquidation", "receivership", "converted-closed", "voluntary-arrangement", "insolvency-proceedings",
              "administration", "closed", "removed"}


def gb_ch(ayar: Ayar, no: str, tasima: Any, uyu: Callable[[float], None]) -> dict:
    y = _iste(ayar, tasima, uyu, "GET", f"{CH_URL}/{no}", auth=(ayar.companies_house, ""),
              headers={"Accept": "application/json"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] == 404:
        return _sonuc("BULUNAMADI", status=404)
    if y["status"] in (401, 403):
        return _sonuc("HATA", durum="ANAHTAR", status=y["status"])
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    b = y["body"]
    st = str(b.get("company_status") or "")
    ra = b.get("registered_office_address") or {}
    adres = " ".join(str(ra.get(k)) for k in ("address_line_1", "address_line_2", "locality", "postal_code", "country") if ra.get(k))
    faal = st not in _CH_KAPALI
    return _sonuc("GECERLI" if faal else "FAAL_DEGIL", faal=faal, unvan=str(b.get("company_name") or ""), adres=adres,
                  durum=f"şirket durumu {st}" + (f"; kapanış {b['date_of_cessation']}" if b.get("date_of_cessation") else ""),
                  resmi_no=str(b.get("company_number") or no),
                  ham={k: b.get(k) for k in ("company_number", "company_status", "company_status_detail", "type",
                                             "date_of_creation", "date_of_cessation", "has_insolvency_history")}, status=200)


class _HmrcJeton:
    def __init__(self) -> None:
        self.deger = ""
        self.bitis = 0.0


def gb_hmrc(ayar: Ayar, vrn: str, tasima: Any, uyu: Callable[[float], None], jeton: _HmrcJeton,
            saat: Callable[[], float] = time.monotonic) -> dict:
    if not jeton.deger or saat() > jeton.bitis:
        t = _iste(ayar, tasima, uyu, "POST", f"{ayar.hmrc_taban}/oauth/token",
                  form={"grant_type": "client_credentials", "client_id": ayar.hmrc_id, "client_secret": ayar.hmrc_sir})
        tb = t["body"] if isinstance(t["body"], dict) else {}
        if t["status"] != 200 or not tb.get("access_token"):
            return _sonuc("HATA", durum="ANAHTAR", status=t["status"])
        jeton.deger = str(tb["access_token"])
        jeton.bitis = saat() + max(60.0, float(tb.get("expires_in") or 3600) - 60.0)
    y = _iste(ayar, tasima, uyu, "GET", f"{ayar.hmrc_taban}/organisations/vat/check-vat-number/lookup/{vrn}",
              headers={"Accept": "application/vnd.hmrc.2.0+json", "Authorization": f"Bearer {jeton.deger}"})
    if (s := _servis_yok(y)) is not None:
        return s
    if y["status"] == 404:
        return _sonuc("GECERSIZ", durum="HMRC: numara kayıtlı değil", status=404)
    if y["status"] == 400:
        return _sonuc("GECERSIZ", durum="HMRC: biçim geçersiz", status=400)
    if y["status"] in (401, 403):
        jeton.deger = ""
        return _sonuc("HATA", durum="ANAHTAR", status=y["status"])
    if y["status"] != 200 or not isinstance(y["body"], dict):
        return _sonuc("HATA", status=y["status"])
    t = y["body"].get("target") or {}
    a = t.get("address") or {}
    adres = " ".join(str(a.get(k)) for k in ("line1", "line2", "line3", "line4", "line5", "postcode", "countryCode") if a.get(k))
    return _sonuc("GECERLI", faal=True, unvan=str(t.get("name") or ""), adres=adres, durum="KDV kaydı geçerli",
                  resmi_no=f"GB{t.get('vatNumber') or vrn}", ham={"processingDate": y["body"].get("processingDate")}, status=200)


# --- Aday listesi ------------------------------------------------------------------------------

_SUTUN = {
    "firma_no": ("firma_no", "firma", "sirket_no"),
    "kart_kodu": ("kart_kodu", "kart kodu", "cari_kod", "kaynak_anahtar", "code"),
    "unvan": ("unvan", "karttaki_unvan", "karttaki unvan", "title", "ad"),
    "ulke": ("ulke", "ulke_kodu", "ülke", "karttaki_ulke", "country"),
    "numara": ("numara", "vergi_no", "kdv_no", "vat", "vat_number", "sicil_no", "lei"),
    "numara_turu": ("numara_turu", "tur", "tür"),
}


def _satirlar_oku(yol: Path) -> list[dict]:
    if yol.suffix.lower() == ".xlsx":
        from mdorm.xlsx_oku import Kitap

        kitap = Kitap(yol)
        sayfa = next(iter(kitap.sayfalar), None)
        ham = kitap.satirlar(sayfa) if sayfa is not None else []
        if not ham:
            return []
        bas = [str(x or "").strip() for x in ham[0]]
        return [{bas[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(bas)} for r in ham[1:]]
    metin = yol.read_text(encoding="utf-8-sig")
    ayrac = ";" if metin.split("\n", 1)[0].count(";") > metin.split("\n", 1)[0].count(",") else ","
    return list(csv.DictReader(io.StringIO(metin), delimiter=ayrac))


def liste_oku(yol: Path) -> list[dict]:
    """CSV (; ya da ,) ya da xlsx: firma, kart_kodu, unvan, ulke, numara [, numara_turu]. Boş numaralı satır atlanır."""
    cikti = []
    for ham in _satirlar_oku(yol):
        kucuk = {str(k or "").strip().lower(): (v or "").strip() for k, v in ham.items()}
        satir = {h: next((kucuk[a] for a in adlar if kucuk.get(a)), "") for h, adlar in _SUTUN.items()}
        if satir["numara"]:
            satir["ulke"] = ulke_kodu(satir["ulke"]) or satir["ulke"].upper()
            cikti.append(satir)
    return cikti


def kayitli_adaylar(session: Session) -> list[dict]:
    """MD-DORM'da YABANCI_VERGI kimliği olan aktif iş ortakları."""
    rows = session.execute(text(
        """
        SELECT p.id AS party_id, p.title_raw AS unvan, i.country AS ulke, i.id_value AS numara
        FROM party_identifier i JOIN party p ON p.id = i.party_id
        WHERE i.id_type = 'YABANCI_VERGI' AND i.active AND p.status = 'AKTIF'
        ORDER BY p.code, i.country
        """
    )).mappings().all()
    return [{"firma_no": "", "kart_kodu": "", "numara_turu": "", **dict(r)} for r in rows]


def _party_bul(session: Session, satir: dict) -> str | None:
    if satir.get("party_id"):
        return satir["party_id"]
    ulke, n = satir["ulke"], _sade(satir["numara"])
    pid = session.execute(text(
        "SELECT party_id FROM party_identifier WHERE id_type = 'YABANCI_VERGI' AND active AND country = :u "
        "AND upper(regexp_replace(id_value, '[\\s.\\-/]', '', 'g')) IN (:n, :g) LIMIT 1"),
        {"u": ulke, "n": n, "g": kdv_govde(ulke, n)}).scalar()
    if pid or not (satir.get("firma_no") and satir.get("kart_kodu")):
        return pid
    return session.execute(text(
        "SELECT party_id FROM aktarim_satir WHERE durum = 'TERFI' AND firma_no = :f AND kaynak_anahtar = :k "
        "AND party_id IS NOT NULL ORDER BY guncelleme DESC NULLS LAST LIMIT 1"),
        {"f": satir["firma_no"], "k": satir["kart_kodu"]}).scalar()


def benzerlik(a: str, b: str) -> float | None:
    """Karttaki unvan ile kaynaktaki unvanın benzerliği (0–100); biri boşsa None."""
    x, y = normalize_title(a or ""), normalize_title(b or "")
    if not x or not y:
        return None
    return round(difflib.SequenceMatcher(None, x, y).ratio() * 100, 2)


# --- Yazım ve tarama ---------------------------------------------------------------------------

def _yaz(session: Session, *, kaynak: str, satir: dict, giden: str, s: dict, party_id: str | None, kaydeden: str,
         now: datetime) -> str:
    rid = uuid.uuid4().hex
    session.execute(text(
        """
        INSERT INTO dis_dogrulama (id, kaynak, ulke, numara, giden_numara, numara_turu, sorgu_zamani, sonuc, faal, unvan, adres,
                                   durum_metni, resmi_no, firma_no, kart_kodu, karttaki_unvan, unvan_benzerlik, party_id,
                                   http_durum, ham, kaydeden)
        VALUES (:id, :kaynak, :ulke, :numara, :giden, :tur, :now, :sonuc, :faal, :unvan, :adres, :durum, :resmi, :firma, :kart,
                :kunvan, :benz, :party, :http, :ham, :kim)
        """
    ), {"id": rid, "kaynak": kaynak, "ulke": satir["ulke"], "numara": _sade(satir["numara"]), "giden": giden,
        "tur": (satir.get("numara_turu") or "").upper(), "now": now, "sonuc": s["sonuc"], "faal": s["faal"],
        "unvan": s["unvan"][:500], "adres": s["adres"][:1000], "durum": s["durum_metni"][:500], "resmi": s["resmi_no"][:60],
        "firma": satir.get("firma_no") or "", "kart": satir.get("kart_kodu") or "", "kunvan": (satir.get("unvan") or "")[:500],
        "benz": benzerlik(satir.get("unvan") or "", s["unvan"]), "party": party_id, "http": s.get("status") or 0,
        "ham": Jsonb(s["ham"]), "kim": kaydeden})
    return rid


def _son_sorgu_gunu(session: Session, kaynak: str, ulke: str, giden: str) -> datetime | None:
    return session.execute(text(
        "SELECT max(sorgu_zamani) FROM dis_dogrulama WHERE kaynak = :k AND ulke = :u AND giden_numara = :g "
        "AND sonuc <> 'SERVIS_YOK' AND sonuc <> 'HATA'"), {"k": kaynak, "u": ulke, "g": giden}).scalar()


def tara(session: Session, principal: Principal, now: datetime, satirlar: Iterable[dict], *, kuru: bool = False,
         kaynaklar: set[str] | None = None, ulkeler: set[str] | None = None, yenile_gun: int = 30, azami: int = 1000,
         ayar: Ayar | None = None, tasima: Any = None, uyu: Callable[[float], None] = time.sleep,
         ilerleme: Callable[[dict], None] | None = None) -> dict:
    """Her satır için sorgu planındaki kaynaklara sorar ve sonucu yazar. Aynı (kaynak, ülke, numara) son `yenile_gun`
    gün içinde başarıyla sorulduysa tekrar sorulmaz. kuru: yalnız planı sayar, istek atmaz, yazmaz."""
    ayar = ayar or ayar_oku()
    bugun = now.date().isoformat()
    is_listesi: list[tuple[dict, str, str]] = []
    plan_yok = kapali = taze = 0
    gorulen: set[tuple[str, str, str, str]] = set()
    for satir in satirlar:
        satir = {**satir, "ulke": ulke_kodu(satir.get("ulke")) or (satir.get("ulke") or "").upper()}
        if ulkeler and satir["ulke"] not in ulkeler:
            continue
        plan = [(k, g) for k, g in sorgu_plani(satir["ulke"], satir["numara"], satir.get("numara_turu", ""))
                if not kaynaklar or k in kaynaklar]
        if not plan:
            plan_yok += 1
            continue
        for kaynak, giden in plan:
            anahtar = (kaynak, satir["ulke"], giden, satir.get("kart_kodu") or "")
            if anahtar in gorulen:
                continue
            gorulen.add(anahtar)
            if not ayar.hazir(kaynak):
                kapali += 1
                continue
            son = _son_sorgu_gunu(session, kaynak, satir["ulke"], giden) if yenile_gun > 0 else None
            if son is not None and (now - son).days < yenile_gun:
                taze += 1
                continue
            is_listesi.append((satir, kaynak, giden))
    is_listesi = is_listesi[:azami]
    plan_say: dict[str, int] = {}
    for _, k, _g in is_listesi:
        plan_say[k] = plan_say.get(k, 0) + 1
    temel = {"plan": plan_say, "sorgu": len(is_listesi), "otomatik_kaynak_yok": plan_yok, "anahtar_yok": kapali,
             "yakinda_sorulmus": taze}
    if kuru:
        return {"durum": "KURU", "etkin": ayar.etkin, **temel}
    if not ayar.etkin:
        return {"durum": "KAPALI", **temel}
    t = tasima or HttpTasima()
    jeton = _HmrcJeton()
    son_istek: dict[str, float] = {}
    sayac: dict[str, dict[str, int]] = {}
    hata = 0
    try:
        for i, (satir, kaynak, giden) in enumerate(is_listesi):
            gecen = time.monotonic() - son_istek.get(kaynak, -1e9)
            if ayar.aralik_sn and gecen < ayar.aralik_sn and kaynak in son_istek:
                uyu(ayar.aralik_sn - gecen)
            son_istek[kaynak] = time.monotonic()
            try:
                s = _sor(ayar, kaynak, satir["ulke"], giden, t, uyu, bugun=bugun, jeton=jeton)
            except Exception as exc:  # tek kaynağın beklenmeyen yanıtı taramayı durdurmaz
                s = _sonuc("HATA", durum=type(exc).__name__)
            try:
                _yaz(session, kaynak=kaynak, satir=satir, giden=giden, s=s, party_id=_party_bul(session, satir),
                     kaydeden=principal.sub, now=now)
                session.commit()
            except Exception:
                session.rollback()
                hata += 1
                continue
            k = sayac.setdefault(kaynak, {})
            k[s["sonuc"]] = k.get(s["sonuc"], 0) + 1
            if ilerleme and (i + 1) % 50 == 0:
                ilerleme({"islenen": i + 1, "toplam": len(is_listesi)})
    finally:
        if tasima is None:
            t.close()
    sonuc = {"durum": "TAMAM", **temel, "sonuc": sayac, "yazim_hatasi": hata}
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="DIS_DOGRULAMA",
                 object_ref="dis-dogrulama:tara", detail={"ozet": json.dumps(sonuc, ensure_ascii=False)[:2000]})
    session.commit()
    return sonuc


def _sor(ayar: Ayar, kaynak: str, ulke: str, giden: str, t: Any, uyu: Callable[[float], None], *, bugun: str,
         jeton: _HmrcJeton) -> dict:
    if kaynak == "VIES":
        return vies(ayar, ulke, giden, t, uyu)
    if kaynak == "ANAF":
        return anaf(ayar, giden, t, uyu, bugun=bugun)
    if kaynak == "FR_RNE":
        return fr_rne(ayar, giden, t, uyu)
    if kaynak == "CZ_ARES":
        return cz_ares(ayar, giden, t, uyu)
    if kaynak == "PL_WL":
        return pl_wl(ayar, giden, t, uyu, bugun=bugun)
    if kaynak == "FI_PRH":
        return fi_prh(ayar, giden, t, uyu)
    if kaynak == "NO_BRREG":
        return no_brreg(ayar, giden, t, uyu)
    if kaynak == "CH_UID":
        return ch_uid(ayar, giden, t, uyu)
    if kaynak == "GLEIF":
        return gleif(ayar, giden, t, uyu)
    if kaynak == "GB_CH":
        return gb_ch(ayar, giden, t, uyu)
    if kaynak == "GB_HMRC":
        return gb_hmrc(ayar, giden, t, uyu, jeton)
    raise ValueError(kaynak)


def yenile_listesi(session: Session) -> list[dict]:
    """Daha önce sorgulanmış tüm (ülke, numara, kart) üçlüleri: aylık yeniden kontrol için."""
    rows = session.execute(text(
        """
        SELECT DISTINCT ON (ulke, numara, firma_no, kart_kodu) ulke, numara, numara_turu, firma_no, kart_kodu,
               karttaki_unvan AS unvan, party_id
        FROM dis_dogrulama WHERE kaynak <> 'ACIK_VERI'
        ORDER BY ulke, numara, firma_no, kart_kodu, sorgu_zamani DESC
        """
    )).mappings().all()
    return [dict(r) for r in rows]


# --- Açık veri dosyası (ağ yok) ------------------------------------------------------------------

def acik_veri(session: Session, principal: Principal, now: datetime, *, ulke: str, dosya: Path, satirlar: Iterable[dict],
              no_sutun: str, ad_sutun: str = "", durum_sutun: str = "", faal_degerleri: Iterable[str] = (),
              adres_sutun: str = "", ayrac: str = "", kodlama: str = "utf-8-sig", kuru: bool = False,
              kaynak_adi: str = "") -> dict:
    """Ülkenin indirilmiş sicil dosyasını (CSV) satır satır okur; listedeki numaralar dosyada var mı bakar.
    Dosya büyük olabilir (Ukrayna EDR birkaç GB): bellekte yalnız aranan numaralar tutulur."""
    ulke = ulke_kodu(ulke) or ulke.upper()
    aranan: dict[str, list[dict]] = {}
    for s in satirlar:
        s = {**s, "ulke": ulke_kodu(s.get("ulke")) or (s.get("ulke") or "").upper()}
        if s["ulke"] != ulke:
            continue
        aranan.setdefault(kdv_govde(ulke, s["numara"]).lstrip("0"), []).append(s)
    faal_set = {x.strip().casefold() for x in faal_degerleri if x.strip()}
    bulunan: dict[str, dict] = {}
    okunan = 0
    with open(dosya, encoding=kodlama, newline="") as f:
        ilk = f.readline()
        f.seek(0)
        ay = ayrac or (";" if ilk.count(";") > ilk.count(",") else "\t" if ilk.count("\t") > ilk.count(",") else ",")
        for r in csv.DictReader(f, delimiter=ay):
            okunan += 1
            anahtar = kdv_govde(ulke, r.get(no_sutun) or "").lstrip("0")
            if anahtar and anahtar in aranan and anahtar not in bulunan:
                bulunan[anahtar] = r
    sayac = {"GECERLI": 0, "FAAL_DEGIL": 0, "BULUNAMADI": 0}
    yazilacak = []
    for anahtar, liste in aranan.items():
        r = bulunan.get(anahtar)
        if r is None:
            s = _sonuc("BULUNAMADI", durum=f"{dosya.name} içinde yok")
        else:
            durum = (r.get(durum_sutun) or "").strip() if durum_sutun else ""
            faal = (durum.casefold() in faal_set) if (durum_sutun and faal_set) else None
            s = _sonuc("FAAL_DEGIL" if faal is False else "GECERLI", faal=faal, unvan=(r.get(ad_sutun) or "") if ad_sutun else "",
                       adres=(r.get(adres_sutun) or "") if adres_sutun else "", durum=durum, resmi_no=anahtar,
                       ham={"dosya": dosya.name, "kaynak": kaynak_adi})
        for satir in liste:
            sayac[s["sonuc"]] += 1
            yazilacak.append((satir, anahtar, s))
    if not kuru:
        for satir, anahtar, s in yazilacak:
            _yaz(session, kaynak="ACIK_VERI", satir=satir, giden=anahtar, s={**s, "ham": {**s["ham"], "dosya": dosya.name}},
                 party_id=_party_bul(session, satir), kaydeden=principal.sub, now=now)
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="DIS_DOGRULAMA",
                     object_ref=f"dis-dogrulama:acik-veri:{ulke}", detail={"dosya": dosya.name, **{k: str(v) for k, v in sayac.items()}})
        session.commit()
    return {"durum": "KURU" if kuru else "TAMAM", "ulke": ulke, "dosya_satiri": okunan, "aranan": len(aranan), **sayac}


# --- Özet ve ekran -----------------------------------------------------------------------------

_SON = """
    SELECT DISTINCT ON (kaynak, ulke, giden_numara, firma_no, kart_kodu) *
    FROM dis_dogrulama ORDER BY kaynak, ulke, giden_numara, firma_no, kart_kodu, sorgu_zamani DESC, id DESC
"""


def gorur(principal: Principal | None) -> bool:
    """Liste tüm kapsamlı Ana Veri Birimi ya da iş verisi okuyan tüm kapsamlı kullanıcıya açılır (kart kapsamı
    yabancı kartlarda çoğu zaman yoktur; kapsam süzgeci yerine tüm kapsam aranır)."""
    from mdorm.scope import has_tum

    return principal is not None and has_tum(principal) and (principal.has("ANA_VERI_BIRIMI") or principal.can_read_business())


def ozet(session: Session) -> dict:
    rows = session.execute(text(f"SELECT kaynak, sonuc, count(*) FROM ({_SON}) s GROUP BY 1, 2")).all()
    cikti: dict[str, dict[str, int]] = {}
    for k, s, n in rows:
        cikti.setdefault(k, {})[s] = int(n)
    ulke = session.execute(text(f"SELECT ulke, count(*) FROM ({_SON}) s GROUP BY 1 ORDER BY 2 DESC")).all()
    return {"kaynak": cikti, "ulke": {u: int(n) for u, n in ulke},
            "son_sorgu": session.execute(text("SELECT max(sorgu_zamani) FROM dis_dogrulama")).scalar()}


def ekran(session: Session, *, ulke: str = "", sonuc: str = "", kaynak: str = "", q: str = "", sayfa: int = 1,
          sayfa_boyu: int = 100) -> dict:
    kosul, p = ["TRUE"], {}
    if ulke:
        kosul.append("s.ulke = :ulke")
        p["ulke"] = ulke
    if sonuc:
        kosul.append("s.sonuc = :sonuc")
        p["sonuc"] = sonuc
    if kaynak:
        kosul.append("s.kaynak = :kaynak")
        p["kaynak"] = kaynak
    if q:
        kosul.append("(s.kart_kodu ILIKE :q OR s.karttaki_unvan ILIKE :q OR s.unvan ILIKE :q OR s.numara ILIKE :q)")
        p["q"] = f"%{q}%"
    rows = session.execute(text(
        f"SELECT s.*, p.code AS party_code FROM ({_SON}) s LEFT JOIN party p ON p.id = s.party_id "
        f"WHERE {' AND '.join(kosul)} ORDER BY CASE s.sonuc WHEN 'GECERSIZ' THEN 0 WHEN 'FAAL_DEGIL' THEN 1 "
        f"WHEN 'BULUNAMADI' THEN 2 WHEN 'SERVIS_YOK' THEN 3 WHEN 'HATA' THEN 4 ELSE 5 END, s.unvan_benzerlik NULLS FIRST, "
        f"s.ulke, s.kart_kodu"), p).mappings().all()
    sayfa = max(1, int(sayfa))
    bas = (sayfa - 1) * sayfa_boyu
    return {"ozet": ozet(session), "satirlar": [dict(r) for r in rows[bas:bas + sayfa_boyu]], "bulunan": len(rows),
            "sayfa": sayfa, "sayfa_sayisi": max(1, -(-len(rows) // sayfa_boyu))}


def kart_bilgisi(session: Session, party_id: str) -> list[dict]:
    """İş ortağı sayfası için her kaynağın son sonucu."""
    rows = session.execute(text(f"SELECT * FROM ({_SON}) s WHERE s.party_id = :p ORDER BY s.kaynak"), {"p": party_id}).mappings().all()
    return [dict(r) for r in rows]
