"""0.1.102: gerçek kişi görünürlüğü, hata yolu ve karar kilidi. Sentetik kimlik."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _govde, _gonder, _say

ROOT = Path(__file__).resolve().parents[1]
ISARET = "SENTETIK-GIZLI-102"


def test_gercek_parti_yalniz_kvkk_acik(client):
    tckn = sentetik_tckn()
    ad = "Sentetik Kisi Yuziki"
    body = _govde(sentetik_vkn(), "soz-kvkk", tur="GERCEK", unvan_aday=ad, vkn_aday=[], tckn_aday=[tckn])
    alindi = _gonder(client, body)
    assert alindi.status_code == 202, alindi.text
    aday = alindi.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-KVKK-01", key="kvkk-oneri"),
    ).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-KVKK-02", key="kvkk-onay"),
    )
    assert onay.status_code == 200, onay.text
    party_id = onay.json()["mdorm_id"]
    acik = client.get(f"/v1/parties/{party_id}", headers=_baslik(client, pozisyon="POZ-KVKK-01", key="oku-kvkk"))
    assert acik.status_code == 200 and tckn in acik.text
    for pozisyon in ("POZ-MDM-UZMAN-01", "POZ-MDM-KONTROL-01", "POZ-DENETIM-01", "POZ-SVC-NEXUS", "POZ-KURAL-YAZAR-01"):
        gizli = client.get(f"/v1/parties/{party_id}", headers=_baslik(client, pozisyon=pozisyon, key=f"oku-{pozisyon}"))
        assert gizli.status_code == 200, gizli.text
        assert tckn not in gizli.text and ad not in gizli.text
    arama = client.get("/v1/parties", params={"q": ad}, headers=_baslik(client, pozisyon="POZ-KURAL-YAZAR-01", key="ara"))
    assert ad not in arama.text and tckn not in arama.text
    kisiler = client.get("/api/v1/taraf/kisiler", headers=_baslik(client, pozisyon="POZ-SVC-CLM-702", key="kisiler"))
    if kisiler.status_code == 200:
        assert tckn not in kisiler.text and ad not in kisiler.text


def test_nul_ve_hata_yolu_kimlik_yazmaz(client, tmp_path: Path):
    assert client.app.state.engine.hide_parameters is True
    tckn = sentetik_tckn()
    govde = _govde(sentetik_vkn(), "soz-nul", unvan_aday=f"Ad{chr(0)}{ISARET}")
    govde["tckn_aday"] = [tckn]
    yanit = _gonder(client, govde)
    assert yanit.status_code == 422 and tckn not in yanit.text and ISARET not in yanit.text
    try:
        with client.app.state.engine.connect() as conn:
            conn.execute(text("SELECT CAST(:kimlik AS integer)"), {"kimlik": tckn})
        gizli = False
    except Exception as exc:
        metin = str(exc)
        gizli = "SQL parameters hidden" in metin and f"(kimlik) {tckn}" not in metin and "{'kimlik':" not in metin
    assert gizli is True
    csv_text = (
        "contract_id,organization_id,tur,unvan_aday,vkn_aday,mersis_aday,tckn_aday,cari_eslesme_var,sektor,firma\n"
        f"soz-cli,org-1,yanlis,{ISARET},{tckn},,,false,04,702\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    done = subprocess.run(
        [sys.executable, "-m", "mdorm.cli", "altin-aday", "ice-aktar", "--stdin", "--dosya-ozet", "a" * 64, "--satir-sayisi", "1"],
        cwd=str(ROOT),
        env=env,
        input=csv_text,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode != 0
    assert tckn not in done.stderr and ISARET not in done.stderr and tckn not in done.stdout
    eksik = subprocess.run(
        [sys.executable, "-m", "mdorm.cli", "altin-aday", "disa-aktar", "--cikti", str(tmp_path / "yok.aes"), "--anahtar-dosyasi", str(tmp_path / "yok.key")],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert eksik.returncode != 0
    assert "yok.key" not in eksik.stderr and "ANAHTAR" in eksik.stderr


def test_uygulama_rolu_karar_yazamaz(client):
    vkn = sentetik_vkn()
    alindi = _gonder(client, _govde(vkn, "soz-kilit"))
    aday = alindi.json()["aday_id"]
    engine = create_engine(os.environ["MDORM_DATABASE_URL"])
    with engine.begin() as conn:
        try:
            conn.execute(
                text(
                    """
                    INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, karar_veren, karar_zamani)
                    VALUES ('uydurma', :id, 'ONERI', 'YENI', 'baskasi', CURRENT_TIMESTAMP)
                    """
                ),
                {"id": aday},
            )
            yazildi = True
        except DBAPIError:
            yazildi = False
    assert yazildi is False
    with engine.begin() as conn:
        try:
            conn.execute(text("UPDATE altin_aday SET eksik_kimlik = false, mdorm_id = 'baskasi' WHERE id = :id"), {"id": aday})
            guncellendi = True
        except DBAPIError:
            guncellendi = False
    assert guncellendi is False
    with engine.begin() as conn:
        try:
            conn.execute(
                text(
                    """
                    INSERT INTO oznitelik_karar_kaydi (id, oznitelik_id, karar, karar_veren, karar_zamani)
                    VALUES ('uydurma-oz', 'yok', 'ONAY', 'baskasi', CURRENT_TIMESTAMP)
                    """
                )
            )
            oz = True
        except DBAPIError:
            oz = False
    assert oz is False


def test_kapsamli_anahtar_catisma_ve_yeniden_gonderim(client):
    vkn = sentetik_vkn()
    ilk = _gonder(client, _govde(vkn, "soz-kapsamli"))
    assert ilk.status_code == 202, ilk.text
    diger = _gonder(client, _govde(vkn, "soz-kapsamli"), sektor="01", firma="701")
    assert diger.status_code == 202 and diger.json()["aday_id"] != ilk.json()["aday_id"]
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, recorded_at, requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'parti-baska-kiraci', 'BP-9000102', 'TUZEL', 'Baska Kiraci', 'BASKA KIRACI', 'TR', NULL,
                  'not', 'AKTIF', 1, 'IC', ARRAY['701'], ARRAY['01'], '', 'KULLANICI',
                  DATE '2026-01-01', CURRENT_TIMESTAMP, 'test', 'POZ', 'test', 'POZ'
                )
                """
            )
        )
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('parti-baska-kiraci', 'VKN', :vkn, 'TR', true)"),
            {"vkn": vkn},
        )
        session.commit()
    aday = ilk.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="cat-oneri"),
    ).status_code == 200
    catisma = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="cat-onay"),
    )
    assert catisma.status_code == 409 and catisma.json()["kod"] == "ACILAMADI"
    assert "parti-baska-kiraci" not in catisma.text and vkn not in catisma.text
    durum = client.get(f"/api/v1/taraf/altin-aday/{aday}", headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="cat-oku"))
    assert durum.json()["durum"] == "ONERI"
    red_aday = diger.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{red_aday}/oneri",
        json={"yontem": "RED"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-02", key="red-oneri"),
    ).status_code == 200
    red = client.post(
        f"/api/v1/taraf/altin-aday/{red_aday}/onay",
        json={"karar": "RED"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="red-onay"),
    )
    assert red.status_code == 200 and red.json()["sonuc"] == "RED"
    yeniden = _gonder(client, _govde(sentetik_vkn(), "soz-kapsamli"), sektor="01", firma="701")
    assert yeniden.status_code == 202 and yeniden.json()["aday_id"] != red_aday


def test_csv_kapsam_kodu_yazmaz(client):
    from mdorm.altin_aday import ice_csv
    from mdorm.errors import MdormError
    from mdorm.party import utcnow

    csv_text = (
        "contract_id,organization_id,tur,unvan_aday,vkn_aday,mersis_aday,tckn_aday,cari_eslesme_var,sektor,firma\n"
        f"soz-yanlis,org-1,tuzel,Sentetik Kalem,{sentetik_vkn()},,,false,ZZ,000\n"
    ).encode()
    with client.app.state.session_factory() as session:
        try:
            ice_csv(session, csv_text, "b" * 64, 1, utcnow())
            session.commit()
            kod = ""
        except MdormError as exc:
            session.rollback()
            kod = exc.kod
    assert kod == "BICIM"
    assert _say(client, "SELECT count(*) FROM altin_aday") == 0
