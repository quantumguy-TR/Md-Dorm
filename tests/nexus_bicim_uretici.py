"""Sentetik Nexus biçim paketi. Gerçek kişi, şirket veya kimlik yoktur."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
from pathlib import Path

from mdorm.nexus_bicim import ATAMASIZ, kolon_adlari, dosya_adlari
from mdorm.validators import sentetik_vkn


def _anahtar(tohum: str, harf: str = "K") -> str:
    ozet = hmac.new(b"sentetik-bicim", tohum.encode("utf-8"), hashlib.sha256).hexdigest()
    return harf + ozet[:14]


def _yaz(yol: Path, kolonlar: list[str], satirlar: list[dict]) -> None:
    tampon = io.StringIO()
    yazici = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    yazici.writerow(kolonlar)
    for satir in satirlar:
        yazici.writerow([satir.get(kolon, "") for kolon in kolonlar])
    yol.write_bytes(b"\xef\xbb\xbf" + tampon.getvalue().encode("utf-8"))


def _satir(dosya: str, vkn: str, ortak: str, mal: str, kisi: str, sinifsiz: str) -> dict:
    if dosya == "party_aday.csv":
        return {
            "aday_anahtari": ortak, "party_type": "TUZEL", "title_raw": "SENTETİK Firma 1 A.Ş.",
            "id_value": vkn, "kimlik_gecerli": "1", "roller": "MUSTERI|TEDARIKCI", "firmalar": "901,902",
            "kume_nedeni": "kimlik", "kimlik_guveni": "YUKSEK", "tasima_dalgasi": "CANLI", "status_onerisi": "AKTIF",
            "il": "Sentetikil",
        }
    if dosya == "party_ortak_numaralar.csv":
        return {"id_value": vkn, "farkli_ad_sayisi": "2", "kimlik_gecerli": "1", "firmalar": "901,902"}
    if dosya == "party_company_link.csv":
        return {"aday_anahtari": ortak, "firma_no": "901", "logo_logicalref": "10", "status": "AKTIF", "logo_clcard_code": "120.01.0001"}
    if dosya == "party_inceleme_adaylari.csv":
        return {"neden_kodu": "benzer_unvan", "neden": "Sentetik benzer unvan", "aday_a": ortak, "aday_b": kisi}
    if dosya == "party_kalite_sorunlari.csv":
        return {"sorun_kodu": "KIMLIK_YOK", "sorun": "Sentetik kalite", "firma_no": "901", "logo_logicalref": "10"}
    if dosya == "party_hesap_baglantisi.csv":
        return {"aday_anahtari": ortak, "firma_no": "901", "logo_logicalref": "10", "hesap_kodu": "120.01.0001", "hesap_adi": "Sentetik Hesap", "durum": "AYNA"}
    if dosya == "malzeme_aday.csv":
        return {"aday_anahtari": mal, "kod": "MLZ-2024-000123", "ad": "Sentetik Malzeme", "kayit_sayisi": "1", "firma_sayisi": "1", "hepsi_pasif": "0"}
    if dosya == "malzeme_kayit.csv":
        return {"aday_anahtari": mal, "firma_no": "901", "logo_logicalref": "41", "kod": "120.01.0001", "ad": "Sentetik Malzeme", "status": "AKTIF"}
    if dosya == "malzeme_inceleme_adaylari.csv":
        return {"neden_kodu": "ayni_barkod", "neden": "Sentetik barkod", "deger": "9900000000017", "deger_2": "PROFIL 40X40X2 6000MM"}
    if dosya == "recete_satir.csv":
        return {"firma_no": "901", "logo_logicalref": "7", "recete_logicalref": "3", "malzeme_logicalref": "41", "malzeme_bulundu": "1", "gecerli_revizyon": "1"}
    if dosya == "logo_xref.csv":
        return {"firma_no": "901", "tablo": "LG_ITEMS", "logicalref": "41", "kod": "MLZ-2024-000123", "entity_type": "malzeme", "aday_anahtari": mal}
    if dosya == "envanter.csv":
        return {"firma_no": "901", "tablo": "LG_ITEMS", "satir": "4", "okunan_alan": "malzeme"}
    if dosya.endswith("_aday.csv"):
        return {"aday_anahtari": _anahtar(dosya, "C"), "kod": "KOD-1", "ad": "Sentetik Ad", "kayit_sayisi": "1", "firma_sayisi": "1", "hepsi_pasif": "0"}
    if dosya.endswith("_kayit.csv"):
        return {"aday_anahtari": _anahtar(dosya, "C"), "firma_no": "901", "logo_logicalref": "5", "kod": "KOD-1", "status": "AKTIF"}
    if "inceleme" in dosya:
        return {"neden_kodu": "benzer_ad", "neden": "Sentetik inceleme", "deger": "Sentetik Ad"}
    return {"firma_no": "901", "logo_logicalref": "1"}


def uret(kok: Path, surum: str = "1.1") -> dict:
    """59 dosyanın sütun sırası resmi biçimle aynıdır. D7 dosyaları da yazılır; yüklemede 0 satır."""
    kok.mkdir(parents=True, exist_ok=True)
    vkn = sentetik_vkn()
    ortak = _anahtar("ortak-kume")
    kisi = "T901-12"
    sinifsiz = _anahtar("sinifsiz", "U")
    mal = _anahtar("malzeme", "M")
    for ad in dosya_adlari():
        kolonlar = list(kolon_adlari(ad, "1.0" if surum == "1.0" else "1.1"))
        govde = _satir(ad, vkn, ortak, mal, kisi, sinifsiz)
        if ad == "party_aday.csv":
            satirlar = [
                govde,
                {"aday_anahtari": kisi, "party_type": "GERCEK", "kimlik_guveni": "DUSUK", "kume_nedeni": "tekil", "status_onerisi": "AKTIF"},
                {"aday_anahtari": sinifsiz, "party_type": "BELIRSIZ", "kimlik_guveni": "INCELE", "kume_nedeni": "unvan", "status_onerisi": "PASIF"},
            ]
        elif any(ad.startswith(f"{alan}_") for alan in ATAMASIZ):
            satirlar = [govde]
        else:
            satirlar = [govde]
        _yaz(kok / ad, kolonlar, satirlar)
    paket = {"bicim_surumu": "1.0" if surum == "1.0" else "1.1", "uretici": "Nexus 1.48.0" if surum == "1.0" else "Nexus 1.48.1", "tarama": "sentetik", "dosyalar": {}}
    for yol in sorted(kok.glob("*.csv")):
        govde = yol.read_bytes()
        metin = govde.decode("utf-8-sig")
        paket["dosyalar"][yol.name] = {
            "satir": max(len([sat for sat in metin.splitlines() if sat.strip()]) - 1, 0),
            "bayt": len(govde),
            "sha256": hashlib.sha256(govde).hexdigest(),
        }
    (kok / "paket.json").write_text(json.dumps(paket, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"vkn": vkn, "ortak": ortak, "kisi": kisi, "mal": mal, "paket": paket}
