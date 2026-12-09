"""0.1.129. Komut satırı bileti, maske ve kapı 2."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

from mdorm.validators import sentetik_kimlik
from tests.test_e2e import party_body, write
from tests.test_ilerleme_128 import _bearer


KOK = Path(__file__).resolve().parents[1]


def _ortam() -> dict:
    env = os.environ.copy()
    env.pop("MDORM_KARAR_BILET", None)
    env["PYTHONPATH"] = str(KOK)
    return env


def test_komut_satiri_bilet_dosyasi(client):
    env = _ortam()
    assert env.get("MDORM_KARAR_BILET_DOSYA")
    assert "MDORM_KARAR_BILET" not in env
    kuru = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle", "--kuru"],
        cwd=KOK,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert kuru.returncode == 0, kuru.stderr[-400:]
    assert "Bankalar\t5" in kuru.stdout
    with client.app.state.session_factory() as session:
        once = session.execute(text("SELECT count(*) FROM party")).scalar()
    yukle = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle"],
        cwd=KOK,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert yukle.returncode == 0, yukle.stderr[-400:]
    with client.app.state.session_factory() as session:
        sonra = session.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
        yayin = session.execute(text("SELECT count(*) FROM outbox_event WHERE published_at IS NOT NULL")).scalar()
    assert once == 0
    assert sonra > 0
    assert yayin == 0


def test_kredi_ondalik_16383_sonrasi_422(client):
    govde = party_body(sentetik_kimlik("VKN", 91001))
    govde["payload"]["kredi_esik"] = "1e-20000"
    yanit = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM", yanit.text


def test_onceden_gecen_kapi_hukuku_atlamaz(client):
    from tests.test_ilerleme_123 import _katalog, _taraf

    koyuncu, _ = _taraf(client, "Sentetik Kapi Koyuncu", grup_ici=True)
    hedef, _ = _taraf(client, "Sentetik Kapi Hedef")
    _katalog(client)
    acik = client.post(
        "/v1/contracts",
        json={"code": "soz-eski-kapi", "party_a": koyuncu, "party_b": hedef, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "eski-kapi-ac"),
    )
    assert acik.status_code == 201, acik.text
    kart = acik.json()["id"]
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(text("UPDATE contract_card SET gate1 = 'GECTI' WHERE id = :id"), {"id": kart})
    assert client.post(f"/v1/contracts/{kart}/onayla", headers=_bearer(client, "POZ-MDM-KONTROL-01", "eski-kapi-onay")).status_code == 200
    kapi = client.post(f"/v1/contracts/{kart}/gates/KAPI2", headers=_bearer(client, "POZ-MDM-KONTROL-01", "eski-kapi-2"))
    assert kapi.status_code == 409, kapi.text
    with sahip.begin() as conn:
        conn.execute(text("UPDATE contract_card SET gate1 = 'BEKLIYOR' WHERE id = :id"), {"id": kart})
    assert client.post(f"/v1/contracts/{kart}/gates/KAPI1", headers=_bearer(client, "POZ-HUKUK-01", "eski-kapi-1")).status_code == 200
    tamam = client.post(f"/v1/contracts/{kart}/gates/KAPI2", headers=_bearer(client, "POZ-MDM-KONTROL-01", "eski-kapi-tam"))
    assert tamam.status_code == 200 and tamam.json()["status"] == "YURURLUKTE", tamam.text
    sahip.dispose()


def test_kayitsiz_sentetik_ad_silinmez(client):
    from mdorm.sentetik_yukle import temizle, yukleyici_oturum, yukle

    session = yukleyici_oturum()
    try:
        yukle(session)
        session.commit()
    finally:
        session.close()
    govde = party_body(sentetik_kimlik("VKN", 91002))
    govde["payload"]["title_raw"] = "SENTETİK kayitsiz sirket"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "kayitsiz ad"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        duran = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'SENTETİK kayitsiz sirket'")).scalar()
        giden = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'SENTETİK Grup Şirketi 01'")).scalar()
    assert duran == 1
    assert giden == 0
    sahip.dispose()
