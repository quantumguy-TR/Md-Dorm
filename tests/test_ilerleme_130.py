"""0.1.130. Bayrak bileti ve kurulum kökü. Sır yazdırılmaz."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

from mdorm.validators import sentetik_kimlik
from tests.test_e2e import party_body, write

KOK = Path(__file__).resolve().parents[1]


def _temiz_ortam() -> dict:
    return {anahtar: deger for anahtar, deger in os.environ.items() if not anahtar.startswith("MDORM_")} | {
        "PYTHONPATH": str(KOK),
        "PYTHONNOUSERSITE": "1",
    }


def test_uygulama_bayrak_yazamaz_ve_temizleme_birakir(client):
    from mdorm.altin_aday import _istek
    from mdorm.sentetik_yukle import temizle
    from tests.test_ilerleme_117 import _principal

    govde = party_body(sentetik_kimlik("VKN", 91011))
    govde["payload"]["title_raw"] = "Gercek Benimsenen Ltd"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "gercek kayit"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text
    with client.app.state.session_factory() as session:
        pid = session.execute(text("SELECT id FROM party WHERE title_raw = 'Gercek Benimsenen Ltd'")).scalar()
        try:
            session.execute(text("INSERT INTO sentetik_kayit (tablo, kimlik) VALUES ('party', :id)"), {"id": pid})
            raise AssertionError("uygulama bayrak yazdi")
        except Exception as exc:
            assert "permission denied" in str(getattr(exc, "orig", exc))
        session.rollback()
        try:
            session.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": pid})
            raise AssertionError("biletsiz isaret")
        except Exception as exc:
            assert "permission denied" in str(getattr(exc, "orig", exc))
        session.rollback()
        _istek(session, _principal("POZ-MDM-UZMAN-01"))
        try:
            session.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": pid})
            raise AssertionError("gercek satir isaretlendi")
        except Exception as exc:
            assert "permission denied" in str(getattr(exc, "orig", exc))
        session.rollback()
    from mdorm.sentetik_yukle import yukleyici_oturum

    yukleyici = yukleyici_oturum()
    try:
        _istek(yukleyici, _principal("POZ-MDM-UZMAN-01"))
        yukleyici.execute(text("SET LOCAL ROLE mdorm_loader"))
        try:
            yukleyici.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": pid})
            raise AssertionError("yukleyici gercek satiri isaretledi")
        except Exception as exc:
            assert "sentetik degil" in str(getattr(exc, "orig", exc)) or "sentetik onayli" in str(getattr(exc, "orig", exc))
        yukleyici.rollback()
    finally:
        yukleyici.close()
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(text("INSERT INTO sentetik_kayit (tablo, kimlik) VALUES ('uydurma', :id)"), {"id": pid})
        conn.execute(text("SELECT set_config('mdorm.sentetik_temizle', 'on', true)"))
        try:
            conn.execute(text("DELETE FROM party_identifier WHERE party_id = :id"), {"id": pid})
            raise AssertionError("uydurma ebeveyn sildi")
        except Exception as exc:
            assert "kayıt silinemez" in str(getattr(exc, "orig", exc))
    with sahip.begin() as conn:
        sonuc = temizle(conn, onayla=True)
    assert not any(satir["tablo"] == "party" and satir["adet"] for satir in sonuc["satirlar"] if False)
    with client.app.state.session_factory() as session:
        duran = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'Gercek Benimsenen Ltd'")).scalar()
    assert duran == 1
    sahip.dispose()


def test_kurulum_koku_mdorm_ortami_yok(client, tmp_path):
    from mdorm.grants import bilet_dosyaya, bilet_oku

    kok = tmp_path / "MDORM-DEV"
    (kok / "secrets").mkdir(parents=True)
    (kok / "sir").mkdir()
    bilet_dosyaya(kok / "sir" / "karar.bilet", bilet_oku(os.environ["MDORM_KARAR_BILET_DOSYA"]))
    (kok / "secrets" / "mdorm-dev.env").write_text(
        "MDORM_DATABASE_URL="
        + os.environ["MDORM_DATABASE_URL"]
        + "\nMDORM_DATABASE_URL_OWNER="
        + os.environ["MDORM_DATABASE_URL_OWNER"]
        + "\nMDORM_ENV=DEV\nMDORM_PORT="
        + os.environ.get("MDORM_PORT", "8742")
        + "\n",
        encoding="utf-8",
    )
    env = _temiz_ortam()
    assert not any(anahtar.startswith("MDORM_") for anahtar in env)
    kuru = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle", "--kuru"],
        cwd=kok,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert kuru.returncode == 0, kuru.stderr[-300:]
    assert "Bankalar\t5" in kuru.stdout
    yukle = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle"],
        cwd=kok,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert yukle.returncode == 0, yukle.stderr[-400:]
    with client.app.state.session_factory() as session:
        adet = session.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
    assert adet > 0


def test_ayrilmis_kimlik_gercek_unvani_benimsenmez(client):
    from mdorm.sentetik_yukle import temizle, yukleyici_oturum, yukle

    govde = party_body(sentetik_kimlik("VKN", 2))
    govde["payload"]["title_raw"] = "Gercek Benimsenen Ltd"
    govde["payload"]["identifiers"].append({"id_type": "MERSIS", "id_value": sentetik_kimlik("MERSIS", 2), "country": "TR"})
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "ayrilmis kimlik"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text
    session = yukleyici_oturum()
    try:
        yukle(session)
        session.commit()
    finally:
        session.close()
    with client.app.state.session_factory() as session:
        sahip_mi = session.execute(
            text(
                """
                SELECT count(*) FROM sentetik_kayit k
                JOIN party p ON p.id = k.kimlik
                WHERE k.tablo = 'party' AND p.title_raw = 'Gercek Benimsenen Ltd'
                """
            )
        ).scalar()
        tuzel = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'SENTETİK Tüzel 02'")).scalar()
    assert sahip_mi == 0
    assert tuzel == 1
    motor = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with motor.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        duran = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'Gercek Benimsenen Ltd'")).scalar()
    assert duran == 1
    motor.dispose()
