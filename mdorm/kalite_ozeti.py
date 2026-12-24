"""Ana veri kalite özeti. Yalnız okur, yalnız sayı döndürür; kayıt içeriği (unvan, numara, kod) çıkmaz.

Kaynak: toplu aktarım ara tabloları (aktarim_satir, aktarim_kod) ile asıl tablolardaki kayıt sayıları.
Ölçüm, Logo'dan MD-DORM'a yüklenmiş satırlar üzerindedir; yüklenmemiş veri ölçülmez.

Boyutlar: yüklemede işaretlenen her sorun bir kalite boyutuna bağlanır. Bir veri setinde bir boyutu
ölçen hiçbir denetim yoksa o boyut "ölçülmedi" kalır ve puana katılmaz (engines.quality_score).
Doğruluk (dış kaynakla karşılaştırma) için bugün denetim yoktur; güncellik yalnız finans verisinde ölçülür.

Ağırlık ve eşikler D8 Veri Yönetişimi Çerçevesi bölüm 4 = tasarım paketi bölüm 4.4 değerleridir.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import __version__
from mdorm.api import get_principal, get_session
from mdorm.aktarim import KOD_SETLERI, KOD_SORUNLARI, SORUNLAR, gorur
from mdorm.aktarim_finans import FINANS_SETLERI, FINANS_SORUNLARI
from mdorm.aktarim_uretim import URETIM_SETLERI, URETIM_SORUNLARI
from mdorm.engines import quality_score
from mdorm.errors import MdormError
from mdorm.security import Principal

OKUYUCU_ROLU = "NEXUS_KALITE_OKUYUCU"
YOL = "/api/v1/kalite-ozeti"

AGIRLIK = {"tamlik": 25.0, "teklik": 25.0, "dogruluk": 12.5, "tutarlilik": 12.5, "guncellik": 12.5, "gecerlilik": 12.5}
ESIK = {"yesil": 90.0, "sari": 75.0}
PARAMETRE_KAYNAGI = "D8 Veri Yönetişimi Çerçevesi bölüm 4 (tasarım paketi bölüm 4.4)"
BOYUTLAR = tuple(AGIRLIK)

# Sorun kodu -> kalite boyutu. Yeni bir yükleme türü kendi kodlarını buraya ekler;
# eklenmemiş kod satırı yine "sorunlu" sayar ama hiçbir boyutun değerini değiştirmez.
SORUN_BOYUTU = {
    "KAYNAKTA_DEGISTI": "guncellik",
    "UNVAN_BOS": "tamlik", "KIMLIK_YOK": "tamlik", "KAPSAM_YOK": "tamlik",
    "KOD_BOS": "tamlik", "AD_BOS": "tamlik", "ANA_URUN_BOS": "tamlik",
    "VKN_GECERSIZ": "gecerlilik", "TCKN_GECERSIZ": "gecerlilik", "MERSIS_GECERSIZ": "gecerlilik",
    "TUR_BELIRSIZ": "gecerlilik", "KAPSAM_TANIMSIZ": "gecerlilik", "FIRMA_YOK": "gecerlilik",
    "BICIM_SEKTOR_YER": "gecerlilik", "MIKTAR_GECERSIZ": "gecerlilik",
    "KOD_TEKRAR": "teklik", "AD_COK_KOD": "teklik", "UNVAN_COK_KIMLIK": "teklik",
    "KIMLIK_COK_UNVAN": "tutarlilik", "KOD_COK_AD": "tutarlilik", "KOD_CAKISMA": "tutarlilik",
    "UST_YOK": "tutarlilik", "BILESEN_KARTSIZ": "tutarlilik", "ANA_URUN_KARTSIZ": "tutarlilik",
    # Finans
    "IBAN_BOS": "tamlik", "BANKA_ADI_BOS": "tamlik", "BITIS_BOS": "tamlik", "BANKA_BOS": "tamlik",
    "KATEGORI_GECERSIZ": "gecerlilik", "IBAN_GECERSIZ": "gecerlilik", "DOVIZ_GECERSIZ": "gecerlilik",
    "TUTAR_GECERSIZ": "gecerlilik", "TARIH_GECERSIZ": "gecerlilik",
    "IBAN_TEKRAR": "teklik", "BANKA_YOK": "tutarlilik",
    "HAREKETSIZ": "guncellik", "VADE_GECMIS_PORTFOY": "guncellik", "SURESI_GECMIS_ACIK": "guncellik",
}
from mdorm.aktarim_fark import FARK_SORUNLARI  # noqa: E402

SORUN_ADI = {**SORUNLAR, **KOD_SORUNLARI, **URETIM_SORUNLARI, **FINANS_SORUNLARI, **FARK_SORUNLARI}

# Veri setinde hangi denetimler çalışıyor: boyutun ölçülüp ölçülmediği buradan çıkar.
_KOD_ORTAK = ("KOD_BOS", "AD_BOS", "FIRMA_YOK", "KOD_TEKRAR", "KOD_COK_AD", "AD_COK_KOD")
_URETIM_ORTAK = ("KOD_BOS", "FIRMA_YOK", "KOD_TEKRAR")
DENETIMLER = {
    "is_ortagi": tuple(SORUNLAR),
    "masraf_merkezi": _KOD_ORTAK,
    "ozel_kod": _KOD_ORTAK + ("BICIM_SEKTOR_YER",),
    "malzeme": _URETIM_ORTAK + ("AD_BOS", "AD_COK_KOD", "KOD_CAKISMA"),
    "urun_agaci": _URETIM_ORTAK + ("ANA_URUN_BOS", "ANA_URUN_KARTSIZ"),
    "urun_agaci_satir": _URETIM_ORTAK + ("MIKTAR_GECERSIZ", "BILESEN_KARTSIZ", "UST_YOK"),
    "rota": _URETIM_ORTAK,
    "rota_satir": _URETIM_ORTAK + ("UST_YOK",),
    "is_istasyonu": _URETIM_ORTAK + ("AD_BOS", "AD_COK_KOD"),
    "sabit_kiymet": _URETIM_ORTAK,
    "banka": _URETIM_ORTAK + ("AD_BOS",),
    "banka_hesabi": _URETIM_ORTAK + ("AD_BOS", "KATEGORI_GECERSIZ", "DOVIZ_GECERSIZ", "IBAN_BOS", "IBAN_GECERSIZ", "IBAN_TEKRAR", "BANKA_YOK", "HAREKETSIZ"),
    "kasa": _URETIM_ORTAK + ("AD_BOS", "DOVIZ_GECERSIZ", "HAREKETSIZ"),
    "cek_senet": _URETIM_ORTAK + ("KATEGORI_GECERSIZ", "DOVIZ_GECERSIZ", "TARIH_GECERSIZ", "TUTAR_GECERSIZ", "BANKA_ADI_BOS", "VADE_GECMIS_PORTFOY"),
    "teminat": _URETIM_ORTAK + ("AD_BOS", "KATEGORI_GECERSIZ", "DOVIZ_GECERSIZ", "TARIH_GECERSIZ", "TUTAR_GECERSIZ", "BANKA_BOS", "BITIS_BOS", "BANKA_YOK", "SURESI_GECMIS_ACIK"),
}
_TANIMSIZ_SET = ("KOD_BOS", "FIRMA_YOK", "KOD_TEKRAR")

SET_ADI = {"is_ortagi": "İş ortağı", **KOD_SETLERI, **URETIM_SETLERI, **FINANS_SETLERI}
SET_ALANI = {"is_ortagi": "İş ortağı", "masraf_merkezi": "Yönetim", "ozel_kod": "Yönetim", **{k: "Üretim" for k in URETIM_SETLERI}, **{k: "Finans" for k in FINANS_SETLERI}}
_SET_SIRASI = list(SET_ADI)

# (anahtar, ad, gereken tablo, sayım sorgusu). Sorgular sabittir; dışarıdan değer almaz.
_ASIL = (
    ("party", "İş ortağı (tekil kayıt)", "party", "SELECT count(*) FROM party"),
    ("party_company_link", "İş ortağı firma bağı", "party_company_link", "SELECT count(*) FROM party_company_link"),
    ("product", "Malzeme / ürün", "product", "SELECT count(*) FROM product"),
    ("bom_header_guncel", "Ürün ağacı (güncel sürüm)", "uretim_firma_bag",
     "SELECT count(DISTINCT hedef_id) FROM uretim_firma_bag WHERE tablo = 'bom_header'"),
    ("bom_header", "Ürün ağacı (eski sürümler dahil)", "bom_header", "SELECT count(*) FROM bom_header"),
    ("routing_header", "Rota", "routing_header", "SELECT count(*) FROM routing_header"),
    ("fixed_asset", "Sabit kıymet", "fixed_asset", "SELECT count(*) FROM fixed_asset"),
)

_ONBELLEK_SN = 60.0
_kilit = threading.Lock()
_onbellek: dict[str, tuple[float, dict]] = {}

router = APIRouter(tags=["kalite"])


def _puan(sayac: dict[str, int], payda: dict[str, int]) -> dict:
    """sayac: boyut -> o boyutta en az bir sorunu olan satır sayısı.
    payda: boyut -> o boyutun ölçüldüğü satır sayısı. Boyut yalnız ölçüldüğü satırlara bölünür:
    güncellik yalnız finans verisinde ölçülürken bütün satırlara bölünürse olduğundan iyi görünür."""
    boyut: dict[str, float | None] = {}
    for ad in BOYUTLAR:
        olculen = payda.get(ad, 0)
        boyut[ad] = round(100.0 * (olculen - sayac.get(ad, 0)) / olculen, 2) if olculen > 0 else None
    if all(v is None for v in boyut.values()):
        return {"boyutlar": boyut, "skor": None, "bant": None, "olculmeyen": list(BOYUTLAR)}
    sonuc = quality_score(boyut, AGIRLIK, ESIK)
    return {"boyutlar": boyut, "skor": sonuc["skor"], "bant": sonuc["bant"], "olculmeyen": [a for a in BOYUTLAR if boyut[a] is None]}


class _Toplam:
    def __init__(self) -> None:
        self.durum = {"TEMIZ": 0, "SORUNLU": 0, "TERFI": 0, "ATLANDI": 0}
        self.boyut: dict[str, int] = {}
        self.sorun: dict[str, int] = {}
        self.payda: dict[str, int] = {}

    def ekle(self, durum: str, sorunlar: list[str], adet: int, denetimler: tuple[str, ...]) -> None:
        self.durum[durum] = self.durum.get(durum, 0) + adet
        if durum == "ATLANDI":
            return
        for ad in {SORUN_BOYUTU[k] for k in denetimler if k in SORUN_BOYUTU}:
            self.payda[ad] = self.payda.get(ad, 0) + adet
        for kod in sorunlar:
            self.sorun[kod] = self.sorun.get(kod, 0) + adet
        for ad in {SORUN_BOYUTU[k] for k in sorunlar if k in SORUN_BOYUTU}:
            self.boyut[ad] = self.boyut.get(ad, 0) + adet

    @property
    def satir(self) -> int:
        return self.durum["TEMIZ"] + self.durum["SORUNLU"] + self.durum["TERFI"]

    def sayilar(self) -> dict:
        return {"satir": self.satir, "temiz": self.durum["TEMIZ"], "sorunlu": self.durum["SORUNLU"],
                "terfi": self.durum["TERFI"], "atlandi": self.durum["ATLANDI"]}

    def ozet(self) -> dict:
        return {**self.sayilar(), **_puan(self.boyut, self.payda)}


def _var(session: Session, tablo: str) -> bool:
    return session.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": tablo}).scalar() is True


def hesapla(session: Session, now: datetime | None = None) -> dict:
    """Özeti veritabanından hesaplar. Yazmaz."""
    now = now or datetime.now(timezone.utc)
    satirlar = list(session.execute(text(
        "SELECT 'is_ortagi' AS veri_seti, firma_no, durum, sorunlar, count(*) AS adet FROM aktarim_satir GROUP BY 2, 3, 4"
    )).mappings())
    satirlar += list(session.execute(text(
        "SELECT veri_seti, firma_no, durum, sorunlar, count(*) AS adet FROM aktarim_kod GROUP BY 1, 2, 3, 4"
    )).mappings())
    son = dict(session.execute(text("SELECT veri_seti, max(olusturma) FROM aktarim_parti GROUP BY 1")).all())

    genel = _Toplam()
    setler: dict[str, _Toplam] = {}
    firmalar: dict[tuple[str, str], _Toplam] = {}
    tanimsiz: set[str] = set()
    for r in satirlar:
        veri_seti, sorunlar = r["veri_seti"], list(r["sorunlar"] or [])
        denetimler = DENETIMLER.get(veri_seti, _TANIMSIZ_SET) + tuple(k for k in sorunlar if k in SORUN_BOYUTU)
        tanimsiz.update(k for k in sorunlar if k not in SORUN_BOYUTU)
        for hedef in (genel, setler.setdefault(veri_seti, _Toplam()), firmalar.setdefault((veri_seti, r["firma_no"] or ""), _Toplam())):
            hedef.ekle(r["durum"], sorunlar, int(r["adet"]), denetimler)

    sira = sorted(setler, key=lambda s: (_SET_SIRASI.index(s) if s in _SET_SIRASI else len(_SET_SIRASI), s))
    veri_setleri = []
    for veri_seti in sira:
        toplam = setler[veri_seti]
        zaman = son.get(veri_seti)
        veri_setleri.append({
            "veri_seti": veri_seti,
            "ad": SET_ADI.get(veri_seti, veri_seti),
            "alan": SET_ALANI.get(veri_seti, "Diğer"),
            **toplam.ozet(),
            "son_yukleme": zaman.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if zaman else None,
            "sorunlar": [
                {"kod": kod, "ad": SORUN_ADI.get(kod, kod), "boyut": SORUN_BOYUTU.get(kod), "satir": adet}
                for kod, adet in sorted(toplam.sorun.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "firmalar": [
                {"firma_no": firma, **{k: v for k, v in t.ozet().items() if k not in ("boyutlar", "olculmeyen")}}
                for (s, firma), t in sorted(firmalar.items()) if s == veri_seti
            ],
        })

    asil = []
    for anahtar, ad, tablo, sorgu in _ASIL:
        if _var(session, tablo):
            asil.append({"tablo": anahtar, "ad": ad, "sayi": int(session.execute(text(sorgu)).scalar() or 0)})

    notlar = [
        "Ölçüm, Logo'dan MD-DORM'a yüklenmiş satırlar üzerindedir; yüklenmemiş veri puanda yoktur.",
        "Doğruluk (dış kaynakla karşılaştırma) hiçbir veri setinde ölçülmüyor. Güncellik yalnız finans verisinde ölçülüyor. Ölçülmeyen boyut puana katılmaz.",
        "Asıl kayda geçen satırlar temiz sayılır. Atlanan satırlar puana katılmaz.",
        "Genel satırda her boyut yalnız o boyutun ölçüldüğü veri setlerinin satırlarına bölünür.",
    ]
    if tanimsiz:
        notlar.append("Kalite boyutuna bağlanmamış sorun türleri var: " + ", ".join(sorted(tanimsiz)) + ".")
    return {
        "surum": 1,
        "olcum_zamani": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mdorm_surum": __version__,
        "agirliklar": dict(AGIRLIK),
        "esikler": dict(ESIK),
        "parametre_kaynagi": PARAMETRE_KAYNAGI,
        "genel": genel.ozet(),
        "veri_setleri": veri_setleri,
        "asil_kayit": asil,
        "notlar": notlar,
    }


def onbellekli(session: Session) -> dict:
    """Aynı özet en çok bir dakikada bir hesaplanır; Nexus sık sorsa da veritabanı yorulmaz."""
    anahtar = str(session.get_bind().url)
    with _kilit:
        kayit = _onbellek.get(anahtar)
        if kayit and time.monotonic() - kayit[0] < _ONBELLEK_SN:
            return kayit[1]
        sonuc = hesapla(session)
        _onbellek[anahtar] = (time.monotonic(), sonuc)
        return sonuc


def onbellek_temizle() -> None:
    with _kilit:
        _onbellek.clear()


@router.get(YOL)
def kalite_ozeti(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if principal.has(OKUYUCU_ROLU):
        if not request.app.state.nexus_okuyucu_rate.allow(principal.sub):
            raise MdormError("HIZ", "Kalite özeti okuma hız sınırı aşıldı.", 429)
    elif not gorur(principal):
        raise MdormError("YETKI", "Kalite özetini Nexus okuyucu belirteci ya da grup kapsamlı ana veri birimi okur.", 403)
    return onbellekli(session)
