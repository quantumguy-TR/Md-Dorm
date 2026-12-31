"""0.1.186: TÜZEL kartta yalnız TCKN varsa GERÇEK önerisi; onaya kadar kart değişmez; onayda tür, sürüm, entity_version."""
from datetime import datetime, timezone

from sqlalchemy import text

from mdorm import aktarim, tur_duzeltme
from mdorm.altin_aday import _parti_ac
from mdorm.errors import MdormError
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_sicil import KOMUT, ONAYCI

NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)


def _kart(session, unvan, *, tckn=None, vkn=None, tur="TUZEL"):
    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    row = {"tur": tur, "unvan_aday": unvan, "vkn_aday": [vkn] if vkn else [], "tckn_aday": [tckn] if tckn else [],
           "mersis_aday": [], "scope_firma": [firma], "scope_sektor": [sek], "oneren": "deneme"}
    pid = _parti_ac(session, ONAYCI, row, NOW, kaynak_notu="deneme", neden="deneme")
    session.commit()
    return pid


def test_siniflandir():
    t = sentetik_tckn()
    assert tur_duzeltme.siniflandir("AHMET ÖRNEK", t) == ("A", "")
    assert tur_duzeltme.siniflandir("MEHMET ÖRNEK PETROL TİC.", t) == ("B", "")
    assert tur_duzeltme.siniflandir("ÖRNEK GIDA LTD. ŞTİ.", t) == ("D", "sirket_eki")
    assert tur_duzeltme.siniflandir("AHMET ÖRNEK 2", t) == ("D", "unvanda_rakam")
    assert tur_duzeltme.siniflandir("AHMET ÖRNEK", "12345678901") == ("D", "tckn_gecersiz")


def test_tur_duzelt_oner_ve_onay(client):
    from tests.test_kapsam_054 import _login, _user

    with client.app.state.session_factory() as session:
        a = _kart(session, "AYŞE ÖRNEK", tckn=sentetik_tckn())
        b = _kart(session, "ALİ ÖRNEK NAKLİYAT", tckn=sentetik_tckn())
        d = _kart(session, "ÖRNEK YAPI A.Ş.", tckn=sentetik_tckn())
        sirket = _kart(session, "ÖRNEK KİMYA A.Ş.", vkn=sentetik_vkn())
        kuru = tur_duzeltme.oner(session, KOMUT, NOW, kuru=True)
        assert (kuru["A"], kuru["B"], kuru["D"], kuru["yazilan"]) == (1, 1, 1, 2), kuru
        assert session.execute(text("SELECT count(*) FROM party_tur_duzeltme")).scalar() == 0
        tur_duzeltme.oner(session, KOMUT, NOW)
        assert tur_duzeltme.oner(session, KOMUT, NOW)["zaten_var"] == 2
        assert session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": a}).scalar() == "TUZEL"
        assert tur_duzeltme.kart_durumu(session, d) is None and tur_duzeltme.kart_durumu(session, sirket) is None
        try:
            tur_duzeltme.karar(session, KOMUT, NOW, [a], onay=True, neden="deneme")
            raise AssertionError("yetki hatası bekleniyordu")
        except MdormError as exc:
            assert exc.kod == "YETKI"
        surum = session.execute(text("SELECT version FROM party WHERE id = :p"), {"p": a}).scalar()
    _user(client, "tur.duzelt", "onaylayici", "tum", "tum")
    oturum = _login(client, "tur.duzelt")
    sayfa = client.get("/tur-duzelt")
    assert sayfa.status_code == 200 and "AYŞE ÖRNEK" in sayfa.text and "Şahıs işletmesi" in sayfa.text
    assert "Kart türü düzeltmesi" in client.get(f"/partiler/{b}").text
    r = client.post("/tur-duzelt/karar", data={"csrf": oturum["csrf"], "party_id": b, "islem": "reddet",
                                              "neden": "Şirket, belge bekleniyor"}, follow_redirects=False)
    assert r.status_code == 303 and "reddedilen+1" in r.headers["location"], r.headers["location"]
    r = client.post("/tur-duzelt/karar", data={"csrf": oturum["csrf"], "kapsam": "tumu", "islem": "onayla",
                                              "neden": "Vergi numarası yok, kimlik geçerli"}, follow_redirects=False)
    assert r.status_code == 303 and "onaylanan+1" in r.headers["location"], r.headers["location"]
    with client.app.state.session_factory() as session:
        p = session.execute(text("SELECT party_type, data_class, version FROM party WHERE id = :p"), {"p": a}).mappings().one()
        assert (p["party_type"], p["data_class"], p["version"]) == ("GERCEK", "KISISEL", surum + 1)
        ev = session.execute(text("SELECT diff, reason FROM entity_version WHERE entity_id = :p AND version = :v"),
                             {"p": a, "v": surum + 1}).mappings().one()
        assert ev["diff"]["party_type"] == ["TUZEL", "GERCEK"] and ev["reason"] == "Vergi numarası yok, kimlik geçerli"
        assert session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": b}).scalar() == "TUZEL"
        assert tur_duzeltme.kart_durumu(session, a)["durum"] == "ONAYLANDI"
        assert tur_duzeltme.kart_durumu(session, b)["durum"] == "REDDEDILDI"


def test_aktarim_tuzel_tckn_gercek(client, tmp_path):
    t = sentetik_tckn()
    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
        y = tmp_path / "o.csv"
        y.write_text(f"kart_kodu;firma_no;sektor;unvan;vergi_no;tur\nK1;{firma};{sek};AYŞE ÖRNEK;{t};tuzel\n", encoding="utf-8")
        parti = aktarim.yukle(session, KOMUT, y, "logo", NOW)["parti"]
        session.commit()
        aktarim.terfi(session, ONAYCI, parti, NOW)
        session.commit()
        pid = session.execute(text("SELECT party_id FROM party_identifier WHERE id_value = :v"), {"v": t}).scalar()
        assert session.execute(text("SELECT party_type, data_class FROM party WHERE id = :p"), {"p": pid}).one() == ("GERCEK", "KISISEL")
