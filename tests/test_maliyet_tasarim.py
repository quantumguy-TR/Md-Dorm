"""0.1.172: maliyet tasarımı kataloğu (not 71)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import maliyet_tasarim

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def test_tohum_dosyasi_tutarli():
    satirlar = maliyet_tasarim.tohum()
    kodlar = [s["kod"] for s in satirlar]
    assert len(kodlar) == len(set(kodlar))
    turler = {t for t, _ in maliyet_tasarim.TURLER}
    assert {s["tur"] for s in satirlar} == turler
    assert sum(1 for s in satirlar if s["tur"] == "KURAL") == 12
    assert sum(1 for s in satirlar if s["tur"] == "ANA_VERI") == 8
    assert sum(1 for s in satirlar if s["tur"] == "GEREKSINIM") == 15
    fiyat = {s["kod"]: s for s in satirlar if s["tur"] == "FIYAT"}
    for s in fiyat.values():
        assert s["ust_kod"] == "" or s["ust_kod"] in fiyat
    # Tasarım tutar taşımaz
    for s in satirlar:
        assert "tutar" not in s["ayrinti"] and "amount" not in s["ayrinti"]


def test_tohumla_bir_kez_ekler_ve_agac_kurar(migrated, clean):
    with Session(migrated) as session:
        ilk = maliyet_tasarim.tohumla(session, NOW)
        session.commit()
        ikinci = maliyet_tasarim.tohumla(session, NOW)
        session.commit()
        assert ilk["eklenen"] == ilk["katalog"] > 0
        assert ikinci["eklenen"] == 0
        sayi = maliyet_tasarim.oge_sayilari(session)
        assert sayi["Fiyatlama Ağacı"] == 12
        assert sayi["Canlı Maliyet"] == 6 + 7 + 8 + 12
        agac = next(g for g in maliyet_tasarim.gruplar(session) if g["tur"] == "FIYAT")["satirlar"]
        assert agac[0]["kod"] == "FYT-TSF" and agac[0]["derinlik"] == 0
        std = next(s for s in agac if s["kod"] == "FYT-STD")
        assert std["derinlik"] == 3
        durumlar = session.execute(text("SELECT DISTINCT durum FROM maliyet_tasarim")).scalars().all()
        assert durumlar == ["TASLAK"]


def test_satirlar_degistirilemez(migrated, clean):
    with Session(migrated) as session:
        maliyet_tasarim.tohumla(session, NOW)
        session.commit()
    with Session(migrated) as session:
        with pytest.raises(Exception):
            session.execute(text("UPDATE maliyet_tasarim SET ad = 'x' WHERE kod = 'R-MAL-01'"))
            session.commit()
        session.rollback()
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM maliyet_tasarim WHERE kod = 'R-MAL-01'"))
            session.commit()


def test_yeni_surum_guncel_olur(migrated, clean):
    with Session(migrated) as session:
        maliyet_tasarim.tohumla(session, NOW)
        session.execute(
            text(
                "INSERT INTO maliyet_tasarim (id, kod, surum, tur, ad, kaynak, durum, kaydeden, kayit_zamani) "
                "VALUES ('R-MAL-02@2', 'R-MAL-02', 2, 'KURAL', 'yeni', 'test', 'ONAYLI', 'test', :n)"
            ),
            {"n": NOW},
        )
        session.commit()
        kural = {s["kod"]: s for s in maliyet_tasarim.guncel(session) if s["tur"] == "KURAL"}
        assert kural["R-MAL-02"]["surum"] == 2 and kural["R-MAL-02"]["durum"] == "ONAYLI"
        assert len(kural) == 12


def test_maliyet_ekrani_tasarimi_gosterir(client):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user

    with client.app.state.session_factory() as session:
        maliyet_tasarim.tohumla(session, NOW)
        session.commit()
    _user(client, "okur.maliyet", "is_okuma")
    _login(client, "okur.maliyet", "parola-kapsam-1")
    alan = client.get("/anaveri/2")
    assert alan.status_code == 200
    assert "Tasarım satırı" in alan.text and "/maliyet-tasarim" in alan.text
    sayfa = client.get("/maliyet-tasarim")
    assert sayfa.status_code == 200
    for parca in ("R-MAL-07", "FYT-TSF", "Dönem kilidi", "İş merkezi kataloğu", "kural motorunda"):
        assert parca in sayfa.text
