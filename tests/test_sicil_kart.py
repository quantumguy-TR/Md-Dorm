"""Şirket Kartı 01-04 alanları ve gerçek kişi akışı (0.1.163, 14.12.2026)."""
import copy
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text

from mdorm import kimlik_dogrulama, risk, sicil
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_sicil import KOMUT, ONAYCI, _ortak, _zarf

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)
KVKK = Principal("kvkk", "POZ-KVKK-01", "kvkk", ("KVKK_SORUMLUSU",), ("tum",), ("tum",))


def _kart04(vkn, tckn):
    z = copy.deepcopy(_zarf(vkn, tckn))
    d = z["data"]
    d["Merkez"][0]["SirketinToplamSermayesi"] = "1.250.000,50 TL"
    d["AdresDetay"][0].update({"Mahalle": "BEDİR", "PostaKodu": "42300", "UAVTKodu": "1234567890"})
    d["Naceler"].append({"NACEKodu": "46.71.01", "AnaFaliyetMi": "false"})
    d["AktifTemsilciler"][0]["TemsilSekli"] = "Tanımsız"
    d["AktifTemsilciler"][0]["YetkiBitisTarihi"] = "06.07.2029"
    d["AktifTemsilciler"][0]["YetkiKapsami"] = "Her türlü işlemde münferiden"
    d["Ortaklar"][0]["OrtaginToplamSermayedekiYuzdesi"] = "40"
    d["IflasKonkordato"] = [{"TalepTuru": "Konkordato", "KararTarihi": "01.11.2026", "GeciciMuhletBitis": "01.02.2027",
                             "Mahkeme": "KONYA 1. ASLİYE TİCARET"}]
    d["Serhler"] = [{"SerhTuru": "Haciz", "Tarih": "02.11.2026"}, {"SerhTuru": "Kayyım ataması"}]
    d["Subeler"] = [{"MersisNo": "0581006125400099", "Unvani": "ÖRNEK NAKLİYE AKSARAY ŞUBESİ", "Il": "AKSARAY",
                     "Durumu": "Aktif", "KurulusTescilTarihi": "01.01.2010"}]
    return z


def test_kart04_ayiklama():
    tckn = sentetik_tckn()
    alan = sicil.ayikla(_kart04(sentetik_vkn(), tckn))
    assert alan["uavt_kodu"] == "1234567890" and alan["posta_kodu"] == "42300"
    assert alan["sermaye_tutar"] == Decimal("1250000.50") and alan["sermaye_para_birimi"] == "TRY"
    assert alan["nace_kodlari"] == ["49.41.01", "46.71.01"] and alan["nace_ana"] == "49.41.01"
    assert alan["kayit_turu"] == "SIRKET" and "pay defteri" in alan["ortaklik_notu"]
    y = [k for k in alan["kisiler"] if k["tur"] == "YETKILI"][0]
    assert y["teyit_gerekir"] and y["yetki_bitis"].isoformat() == "2029-07-06" and "münferiden" in y["yetki_kapsami"]
    o = [k for k in alan["kisiler"] if k["tur"] == "ORTAK"][0]
    assert o["pay_tutar"] == Decimal("1000") and o["pay_yuzde"] == Decimal("40") and o["kisi_turu"] == "GERCEK"
    turler = sorted(r["tur"] for r in alan["serhler"])
    assert turler == ["HACIZ", "KAYYIM", "KONKORDATO"]
    k = [r for r in alan["serhler"] if r["tur"] == "KONKORDATO"][0]
    assert k["muhlet_bitis"].isoformat() == "2027-02-01" and k["mahkeme"].startswith("KONYA")
    assert alan["sube_sayisi"] == 1 and alan["subeler"][0]["il"] == "AKSARAY"
    assert sicil.sayi("1250000.50") == Decimal("1250000.50") and sicil.sayi("1.000.000") == Decimal("1000000")


def test_kart04_kayit_ve_risk(client, tmp_path):
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)
        alan = sicil.ayikla(_kart04(vkn, sentetik_tckn()))
        sid = sicil.kaydet(session, pid, alan, kaynak="ELLE", kart="KART04", evidence_id=None, ham={}, kaydeden="test", now=NOW)
        session.commit()
        g = sicil.guncel(session, pid)
        assert g["id"] == sid and len(g["serhler"]) == 3 and len(g["subeler"]) == 1 and g["nace_kodlari"] == ["49.41.01", "46.71.01"]
        kodlar = {b["kod"] for b in risk.bulgular(session, pid, NOW)}
        assert {"R3_IFLAS_KONKORDATO", "R9_TASFIYE_KAYYIM_TEDBIR", "R10_REHIN_HACIZ"} <= kodlar
        with pytest.raises(Exception):
            session.execute(text("UPDATE party_sicil_serh SET tur = 'DIGER' WHERE sicil_id = :s"), {"s": sid})
        session.rollback()


def _gercek(session, tmp_path, tckn, vkn=None):
    from mdorm import aktarim

    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    y = tmp_path / "g.csv"
    y.write_text(f"kart_kodu;firma_no;sektor;tur;unvan;tckn;vergi_no\nG1;{firma};{sek};GERCEK;ALİ ÖRNEK;{tckn};{vkn or ''}\n",
                 encoding="utf-8")
    parti = aktarim.yukle(session, KOMUT, y, "logo", NOW)["parti"]
    session.commit()
    aktarim.terfi(session, ONAYCI, parti, NOW)
    session.commit()
    return session.execute(text("SELECT party_id FROM party_identifier WHERE id_value = :v"), {"v": tckn}).scalar()


def test_gercek_kisi_bireysel_akis(client, tmp_path):
    tckn = sentetik_tckn()
    with client.app.state.session_factory() as session:
        pid = _gercek(session, tmp_path, tckn)
        assert pid
        assert kimlik_dogrulama.akis(session, pid) == {"tur": "GERCEK", "yol": "BIREYSEL", "dogrulama": "YAPILMADI"}
        assert "R14_KIMLIK_DOGRULANMADI" in {b["kod"] for b in risk.bulgular(session, pid, NOW)}
        with pytest.raises(MdormError) as e:
            kimlik_dogrulama.kaydet(session, KVKK, pid, {"yontem": "KYC_SAGLAYICI", "sonuc": "DOGRULANDI",
                                                          "dayanak": "SOZLESME", "anne_adi": "X"}, NOW)
        assert e.value.kod == "KVKK"
        with pytest.raises(MdormError):
            kimlik_dogrulama.kaydet(session, KVKK, pid, {"yontem": "KPS", "sonuc": "DOGRULANDI", "dayanak": "ACIK_RIZA"}, NOW)
        audit = session.execute(text("SELECT count(*) FROM audit_log")).scalar()
        kimlik_dogrulama.kaydet(session, KVKK, pid, {"yontem": "EDEVLET_ONAY", "sonuc": "VEFAT", "dayanak": "SOZLESME",
                                                      "ad_soyad_eslesti": True, "uavt_kodu": "1234567890"}, NOW)
        session.commit()
        assert session.execute(text("SELECT count(*) FROM audit_log")).scalar() == audit + 1
        assert kimlik_dogrulama.akis(session, pid)["dogrulama"] == "VEFAT"
        assert "R12_VEFAT" in {b["kod"] for b in risk.bulgular(session, pid, NOW)}


def test_gercek_kisi_sahis_isletmesi(client, tmp_path):
    tckn, vkn = sentetik_tckn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        pid = _gercek(session, tmp_path, tckn, vkn)
        assert kimlik_dogrulama.akis(session, pid)["yol"] == "SICIL_SORGUSU_GEREKIR"
        assert pid in {a["id"] for a in sicil.adaylar(session, azami=50)}
        z = _zarf(vkn, tckn)
        z["data"]["Merkez"][0]["TicariIsletmeSirketTuru"] = "TİCARİ İŞLETME (GERÇEK KİŞİ)"
        z["data"]["Merkez"][0]["FirmaNevi"] = "GERÇEK KİŞİ"
        z["data"]["TicariMumessiller"] = [{"TCKimlikNo": sentetik_tckn(), "AdiSoyadi": "VELİ ÖRNEK", "Gorevi": "Ticari Mümessil"}]
        z["data"]["EhliyetSerhleri"] = [{"SerhTuru": "Vesayet kararı", "Tarih": "01.10.2026"}]
        alan = sicil.ayikla(z)
        assert alan["kayit_turu"] == "SAHIS_ISLETMESI" and not alan["ortaklik_notu"]
        assert any(k["tur"] == "MUMESSIL" for k in alan["kisiler"])
        sicil.kaydet(session, pid, alan, kaynak="ELLE", kart="KART04", evidence_id=None, ham={}, kaydeden="test", now=NOW)
        session.commit()
        assert kimlik_dogrulama.akis(session, pid)["yol"] == "SAHIS_ISLETMESI"
        assert "R11_EHLIYET_KISITI" in {b["kod"] for b in risk.bulgular(session, pid, NOW)}
        with pytest.raises(MdormError):
            kimlik_dogrulama.kaydet(session, KOMUT, pid, {"yontem": "KPS", "sonuc": "DOGRULANDI", "dayanak": "SOZLESME"}, NOW)


def test_api_uclari(client, tmp_path):
    from tests.test_milestone import bearer

    tckn = sentetik_tckn()
    with client.app.state.session_factory() as session:
        pid = _gercek(session, tmp_path, tckn)
    h = bearer(client, "POZ-MDM-KONTROL-01")
    r = client.get(f"/v1/parties/{pid}/dogrulama-akisi", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["yol"] == "BIREYSEL"
    yaz = client.post(f"/v1/parties/{pid}/kimlik-dogrulama", headers=bearer(client, "POZ-KVKK-01"),
                      json={"yontem": "KYC_SAGLAYICI", "sonuc": "DOGRULANDI", "dayanak": "SOZLESME", "dogum_yeri": "X"})
    assert yaz.status_code == 422 and yaz.json()["kod"] == "KVKK"
