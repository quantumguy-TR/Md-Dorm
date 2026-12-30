"""0.1.128 sentetik ana veri. Canlı çağrı yoktur."""

import os

from sqlalchemy import create_engine, text

from mdorm.errors import MdormError
from mdorm.sentetik_yukle import planla, prod_mu, temizle, yukle, yukleyici_oturum
from mdorm.validators import sentetik_kimlik, sentetik_kimlik_mi
from tests.test_e2e import party_body, write
from mdorm.validators import sentetik_tckn, sentetik_vkn


def test_plan_her_oge_ve_kuru_yazmaz(client):
    from mdorm.cli import main

    plan = planla()
    assert len({satir["sira"] for satir in plan}) == 13
    assert all(5 <= satir["adet"] <= 20 for satir in plan)
    assert any(satir["oge"] == "Bankalar" for satir in plan)
    assert any(satir["oge"] == "Duran Varlıklar" for satir in plan)
    once = session_say(client)
    assert main(["sentetik", "yukle", "--kuru"]) == 0
    assert sentetik_kimlik_mi(sentetik_kimlik("VKN", 1), "VKN")
    assert not sentetik_kimlik_mi("1234567890", "VKN")
    assert once == session_say(client)


def session_say(client) -> int:
    with client.app.state.session_factory() as session:
        return session.execute(text("SELECT count(*) FROM party")).scalar()


def test_prod_yukleme_kapali(monkeypatch):
    monkeypatch.setenv("MDORM_ENV", "PROD")
    assert prod_mu() is True
    try:
        yukle(None)
        raise AssertionError("prod yuklendi")
    except MdormError as exc:
        assert exc.kod == "PROD"


def test_yukle_sayfa_ve_temizle(client):
    session = yukleyici_oturum()
    try:
        ilk = yukle(session)
        session.commit()
        ikinci = yukle(session)
        session.commit()
    finally:
        session.close()
    assert ilk["yazilan"] > 0
    assert ikinci["yazilan"] == 0
    with client.app.state.session_factory() as session:
        yayin = session.execute(text("SELECT count(*) FROM outbox_event WHERE published_at IS NOT NULL")).scalar()
        grup = session.execute(text("SELECT grup_ici FROM party WHERE title_raw = 'SENTETİK Grup Şirketi 01'")).scalar()
    assert yayin == 0
    assert grup is True
    bos = client.get("/anaveri", follow_redirects=False)
    assert bos.status_code == 303 and bos.headers["location"] == "/giris"
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    # 0.1.183: deneme kayıtları ana veri ekranında görünmez; gerçek kişi kaydı görünür ve maskelenir.
    liste = client.get("/anaveri/6/0")
    assert liste.status_code == 200 and "SENTETİK" not in liste.text
    with client.app.state.session_factory() as session:
        deneme_kisi = session.execute(text("SELECT id FROM party WHERE title_raw = 'SENTETİK Kişi 01'")).scalar()
    assert client.get(f"/anaveri/6/0/{deneme_kisi}", follow_redirects=False).status_code == 303
    kisi_govde = party_body(sentetik_vkn())
    kisi_govde["payload"].update(
        party_type="GERCEK", title_raw="Ornek Gercek Kisi 128",
        identifiers=[{"id_type": "TCKN", "id_value": sentetik_tckn(), "country": "TR"}],
    )
    kisi_govde["payload"].pop("roles", None)
    acik_kisi = client.post("/v1/change-requests", json=kisi_govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik_kisi.status_code == 201, acik_kisi.text
    gorev = client.post(f"/v1/change-requests/{acik_kisi.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert gorev.status_code == 200, gorev.text
    onay = client.post(
        f"/v1/approvals/{gorev.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "gercek kisi"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert onay.status_code == 200, onay.text
    kisi = onay.json()["entity_id"]
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    arama = client.get("/anaveri/6/0?q=Ornek")
    assert arama.status_code == 200 and "SENTETIK-TCKN-" not in arama.text and "Ornek Gercek Kisi 128" not in arama.text
    assert kisi in arama.text
    bos_ara = client.get("/anaveri/6/0?q=olmayan-kayit")
    assert "görünen kayıt yok" in bos_ara.text
    client.post("/giris", data={"position_code": "POZ-HUKUK-01"})
    hukuk = client.get("/anaveri")
    assert "görmez" in hukuk.text
    for poz, aktor in (("POZ-MDM-UZMAN-01", "u-dev-sorumlu"), ("POZ-MDM-KONTROL-01", "u-dev-kontrol")):
        client.post("/giris", data={"position_code": poz})
        detay = client.get(f"/anaveri/6/0/{kisi}")
        assert detay.status_code == 200, detay.text
        assert "Ornek Gercek Kisi 128" not in detay.text
        with client.app.state.session_factory() as session:
            iz = session.execute(
                text("SELECT count(*) FROM access_audit WHERE object_ref = :r AND actor = :a"),
                {"r": f"party:{kisi}", "a": aktor},
            ).scalar()
        assert iz >= 1
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-02"})
    dar = client.get("/anaveri/6/0?q=Ornek")
    assert kisi not in dar.text
    govde = party_body(sentetik_vkn())
    govde["payload"]["title_raw"] = "Kalici Sentetik Sanayi"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert gonder.status_code == 200, gonder.text
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "kalici kayit"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    conn = sahip.connect()
    trans = conn.begin()
    conn.execute(text("SELECT set_config('mdorm.sentetik_temizle', 'on', true)"))
    try:
        conn.execute(text("DELETE FROM party WHERE title_raw = 'Kalici Sentetik Sanayi'"))
        raise AssertionError("isaretsiz satir silindi")
    except Exception as exc:
        trans.rollback()
        assert "kayıt silinemez" in str(getattr(exc, "orig", exc))
    finally:
        conn.close()
    with sahip.connect() as conn:
        ozet = temizle(conn, onayla=False)
        conn.rollback()
    assert any(satir["adet"] for satir in ozet["satirlar"])
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        kalan = session.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
        duran = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'Kalici Sentetik Sanayi'")).scalar()
    assert kalan == 0
    assert duran == 1
    sahip.dispose()
