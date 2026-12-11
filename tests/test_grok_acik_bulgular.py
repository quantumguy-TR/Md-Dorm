"""Grok devir notunda açık kalan maskeleme bulguları (0.1.144 incelemesi B-2 … B-5)."""
import pytest

from mdorm.nexus_maske import _iban_var, _telefon_mi, _uluslar_mi, tasiyan_mi, tel_baglam_ozeti
from mdorm.validators import iban_gecerli


def _sentetik_iban() -> str:
    govde = "0000100000000000000001"
    sayi = int(govde + "292700")  # T=29, R=27, "00"
    iban = f"TR{98 - sayi % 97:02d}{govde}"
    assert iban_gecerli(iban)
    return iban


@pytest.mark.parametrize("sutun", ["tel_no", "TEL_NO", "irtibat_tel", "musteri_tel", "sabit_hat", "sabit.hat", "Sabit Hat", "musteri.tel", "tel2", "telno", "irtibat", "iletisim", "İletişim"])
def test_b2_sabit_hat_sutun_adi_baglam_sayilir(sutun):
    assert _telefon_mi("332 123 45 67", baglam=sutun)
    assert _telefon_mi("3321234567", baglam=sutun)
    assert _telefon_mi("332.123.45.67", baglam=sutun)
    assert _telefon_mi("332-123-45-67", baglam=sutun)


@pytest.mark.parametrize("hucre", ["T: 332 123 45 67", "T:3321234567", "Irtibat 332-123-45-67", "Tel: 332.123.45.67"])
def test_hucre_oneki_baglam_sayilir(hucre):
    assert _telefon_mi(hucre)
    assert tasiyan_mi(hucre)


@pytest.mark.parametrize("hucre", ["Not: 332 123 45 67", "Adet: 3321234567", "332.123.45.67"])
def test_baglamsiz_hucre_ham_kalir(hucre):
    assert not _telefon_mi(hucre)


@pytest.mark.parametrize("sutun", ["otel", "hotel_no", "intel_no", "tutar", "stelaj", "aciklama", "notlar", "ad", "kod"])
def test_b2_harfle_bitisik_tel_baglam_degil(sutun):
    assert not _telefon_mi("332 123 45 67", baglam=sutun)


@pytest.mark.parametrize("numara", ["00 49 15112345678", "00 44 2071234567", "00-49-151-12345678", "00 49 151 1234 5678"])
def test_b3_00_onekli_uzun_grup(numara):
    assert _uluslar_mi(numara)
    assert tasiyan_mi(numara)


def test_b3_kisa_00_dizisi_telefon_degil():
    assert not _uluslar_mi("00 12 345")


@pytest.mark.parametrize("sekil", ["12345,", "123,", "12345|", "0,5 "])
def test_b4_liste_hucresi_dogrusal(sekil):
    import time

    from mdorm.nexus_oku import _v2_yaz

    ayrac = "|" if "|" in sekil else ","
    spec = {"hedef": "alan", "rol": "liste", "alan": "alan", "bicim": "", "ayrac": ayrac, "degerler": []}

    def sure(boy: int) -> float:
        hucre = (sekil * (boy // len(sekil) + 1))[:boy].rstrip(ayrac + " ")
        en_iyi = 9.0
        for _ in range(3):
            bas = time.perf_counter()
            try:
                _v2_yaz(bytes(range(32)), spec, hucre)
            except Exception:
                pass
            en_iyi = min(en_iyi, time.perf_counter() - bas)
        return en_iyi

    kisa, uzun = sure(1022), sure(4090)
    assert uzun < 0.1
    assert uzun < 8 * kisa + 0.02


def test_b4_baglam_ozeti_ayni_karari_verir():
    uzun = "tel_no " + "|".join(["332 123 45 67"] * 200)
    assert tel_baglam_ozeti(uzun) == "tel"
    assert tel_baglam_ozeti("aciklama " + "x" * 4000) == ""
    for parca in ("332 123 45 67", "deneme"):
        assert _telefon_mi(parca, baglam=uzun) == _telefon_mi(parca, baglam=tel_baglam_ozeti(uzun))


@pytest.mark.parametrize("onek", ["", "X", "XY", "12", "ABC9", "REF2026", "odeme"])
def test_b5_bitisik_iban_yakalanir(onek):
    iban = _sentetik_iban()
    assert _iban_var(onek + iban)
    assert tasiyan_mi(onek + iban)
    assert _iban_var(onek + iban.lower())


@pytest.mark.parametrize("kod", ["AB12CD34EF56GH78", "MLZ2026URUN0001KOD", "TR12", "SIP20261211A0001"])
def test_b5_siradan_kod_iban_sayilmaz(kod):
    assert not _iban_var(kod)


def test_b1_gercek_gorunumlu_sid_yok():
    """Sentetik SID'ler kısa sayılıdır. Uzun alt yetkili (gerçek görünümlü) SID depoda ve fikstür arşivinde olmamalı."""
    import re
    import tarfile
    from pathlib import Path

    kok = Path(__file__).resolve().parents[1]
    desen = re.compile(rb"S-1-5-21-\d{6,}")
    bulunan = []
    for ust in ("mdorm", "tests", "deploy", "docs", "lab", "traceability"):
        for yol in (kok / ust).rglob("*"):
            if yol.is_file() and yol.suffix not in {".tar", ".whl", ".zip", ".pyc"} and desen.search(yol.read_bytes()):
                bulunan.append(str(yol.relative_to(kok)))
    arsiv = kok / "tests" / "fixtures" / "mdorm-0.1.100.tar"
    if arsiv.is_file():
        with tarfile.open(arsiv) as tar:
            for uye in tar.getmembers():
                if uye.isfile() and desen.search(tar.extractfile(uye).read()):
                    bulunan.append(f"{arsiv.name}:{uye.name}")
    assert bulunan == []
