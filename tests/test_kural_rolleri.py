"""Kural yazarı ve kural onaylayıcı rolleri parolalı hesaplara verilebilir (11 Aralık 2026 bulgusu)."""
from sqlalchemy import text
from ulid import ULID

from tests.test_e2e import rule_body
from tests.test_guvenlik_053 import _login, _user
from tests.test_kapsam_054 import _user as _kapsamli


def _yaz(csrf: str) -> dict:
    return {"X-CSRF-Token": csrf, "Idempotency-Key": str(ULID())}


def test_parolali_kural_yazari_kural_yazar_onaylayici_onaylar(client):
    _kapsamli(client, "kural.yazar", "kural_yazar", "tum", "tum")
    _kapsamli(client, "kural.onay", "kural_onay", "tum", "tum")
    yazar = _login(client, "kural.yazar", "parola-kapsam-1")
    govde = rule_body("R8-PAROLA-001")
    acildi = client.post("/v1/rules", json=govde, headers=_yaz(yazar["csrf"]))
    assert acildi.status_code == 201, acildi.text
    assert client.post("/v1/rules/R8-PAROLA-001/tests", headers=_yaz(yazar["csrf"])).status_code == 200
    assert client.post("/v1/rules/R8-PAROLA-001/simulate", headers=_yaz(yazar["csrf"])).status_code == 200
    gonder = client.post("/v1/rules/R8-PAROLA-001/submit", headers=_yaz(yazar["csrf"]))
    assert gonder.status_code == 200, gonder.text
    kendi = client.post("/v1/rules/R8-PAROLA-001/publish", headers=_yaz(yazar["csrf"]))
    assert kendi.status_code == 403
    onay = _login(client, "kural.onay", "parola-kapsam-1")
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "bağımsız gözden geçirildi"},
        headers=_yaz(onay["csrf"]),
    )
    assert karar.status_code == 200, karar.text
    yayin = client.post("/v1/rules/R8-PAROLA-001/publish", headers=_yaz(onay["csrf"]))
    assert yayin.status_code == 200, yayin.text


def test_is_okuma_hesabi_kural_yazamaz(client):
    _user(client, "okur.kural", "is_okuma")
    okur = _login(client, "okur.kural", "parola-guvenli-1")
    red = client.post("/v1/rules", json=rule_body("R8-PAROLA-002"), headers=_yaz(okur["csrf"]))
    assert red.status_code == 403


def test_rol_degisimi_kural_rollerini_kabul_eder(client):
    from mdorm.hesap import AYRIK, ROLES

    assert ROLES["kural_yazar"][0] == ["KURAL_SAHIBI"]
    assert ROLES["kural_onay"][0] == ["BAGIMSIZ_GOZDEN_GECIREN"]
    assert "kural_onay" in AYRIK and "kural_yazar" not in AYRIK
    _user(client, "bt.kural", "bt")
    _user(client, "hedef.kural", "is_okuma")
    bt = _login(client, "bt.kural", "parola-guvenli-1")
    with client.app.state.session_factory() as session:
        hedef = session.execute(text("SELECT id FROM app_user WHERE username = 'hedef.kural'")).scalar()
    verildi = client.post(f"/v1/kullanicilar/{hedef}/rol", json={"rol": "kural_yazar"}, headers=_yaz(bt["csrf"]))
    assert verildi.status_code == 200, verildi.text
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT roles FROM app_user WHERE id = :i"), {"i": hedef}).scalar() == ["KURAL_SAHIBI"]
