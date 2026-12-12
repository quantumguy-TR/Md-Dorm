"""Tüzel kişi sicil kaydı: Apivom kartından ayıklama, değiştirilemez kayıt, bütçe, ekran (12 Aralık 2026)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text

from mdorm import apivom, sicil
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
KOMUT = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
ONAYCI = Principal("onayci", "POZ-ANAVERI-02", "onayci", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))


def _zarf(vkn, kisi_tckn):
    return {
        "cached": False, "charged": True, "chargeMinor": 155, "upstreamStatus": 200,
        "data": {
            "Merkez": [{
                "Unvani": "ÖRNEK NAKLİYE PAZARLAMA VE TİCARET ANONİM ŞİRKETİ", "MersisNo": "0581006125400013", "VergiNo": vkn,
                "SicilNo": "11641", "TicaretSicilMudurlugu": "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ",
                "TicariIsletmeSirketTuru": "ANONİM ŞİRKET", "FirmaNevi": "PAY SAHİBİ SAYISI BİRDEN FAZLA ANONİM ŞİRKET",
                "FirmaNeviAltGrubu": "DİĞER", "MerkezSube": "Merkez", "KurulusTescilTarihi": "19.06.1981",
                "TerkinTescilTarihi": "-", "Durumu": "Aktif", "Adres": "BEDİR MAH. ÇEVREYOLU CAD. NO: 1",
            }],
            "AdresDetay": [{"Ulke": "TÜRKİYE", "Il": "KONYA", "Ilce": "SELÇUKLU"}],
            "Naceler": [{"NACEKodu": "49.41.01", "AnaFaliyetMi": "true"}],
            "AktifTemsilciler": [
                {"TCKimlikNo": kisi_tckn, "AdiSoyadi": "AYŞE ÖRNEK", "Gorevi": "Temsile Yetkili",
                 "TemsilSekli": "Sınırlı Yetkili", "YetkiBaslangicTarihi": "06.07.2026", "YetkiSuresi": "tarihine kadar", "Musterekler": "-"},
            ],
            "Ortaklar": [{"TCKimlikNo": kisi_tckn, "AdiSoyadi": "AYŞE ÖRNEK", "PayTutari": "1000"}],
        },
    }


class SahteTasima:
    def __init__(self, zarflar):
        self.zarflar = zarflar
        self.cagri = []

    def request(self, method, url, headers, body, timeout):
        self.cagri.append((method, url))
        if method == "GET":
            return {"status": 200, "body": {"balanceMinor": "100000"}}
        return {"status": 200, "body": self.zarflar[body["VergiNo"]]}


def _ortak(session, tmp_path, vkn):
    from mdorm import aktarim

    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    y = tmp_path / "o.csv"
    y.write_text(f"kart_kodu;firma_no;sektor;unvan;vergi_no\nK1;{firma};{sek};ÖRNEK NAKLİYE A.Ş.;{vkn}\n", encoding="utf-8")
    parti = aktarim.yukle(session, KOMUT, y, "logo", NOW)["parti"]
    session.commit()
    aktarim.terfi(session, ONAYCI, parti, NOW)
    session.commit()
    return session.execute(text("SELECT party_id FROM party_identifier WHERE id_value = :v"), {"v": vkn}).scalar()


def _ayar(butce="10"):
    return apivom.ApivomSettings(enabled=True, api_key="test-anahtari-uzun-1234", daily_budget_usd=Decimal(butce))


def test_ayikla_alanlar_ve_maske():
    tckn = sentetik_tckn()
    alan = sicil.ayikla(_zarf(sentetik_vkn(), tckn))
    assert alan["sicil_no"] == "11641" and alan["sicil_mudurlugu"].startswith("KONYA")
    assert alan["kurulus_tescil"].isoformat() == "1981-06-19" and alan["terkin_tescil"] is None
    assert alan["firma_nevi_alt"] == "DİĞER" and alan["il"] == "KONYA" and alan["nace_ana"] == "49.41.01"
    yetkili = [k for k in alan["kisiler"] if k["tur"] == "YETKILI"][0]
    assert yetkili["kimlik_maskeli"] != tckn and "*" in yetkili["kimlik_maskeli"]
    assert yetkili["yetki_baslangic"].isoformat() == "2026-07-06"
    assert tckn not in str(sicil.kimlik_temizle(_zarf("1", tckn)))


def test_toplu_sorgu_kayit_butce_ekran(client, tmp_path):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user

    vkn, tckn = sentetik_vkn(), sentetik_tckn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)
        tasima = SahteTasima({vkn: _zarf(vkn, tckn)})
        sonuc = sicil.toplu_sorgu(session, KOMUT, NOW, kart="KART04", azami=5, transport=tasima, settings=_ayar())
        assert sonuc["durum"] == "TAMAM" and sonuc["kaydedilen"] == 1 and sonuc["ucretli"] == 1
        assert sonuc["maliyet_usd"] == "1.55"
        assert session.execute(text("SELECT count(*) FROM party_sicil WHERE party_id = :p"), {"p": pid}).scalar() == 1
        assert session.execute(text("SELECT count(*) FROM party_sicil_kisi")).scalar() == 2
        assert tckn not in str(session.execute(text("SELECT ham::text FROM party_sicil")).scalar())
        assert session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar() == Decimal("1.55")
        # Aynı kayıt yeniden seçilmez; yenile_gun ile seçilir.
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=tasima, settings=_ayar())["sorgulanan"] == 0
        # Değiştirilemez.
        with pytest.raises(Exception):
            session.execute(text("UPDATE party_sicil SET unvan = 'X'"))
        session.rollback()
    _user(client, "sicil.okur", "onaylayici", "tum", "tum")
    _login(client, "sicil.okur", "parola-kapsam-1")
    r = client.get(f"/partiler/{pid}")
    assert r.status_code == 200
    assert "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ" in r.text and "19.06.1981" in r.text and "Temsile Yetkili" in r.text
    assert tckn not in r.text


def test_butce_ve_kapali(client, tmp_path):
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        _ortak(session, tmp_path, vkn)
        tasima = SahteTasima({vkn: _zarf(vkn, sentetik_tckn())})
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=tasima, settings=_ayar("1"))["durum"] == "BUTCE"
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == 0
        kapali = apivom.ApivomSettings(enabled=False)
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=tasima, settings=kapali)["durum"] == "KAPALI"


# --- TOBB Şirket Kartı (KTO yönlendirmesi, 12.12.2026). Alan adları TOBB 01.10.2024 belgesinden. ---
from mdorm import tobb  # noqa: E402

GAZETE = "JVBERi0xLjQK" * 50


def _tobb_yanit(vkn, kisi_tckn):
    maskeli = kisi_tckn[:3] + "******" + kisi_tckn[-2:]
    return {
        "Sonuc": {
            "MersisNo": "0581006125400013", "Unvani": "ÖRNEK NAKLİYE PAZARLAMA VE TİCARET ANONİM ŞİRKETİ",
            "FirmaNeviGrup": "ANONİM ŞİRKET", "FirmaNevi": "PAY SAHİBİ SAYISI BİRDEN FAZLA ANONİM ŞİRKET",
            "TSMNo": "42", "TSM": "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ", "SicilNo": "11641", "VergiDairesi": "MERAM",
            "TescilTarihi": "19.06.1981", "IseBaslamaTarihi": "01.07.1981", "KapanisTarihi": "", "Durumu": "Aktif",
            "Adres": "BEDİR MAH. ÇEVREYOLU CAD. NO: 1", "AmacKonuIcerik": "Nakliye", "SirketinToplamSermayesi": "50000000",
            "InternetSitesi": "www.ornek.com.tr",
            "AdresDetay": [{"IlAdi": "KONYA", "IlceAdi": "SELÇUKLU"}],
            "Naceler": [{"NACEKodu": "49.41.01", "Tanimi": "Karayolu", "AnaFaliyetMi": "true"}],
            "Ortaklar": [{"Adi": "AYŞE", "Soyadi": "ÖRNEK", "Unvani": "", "TCKimlikNoMersisNo": maskeli, "PayAdedi": "1000",
                          "OrtaginToplamSermayedekiYuzdesi": "100"}],
            "AktifTemsilciler": [{"Adi": "AYŞE", "Soyadi": "ÖRNEK", "KimlikNo": maskeli, "Gorevi": "Yönetim Kurulu Başkanı",
                                  "TemsilYetkiSekli": "Münferiden", "BaslangicTarihi": "06.07.2026",
                                  "MusterekListesi": []}],
            "Denetciler": [{"AdSoyadUnvan": "ÖRNEK DENETİM A.Ş.", "MersisNo": "0123456789000017"}],
            "IflasKonkordato": [],
            "Subeler": [{"Unvani": "ÖRNEK ŞUBE", "MersisNo": "0581006125400099"}],
            "SonGazete": GAZETE,
        }
    }


class TobbSahte:
    def __init__(self, yanitlar, status=200):
        self.yanitlar, self.status, self.cagri = yanitlar, status, []

    def request(self, method, url, params, govde, timeout):
        self.cagri.append((method, url, dict(params), govde))
        return {"status": self.status, "body": self.yanitlar.get(params.get("VergiNo"), {"Hata": "Kayıt bulunamadı"})}


def _tobb_ayar(butce=None):
    return tobb.TobbAyar(etkin=True, kodu="abone-kodu", sifre="gizli-sifre-123", aralik_sn=0,
                         gunluk_butce_tl=Decimal(butce) if butce else None)


def test_tobb_gorunum_ve_ayiklama():
    tckn = sentetik_tckn()
    ham = tobb.gazete_ayikla(_tobb_yanit(sentetik_vkn(), tckn))
    assert GAZETE not in str(ham) and ham["Sonuc"]["SonGazete"]["base64_uzunluk"] == len(GAZETE)
    alan = sicil.ayikla(ham, tobb.gorunum(ham))
    assert alan["sicil_mudurlugu"].startswith("KONYA") and alan["isletme_turu"] == "ANONİM ŞİRKET"
    assert alan["kurulus_tescil"].isoformat() == "1981-06-19" and alan["ise_baslama"].isoformat() == "1981-07-01"
    assert alan["terkin_tescil"] is None and alan["sermaye"] == "50000000" and alan["il"] == "KONYA"
    assert alan["nace_ana"] == "49.41.01" and alan["vergi_dairesi"] == "MERAM" and alan["sube_sayisi"] == 1
    turler = sorted(k["tur"] for k in alan["kisiler"])
    assert turler == ["DENETCI", "ORTAK", "YETKILI"]
    ortak = [k for k in alan["kisiler"] if k["tur"] == "ORTAK"][0]
    assert ortak["ad_unvan"] == "AYŞE ÖRNEK" and ortak["pay"] == "1000 %100" and tckn not in ortak["kimlik_maskeli"]
    yetkili = [k for k in alan["kisiler"] if k["tur"] == "YETKILI"][0]
    assert yetkili["temsil_sekli"] == "Münferiden" and yetkili["yetki_baslangic"].isoformat() == "2026-07-06"
    assert alan["bulunamadi"] is False


def test_tobb_sinifla():
    assert tobb.sinifla(401, None) == "ANAHTAR"
    assert tobb.sinifla(200, {"Hata": "Kullanıcı kodu veya şifre hatalı"}) == "ANAHTAR"
    assert tobb.sinifla(200, {"Mesaj": "Bakiyeniz yetersiz"}) == "BAKIYE"
    assert tobb.sinifla(200, {"Hata": "Kayıt bulunamadı"}) == "BULUNAMADI"
    assert tobb.sinifla(200, {}) == "BULUNAMADI"
    assert tobb.sinifla(500, {}) == "HATA"


def test_tobb_kimlik_dosyasi(tmp_path):
    import os

    d = tmp_path / "tobb.txt"
    d.write_text("kodu=abone-kodu\nsifre=gizli-sifre-123\n", encoding="utf-8")
    os.chmod(d, 0o600)
    ayar = tobb.ayar_oku({"MDORM_TOBB_ENABLED": "1", "MDORM_TOBB_KIMLIK_DOSYASI": str(d), "MDORM_TOBB_FIYAT_KART04": "31,5"})
    assert ayar.hazir() and ayar.fiyat["KART04"] == Decimal("31.5")
    assert "gizli-sifre-123" not in str(ayar.acik()) and "gizli-sifre-123" not in repr(ayar)
    assert not tobb.ayar_oku({"MDORM_TOBB_ENABLED": "1"}).hazir()


def test_tobb_toplu_sorgu(client, tmp_path):
    vkn, tckn = sentetik_vkn(), sentetik_tckn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)
        tasima = TobbSahte({vkn: _tobb_yanit(vkn, tckn)})
        sonuc = sicil.toplu_sorgu(session, KOMUT, NOW, kart="KART04", transport=tasima, settings=_tobb_ayar())
        assert sonuc["durum"] == "TAMAM" and sonuc["kaynak"] == "TOBB" and sonuc["kaydedilen"] == 1
        assert sonuc["maliyet_tl"] == "25"
        metot, url, params, govde = tasima.cagri[0]
        assert (metot, url, govde) == ("POST", "https://ttsg.tobb.org.tr/webservis15.php", "form")
        assert params == {"Kodu": "abone-kodu", "Sifre": "gizli-sifre-123", "VergiNo": vkn}
        s = session.execute(text("SELECT kaynak, sicil_mudurlugu, sube_sayisi, ham::text AS ham FROM party_sicil WHERE party_id = :p"),
                            {"p": pid}).mappings().one()
        assert s["kaynak"] == "TOBB_SIRKET_KARTI" and s["sube_sayisi"] == 1
        assert GAZETE not in s["ham"] and "gizli-sifre-123" not in s["ham"]
        assert session.execute(text("SELECT count(*) FROM party_sicil_kisi")).scalar() == 3
        assert session.execute(text("SELECT harcanan FROM sicil_butce_gun WHERE kaynak = 'TOBB'")).scalar() == Decimal("25")
        denetim = session.execute(text("SELECT detail::text FROM audit_log WHERE action = 'SICIL_SORGU'")).scalar()
        assert "gizli-sifre-123" not in denetim and "abone-kodu" not in denetim


def test_tobb_durdurma(client, tmp_path):
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        _ortak(session, tmp_path, vkn)
        red = TobbSahte({}, status=401)
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=red, settings=_tobb_ayar())["durum"] == "ANAHTAR"
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=red, settings=_tobb_ayar("10"))["durum"] == "BUTCE"
        assert sicil.toplu_sorgu(session, KOMUT, NOW, transport=red, settings=tobb.TobbAyar(etkin=True))["durum"] == "ANAHTAR_YOK"
        yok = TobbSahte({})
        sonuc = sicil.toplu_sorgu(session, KOMUT, NOW, transport=yok, settings=_tobb_ayar())
        assert sonuc["bulunamadi"] == 1 and sonuc["maliyet_tl"] == "25"
        assert session.execute(text("SELECT bulunamadi FROM party_sicil")).scalar() is True
        assert red.cagri and red.cagri[0][1].endswith("webservis15.php")
