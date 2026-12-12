"""TOBB Şirket Kartı web servisi bağlantısı (12 Aralık 2026, KTO yönlendirmesi).

Kaynak belge: TOBB "Şirket Kartı Web Servisleri" (01.10.2024). Bilinenler:
  * REST, JSON yanıt; adresler https://ttsg.tobb.org.tr/webservis12.php (Kart 01 ve bakiye),
    13 (Kart 02), 14 (Kart 03), 15 (Kart 04), 16 (Şube Kartı 01).
  * Kimlik: TOBB'un aboneye verdiği "Kodu" ve "Şifre"; abonelik formunda sabit IP istenir.
  * Girdi: Kart 01 için vergi kimlik numarası, Şube Kartı için MERSİS numarası.
  * Ücret (2024): Kart 01 5 TL, 02 10 TL, 03 20 TL, 04 25 TL; ön ödeme en az 50.000 TL;
    fiyat her ocak ayında güncellenir.
  * TC kimlik ve pasaport numaraları maskeli gelir; SonGazete base64 PDF'dir.

Belgede YAZMAYANLAR ayarla değiştirilebilir bırakıldı, abonelikte gelecek teknik belgeyle
doğrulanmalıdır: HTTP metodu, gövde biçimi (form ya da JSON), vergi numarası parametresinin
adı, yanıtın kök yapısı ve hata alanları. Varsayılanlar: POST, form, "Kodu", "Sifre", "VergiNo".

Kimlik bilgisi yalnız dosyadan okunur (MDORM_TOBB_KIMLIK_DOSYASI, iki satır: kodu=..., sifre=...);
dosya izinleri sıkı değilse okunmaz. Kimlik bilgisi günlüğe, denetim kaydına ya da çıktıya yazılmaz.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

_TABAN = "https://ttsg.tobb.org.tr"
_ROTALAR = {
    "KART01": "/webservis12.php",
    "KART02": "/webservis13.php",
    "KART03": "/webservis14.php",
    "KART04": "/webservis15.php",
    "SUBE01": "/webservis16.php",
    "BAKIYE": "/webservis12.php",
}
# 2024 liste fiyatı (TL). Ocak güncellemesi için MDORM_TOBB_FIYAT_KART0n ile değiştirilir.
_FIYAT = {"KART01": "5", "KART02": "10", "KART03": "20", "KART04": "25", "SUBE01": "10"}
_GRUPLAR = ("AdresDetay", "Naceler", "SermayeDetay", "Ortaklar", "AktifTemsilciler", "Denetciler",
            "IflasKonkordato", "Subeler")
_HATA_ANAHTAR = ("hata", "hatamesaji", "hatakodu", "error", "errormessage", "mesaj", "message", "aciklama")


def _flag(v: str | None) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "evet", "yes"}


@dataclass
class TobbAyar:
    etkin: bool = False
    taban: str = _TABAN
    kodu: str = field(default="", repr=False)
    sifre: str = field(default="", repr=False)
    metot: str = "POST"
    govde: str = "form"
    p_kodu: str = "Kodu"
    p_sifre: str = "Sifre"
    p_vkn: str = "VergiNo"
    p_mersis: str = "MersisNo"
    gunluk_butce_tl: Decimal | None = None
    zaman_asimi: float = 30.0
    aralik_sn: float = 1.0
    rotalar: dict[str, str] = field(default_factory=lambda: dict(_ROTALAR))
    fiyat: dict[str, Decimal] = field(default_factory=lambda: {k: Decimal(v) for k, v in _FIYAT.items()})

    def hazir(self) -> bool:
        return bool(self.kodu and self.sifre)

    def acik(self) -> dict:
        """Çıktıya yazılabilen ayarlar (kimlik bilgisi yok)."""
        return {"etkin": self.etkin, "taban": self.taban, "metot": self.metot, "govde": self.govde,
                "parametreler": [self.p_kodu, self.p_sifre, self.p_vkn], "kimlik_dosyasi": self.hazir(),
                "gunluk_butce_tl": str(self.gunluk_butce_tl) if self.gunluk_butce_tl is not None else "",
                "fiyat": {k: str(v) for k, v in self.fiyat.items()}}


def _kimlik(env: dict[str, str]) -> tuple[str, str]:
    yol = (env.get("MDORM_TOBB_KIMLIK_DOSYASI") or "").strip()
    if not yol:
        return "", ""
    dosya = Path(yol)
    if not dosya.is_file():
        return "", ""
    from mdorm.clm_gate import assert_secret_acl
    from mdorm.errors import ConfigError

    try:
        assert_secret_acl(dosya)
    except OSError:
        raise ConfigError("TOBB kimlik dosyası okunamadı. Bağlantı kapalıdır.") from None
    kodu = sifre = ""
    for satir in dosya.read_text(encoding="utf-8-sig").splitlines():
        ad, _, deger = satir.partition("=")
        ad = ad.strip().lower()
        if ad == "kodu":
            kodu = deger.strip()
        elif ad in {"sifre", "şifre"}:
            sifre = deger.strip()
    return kodu, sifre


def ayar_oku(environ: dict[str, str] | None = None) -> TobbAyar:
    env = environ if environ is not None else os.environ
    kodu, sifre = _kimlik(env)
    rotalar = dict(_ROTALAR)
    fiyat = {k: Decimal(v) for k, v in _FIYAT.items()}
    for k in _ROTALAR:
        r = (env.get(f"MDORM_TOBB_ROTA_{k}") or "").strip()
        if r:
            rotalar[k] = r if r.startswith("/") else "/" + r
    for k in _FIYAT:
        f = (env.get(f"MDORM_TOBB_FIYAT_{k}") or "").strip().replace(",", ".")
        if f:
            fiyat[k] = Decimal(f)
    butce = (env.get("MDORM_TOBB_GUNLUK_BUTCE_TL") or "").strip().replace(",", ".")
    return TobbAyar(
        etkin=_flag(env.get("MDORM_TOBB_ENABLED")),
        taban=(env.get("MDORM_TOBB_TABAN") or _TABAN).rstrip("/"),
        kodu=kodu, sifre=sifre,
        metot=(env.get("MDORM_TOBB_METOT") or "POST").strip().upper(),
        govde=(env.get("MDORM_TOBB_GOVDE") or "form").strip().lower(),
        p_kodu=(env.get("MDORM_TOBB_PARAM_KODU") or "Kodu").strip(),
        p_sifre=(env.get("MDORM_TOBB_PARAM_SIFRE") or "Sifre").strip(),
        p_vkn=(env.get("MDORM_TOBB_PARAM_VKN") or "VergiNo").strip(),
        p_mersis=(env.get("MDORM_TOBB_PARAM_MERSIS") or "MersisNo").strip(),
        gunluk_butce_tl=Decimal(butce) if butce else None,
        zaman_asimi=float((env.get("MDORM_TOBB_ZAMAN_ASIMI_SN") or "30").strip() or "30"),
        aralik_sn=float((env.get("MDORM_TOBB_ARALIK_SN") or "1").strip() or "1"),
        rotalar=rotalar, fiyat=fiyat,
    )


class HttpTasima:
    """Canlı taşıma. Hata gövdesi ve kimlik bilgisi yazılmaz; yönlendirme izlenmez."""

    def __init__(self) -> None:
        import httpx

        self._c = httpx.Client(follow_redirects=False)

    def request(self, method: str, url: str, params: dict, govde: str, timeout: float) -> dict:
        import httpx

        try:
            if method == "GET":
                r = self._c.get(url, params=params, timeout=timeout)
            elif govde == "json":
                r = self._c.request(method, url, json=params, timeout=timeout)
            else:
                r = self._c.request(method, url, data=params, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise TimeoutError("zaman aşımı") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError(type(exc).__name__) from exc
        try:
            b = r.json()
        except ValueError:
            b = None
        return {"status": r.status_code, "body": b}

    def close(self) -> None:
        self._c.close()


def _anahtar(ad: str) -> str:
    from mdorm.sicil import _anahtar as a

    return a(ad)


def _merkez_bul(veri: Any, derinlik: int = 0) -> dict | None:
    """Şirket alanlarını taşıyan ilk sözlük (MersisNo ya da Unvani anahtarı olan)."""
    if derinlik > 4:
        return None
    if isinstance(veri, dict):
        anahtarlar = {_anahtar(k) for k in veri}
        if anahtarlar & {"mersisno", "unvani"} and not anahtarlar & {"adi", "soyadi"}:
            return veri
        for v in veri.values():
            bulunan = _merkez_bul(v, derinlik + 1)
            if bulunan is not None:
                return bulunan
    elif isinstance(veri, list):
        for v in veri:
            bulunan = _merkez_bul(v, derinlik + 1)
            if bulunan is not None:
                return bulunan
    return None


def gazete_ayikla(veri: Any) -> Any:
    """SonGazete base64 PDF'i ham kayıttan çıkarır; yerine boyut ve özet kalır."""
    if isinstance(veri, dict):
        out = {}
        for k, v in veri.items():
            if _anahtar(k) == "songazete" and isinstance(v, str) and v:
                out[k] = {"base64_uzunluk": len(v), "sha256": hashlib.sha256(v.encode("ascii", "ignore")).hexdigest()}
            else:
                out[k] = gazete_ayikla(v)
        return out
    if isinstance(veri, list):
        return [gazete_ayikla(v) for v in veri]
    return veri


def gorunum(govde: Any) -> dict:
    """TOBB yanıtını sicil ayıklayıcısının beklediği biçime çevirir:
    {"merkez": [sözlük], "gruplar": {Ad: {"rows": [...]}}}. Kök yapısı belgede yazmadığından
    şirket alanları ve grup listeleri yanıtın içinde aranır."""
    merkez = _merkez_bul(govde)
    gruplar: dict[str, dict] = {}
    for ad in _GRUPLAR:
        satirlar: list = []
        for kap in (merkez, govde if isinstance(govde, dict) else None,
                    govde.get("data") if isinstance(govde, dict) and isinstance(govde.get("data"), dict) else None):
            if isinstance(kap, dict):
                for k, v in kap.items():
                    if _anahtar(k) == _anahtar(ad):
                        if isinstance(v, list):
                            satirlar = [x for x in v if isinstance(x, dict)]
                        elif isinstance(v, dict) and v:
                            satirlar = [v]
                if satirlar:
                    break
        gruplar[ad] = {"rows": satirlar}
    return {"merkez": [merkez] if merkez else [], "gruplar": gruplar}


def _hata_metni(govde: Any) -> str:
    if isinstance(govde, dict):
        for k, v in govde.items():
            if _anahtar(k) in _HATA_ANAHTAR and isinstance(v, (str, int)) and str(v).strip():
                return str(v).strip()
    if isinstance(govde, str):
        return govde.strip()[:200]
    return ""


def sinifla(status: int, govde: Any) -> str:
    """TAMAM | BULUNAMADI | ANAHTAR (kimlik/IP reddi, durdur) | BAKIYE (durdur) | HATA (atla)."""
    if status in (401, 403):
        return "ANAHTAR"
    if status == 402:
        return "BAKIYE"
    if status != 200:
        return "HATA"
    if _merkez_bul(govde) is not None:
        return "TAMAM"
    hata = _hata_metni(govde).lower()
    if any(s in hata for s in ("bakiye", "yetersiz", "kontör", "kontor")):
        return "BAKIYE"
    if any(s in hata for s in ("şifre", "sifre", "kullanıcı", "kullanici", "yetki", "ip ", "ip adres", "abone", "kodu")):
        return "ANAHTAR"
    if hata and not any(s in hata for s in ("bulunama", "kayıt yok", "kayit yok", "bulunmamaktadır", "bulunmamaktadir")):
        return "HATA"
    return "BULUNAMADI"


def _params(ayar: TobbAyar, ek: dict) -> dict:
    return {ayar.p_kodu: ayar.kodu, ayar.p_sifre: ayar.sifre, **ek}


def kart_sorgu(ayar: TobbAyar, vkn: str, kart: str, tasima: Any) -> dict:
    """Tek sorgu. Dönen sözlükte kimlik bilgisi yoktur."""
    if kart not in ("KART01", "KART02", "KART03", "KART04"):
        raise ValueError("Kart KART01-KART04 olmalı.")
    url = ayar.taban + ayar.rotalar[kart]
    try:
        y = tasima.request(ayar.metot, url, _params(ayar, {ayar.p_vkn: vkn}), ayar.govde, ayar.zaman_asimi)
    except (TimeoutError, ConnectionError) as exc:
        return {"durum": "HATA", "neden": type(exc).__name__, "govde": None, "status": 0}
    durum = sinifla(int(y.get("status") or 0), y.get("body"))
    return {"durum": durum, "status": int(y.get("status") or 0), "govde": y.get("body"),
            "neden": "" if durum in ("TAMAM", "BULUNAMADI") else _hata_metni(y.get("body"))[:120]}


def bakiye(ayar: TobbAyar, tasima: Any) -> dict:
    """Bakiye sorgusu. Yalnız sayısal alanlar döner."""
    url = ayar.taban + ayar.rotalar["BAKIYE"]
    y = tasima.request(ayar.metot, url, _params(ayar, {"Bakiye": "1"}), ayar.govde, ayar.zaman_asimi)
    govde = y.get("body")
    sayilar = {}
    if isinstance(govde, dict):
        for k, v in govde.items():
            if "bakiye" in _anahtar(k) or "balance" in _anahtar(k):
                sayilar[k] = str(v)
    return {"status": y.get("status"), "durum": sinifla(int(y.get("status") or 0), govde) if not sayilar else "TAMAM",
            "bakiye": sayilar}
