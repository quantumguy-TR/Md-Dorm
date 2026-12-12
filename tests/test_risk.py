"""İş ortağı riski: kural önerisi + birim kararı (12 Aralık 2026 kararı)."""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from mdorm import risk, sicil
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_sicil import KOMUT, _ortak, _zarf

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
SATINALMA = Principal("satinalma", "POZ-RISK-SATINALMA-01", "satinalma", ("RISK_SATINALMA",), ("tum",), ("tum",))
YAZAR = Principal("yazar", "POZ-MDM-UZMAN-01", "yazar", ("VERI_SORUMLUSU",), ("tum",), ("tum",))


def test_kural_onerisi_ve_degismeyen_sonuc(client, tmp_path):
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)
        # Sicil yok: yalnız eksik bilgi, öneri Değerlendirilmedi.
        b = risk.bulgular(session, pid, NOW)
        assert [x["kod"] for x in b] == ["R8_SICIL_YOK"] and risk.oneri(b) == "DEGERLENDIRILMEDI"
        s1 = risk.hesapla(session, KOMUT, NOW, party_ids=[pid])
        assert s1["yazilan"] == 1 and s1["oneri"]["DEGERLENDIRILMEDI"] == 1
        assert risk.hesapla(session, KOMUT, NOW, party_ids=[pid])["yazilan"] == 0
        # Temiz sicil: öneri Düşük.
        alan = sicil.ayikla(_zarf(vkn, sentetik_tckn()))
        sicil.kaydet(session, pid, alan, kaynak="ELLE", kart="", evidence_id=None, ham={}, kaydeden="test", now=NOW)
        session.commit()
        assert risk.hesapla(session, KOMUT, NOW, party_ids=[pid])["oneri"]["DUSUK"] == 1
        # İflas kaydı: öneri Yüksek.
        alan["iflas_konkordato"] = "Konkordato ilanı"
        sicil.kaydet(session, pid, alan, kaynak="ELLE", kart="", evidence_id=None, ham={}, kaydeden="test", now=NOW)
        session.commit()
        assert risk.hesapla(session, KOMUT, NOW, party_ids=[pid])["oneri"]["YUKSEK"] == 1
        # Kural sonucu geçerli seviye değildir.
        durum = risk.guncel(session, pid, NOW)
        assert durum["seviye"] == "DEGERLENDIRILMEDI" and durum["kural_onerisi"] == "YUKSEK" and durum["kaynak"] == "KARAR_YOK"
        with pytest.raises(MdormError):
            risk.hesapla(session, YAZAR, NOW)
        assert session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'RISK_KURAL'")).scalar() == 4


def test_birim_karari_gerekce_sure_ve_degismezlik(client, tmp_path):
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, sentetik_vkn())
        with pytest.raises(MdormError) as yetki:
            risk.karar_ver(session, YAZAR, NOW, pid, seviye="DUSUK", gerekce="yeterli uzunlukta gerekçe")
        assert yetki.value.kod == "YETKI"
        with pytest.raises(MdormError) as kisa:
            risk.karar_ver(session, SATINALMA, NOW, pid, seviye="DUSUK", gerekce="kısa")
        assert kisa.value.kod == "GEREKCE"
        sonuc = risk.karar_ver(session, SATINALMA, NOW, pid, seviye="ORTA", gerekce="Tedarik geçmişi kısa, teminat istenecek.",
                               gecerlilik_bitis=date(2027, 6, 30))
        assert sonuc["birim"] == "SATINALMA" and sonuc["kural_onerisi"] == "DEGERLENDIRILMEDI"
        durum = risk.guncel(session, pid, NOW)
        assert durum["seviye"] == "ORTA" and durum["kaynak"] == "KARAR" and durum["gecerlilik_bitis"] == "2027-06-30"
        sonra = datetime(2027, 7, 1, tzinfo=timezone.utc)
        assert risk.guncel(session, pid, sonra)["seviye"] == "DEGERLENDIRILMEDI"
        assert risk.guncel(session, pid, sonra)["kaynak"] == "SURESI_DOLDU"
        assert session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'RISK_KARAR'")).scalar() == 1
        with pytest.raises(Exception):
            session.execute(text("UPDATE party_risk SET seviye = 'DUSUK'"))
        session.rollback()


def test_risk_ekrani_ve_rol(client, tmp_path):
    from tests.test_kapsam_054 import _login, _user

    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, sentetik_vkn())
        alan = sicil.ayikla(_zarf(sentetik_vkn(), sentetik_tckn()))
        alan["durum"] = "Tasfiye halinde"
        sicil.kaydet(session, pid, alan, kaynak="ELLE", kart="", evidence_id=None, ham={}, kaydeden="test", now=NOW)
        session.commit()
        risk.hesapla(session, KOMUT, NOW, party_ids=[pid])
    _user(client, "risk.satinalma", "risk_satinalma", "tum", "tum")
    oturum = _login(client, "risk.satinalma")
    liste = client.get("/risk")
    assert liste.status_code == 200 and f"/risk/{pid}" in liste.text
    sayfa = client.get(f"/risk/{pid}")
    assert sayfa.status_code == 200 and "Kural önerisi: Yüksek" in sayfa.text and "Karar ver (SATINALMA)" in sayfa.text
    kayit = client.post(f"/risk/{pid}/karar", data={"csrf": oturum["csrf"], "seviye": "YUKSEK",
                                                     "gerekce": "Sicilde tasfiye görünüyor, çalışılmayacak."}, follow_redirects=False)
    assert kayit.status_code == 303
    sonra = client.get(f"/risk/{pid}")
    assert "Geçerli seviye: Yüksek" in sonra.text and "tasfiye görünüyor" in sonra.text
    assert f"/risk/{pid}" not in client.get("/risk").text
    _user(client, "risk.okur", "yazar", "tum", "tum")
    _login(client, "risk.okur")
    okur = client.get(f"/risk/{pid}")
    assert okur.status_code == 200 and "Karar ver" not in okur.text
    parti = client.get(f"/partiler/{pid}")
    assert parti.status_code == 200 and "Geçerli seviye: <strong>Yüksek</strong>" in parti.text


def test_clm_risk_okuma(client, clean):
    from tests.test_belge import headers
    from tests.test_clm_taraf import _seed

    _seed(clean)
    own = headers(client, "POZ-SVC-CLM-702")
    other = headers(client, "POZ-SVC-CLM-701")
    r = client.get("/api/v1/taraf/risk/sirket-702", headers=own)
    assert r.status_code == 200, r.text
    assert r.json()["seviye"] == "DEGERLENDIRILMEDI" and r.json()["kaynak"] == "KARAR_YOK"
    assert client.get("/api/v1/taraf/risk/sirket-702", headers=other).status_code == 404
    writer = headers(client, "POZ-MDM-UZMAN-01")
    assert client.get("/api/v1/taraf/risk/sirket-702", headers=writer).status_code == 403
