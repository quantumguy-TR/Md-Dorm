"""0.1.175: ürün teknik bilgisi (Klor-Alkali dört ürünü)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import urun_teknik

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def test_tohum_dosyasi_tutarli():
    satirlar = urun_teknik.tohum()
    anahtarlar = [(s["firma"], s["urun_kodu"], s["anahtar"]) for s in satirlar]
    assert len(anahtarlar) == len(set(anahtarlar))
    urunler = {s["urun_kodu"] for s in satirlar}
    assert urunler == {"K01-2.01.02", "K01-1.01.01", "K01-2.01.03", "K01-2.01.04"}
    for kod in urunler:
        turler = {s["tur"] for s in satirlar if s["urun_kodu"] == kod}
        assert {"URUN", "KIMLIK", "TEHLIKE", "SPEK", "BELGE"} <= turler
    kimlik = {s["urun_kodu"]: s["ayrinti"] for s in satirlar if s["tur"] == "KIMLIK"}
    # Hipoklorit: CAS ve EC yer değiştirmemiş olmalı (24.12.2026 düzeltmesi)
    assert kimlik["K01-2.01.03"]["cas"] == "7681-52-9" and kimlik["K01-2.01.03"]["ec"] == "231-668-3"
    un = {s["urun_kodu"]: s["ayrinti"]["un_numarasi"] for s in satirlar if s["tur"] == "TEHLIKE"}
    assert un == {"K01-2.01.02": "UN1789", "K01-1.01.01": "UN1824", "K01-2.01.03": "UN1791", "K01-2.01.04": "UN1791"}
    from mdorm.domain import un_number_gecerli

    assert all(un_number_gecerli(v) for v in un.values())
    belgeler = {s["anahtar"] for s in satirlar if s["tur"] == "BELGE"}
    assert {"FRM-93", "FRM-94", "FRM-95", "FRM-96", "GBF-4506", "GBF-4508", "GBF-4509", "GBF-4510"} == belgeler


def test_tohumla_bir_kez_ekler_ve_gruplar(migrated, clean):
    with Session(migrated) as session:
        ilk = urun_teknik.tohumla(session, NOW)
        session.commit()
        ikinci = urun_teknik.tohumla(session, NOW)
        session.commit()
        assert ilk["eklenen"] == ilk["katalog"] > 0 and ilk["urun"] == 4
        assert ikinci["eklenen"] == 0
        assert urun_teknik.sayi(session) == 4
        gruplar = {u["urun_kodu"]: u for u in urun_teknik.urunler(session)}
        tip1 = gruplar["K01-2.01.04"]
        assert tip1["ayrinti"]["gecerlilik_baslangic"] == "2027-01-01"
        assert tip1["asil"] is None
        spek = next(b for b in tip1["bolumler"] if b["tur"] == "SPEK")["satirlar"]
        assert spek[0]["ad"] == "Aktif klor" and spek[0]["ayrinti"]["alt"] == 15
        durumlar = session.execute(text("SELECT DISTINCT durum FROM urun_teknik")).scalars().all()
        assert durumlar == ["TASLAK"]
        # product_hazard'a yazılmaz
        assert session.execute(text("SELECT count(*) FROM product_hazard")).scalar() == 0


def test_satirlar_degistirilemez(migrated, clean):
    with Session(migrated) as session:
        urun_teknik.tohumla(session, NOW)
        session.commit()
    with Session(migrated) as session:
        with pytest.raises(Exception):
            session.execute(text("UPDATE urun_teknik SET ad = 'x' WHERE anahtar = 'KIMLIK'"))
            session.commit()
        session.rollback()
        with pytest.raises(Exception):
            session.execute(text("DELETE FROM urun_teknik WHERE anahtar = 'KIMLIK'"))
            session.commit()


def test_yeni_surum_guncel_olur(migrated, clean):
    with Session(migrated) as session:
        urun_teknik.tohumla(session, NOW)
        session.execute(
            text(
                "INSERT INTO urun_teknik (id, firma, urun_kodu, anahtar, surum, tur, ad, ayrinti, kaynak, durum, kaydeden, kayit_zamani) "
                "VALUES ('702:K01-2.01.03:GBF-4510@2', '702', 'K01-2.01.03', 'GBF-4510', 2, 'BELGE', 'yeni', "
                "'{\"revizyon\": \"04\"}'::jsonb, 'test', 'ONAYLI', 'test', :n)"
            ),
            {"n": NOW},
        )
        session.commit()
        gbf = next(s for s in urun_teknik.guncel(session) if s["anahtar"] == "GBF-4510")
        assert gbf["surum"] == 2 and gbf["ayrinti"]["revizyon"] == "04"


def test_urun_teknik_ekrani(client):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user

    with client.app.state.session_factory() as session:
        urun_teknik.tohumla(session, NOW)
        session.commit()
    _user(client, "okur.teknik", "is_okuma")
    _login(client, "okur.teknik", "parola-kapsam-1")
    alan = client.get("/anaveri/12")
    assert alan.status_code == 200 and "/urun-teknik" in alan.text
    sayfa = client.get("/urun-teknik")
    assert sayfa.status_code == 200
    for parca in ("K01-2.01.04", "7681-52-9", "UN1791", "FRM-96", "Aktif klor", "2027-01-01", "kural motorunda"):
        assert parca in sayfa.text
