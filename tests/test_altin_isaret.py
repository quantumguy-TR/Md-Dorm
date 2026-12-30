"""Altın kayıt (veri) işareti: ALTIN-KAYIT-1 önerisi + Ana Veri Birimi onayı (0.1.179, 30.12.2026)."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from mdorm import aktarim, altin_isaret, kyb, risk
from mdorm.errors import MdormError
from mdorm.validators import sentetik_vkn
from tests.test_kyb import Sahte, _ayar, _sirket
from tests.test_sicil import KOMUT, ONAYCI

NOW = datetime(2026, 12, 30, 16, 0, tzinfo=timezone.utc)
UNVAN = "ÖRNEK SİBER GÜVENLİK ANONİM ŞİRKETİ"


def _kart(session, tmp_path, vkn, kod="120.01.001", unvan=UNVAN, adres="Bedir Mah. 1", vd="MERAM"):
    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    y = tmp_path / f"{vkn}.csv"
    y.write_text("kart_kodu;firma_no;sektor;unvan;vergi_no;adres;vergi_dairesi;il\n"
                 f"{kod};{firma};{sek};{unvan};{vkn};{adres};{vd};KONYA\n", encoding="utf-8")
    parti = aktarim.yukle(session, KOMUT, y, f"logo-{vkn}", NOW)["parti"]
    session.commit()
    aktarim.terfi(session, ONAYCI, parti, NOW)
    session.commit()
    return session.execute(text("SELECT party_id FROM party_identifier WHERE id_value = :v"), {"v": vkn}).scalar()


def _hazirla(session, tmp_path):
    v = {k: sentetik_vkn() for k in ("tam", "unvan", "bayrak", "satici", "adressiz", "yok")}
    p = {
        "tam": _kart(session, tmp_path, v["tam"]),
        "unvan": _kart(session, tmp_path, v["unvan"], unvan="ÖRNEK SİBER GÜV. A.Ş."),
        "bayrak": _kart(session, tmp_path, v["bayrak"]),
        "satici": _kart(session, tmp_path, v["satici"], kod="320.01.001"),
        "adressiz": _kart(session, tmp_path, v["adressiz"], adres=""),
        "yok": _kart(session, tmp_path, v["yok"]),
    }
    yanit = {v[k]: [_sirket(v[k])] for k in ("tam", "unvan", "satici", "adressiz")}
    yanit[v["bayrak"]] = [_sirket(v["bayrak"], bayrak=["haciz"], band="orta")]
    kyb.tara(session, KOMUT, NOW, azami=20, ayar=_ayar(), tasima=Sahte(yanit), uyu=lambda s: None)
    risk.hesapla(session, KOMUT, NOW, party_ids=list(p.values()))
    return v, p


def test_oner_siniflar_ve_onay(client, tmp_path):
    with client.app.state.session_factory() as session:
        v, p = _hazirla(session, tmp_path)
        kuru = altin_isaret.oner(session, KOMUT, NOW, kuru=True)
        assert kuru["musteri_tuzel"] == 5 and kuru["tam"] == 1 and kuru["unvan_farki"] == 1 and kuru["yeni_aday"] == 2
        assert session.execute(text("SELECT count(*) FROM party_altin_isaret")).scalar() == 0
        s = altin_isaret.oner(session, KOMUT, NOW)
        assert s["yeni_aday"] == 2 and s["eksik_kontrol"]["adres"] == 1 and s["eksik_kontrol"]["kyb_eslesti"] == 1
        g = {r["party_id"]: r for r in session.execute(text("SELECT party_id, durum, sinif FROM party_altin_isaret")).mappings()}
        assert g[p["tam"]]["sinif"] == "TAM" and g[p["unvan"]]["sinif"] == "UNVAN_FARKI"
        assert p["satici"] not in g and p["bayrak"] not in g and p["adressiz"] not in g and p["yok"] not in g
        # Yeniden çalışınca aynı aday tekrar yazılmaz.
        assert altin_isaret.oner(session, KOMUT, NOW)["yeni_aday"] == 0
        # BT onaylayamaz; gerekçe şart.
        with pytest.raises(MdormError):
            altin_isaret.karar(session, KOMUT, NOW, [p["tam"]], onay=True, neden="tamam")
        with pytest.raises(MdormError):
            altin_isaret.karar(session, ONAYCI, NOW, [p["tam"]], onay=True, neden="")
        r = altin_isaret.karar(session, ONAYCI, NOW, [p["tam"], p["satici"]], onay=True, neden="KYB ile doğrulandı")
        assert r == {"onaylanan": 1, "reddedilen": 0, "aday_degil": 1, "kontrol_gecmedi": 0}
        assert altin_isaret.kart_durumu(session, p["tam"])["durum"] == "ONAYLANDI"
        r = altin_isaret.karar(session, ONAYCI, NOW, [p["unvan"]], onay=False, neden="Unvan farklı şirket")
        assert r["reddedilen"] == 1
        assert altin_isaret.oner(session, KOMUT, NOW)["reddedilmis"] == 1
        # Altın kayıt yaşamı (CLM) değişmez.
        assert session.execute(text("SELECT durum FROM altin_yasam WHERE party_id = :p"), {"p": p["tam"]}).scalar() != "aktif"


def test_veri_bozulunca_duser(client, tmp_path):
    with client.app.state.session_factory() as session:
        v, p = _hazirla(session, tmp_path)
        altin_isaret.oner(session, KOMUT, NOW)
        altin_isaret.karar(session, ONAYCI, NOW, [p["tam"]], onay=True, neden="KYB ile doğrulandı")
        sonra = NOW + timedelta(days=1)
        from mdorm.sicil import kaydet

        yeni = _sirket(v["tam"], bayrak=["konkordato"], band="kritik")
        kaydet(session, p["tam"], kyb.alan_uret(yeni), kaynak=kyb.KAYNAK, kart=kyb.KART, evidence_id=None,
               ham={"kaynak": kyb.KAYNAK, "eslesen_sayisi": 1, "toplam": 1, "sirket": yeni}, kaydeden="test", now=sonra)
        session.commit()
        s = altin_isaret.oner(session, KOMUT, sonra)
        assert s["dustu"] >= 1
        assert altin_isaret.kart_durumu(session, p["tam"])["durum"] == "DUSTU"


def test_ekran_ve_toplu_onay(client, tmp_path):
    from tests.test_kapsam_054 import _login, _user

    with client.app.state.session_factory() as session:
        v, p = _hazirla(session, tmp_path)
        altin_isaret.oner(session, KOMUT, NOW)
    _user(client, "ai.okur", "yazar", "tum", "tum")
    _login(client, "ai.okur")
    assert client.get("/altin-isaret").status_code == 403
    _user(client, "ai.onay", "onaylayici", "tum", "tum")
    oturum = _login(client, "ai.onay")
    r = client.get("/altin-isaret")
    assert r.status_code == 200 and f"/partiler/{p['tam']}" in r.text and f"/partiler/{p['unvan']}" in r.text
    tam = client.get("/altin-isaret?sinif=TAM").text
    assert f"/partiler/{p['unvan']}" not in tam
    k = client.post("/altin-isaret/karar", data={"csrf": oturum["csrf"], "islem": "onayla", "sinif": "TAM", "q": "",
                                                "kapsam": "suzulen", "neden": "KYB ile doğrulandı"}, follow_redirects=False)
    assert k.status_code == 303 and "onaylanan+1" in k.headers["location"]
    kart = client.get(f"/partiler/{p['tam']}").text
    assert "Altın kayıt (doğrulanmış ve eksiksiz)" in kart
    assert "Altın kayıt adayı" in client.get(f"/partiler/{p['unvan']}").text
    bos = client.post("/altin-isaret/karar", data={"csrf": oturum["csrf"], "islem": "onayla", "neden": "x y z"},
                      follow_redirects=False)
    assert bos.status_code == 303 and "hata=" in bos.headers["location"]


def test_unvan_benzerlik_yuzdesi(client, tmp_path):
    from tests.test_kapsam_054 import _login, _user

    with client.app.state.session_factory() as session:
        v, p = _hazirla(session, tmp_path)
        altin_isaret.oner(session, KOMUT, NOW)
        e = altin_isaret.ekran(session, durum="ADAY", sinif="UNVAN_FARKI")
        satir = [r for r in e["satirlar"] if r["party_id"] == p["unvan"]][0]
        assert 0 < satir["benzerlik"] < 100
        kova = next(k for k, (a, u) in altin_isaret.BENZERLIK_ARALIK.items() if a <= satir["benzerlik"] < u)
        assert e["benzerlik_dagilim"][kova] == 1 and sum(e["benzerlik_dagilim"].values()) == 1
        assert altin_isaret.ekran(session, durum="ADAY", sinif="UNVAN_FARKI", benzerlik=kova)["bulunan"] == 1
        baska = next(k for k in altin_isaret.BENZERLIK_ARALIK if k != kova)
        assert altin_isaret.ekran(session, durum="ADAY", sinif="UNVAN_FARKI", benzerlik=baska)["bulunan"] == 0
        tam = [r for r in altin_isaret.ekran(session, sinif="TAM")["satirlar"] if r["party_id"] == p["tam"]][0]
        assert tam["benzerlik"] == 100.0
    _user(client, "ai.benz", "onaylayici", "tum", "tum")
    oturum = _login(client, "ai.benz")
    r = client.get(f"/altin-isaret?durum=ADAY&sinif=UNVAN_FARKI&benzerlik={kova}")
    assert r.status_code == 200 and "Benzerlik" in r.text and f"%{satir['benzerlik']:.0f}" in r.text
    k = client.post("/altin-isaret/karar", data={"csrf": oturum["csrf"], "islem": "onayla", "sinif": "UNVAN_FARKI",
                                                "benzerlik": baska, "kapsam": "suzulen", "neden": "yüksek benzerlik"},
                    follow_redirects=False)
    assert "hata=" in k.headers["location"]  # o kovada kart yok: seçim boş
    with client.app.state.session_factory() as session:
        assert altin_isaret.kart_durumu(session, p["unvan"])["durum"] == "ADAY"
