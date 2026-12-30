"""0.1.182: iş ortağı huni + fraud.com KYB risk özeti (Nexus Ana Veri Kalitesi ekranı için)."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from mdorm import kyb, kyb_ozeti
from mdorm.config import get_settings
from mdorm.main import create_app
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_clm_taraf import _apply_secret_acl
from tests.test_kyb import Sahte, _ayar, _sirket
from tests.test_sicil import KOMUT, ONAYCI

NOW = datetime(2026, 12, 30, 18, 0, tzinfo=timezone.utc)


def _yukle(session, tmp_path):
    from mdorm import aktarim

    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    v1, v2, v3, v4 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    t1, t2 = sentetik_tckn(), sentetik_tckn()
    y = tmp_path / "huni.csv"
    y.write_text(
        "kart_kodu;firma_no;sektor;unvan;vergi_no;tckn\n"
        f"120.01.001;{firma};{sek};İFLASLI MÜŞTERİ A.Ş.;{v1};\n"
        f"320.01.001;{firma};{sek};İFLASLI MÜŞTERİ A.Ş.;{v1};\n"
        f"120.01.002;{firma};{sek};TEMİZ MÜŞTERİ LTD;{v2};\n"
        f"320.01.002;{firma};{sek};BULUNAMAYAN TEDARİKÇİ LTD;{v3};\n"
        f"320.01.003;{firma};{sek};KAYYIMLI TEDARİKÇİ A.Ş.;{v4};\n"
        f"195.01.001;{firma};{sek};ÇALIŞAN BİR;;{t1}\n"
        f"120.05.001;{firma};{sek};ÇALIŞAN BİR;;{t1}\n"
        f"120.05.002;{firma};{sek};GERÇEK MÜŞTERİ;;{t2}\n",
        encoding="utf-8",
    )
    parti = aktarim.yukle(session, KOMUT, y, "logo", NOW)["parti"]
    session.commit()
    aktarim.terfi(session, ONAYCI, parti, NOW)
    session.commit()
    t = Sahte({v1: [_sirket(v1, bayrak=["iflas"], band="orta", mersis="01")],
               v2: [_sirket(v2, mersis="02")],
               v4: [_sirket(v4, bayrak=[], band="yuksek", mersis="04")]})
    kyb.tara(session, KOMUT, NOW, azami=10, ayar=_ayar(), tasima=t, uyu=lambda s: None)
    return firma


def test_huni_venn_ve_riskli_liste(client, tmp_path):
    with client.app.state.session_factory() as session:
        firma = _yukle(session, tmp_path)
        once = session.execute(text("SELECT count(*) FROM audit_log")).scalar()
        o = kyb_ozeti.hesapla(session, NOW)
        assert session.execute(text("SELECT count(*) FROM audit_log")).scalar() == once
    h = o["huni"]
    assert (h["is_ortagi"], h["gercek"], h["tuzel"]) == (6, 2, 4)
    assert (h["calisan"], h["calisan_musteri"], h["gercek_musteri"]) == (1, 1, 2)
    assert (h["musteri"], h["tuzel_musteri"], h["taranan"], h["bulunan"], h["bulunamadi"]) == (4, 2, 4, 3, 1)
    assert (h["riskli"], h["riskli_musteri"], h["riskli_agir_bayrak"]) == (2, 1, 1)
    assert sum(o["venn"]["bolgeler"].values()) == 6
    assert o["venn"]["bolgeler"]["A_B_C"] == 2 and o["venn"]["bolgeler"]["A"] == 2 and o["venn"]["bolgeler"]["B_C"] == 2
    assert o["kart"]["toplam"] == 8 and o["kart"]["musteri"] == 4 and o["kart"]["calisan"] == 1 and o["kart"]["riskli"] == 3
    liste = {r["unvan"]: r for r in o["riskli_liste"]}
    assert set(liste) == {"İFLASLI MÜŞTERİ A.Ş.", "KAYYIMLI TEDARİKÇİ A.Ş."}
    iflas = liste["İFLASLI MÜŞTERİ A.Ş."]
    assert iflas["musteri"] and iflas["bayraklar"] == ["iflas"] and iflas["bant"] == "orta"
    assert iflas["kartlar"] == [{"firma_no": firma, "kart_kodu": "120.01.001"}, {"firma_no": firma, "kart_kodu": "320.01.001"}]
    assert not liste["KAYYIMLI TEDARİKÇİ A.Ş."]["musteri"] and liste["KAYYIMLI TEDARİKÇİ A.Ş."]["bant"] == "yuksek"
    assert o["bayrak"]["iflas"] == 1 and o["riskli_firma_kumesi"] == {firma: 2}


def test_bos_veritabani(client):
    with client.app.state.session_factory() as session:
        o = kyb_ozeti.hesapla(session, NOW)
    assert o["huni"]["is_ortagi"] == 0 and o["riskli_liste"] == [] and o["son_kyb_sorgusu"] is None


def test_okuyucu_belirteci_iki_ucu_okur_baska_yeri_okuyamaz(client, clean, tmp_path: Path):
    kyb_ozeti.onbellek_temizle()
    secret = "sentetik-nexus-kyb-belirtec"
    assert client.get(kyb_ozeti.YOL).status_code == 401
    yol = tmp_path / "nexus.token"
    yol.write_text("token=" + secret + "\n", encoding="ascii")
    _apply_secret_acl(yol, private=True)
    app = create_app(get_settings().model_copy(update={
        "nexus_okuyucu_token_enabled": True, "nexus_okuyucu_token_file": str(yol), "nexus_okuyucu_rate_per_minute": 5}))
    try:
        with TestClient(app) as yerel:
            baslik = {"Authorization": f"Bearer {secret}"}
            ilk = yerel.get(kyb_ozeti.YOL, headers=baslik)
            kalite = yerel.get("/api/v1/kalite-ozeti", headers=baslik)
            disari = [yerel.get(y, headers=baslik) for y in ("/v1/party", "/risk/kyb", "/api/v1/taraf/sirketler")]
            yazma = yerel.post(kyb_ozeti.YOL, headers=baslik, json={})
    finally:
        app.state.engine.dispose()
    assert ilk.status_code == 200 and "huni" in ilk.json() and kalite.status_code == 200
    assert [r.status_code for r in disari] == [403, 403, 403]
    assert yazma.status_code in (403, 405)
