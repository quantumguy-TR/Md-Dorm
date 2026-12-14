"""Finans ana verisi: Logo banka, hesap, kasa, çek/senet, teminat listeleri ara tabloya (14 Aralık 2026)."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from mdorm.errors import MdormError
from mdorm.security import Principal

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
KOMUT = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
OKUR = Principal("okur", "POZ-IC-DENETIM-01", "okur", ("IC_DENETIM",), (), ())
# Denetim hanesi doğru sentetik IBAN'lar (gerçek hesap değildir).
IBAN_1 = "TR330006100519786457841326"


def test_iban_denetimi():
    from mdorm.aktarim_finans import iban_gecerli

    assert iban_gecerli(IBAN_1)
    assert not iban_gecerli(IBAN_1[:-1] + "7")
    assert not iban_gecerli("TR33000610051978645784132")


def test_finans_yukle_denetle(client, tmp_path):
    from mdorm import aktarim, aktarim_finans
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user as _kapsamli

    def yaz(ad, metin):
        yol = tmp_path / ad
        yol.write_text(metin, encoding="utf-8")
        return yol

    with client.app.state.session_factory() as session:
        f = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        with pytest.raises(MdormError):
            aktarim_finans.yukle(session, OKUR, yaz("y.csv", "kod;ad\nX;Y\n"), "banka", "logo", NOW, firma_no=f)
        with pytest.raises(MdormError):
            aktarim_finans.yukle(session, KOMUT, yaz("s.csv", "kod;ad\nX;Y\n"), "malzeme", "logo", NOW, firma_no=f)
        b = aktarim_finans.yukle(session, KOMUT, yaz("banka.csv",
            "firma_no;kod;ad;sube;aktif\n"
            f"{f};B01;SENTETİK BANKA A;MERKEZ;1\n"
            f"{f};B02;;MERKEZ;1\n"), "banka", "logo", NOW)
        assert b["durum"] == {"TEMIZ": 1, "SORUNLU": 1} and b["sorun"] == {"AD_BOS": 1}
        h = aktarim_finans.yukle(session, KOMUT, yaz("banka_hesabi.csv",
            "firma_no;kod;ad;banka_kodu;iban;doviz;kategori;ticari;aktif;son_hareket\n"
            f"{f};H1;VADESİZ TL;B01;{IBAN_1};TRY;HESAP;1;1;2026-11-30\n"
            f"{f};H2;VADESİZ USD;B01;{IBAN_1};USD;HESAP;1;1;2026-11-30\n"      # aynı IBAN
            f"{f};H3;ESKİ HESAP;B01;;TRY;HESAP;1;1;2023-01-10\n"               # IBAN boş, hareketsiz
            f"{f};H4;POS;B09;;TRY;POS;0;1;2026-12-01\n"                        # banka yok
            f"{f};H5;BOZUK;B01;TR330006100519786457841327;TRY;HESAP;1;0;\n"    # IBAN geçersiz, pasif
            f"{f};H6;TUR YOK;B01;;TRY;;0;0;\n"), "banka_hesabi", "logo", NOW)
        assert h["sorun"] == {"IBAN_TEKRAR": 2, "IBAN_BOS": 1, "HAREKETSIZ": 1, "BANKA_YOK": 1, "IBAN_GECERSIZ": 1, "KATEGORI_GECERSIZ": 1}
        k = aktarim_finans.yukle(session, KOMUT, yaz("kasa.csv",
            f"firma_no;kod;ad;doviz;aktif;son_hareket\n{f};K1;MERKEZ KASA;TRY;1;2026-12-10\n{f};K2;ŞUBE;TL;1;2026-12-10\n"), "kasa", "logo", NOW)
        assert k["sorun"] == {"DOVIZ_GECERSIZ": 1}
        c = aktarim_finans.yukle(session, KOMUT, yaz("cek_senet.csv",
            "firma_no;portfoy_no;kategori;yon;durum;vade;tutar;doviz;banka_adi;cari_kodu;son_hareket\n"
            f"{f};P1;CEK;ALINAN;PORTFOY;2026-01-05;1000,00;TRY;SENTETİK BANKA;C1;2026-01-05\n"   # vadesi geçmiş portföyde
            f"{f};P2;CEK;ALINAN;TAHSILDE;2027-01-05;500;TRY;;C1;2026-12-01\n"                     # banka adı boş
            f"{f};P3;SENET;ALINAN;KAPALI;2026-10-01;0;TRY;;C2;2026-10-01\n"                       # tutar sıfır
            f"{f};P4;SENET;VERILEN;PORTFOY;2027-02-01;250;TRY;;C3;2026-12-01\n"
            f"{f};P4;SENET;ALINAN;TAHSILDE;2027-02-01;250;TRY;;C3;2026-12-01\n"), "cek_senet", "logo", NOW)  # aynı no, farklı yön: tekrar değil
        assert c["sorun"] == {"VADE_GECMIS_PORTFOY": 1, "BANKA_ADI_BOS": 1, "TUTAR_GECERSIZ": 1}
        t = aktarim_finans.yukle(session, KOMUT, yaz("teminat.csv",
            "firma_no;kod;ad;kategori;yon;banka_kodu;baslangic;bitis;tutar;doviz;acik\n"
            f"{f};T1;KESİN TEMİNAT;MEKTUP;VERILEN;B01;2026-01-01;2027-01-01;100000;TRY;1\n"
            f"{f};T2;GEÇİCİ TEMİNAT;MEKTUP;ALINAN;B01;2025-01-01;2026-01-01;5000;TRY;1\n"   # süresi geçmiş açık
            f"{f};T3;SÜRESİZ;MEKTUP;VERILEN;B01;2026-01-01;;7000;TRY;1\n"                  # bitiş boş
            f"{f};T4;İPOTEK;IPOTEK;ALINAN;;2026-01-01;2030-01-01;900000;TRY;1\n"
            f"{f};T5;BANKASIZ;MEKTUP;ALINAN;;2026-01-01;2030-01-01;900;XEU;1\n"), "teminat", "logo", NOW)
        assert t["durum"] == {"TEMIZ": 2, "SORUNLU": 3}
        assert t["sorun"] == {"SURESI_GECMIS_ACIK": 1, "BITIS_BOS": 1, "BANKA_BOS": 1, "DOVIZ_GECERSIZ": 1}
        session.commit()
        sayi = aktarim_finans.sayilar(session)
        assert sayi["Bankalar"] == {"toplam": 2, "temiz": 1, "asil": 0}
        assert sayi["POSlar"]["toplam"] == 1 and sayi["Çekler"]["toplam"] == 2 and sayi["Senetler"]["toplam"] == 3
        assert sayi["Teminat Mektupları"]["toplam"] == 4 and sayi["İpotek"] == {"toplam": 1, "temiz": 1, "asil": 0}
        assert session.execute(text("SELECT count(*) FROM bank_master WHERE code = 'B01'")).scalar() == 0
        bos = session.execute(text("SELECT id FROM aktarim_kod WHERE veri_seti = 'banka' AND kod = 'B02'")).scalar()
        parti_b = b["parti"]
    _kapsamli(client, "avb.finans", "onaylayici", "tum", "tum")
    avb = _login(client, "avb.finans", "parola-kapsam-1")
    alan = client.get("/anaveri/1")
    assert alan.status_code == 200 and "Kaynaktan aktarılan" in alan.text
    assert "dan yalnız okunarak" in alan.text
    sayfa = client.get(f"/aktarim/kodlar?parti={parti_b}")
    assert sayfa.status_code == 200 and "Banka" in sayfa.text
    duz = client.post("/aktarim/kodlar/duzelt", data={"satir_id": bos, "parti": parti_b, "csrf": avb["csrf"], "kod": "B02", "ad": "SENTETİK BANKA B", "firma_no": f}, follow_redirects=False)
    assert duz.status_code == 303
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT durum FROM aktarim_kod WHERE id = :i"), {"i": bos}).scalar() == "TEMIZ"
