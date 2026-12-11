"""Nexus hazırlık klasörü salt okunur. Ham kimlik veritabanına ve çıktıya girmez."""

from __future__ import annotations

import csv
import io
import json
import os
import re
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.nexus_maske import (
    NEDEN_KOD,
    anahtar_oku,
    belirtec,
    temizle,
    ekran,
    gorunen,
    csv_kacis,
    aday_anahtar_mi,
    guvenli_baslik,
    hassas_mi,
    kod_kimligi_mi,
    kod_mu,
    liste_birlesik_gizli,
    norm_kimlik,
    sinir_kimligi_mi,
    tasiyan_mi,
    tel_baglam_ozeti,
    _kart_var,
    _onalti_mi,
    _telefon_mi,
    _tutar_ayikla,
    _tutar_mi,
)
from mdorm.validators import iban_gecerli, mersis_bicim_uygun, tckn_gecerli, vkn_gecerli

IZIN = frozenset({
    "unvan", "kisi_adi", "vkn", "tckn", "mersis", "iban", "telefon", "eposta",
    "logo_kart", "aday_ref", "inceleme_neden", "ortak_no",
    "malzeme_kod", "malzeme_ad", "hizmet_kod", "hizmet_ad", "hesap_kod", "hesap_ad",
    "tur", "kalite_kod",
})
_ZORUNLU = {
    "is_ortagi": ("unvan", "kisi_adi"),
    "malzeme": ("malzeme_kod",),
    "hizmet": ("hizmet_kod",),
    "hesap": ("hesap_kod",),
    "inceleme": ("inceleme_neden", "aday_ref"),
    "kalite": ("kalite_kod",),
    "ortak_no": ("ortak_no",),
    "logo_xref": ("logo_kart", "aday_ref"),
}
_UZANTI = {".csv", ".tsv", ".jsonl"}
_ROLLER = frozenset({"belirtec", "kod", "metin", "enum", "tamsayi", "ondalik", "mantik", "tarih", "liste", "yoksay", "eski"})
_MODELLER = frozenset({"aday", "kayit", "inceleme", "kalite", "yoksay"})
_HEDEF_RE = re.compile(r"[a-z][a-z0-9_]{0,40}")
_KOD_BICIM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,80}$")
_TARIH = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$")


def _oku(yol: Path) -> str:
    if yol.is_symlink():
        raise MdormError("KAYNAK", "Kaynak bağlantı dosyası okunmaz.", 422)
    fd = os.open(yol, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as handle:
        ham = handle.read()
    if ham.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return ham.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise MdormError("KAYNAK", "Dosya kodlaması okunamadı.", 422) from exc
    try:
        return ham.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return ham.decode("cp1254")
        except UnicodeDecodeError as exc:
            raise MdormError("KAYNAK", "Dosya kodlaması okunamadı.", 422) from exc


def _kaynak_ici(kaynak: Path, ad: str) -> Path:
    if not ad or ad != temizle(ad) or ".." in Path(ad).parts or ad.startswith(("/", "\\")) or ":" in ad:
        raise MdormError("ESLEME", "Eşleme yolu klasörün dışında.", 422)
    kok = kaynak.resolve()
    hedef = (kok / ad).resolve()
    if hedef != kok and kok not in hedef.parents:
        raise MdormError("ESLEME", "Eşleme yolu klasörün dışında.", 422)
    return hedef


def _hedef_uygun(ad: str) -> bool:
    return bool(ad) and (ad in IZIN or bool(_HEDEF_RE.fullmatch(ad)))


def _kolon_norm(kolon: dict) -> dict:
    sonuc = {}
    for bas, hedef in kolon.items():
        if not isinstance(bas, str) or not bas.strip():
            raise MdormError("ESLEME", "Eşleme başlığı boş.", 422)
        if isinstance(hedef, str):
            if hedef not in IZIN:
                raise MdormError("ESLEME", "Eşleme hedefi izin listesinde yok.", 422)
            sonuc[bas] = {"hedef": hedef, "rol": "eski", "alan": hedef, "bicim": "", "ayrac": "|", "degerler": []}
            continue
        if not isinstance(hedef, dict):
            raise MdormError("ESLEME", "Eşleme hedefi izin listesinde yok.", 422)
        rol = str(hedef.get("rol") or "")
        ad = str(hedef.get("hedef") or "")
        if rol not in _ROLLER or (rol != "yoksay" and not _hedef_uygun(ad)):
            raise MdormError("ESLEME", "Eşleme hedefi izin listesinde yok.", 422)
        degerler = hedef.get("degerler") or []
        if degerler and not isinstance(degerler, list):
            raise MdormError("ESLEME", "Eşleme hedefi izin listesinde yok.", 422)
        sonuc[bas] = {
            "hedef": ad,
            "rol": rol,
            "alan": str(hedef.get("alan") or ad),
            "bicim": str(hedef.get("bicim") or ""),
            "ayrac": str(hedef.get("ayrac") or "|"),
            "degerler": [str(parca) for parca in degerler],
        }
    return sonuc


def _esleme(yol: Path) -> dict:
    govde = _oku(yol)
    if yol.suffix.lower() in {".yaml", ".yml"}:
        import yaml

        veri = yaml.safe_load(govde)
    else:
        veri = json.loads(govde)
    if not isinstance(veri, dict) or not isinstance(veri.get("dosyalar"), dict):
        raise MdormError("ESLEME", "Eşleme dosyası dosyalar sözlüğü taşımıyor.", 422)
    for ad, tanim in veri["dosyalar"].items():
        if not isinstance(tanim, dict):
            raise MdormError("ESLEME", "Eşleme türü tanınmıyor.", 422)
        tur = str(tanim.get("tur") or "")
        model = str(tanim.get("model") or "")
        if model:
            if model not in _MODELLER or not _HEDEF_RE.fullmatch(tur):
                raise MdormError("ESLEME", "Eşleme türü tanınmıyor.", 422)
        elif tur not in _ZORUNLU:
            raise MdormError("ESLEME", "Eşleme türü tanınmıyor.", 422)
        kolon = tanim.get("kolonlar")
        if not isinstance(kolon, dict) or not kolon:
            raise MdormError("ESLEME", "Eşleme kolonları yok.", 422)
        tanim["kolonlar"] = _kolon_norm(kolon)
        tanim["model"] = model
        if isinstance(tanim.get("anahtar"), list):
            tanim["anahtar"] = [str(parca) for parca in tanim["anahtar"]]
    surum = veri.get("bicim_surumu") or "1.0"
    if isinstance(surum, list):
        surum = "1.0" if any(str(parca).startswith("1.") for parca in surum) else str(surum[0])
    veri["bicim_surumu"] = str(surum)
    return veri


def _satirlar(metin: str, uzanti: str, ayirac: str) -> tuple[list[str], list[dict[str, str]]]:
    if uzanti == ".jsonl":
        baslik: list[str] = []
        kayit: list[dict[str, str]] = []
        for sira, satir in enumerate(metin.splitlines(), start=1):
            if not satir.strip():
                continue
            try:
                govde = json.loads(satir)
            except json.JSONDecodeError as exc:
                raise MdormError("KAYNAK", f"Satır {sira} okunamadı.", 422) from exc
            if not isinstance(govde, dict):
                raise MdormError("KAYNAK", f"Satır {sira} nesne değil.", 422)
            if any(isinstance(v, (dict, list)) for v in govde.values()):
                kayit.append({"__nesne__": "1"})
                continue
            for anahtar in govde:
                if str(anahtar) not in baslik:
                    baslik.append(str(anahtar))
            kayit.append({str(k): "" if v is None else str(v) for k, v in govde.items()})
        return baslik, kayit
    ayir = "\t" if uzanti == ".tsv" else (ayirac or ",")
    okuyucu = csv.DictReader(io.StringIO(metin), delimiter=ayir)
    try:
        if not okuyucu.fieldnames:
            raise MdormError("KAYNAK", "Başlık yok.", 422)
        baslik = [ad for ad in okuyucu.fieldnames if ad]
        return baslik, [{k: (v or "") for k, v in satir.items() if k} for satir in okuyucu]
    except csv.Error as exc:
        raise MdormError("KAYNAK", "Hücre okunamadı.", 422) from exc


def _ayirac_dosya(metin: str, uzanti: str, tanim: dict | None) -> str:
    """Yükleme ile aynı ayraç. Eşleme yoksa başlık satırındaki ayraç."""
    if uzanti == ".tsv":
        return "\t"
    if tanim is not None and tanim.get("ayirac"):
        return str(tanim["ayirac"])
    ilk = ""
    for satir in metin.splitlines():
        if satir.strip():
            ilk = satir.lstrip("\ufeff")
            break
    if ";" in ilk and "," not in ilk:
        return ";"
    return ","


def basliklar(kaynak: Path, esleme: Path | None = None) -> list[dict]:
    if not kaynak.is_dir():
        raise MdormError("KAYNAK", "Kaynak klasör değil.", 422)
    plan = _esleme(esleme) if esleme is not None else None
    bilinen: set[str] = set()
    if plan is not None:
        for tanim in plan["dosyalar"].values():
            bilinen.update(tanim["kolonlar"])
    cikti = []
    for yol in sorted(kaynak.iterdir()):
        if not yol.is_file() or yol.suffix.lower() not in _UZANTI:
            continue
        metin = _oku(yol)
        dosya = yol.name if guvenli_baslik(yol.stem) and not tasiyan_mi(yol.name) else f"dosya-{len(cikti) + 1}"
        tanim = (plan or {}).get("dosyalar", {}).get(yol.name) if plan else None
        try:
            bas, satir = _satirlar(metin, yol.suffix.lower(), _ayirac_dosya(metin, yol.suffix.lower(), tanim))
        except MdormError:
            cikti.append({"dosya": dosya, "satir": 0, "baslik": "", "uyari": "baslik_yok", "sutun": 0})
            continue
        guvenli = []
        for baslik in bas:
            if (bilinen and baslik not in bilinen) or not guvenli_baslik(baslik):
                guvenli.append("?")
            else:
                guvenli.append(baslik)
        if not guvenli or all(parca == "?" for parca in guvenli):
            cikti.append({"dosya": dosya, "satir": len(satir), "baslik": "", "uyari": "baslik_yok", "sutun": len(bas)})
        else:
            cikti.append({"dosya": dosya, "satir": len(satir), "baslik": "|".join(csv_kacis(parca) for parca in guvenli)})
    return cikti


def _saglama(alan: str, deger: str) -> str:
    if not deger:
        return "yok"
    if alan == "vkn":
        return "gecerli" if vkn_gecerli(deger) else "gecersiz"
    if alan == "tckn":
        return "gecerli" if tckn_gecerli(deger) else "gecersiz"
    if alan == "mersis":
        return "gecerli" if mersis_bicim_uygun(deger) else "gecersiz"
    if alan == "iban":
        return "gecerli" if iban_gecerli(deger) else "gecersiz"
    return "yok"


def _maskele(anahtar: bytes, alan: str, deger: str, *, acik_unvan: bool) -> tuple[str, str]:
    if not deger:
        return "", "yok"
    if alan == "inceleme_neden":
        kod = temizle(deger).strip()
        if kod not in NEDEN_KOD or tasiyan_mi(kod):
            raise MdormError("RED", "Satır reddedildi.", 422)
        return kod, "yok"
    if alan == "tur":
        kod = temizle(deger).strip()
        if not re.fullmatch(r"[a-z_]{1,32}", kod):
            raise MdormError("RED", "Satır reddedildi.", 422)
        return kod, "yok"
    normal = norm_kimlik(alan, deger) if alan in {"vkn", "tckn", "mersis", "iban", "telefon", "eposta"} else temizle(deger).strip()
    sonuc = _saglama(alan, normal)
    if hassas_mi(alan) and not (acik_unvan and alan == "unvan"):
        return gorunen(belirtec(anahtar, alan, normal)), sonuc
    if tasiyan_mi(normal):
        raise MdormError("RED", "Satır reddedildi.", 422)
    return normal, sonuc


def _surum_parca(surum: str) -> tuple[str, int]:
    parca = (surum or "1.0").split(".")
    ana = parca[0] or "0"
    try:
        kucuk = int(parca[1]) if len(parca) > 1 else 0
    except ValueError:
        kucuk = 0
    return ana, kucuk


def _paket_oku(kaynak: Path, beklenen: str) -> dict | None:
    yol = kaynak / "paket.json"
    if not yol.is_file():
        return None
    try:
        veri = json.loads(_oku(yol))
    except json.JSONDecodeError as exc:
        raise MdormError("BICIM", "Paket özeti okunamadı.", 422) from exc
    if not isinstance(veri, dict):
        raise MdormError("BICIM", "Paket özeti okunamadı.", 422)
    ham_surum = veri.get("bicim_surumu")
    if not isinstance(ham_surum, str) or not ham_surum.strip():
        raise MdormError("BICIM", "Biçim sürümü boş.", 422)
    gelen, _kucuk = _surum_parca(ham_surum.strip())
    ana, _beklenen_kucuk = _surum_parca(beklenen)
    if gelen != ana:
        raise MdormError("BICIM", "Biçim sürümü uyumsuz.", 422)
    return veri


def anahtar_surumu_oku(kaynak: Path) -> str:
    """Paketin aday anahtarı sürümü. Alan yoksa "0": gizli anahtar öncesi, anahtarsız özet."""
    yol = kaynak / "paket.json"
    if not yol.is_file():
        return "0"
    try:
        veri = json.loads(_oku(yol))
    except json.JSONDecodeError as exc:
        raise MdormError("BICIM", "Paket özeti okunamadı.", 422) from exc
    ham = veri.get("anahtar_surumu") if isinstance(veri, dict) else None
    if ham is None or ham == "":
        return "0"
    if isinstance(ham, bool) or not isinstance(ham, (int, str)) or not str(ham).strip().isdecimal():
        raise MdormError("BICIM", "Anahtar sürümü okunamadı.", 422)
    return str(int(str(ham).strip()))


def _ozet_uyus(yol: Path, kayit: dict) -> None:
    govde = yol.read_bytes()
    import hashlib

    if int(kayit.get("bayt") or -1) != len(govde) or str(kayit.get("sha256") or "") != hashlib.sha256(govde).hexdigest():
        raise MdormError("BICIM", f"Dosya özeti uyuşmuyor: {yol.name}", 422)
    metin = _oku(yol)
    satir = len([sat for sat in metin.splitlines() if sat.strip()]) - 1
    if int(kayit.get("satir") or -1) != max(satir, 0):
        raise MdormError("BICIM", f"Dosya özeti uyuşmuyor: {yol.name}", 422)


def _tarih_mi(deger: str) -> bool:
    if not _TARIH.fullmatch(deger):
        return False
    from datetime import date

    try:
        date.fromisoformat(deger[:10])
    except ValueError:
        return False
    return True


def _kapali_ad() -> bool:
    return os.environ.get("MDORM_NEXUS_ACIK_AD") == "0"


def _belirtec_yaz(anahtar: bytes, spec: dict, deger: str) -> str:
    return gorunen(belirtec(anahtar, spec["alan"] or spec["hedef"], deger))


def _kod_gizli(deger: str, baglam: str = "") -> bool:
    return kod_kimligi_mi(deger) or _telefon_mi(deger, kod=True, baglam=baglam) or _kart_var(deger) or _onalti_mi(deger)


def _tamsayi_gizli(deger: str, baglam: str = "") -> bool:
    rakam = deger.lstrip("-")
    return _kod_gizli(rakam, baglam)


def _baglam(spec: dict, ek: str = "") -> str:
    return f"{spec.get('alan') or ''} {spec.get('hedef') or ''} {ek}"


def _v2_yaz(anahtar: bytes, spec: dict, deger: str) -> str:
    rol = spec["rol"]
    hedef = spec["hedef"]
    baglam = _baglam(spec)
    if _kapali_ad() and rol in {"metin", "kod"}:
        if kod_kimligi_mi(deger) or tasiyan_mi(deger, baglam):
            raise MdormError("RED", "Satır reddedildi.", 422)
        return _belirtec_yaz(anahtar, spec, deger)
    if rol == "belirtec":
        if spec["alan"] == "aday_ref" and not aday_anahtar_mi(deger):
            raise MdormError("BICIM", "Satır reddedildi.", 422)
        return gorunen(belirtec(anahtar, spec["alan"] or hedef, deger))
    if rol == "kod":
        if _kod_gizli(deger, baglam):
            return gorunen(belirtec(anahtar, spec["alan"] or hedef, deger))
        if not _KOD_BICIM.fullmatch(deger):
            raise MdormError("RED", "Satır reddedildi.", 422)
        return deger
    if rol == "metin":
        if tasiyan_mi(deger, baglam) or kod_kimligi_mi(deger):
            return gorunen(belirtec(anahtar, spec["alan"] or hedef, deger))
        return deger
    if rol == "enum":
        if deger not in set(spec["degerler"]):
            raise MdormError("ENUM", "Satır reddedildi.", 422)
        return deger
    if rol == "tamsayi":
        if not re.fullmatch(r"-?\d+", deger):
            raise MdormError("TIP", "Satır reddedildi.", 422)
        if _tamsayi_gizli(deger, baglam):
            if _kapali_ad():
                raise MdormError("RED", "Satır reddedildi.", 422)
            return _belirtec_yaz(anahtar, spec, deger)
        if _kapali_ad():
            return _belirtec_yaz(anahtar, spec, deger)
        return deger
    if rol == "ondalik":
        if not re.fullmatch(r"-?\d+(?:\.\d+)?", deger):
            raise MdormError("TIP", "Satır reddedildi.", 422)
        return deger
    if rol == "mantik":
        if deger not in {"0", "1"}:
            raise MdormError("TIP", "Satır reddedildi.", 422)
        return deger
    if rol == "tarih":
        if not _tarih_mi(deger):
            raise MdormError("TIP", "Satır reddedildi.", 422)
        return deger
    if rol == "liste":
        ayrac = spec["ayrac"] or "|"
        parca = [bir.strip() for bir in deger.split(ayrac)]
        if not parca or any(not bir for bir in parca):
            raise MdormError("TIP", "Satır reddedildi.", 422)
        incelenecek = _tutar_ayikla(deger) if _tutar_mi(deger) else deger
        parca_ince = [bir.strip() for bir in incelenecek.split(ayrac) if bir.strip()]
        hucre_baglam = tel_baglam_ozeti(_baglam(spec, incelenecek))
        if any(_kod_gizli(bir, hucre_baglam) or tasiyan_mi(bir, hucre_baglam) for bir in parca_ince) or liste_birlesik_gizli(incelenecek, ayrac) or _onalti_mi(incelenecek):
            if _kapali_ad():
                raise MdormError("RED", "Satır reddedildi.", 422)
            return _belirtec_yaz(anahtar, spec, deger)
        if _kapali_ad():
            return _belirtec_yaz(anahtar, spec, deger)
        return ayrac.join(parca)
    raise MdormError("ESLEME", "Eşleme hedefi izin listesinde yok.", 422)


def _bos_sayac(ad: str) -> dict:
    return {"dosya": ad, "satir": 0, "yazilan": 0, "RED": 0, "ZORUNLU": 0, "ENUM": 0, "TIP": 0, "BICIM": 0, "NESNE": 0, "YOK": 0}


def _hazirla(kaynak: Path, esleme_yol: Path, kok: Path) -> tuple[list[dict], list[dict], bool, list[dict], int, int, int, int]:
    plan = _esleme(esleme_yol)
    anahtar = anahtar_oku(kok)
    acik = bool(plan.get("acik_unvan")) and os.environ.get("MDORM_NEXUS_ACIK_UNVAN") == "1"
    paket = _paket_oku(kaynak, plan.get("bicim_surumu") or "1.0")
    paket_dosya = (paket or {}).get("dosyalar") if isinstance((paket or {}).get("dosyalar"), dict) else {}
    beklenen_ana, beklenen_kucuk = _surum_parca(plan.get("bicim_surumu") or "1.0")
    gelen_ana, gelen_kucuk = _surum_parca(str((paket or {}).get("bicim_surumu") or plan.get("bicim_surumu") or "1.0"))
    kucuk_artti = paket is not None and gelen_ana == beklenen_ana and gelen_kucuk > beklenen_kucuk
    hazir: list[dict] = []
    hatalar: list[dict] = []
    sayaclar: list[dict] = []
    uyari_kolon = 0
    uyari_paket = [0]
    for ad, tanim in plan["dosyalar"].items():
        sayac = _bos_sayac(ad)
        yol = _kaynak_ici(kaynak, ad)
        if not yol.is_file():
            if paket is not None and ad not in paket_dosya:
                sayaclar.append(sayac)
                continue
            if tanim.get("opsiyonel") and (paket is None or ad not in paket_dosya):
                sayaclar.append(sayac)
                continue
            if paket is not None and ad in paket_dosya:
                raise MdormError("BICIM", f"Dosya pakette yok: {ad}", 422)
            sayac["YOK"] = 1
            hatalar.append({"dosya": ad, "satir": 0, "kod": "YOK"})
            sayaclar.append(sayac)
            continue
        if paket is not None and ad in paket_dosya:
            _ozet_uyus(yol, paket_dosya[ad])
        metin = _oku(yol)
        bas, satirlar = _satirlar(metin, yol.suffix.lower(), str(tanim.get("ayirac") or ","))
        kolon = tanim["kolonlar"]
        if paket is not None and ad not in paket_dosya:
            uyari_paket[0] += 1
        fazla = [baslik for baslik in bas if baslik not in kolon]
        if fazla:
            if tanim.get("model"):
                uyari_kolon += len(fazla)
            else:
                raise MdormError("KOLON", "Tanınmayan kolon. Yüklenmedi.", 422)
        if tanim.get("model") == "yoksay":
            sayac["satir"] = len(satirlar)
            sayaclar.append(sayac)
            continue
        eski = all(spec["rol"] == "eski" for spec in kolon.values())
        for sira, satir in enumerate(satirlar, start=2 if yol.suffix.lower() != ".jsonl" else 1):
            sayac["satir"] += 1
            if satir.get("__nesne__"):
                hatalar.append({"dosya": ad, "satir": sira, "kod": "NESNE"})
                sayac["NESNE"] += 1
                continue
            alanlar: dict[str, str] = {}
            saglamalar: dict[str, str] = {}
            ham_kod: list[str] = []
            ham_deger = ""
            ham_deger_2 = ""
            try:
                for baslik, spec in kolon.items():
                    if baslik not in satir and baslik in fazla:
                        continue
                    deger = (satir.get(baslik) or "").strip()
                    if not deger or spec["rol"] == "yoksay":
                        continue
                    if len(deger) > 4096:
                        raise MdormError("KAYNAK", "Hücre okunamadı.", 422)
                    if spec["rol"] == "eski":
                        hedef = spec["hedef"]
                        if kod_mu(hedef):
                            ham_kod.append(deger)
                        gorunen_deger, sonuc = _maskele(anahtar, hedef, deger, acik_unvan=acik)
                        alanlar[hedef] = gorunen_deger
                        if hedef in {"vkn", "tckn", "mersis", "iban"}:
                            saglamalar[hedef] = sonuc
                        continue
                    if baslik == "deger":
                        ham_deger = deger
                    if baslik == "deger_2":
                        ham_deger_2 = deger
                    alanlar[spec["hedef"]] = _v2_yaz(anahtar, spec, deger)
                if eski:
                    for sol, sag in zip(ham_kod, ham_kod[1:]):
                        if sinir_kimligi_mi(sol, sag):
                            raise MdormError("RED", "Satır reddedildi.", 422)
            except MdormError as exc:
                if exc.kod == "KAYNAK":
                    raise
                kod = "RED" if exc.kod in {"RED", "MASKE"} else exc.kod
                if kod not in {"RED", "TIP", "ENUM", "BICIM"}:
                    raise
                hatalar.append({"dosya": ad, "satir": sira, "kod": kod})
                sayac[kod] = sayac.get(kod, 0) + 1
                continue
            model = tanim.get("model") or ""
            if model == "inceleme":
                neden = alanlar.get("neden_kodu") or alanlar.get("neden") or ""
                sol = alanlar.get("aday_ref_a") or (gorunen(belirtec(anahtar, "aday_ref", ham_deger)) if ham_deger else "")
                sag = alanlar.get("aday_ref_b") or (gorunen(belirtec(anahtar, "aday_ref", ham_deger_2)) if ham_deger_2 else "")
                if not neden or not (sol or sag):
                    hatalar.append({"dosya": ad, "satir": sira, "kod": "ZORUNLU"})
                    sayac["ZORUNLU"] += 1
                    continue
                aciklama = alanlar.get("neden") if alanlar.get("neden_kodu") else ""
                alanlar = {"neden": neden, "sol": sol, "sag": sag}
                if aciklama and aciklama != neden:
                    alanlar["aciklama"] = aciklama
                zorunlu_tamam = True
                birincil = sol or sag
            elif eski:
                zorunlu = _ZORUNLU[tanim["tur"]]
                zorunlu_tamam = any(alanlar.get(alan) for alan in zorunlu)
                birincil = next((alanlar[alan] for alan in zorunlu if alanlar.get(alan)), "")
            else:
                anahtarlar = [parca for parca in (tanim.get("anahtar") or []) if parca in {kolon[ad]["hedef"] for ad in bas if ad in kolon}]
                if anahtarlar:
                    zorunlu_tamam = all(alanlar.get(parca) for parca in anahtarlar)
                    birincil = "|".join(alanlar.get(parca) or "" for parca in anahtarlar)
                elif model == "aday":
                    zorunlu_tamam = bool(alanlar.get("aday_ref"))
                    birincil = alanlar.get("aday_ref") or ""
                else:
                    zorunlu_tamam = bool(alanlar.get("aday_ref") or alanlar.get("kod") or alanlar.get("vkn"))
                    birincil = alanlar.get("aday_ref") or alanlar.get("kod") or alanlar.get("vkn") or ""
            if not zorunlu_tamam or not birincil:
                hatalar.append({"dosya": ad, "satir": sira, "kod": "ZORUNLU"})
                sayac["ZORUNLU"] += 1
                continue
            firma = alanlar.get("firma_no") or ""
            logical = alanlar.get("logo_logicalref") or ""
            if eski:
                ozet = belirtec(anahtar, "satir", birincil)
            else:
                ozet = belirtec(anahtar, "satir", f"{tanim['tur']}|{firma}|{logical}|{birincil}")
            if alanlar.get("kimlik_gecerli") == "1":
                saglama = "gecerli"
            elif alanlar.get("kimlik_gecerli") == "0":
                saglama = "gecersiz"
            elif any(sonuc == "gecersiz" for sonuc in saglamalar.values()):
                saglama = "gecersiz"
            elif any(sonuc == "gecerli" for sonuc in saglamalar.values()):
                saglama = "gecerli"
            else:
                saglama = "yok"
            if model == "inceleme" or tanim["tur"] == "inceleme":
                durum = "inceleme_bekliyor"
            elif model == "kalite":
                durum = "kalite_sorunu"
            elif model == "aday" or tanim["tur"] == "is_ortagi":
                durum = "aday" if (alanlar.get("kimlik_gecerli") == "1" or (eski and saglama == "gecerli")) else "dogrulanmamis_aday"
            elif eski:
                durum = "aday" if saglama == "gecerli" else "dogrulanmamis_aday"
            else:
                durum = "aday" if alanlar.get("kimlik_gecerli") == "1" else "dogrulanmamis_aday"
            goster = gorunen(ozet) if str(birincil).startswith("MASKE-") or not eski else birincil
            if eski and not str(birincil).startswith("MASKE-"):
                goster = birincil
            hazir.append({
                "tur": tanim["tur"],
                "model": model or ("inceleme" if tanim["tur"] == "inceleme" else ""),
                "durum": durum,
                "gorunen": ekran(goster if not eski else (gorunen(ozet) if str(birincil).startswith("MASKE-") else birincil)),
                "belirtec": ozet,
                "saglama": saglama,
                "saglamalar": saglamalar,
                "alanlar": alanlar,
                "dosya": ad,
            })
            sayac["yazilan"] += 1
        sayaclar.append(sayac)
    yetim = 0
    aday_belirtec = {
        satir["alanlar"].get("aday_ref"): satir["belirtec"]
        for satir in hazir
        if satir.get("model") == "aday" and satir["alanlar"].get("aday_ref")
    }
    # Kalite sorunu satırı aday anahtarı taşımaz; firma ve Logo kaydı üzerinden adayına bağlanır.
    kayit_aday = {
        (satir["alanlar"].get("firma_no"), satir["alanlar"].get("logo_logicalref")): satir["alanlar"].get("aday_ref")
        for satir in hazir
        if satir.get("tur") == "party_company_link" and satir["alanlar"].get("aday_ref")
    }
    for satir in hazir:
        if satir.get("model") not in {"kayit", "bag"}:
            if satir.get("model") == "inceleme":
                ebeveyn = aday_belirtec.get(satir["alanlar"].get("sol"))
                if ebeveyn:
                    satir["ebeveyn"] = ebeveyn
            elif satir.get("model") == "kalite":
                aday = kayit_aday.get((satir["alanlar"].get("firma_no"), satir["alanlar"].get("logo_logicalref")))
                ebeveyn = aday_belirtec.get(aday) if aday else None
                if ebeveyn:
                    satir["ebeveyn"] = ebeveyn
            continue
        bag = aday_belirtec.get(satir["alanlar"].get("aday_ref"))
        if bag:
            satir["ebeveyn"] = bag
        elif satir["alanlar"].get("aday_ref"):
            yetim += 1
    eslenmemis = 0
    if kaynak.is_dir():
        for yol in kaynak.iterdir():
            if yol.is_file() and yol.suffix.lower() in _UZANTI and yol.name not in plan["dosyalar"] and yol.name != "paket.json":
                eslenmemis += 1
    return hazir, hatalar, acik, sayaclar, yetim, uyari_kolon, uyari_paket[0], eslenmemis


def _kuyruk(hazir: list[dict]) -> list[dict]:
    kuyruk: list[dict] = []
    adaylar = [satir for satir in hazir if satir["tur"] == "is_ortagi"]
    for i, sol in enumerate(adaylar):
        for sag in adaylar[i + 1:]:
            neden = ""
            if sol["alanlar"].get("vkn") and sol["alanlar"].get("vkn") == sag["alanlar"].get("vkn") and sol["alanlar"].get("unvan") != sag["alanlar"].get("unvan"):
                neden = "ayni_vkn_farkli_unvan"
            elif sol["alanlar"].get("unvan") and sol["alanlar"].get("unvan") == sag["alanlar"].get("unvan"):
                neden = "ayni_unvan"
            elif sol["alanlar"].get("kisi_adi") and sol["alanlar"].get("kisi_adi") == sag["alanlar"].get("kisi_adi") and not sol["alanlar"].get("vkn") and not sag["alanlar"].get("vkn"):
                neden = "ayni_ad_vkn_yok"
            if not neden:
                continue
            cift = sol["belirtec"] + sag["belirtec"] + neden
            kuyruk.append({
                "tur": "inceleme",
                "durum": "inceleme_bekliyor",
                "gorunen": gorunen(belirtec(b"nexus-kuyruk", "cift", cift)),
                "belirtec": belirtec(b"nexus-kuyruk", "cift", cift),
                "saglama": "yok",
                "alanlar": {"neden": neden, "sol": sol["belirtec"], "sag": sag["belirtec"]},
                "ebeveyn": sol["belirtec"],
            })
    return kuyruk


def yukle(session: Session, kaynak: Path, esleme: Path, kok: Path, *, kuru: bool) -> dict:
    from mdorm.sentetik_yukle import prod_mu

    if prod_mu():
        raise MdormError("PROD", "PROD ortamında Nexus aktarımı kapalıdır.", 403)
    hazir, hatalar, _acik, sayaclar, yetim, uyari_kolon, uyari_paket, eslenmemis = _hazirla(kaynak, esleme, kok)
    kuyruk = [] if any(satir.get("model") == "inceleme" for satir in hazir) else _kuyruk(hazir)
    ozet = {
        "satir": len(hazir),
        "kuyruk": len(kuyruk),
        "hata": len(hatalar),
        "kodlar": {},
        "yazilan": 0,
        "parti": "",
        "dosyalar": sayaclar,
        "yetim": yetim,
        "uyari_kolon": uyari_kolon,
        "uyari_paket": uyari_paket,
        "eslenmemis": eslenmemis,
        "bicim": "",
        "uyari_butunluk": "",
        "uyari_anahtar": 0,
        "anahtar_surumu": anahtar_surumu_oku(kaynak),
        "uyari_anahtar_surumu": 0,
    }
    # Farklı anahtar sürümüyle üretilen aday anahtarları birbiriyle karşılaştırılamaz:
    # aynı taraf iki sürümde iki ayrı anahtar alır. Eski parti geri alınmadan yenisi yazılmaz.
    farkli = session.execute(
        text("SELECT count(*) FROM nexus_parti WHERE anahtar_surumu <> :surum"),
        {"surum": ozet["anahtar_surumu"]},
    ).scalar()
    if farkli:
        if not kuru and hazir:
            raise MdormError(
                "ANAHTAR_SURUMU",
                "Yüklü partiler farklı anahtar sürümüyle üretilmiş. Önce onları geri alın, sonra bu paketi yükleyin.",
                409,
            )
        ozet["uyari_anahtar_surumu"] = 1
    paket_yol = kaynak / "paket.json"
    if not paket_yol.is_file():
        ozet["uyari_butunluk"] = "atlandi"
    if paket_yol.is_file():
        try:
            ozet["bicim"] = str(json.loads(_oku(paket_yol)).get("bicim_surumu") or "")
        except (OSError, json.JSONDecodeError, MdormError):
            ozet["bicim"] = ""
    from mdorm.nexus_maske import anahtar_oku, parmak_uyari

    if parmak_uyari(kok, anahtar_oku(kok)):
        ozet["uyari_anahtar"] = 1
    from collections import Counter

    ozet["kodlar"] = dict(Counter(item["kod"] for item in hatalar))
    if kuru or not hazir:
        return ozet
    from mdorm.anaveri import _new_id

    parti = _new_id()
    session.execute(
        text(
            """
            INSERT INTO nexus_parti (id, durum, dosya_sayisi, satir_sayisi, hata_sayisi, olusturma, anahtar_surumu)
            VALUES (:id, 'INCELEME', :dosya, :satir, :hata, now(), :surum)
            """
        ),
        {"id": parti, "dosya": len(_esleme(esleme)["dosyalar"]), "satir": len(hazir) + len(kuyruk), "hata": len(hatalar), "surum": ozet["anahtar_surumu"]},
    )
    for satir in hazir + kuyruk:
        satir["id"] = _new_id()
    kimlik = {satir["belirtec"]: satir["id"] for satir in hazir + kuyruk}
    for satir in hazir + kuyruk:
        session.execute(
            text(
                """
                INSERT INTO nexus_satir (id, parti_id, tur, durum, gorunen, belirtec, saglama, saglamalar, ebeveyn_id, alanlar)
                VALUES (:id, :parti, :tur, :durum, :gorunen, :belirtec, :saglama, CAST(:saglamalar AS jsonb), :ebeveyn, CAST(:alanlar AS jsonb))
                """
            ),
            {
                "id": satir["id"],
                "parti": parti,
                "tur": satir["tur"],
                "durum": satir["durum"],
                "gorunen": satir["gorunen"],
                "belirtec": satir["belirtec"],
                "saglama": satir["saglama"],
                "saglamalar": json.dumps(satir.get("saglamalar") or {}, ensure_ascii=True),
                "ebeveyn": kimlik.get(satir.get("ebeveyn") or ""),
                "alanlar": json.dumps(satir["alanlar"], ensure_ascii=True),
            },
        )
    ozet["yazilan"] = len(hazir) + len(kuyruk)
    ozet["parti"] = parti
    return ozet


def geri_al(session: Session, parti: str) -> dict:
    from mdorm.sentetik_yukle import prod_mu

    if prod_mu():
        raise MdormError("PROD", "PROD ortamında Nexus aktarımı kapalıdır.", 403)
    var = session.execute(text("SELECT 1 FROM nexus_parti WHERE id = :id"), {"id": parti}).scalar()
    if not var:
        raise MdormError("PARTI", "Parti yok.", 404)
    once = session.execute(text("SELECT count(*) FROM party"), {}).scalar()
    sentetik = session.execute(
        text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'"),
    ).scalar()
    session.execute(
        text(
            """
            UPDATE approval_task
               SET status = 'PARTI_SILINDI'
             WHERE subject_type = 'nexus_birlestirme'
               AND subject_id IN (SELECT id FROM nexus_satir WHERE parti_id = :parti)
            """
        ),
        {"parti": parti},
    )
    from datetime import datetime, timezone

    from mdorm.auditlog import append_audit

    append_audit(
        session,
        at=datetime.now(timezone.utc),
        actor="nexus-geri-al",
        position="NEXUS",
        action="NEXUS_PARTI_GERI",
        object_ref=f"nexus-parti:{parti}",
        detail={"durum": "PARTI_SILINDI"},
    )
    session.execute(text("SELECT set_config('mdorm.nexus_geri_al', :parti, true)"), {"parti": parti})
    session.execute(text("DELETE FROM nexus_satir WHERE parti_id = :parti"), {"parti": parti})
    kalan = session.execute(text("SELECT count(*) FROM nexus_satir WHERE parti_id = :parti"), {"parti": parti}).scalar()
    if int(kalan or 0):
        raise MdormError("PARTI", "Parti satırının doğum damgası tutmadı. Silinmedi.", 409)
    session.execute(text("DELETE FROM nexus_parti WHERE id = :id"), {"id": parti})
    sonra = session.execute(text("SELECT count(*) FROM party"), {}).scalar()
    if sonra != once or session.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar() != sentetik:
        raise MdormError("PARTI", "Parti dışı satır değişti.", 409)
    return {"parti": parti, "silinen": True}


def birlestirme_iste(session: Session, principal, sol: str, sag: str, now) -> dict:
    if not principal.has("ANA_VERI_BIRIMI") and not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Birleştirme isteğini ana veri birimi açar.", 403)
    if sol == sag:
        raise MdormError("BIRLESTIRME", "Kayıt kendisiyle birleştirilemez.", 422)
    for kimlik in (sol, sag):
        durum = session.execute(text("SELECT durum FROM nexus_satir WHERE id = :id"), {"id": kimlik}).scalar()
        if durum is None:
            raise MdormError("BIRLESTIRME", "Aday yok.", 404)
        if durum == "aktif":
            raise MdormError("BIRLESTIRME", "Aktif kayıt inmez.", 409)
    from mdorm.anaveri import _new_id

    gorev = _new_id()
    konu = _new_id()
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    session.execute(
        text("SELECT mdorm_nexus_birlestir_iste(:sol, :sag, :belirtec, :konu, :gorev)"),
        {
            "sol": sol,
            "sag": sag,
            "belirtec": belirtec(b"nexus-birlestirme", "istek", sol + sag),
            "konu": konu,
            "gorev": gorev,
        },
    )
    _birlestirme_iz(session, principal, "NEXUS_BIRLESTIRME_ISTE", f"gorev:{gorev}", now)
    return {"gorev": gorev, "konu": konu}


def birlestirme_uygula(session: Session, principal, task: dict, now) -> dict:
    if principal.sub == task["requested_by"]:
        raise MdormError("DORT_GOZ", "Birleştirmeyi açan onaylayamaz.", 403)
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Birleştirmeyi ana veri birimi onaylar.", 403)
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    try:
        session.execute(text("SELECT mdorm_nexus_birlestir_uygula(:gorev)"), {"gorev": task["id"]})
    except Exception as exc:
        metin = str(getattr(exc, "orig", exc))
        if "dort goz" in metin:
            raise MdormError("DORT_GOZ", "Birleştirmeyi açan onaylayamaz.", 403) from exc
        raise MdormError("BIRLESTIRME", "Birleştirme uygulanamadı.", 409) from exc
    _birlestirme_iz(session, principal, "NEXUS_BIRLESTIRME_ONAY", f"gorev:{task['id']}", now)
    return {"durum": "dogrulanmamis_aday", "aktif": False}


def birlestirme_iade(session: Session, principal, task: dict, now) -> dict:
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Birleştirmeyi ana veri birimi iade eder.", 403)
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    try:
        session.execute(text("SELECT mdorm_nexus_birlestir_iade(:gorev)"), {"gorev": task["id"]})
    except Exception as exc:
        metin = str(getattr(exc, "orig", exc))
        if "dort goz" in metin:
            raise MdormError("DORT_GOZ", "Birleştirmeyi açan iade edemez.", 403) from exc
        raise MdormError("BIRLESTIRME", "Birleştirme iade edilemedi.", 409) from exc
    _birlestirme_iz(session, principal, "NEXUS_BIRLESTIRME_IADE", f"gorev:{task['id']}", now)
    return {"durum": "IADE", "aktif": False}


def _birlestirme_iz(session, principal, action: str, ref: str, now) -> None:
    from mdorm.auditlog import append_audit

    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action=action,
        object_ref=ref,
        detail={"tur": "nexus_birlestirme"},
    )
