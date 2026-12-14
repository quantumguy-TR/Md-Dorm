"""Tekil kişi kartı ile kurum bağı: öneri, dört göz, maskeli TCKN çapraz doğrulama, yetki bitişi (0.1.169)."""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from mdorm import kisi_kurum, sicil
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_sicil import KOMUT, _ortak
from tests.test_sicil_kart import NOW, _gercek, _kart04

AVB = Principal("avb.bag", "POZ-ANAVERI-01", "avb.bag", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
AVB2 = Principal("avb.bag2", "POZ-ANAVERI-02", "avb.bag2", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))


def _maske(t):
    return t[:3] + "*****" + t[-3:]


def test_maske_uyar():
    t = sentetik_tckn()
    assert kisi_kurum.maske_uyar(_maske(t), t)
    baska = t[:3] + str((int(t[3]) + 1) % 10) + t[4:]
    assert kisi_kurum.maske_uyar(_maske(t), baska)          # desen yalnız açık haneleri sınar
    assert not kisi_kurum.maske_uyar(_maske(t), str((int(t[0]) % 9) + 1) + t[1:])
    assert not kisi_kurum.maske_uyar("***********", t) and not kisi_kurum.maske_uyar("", t)


def _kurum_sicili(session, tmp_path, kisi_tckn, *, bitis):
    vkn = sentetik_vkn()
    kurum = _ortak(session, tmp_path, vkn)
    alan = sicil.ayikla(_kart04(vkn, sentetik_tckn()))
    for k in alan["kisiler"]:
        if k["tur"] in ("YETKILI", "ORTAK"):
            k.update({"ad_unvan": "ALİ ÖRNEK", "kimlik_maskeli": _maske(kisi_tckn), "kisi_turu": "GERCEK"})
            if k["tur"] == "YETKILI":
                k["yetki_bitis"] = bitis
    sicil.kaydet(session, kurum, alan, kaynak="ELLE", kart="KART04", evidence_id=None, ham={}, kaydeden="test", now=NOW)
    session.commit()
    return kurum


def test_oneri_karar_sure(client, tmp_path):
    tckn = sentetik_tckn()
    with client.app.state.session_factory() as session:
        kisi = _gercek(session, tmp_path, tckn)
        kurum = _kurum_sicili(session, tmp_path, tckn, bitis=date(2027, 1, 31))
        s = kisi_kurum.oner(session, AVB, NOW)
        session.commit()
        assert s["oneri"] == 2  # imza yetkilisi + ortak, aynı kişi kartına
        assert kisi_kurum.oner(session, AVB, NOW)["oneri"] == 0
        baglar = kisi_kurum.baglar(session, kisi, NOW.date())
        assert {b["rol"] for b in baglar} == {"IMZA_YETKILISI", "ORTAK"} and all(b["durum"] == "ONERI" for b in baglar)
        yetkili = [b for b in baglar if b["rol"] == "IMZA_YETKILISI"][0]
        with pytest.raises(MdormError) as e:
            kisi_kurum.karar(session, AVB, yetkili["id"], "AKTIF", NOW)
        assert e.value.kod == "DORT_GOZ"
        kisi_kurum.karar(session, AVB2, yetkili["id"], "AKTIF", NOW)
        kisi_kurum.bireysel_musteri(session, AVB2, kisi, NOW)
        session.commit()
        sonra = NOW + timedelta(days=60)
        etkin = {b["rol"]: b["etkin"] for b in kisi_kurum.baglar(session, kisi, sonra.date())}
        assert etkin["IMZA_YETKILISI"] == "PASIF"
        d = kisi_kurum.yetki_denetle(session, KOMUT, sonra)
        session.commit()
        assert d["sure_doldu"] == 1
        assert session.execute(text("SELECT 1 FROM party_role WHERE party_id = :p AND role_type = 'BIREYSEL_MUSTERI'"), {"p": kisi}).first()
        assert {b["kurum_party_id"] for b in kisi_kurum.baglar(session, kisi, sonra.date())} == {kurum}
        with pytest.raises(Exception):
            session.execute(text("UPDATE kisi_kurum_bag_olay SET durum = 'AKTIF'"))
        session.rollback()


def test_capraz_dogrulama(client, tmp_path):
    tckn = sentetik_tckn()
    with client.app.state.session_factory() as session:
        kisi = _gercek(session, tmp_path, tckn)
        _kurum_sicili(session, tmp_path, tckn, bitis=date(2029, 7, 6))
        sk = session.execute(text("SELECT id FROM party_sicil_kisi WHERE tur = 'YETKILI' AND ad_unvan = 'ALİ ÖRNEK'")).scalar()
        kotu = kisi_kurum.capraz_dogrula(session, AVB, sk, tckn, "VELİ ÖRNEK", NOW)
        assert kotu["sonuc"] == "ESLESMEDI" and kotu["desen_eslesti"] and not kotu["ad_eslesti"] and kotu["bag_id"] is None
        iyi = kisi_kurum.capraz_dogrula(session, AVB, sk, tckn, "Ali Örnek", NOW)
        session.commit()
        assert iyi["sonuc"] == "DOGRULANDI" and iyi["bag_id"]
        assert [b["durum"] for b in kisi_kurum.baglar(session, kisi, NOW.date())] == ["AKTIF"]
        assert session.execute(text("SELECT count(*) FROM party_kimlik_dogrulama WHERE party_id = :p AND yontem = 'SICIL_CAPRAZ'"), {"p": kisi}).scalar() == 2
        detay = session.execute(text("SELECT detail::text FROM audit_log WHERE action = 'KISI_CAPRAZ_DOGRULAMA'")).scalars().all()
        assert detay and all(tckn not in d for d in detay)
        with pytest.raises(MdormError):
            kisi_kurum.capraz_dogrula(session, KOMUT, sk, tckn, "ALİ ÖRNEK", NOW)


def test_ekranlar(client, tmp_path):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user as _kapsamli

    tckn = sentetik_tckn()
    with client.app.state.session_factory() as session:
        kisi = _gercek(session, tmp_path, tckn)
        kurum = _kurum_sicili(session, tmp_path, tckn, bitis=date(2029, 7, 6))
        kisi_kurum.oner(session, KOMUT, NOW)
        session.commit()
    _kapsamli(client, "avb.kisi", "onaylayici", "tum", "tum")
    avb = _login(client, "avb.kisi", "parola-kapsam-1")
    r = client.get("/kisi-bag")
    assert r.status_code == 200, r.text
    assert "Onay bekleyen öneriler" in r.text and "İmza yetkilisi" in r.text
    bag = r.text.split('name="bag_id" value="')[1].split('"')[0]
    k = client.post("/kisi-bag/karar", data={"bag_id": bag, "karar": "AKTIF", "csrf": avb["csrf"]}, follow_redirects=False)
    assert k.status_code == 303
    p = client.get(f"/partiler/{kurum}")
    assert p.status_code == 200 and "Bağlı kişiler" in p.text
    p = client.get(f"/partiler/{kisi}")
    assert p.status_code == 200 and "Kurumlardaki rolleri" in p.text
