"""Ölçülmeyen kalite boyutu puana katılmaz ve sıfır sayılmaz (MDM-F-012, 09.12.2026 kararı)."""

import pytest

from mdorm.engines import quality_score
from mdorm.errors import MdormError
from mdorm.nexus_bicim import esleme

AGIRLIK = {"tamlik": 1, "teklik": 1, "dogruluk": 2, "tutarlilik": 1, "guncellik": 1, "gecerlilik": 1}
ESIK = {"yesil": 90, "sari": 70}
TAM = {"tamlik": 100, "teklik": 100, "dogruluk": 40, "tutarlilik": 100, "guncellik": 100, "gecerlilik": 100}


def test_tam_olcum_alti_boyut():
    sonuc = quality_score(TAM, AGIRLIK, ESIK)
    assert sonuc["skor"] == 82.86
    assert sonuc["bant"] == "SARI"
    assert sonuc["tam_olcum"] is True and sonuc["olculen_boyut"] == 6 and sonuc["olculmeyen"] == []


@pytest.mark.parametrize("isaret", [None, "olculmedi", " OLCULMEDI "])
def test_olculmeyen_boyut_sifir_sayilmaz(isaret):
    sonuc = quality_score(TAM | {"dogruluk": isaret}, AGIRLIK, ESIK)
    assert sonuc["skor"] == 100.0
    assert sonuc["tam_olcum"] is False
    assert sonuc["olculen_boyut"] == 5 and sonuc["toplam_boyut"] == 6
    assert sonuc["olculmeyen"] == ["dogruluk"]


def test_boyut_anahtari_yine_zorunlu():
    eksik = {ad: deger for ad, deger in TAM.items() if ad != "dogruluk"}
    with pytest.raises(MdormError) as hata:
        quality_score(eksik, AGIRLIK, ESIK)
    assert hata.value.kod == "BOYUT"


def test_hic_olcum_yoksa_puan_yok():
    with pytest.raises(MdormError) as hata:
        quality_score({ad: None for ad in TAM}, AGIRLIK, ESIK)
    assert hata.value.kod == "BOYUT"


def test_sayi_olmayan_deger_reddedilir():
    with pytest.raises(MdormError) as hata:
        quality_score(TAM | {"teklik": "yuksek"}, AGIRLIK, ESIK)
    assert hata.value.kod == "BOYUT"


def test_rol_diger_bicimde_izinli():
    degerler = set()
    for dosya in esleme()["dosyalar"].values():
        rol = dosya["kolonlar"].get("rol")
        if rol and rol.get("rol") == "enum":
            degerler |= set(rol["degerler"])
    assert {"musteri", "satici", "ikisi", "diger"} <= degerler
