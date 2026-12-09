"""Yerel hesap kapsamı. Boş kapsam kayıt görmez."""

from pathlib import Path

from sqlalchemy import text
from ulid import ULID

from mdorm.validators import sentetik_vkn

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = ROOT / "deploy" / "windows"


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _login(client, username, password="parola-kapsam-1"):
    response = client.post("/v1/giris", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _user(client, name, role, sektor="", firma=""):
    from mdorm.hesap import assign_scope, create_user
    from mdorm.security import Principal

    actor = Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ())
    with client.app.state.session_factory() as session:
        user_id = create_user(session, name, "parola-kapsam-1", role, must_change=False)
        session.commit()
        if sektor:
            assign_scope(session, actor, user_id, sektor, firma, "test")
    return user_id


def _headers(csrf):
    return {"X-CSRF-Token": csrf, "Idempotency-Key": str(ULID())}


def test_kapsamli_yazar_gorur_bos_gormez_ve_dort_goz(client):
    _user(client, "yazar.kapsam", "yazar", "04", "702")
    _user(client, "yazar.bos", "yazar")
    _user(client, "yazar.baska", "yazar", "01", "701")
    _user(client, "onay.kapsam", "onaylayici", "04", "702")
    _user(client, "onay.baska", "onaylayici", "01", "701")
    _user(client, "okur.tum", "is_okuma", "tum", "tum")
    writer = _login(client, "yazar.kapsam")
    denied = client.post(
        "/v1/products/sku",
        json={"product_code": "DIS1", "packaging_code": "PK", "title": "Dış ürün", "valid_from": "2026-01-01", "scope_firma": ["701"], "scope_sektor": ["01"]},
        headers=_headers(writer["csrf"]),
    )
    assert denied.status_code == 403 and denied.json()["kod"] == "KAPSAM"
    created = client.post(
        "/v1/products/sku",
        json={"product_code": "IC1", "packaging_code": "PK", "title": "İç ürün", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=_headers(writer["csrf"]),
    )
    assert created.status_code == 201, created.text
    sku_id = created.json()["sku_id"]
    own = client.post(f"/v1/products/sku/{sku_id}/onayla", headers=_headers(writer["csrf"]))
    assert own.status_code == 403 and own.json()["kod"] == "DORT_GOZ"
    foreign = _login(client, "onay.baska")
    missing = client.post(f"/v1/products/sku/{sku_id}/onayla", headers=_headers(foreign["csrf"]))
    assert missing.status_code == 404
    approver = _login(client, "onay.kapsam")
    approved = client.post(f"/v1/products/sku/{sku_id}/onayla", headers=_headers(approver["csrf"]))
    assert approved.status_code == 200 and approved.json()["status"] == "ONAYLI"
    writer = _login(client, "yazar.kapsam")
    party = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Kapsam Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=_headers(writer["csrf"]),
    )
    assert party.status_code == 201, party.text
    outside = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Başka Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["701"],
                "scope_sektor": ["01"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=_headers(writer["csrf"]),
    )
    assert outside.status_code == 403 and outside.json()["kod"] == "KAPSAM"
    task = client.post(f"/v1/change-requests/{party.json()['id']}/submit", headers=_headers(writer["csrf"])).json()["gorev"]
    foreign = _login(client, "onay.baska")
    closed = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "yanlis kapsam"},
        headers=_headers(foreign["csrf"]),
    )
    assert closed.status_code == 404
    approver = _login(client, "onay.kapsam")
    opened = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "kapsam onay"},
        headers=_headers(approver["csrf"]),
    )
    assert opened.status_code == 200, opened.text
    seen = _login(client, "yazar.kapsam")
    products = client.get("/v1/products").json()["items"]
    parties = client.get("/v1/parties").json()["items"]
    assert any(item["product_code"] == "IC1" for item in products)
    assert any(item["title_raw"] == "Kapsam Sanayi Limited Şirketi" for item in parties)
    _login(client, "yazar.bos")
    assert client.get("/v1/products").json()["items"] == []
    assert client.get("/v1/parties").json()["items"] == []
    _login(client, "yazar.baska")
    assert all(item["product_code"] != "IC1" for item in client.get("/v1/products").json()["items"])
    _login(client, "okur.tum")
    assert any(item["product_code"] == "IC1" for item in client.get("/v1/products").json()["items"])
    assert any(item["title_raw"] == "Kapsam Sanayi Limited Şirketi" for item in client.get("/v1/parties").json()["items"])
    assert seen["roller"] == ["VERI_SORUMLUSU"]


def test_yonetici_kendine_kapsam_veremez_ve_gecici_bir_kez(client):
    _user(client, "bt.kapsam", "bt")
    admin = _login(client, "bt.kapsam")
    own = next(item["id"] for item in client.get("/v1/kullanicilar").json()["items"] if item["username"] == "bt.kapsam")
    blocked = client.post(
        f"/v1/kullanicilar/{own}/kapsam",
        json={"sektor": "tum", "firma": "tum"},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert blocked.status_code == 403
    added = client.post(
        "/v1/kullanicilar",
        json={"username": "yazar.yeni", "rol": "yazar", "kapsam": [{"sektor": "04", "firma": "702"}]},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert added.status_code == 201 and added.json()["sifre_degistir"] is True
    shown_new = client.get(f"/v1/kullanicilar/gecici/{added.json()['bilet']}")
    secret = shown_new.json()["gecici"]
    assert "gecici" not in added.json()
    assert client.get(f"/v1/kullanicilar/gecici/{added.json()['bilet']}").status_code == 404
    assert secret not in client.get("/v1/kullanicilar").text
    target = next(item["id"] for item in client.get("/v1/kullanicilar").json()["items"] if item["username"] == "yazar.yeni")
    first = client.post(f"/v1/kullanicilar/{target}/sifre-sifirla", headers={"X-CSRF-Token": admin["csrf"]})
    shown = client.get(f"/v1/kullanicilar/gecici/{first.json()['bilet']}")
    again = client.get(f"/v1/kullanicilar/gecici/{first.json()['bilet']}")
    assert shown.status_code == 200 and shown.json()["gecici"]
    assert again.status_code == 404
    second = client.post(f"/v1/kullanicilar/{target}/sifre-sifirla", headers={"X-CSRF-Token": admin["csrf"]})
    other = client.get(f"/v1/kullanicilar/gecici/{second.json()['bilet']}")
    assert other.json()["gecici"] != shown.json()["gecici"]
    with client.app.state.session_factory() as session:
        dumped = " ".join(session.execute(text("SELECT username || action FROM login_audit")).scalars().all())
    assert shown.json()["gecici"] not in dumped and secret not in dumped
    page = client.get("/kullanicilar")
    csrf = page.text.split('name="csrf" value="', 1)[1].split('"', 1)[0]
    shown = client.post("/kullanicilar/ekle", data={"csrf": csrf, "username": "okur.yeni", "rol": "is_okuma", "sektor": "04", "firma": "702"})
    assert shown.status_code == 200 and "bir kez" in shown.text
    assert "parola" in shown.text.lower() or "Parola" in shown.text
    again = client.get("/kullanicilar")
    card = shown.text.split('class="card">', 1)[1].split("<", 1)[0].strip()
    assert card and card not in again.text


def test_oauth_kapali_ve_izinli_ag_zorunlu(client):
    client.app.state.settings.network_open = True
    blocked = client.get("/docs/oauth2-redirect")
    assert blocked.status_code == 401
    firewall = (WINDOWS / "GuvenlikDuvari-MDORM.ps1").read_text(encoding="utf-8")
    assert "[Parameter(Mandatory = $true)][string]$IzinliAg" in firewall
    assert 'IzinliAg = "LocalSubnet"' not in firewall
    ilk = (WINDOWS / "Ilk-Yonetici.ps1").read_text(encoding="utf-8")
    assert "Kullanici-Ekle" in ilk
    assert "Write-Output $password" not in ilk
