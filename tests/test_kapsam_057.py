"""Çapraz kapsam ve arayüz listesi."""

from ulid import ULID

from mdorm.security import Principal


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _login(client, username):
    response = client.post("/v1/giris", json={"username": username, "password": "parola-kapsam-1"})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _user(client, name, role, sektor, firma):
    from mdorm.hesap import assign_scope, create_user

    actor = Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ())
    with client.app.state.session_factory() as session:
        user_id = create_user(session, name, "parola-kapsam-1", role, must_change=False)
        session.commit()
        if sektor and firma:
            assign_scope(session, actor, user_id, sektor, firma, "test")


def _headers(csrf):
    return {"X-CSRF-Token": csrf, "Idempotency-Key": str(ULID())}


def test_alanlar_ve_capraz_lokasyon(client):
    _user(client, "yazar.a", "yazar", "04", "702")
    _user(client, "yazar.bos", "yazar", "", "")
    _user(client, "onay.b", "onaylayici", "01", "701")
    _user(client, "onay.a", "onaylayici", "04", "702")
    writer = _login(client, "yazar.a")
    created = client.post(
        "/v1/locations",
        json={"code": "LOK-A-057", "city": "İstanbul", "district": "Kadıköy"},
        headers=_headers(writer["csrf"]),
    )
    assert created.status_code == 201, created.text
    page = client.get("/alanlar")
    assert "LOK-A-057" not in page.text
    client.post(
        f"/v1/anaveri/lokasyonlar/{created.json()['id']}/onayla",
        headers=_headers(_login(client, "onay.a")["csrf"]),
    )
    own = _login(client, "yazar.a")
    assert any(item["code"] == "LOK-A-057" for item in client.get("/v1/locations").json()["items"])
    assert "LOK-A-057" in client.get("/alanlar").text
    _login(client, "yazar.bos")
    assert client.get("/v1/locations").json()["items"] == []
    assert "LOK-A-057" not in client.get("/alanlar").text
    other = _login(client, "onay.b")
    assert all(item["code"] != "LOK-A-057" for item in client.get("/v1/locations").json()["items"])
    denied = client.post(
        f"/v1/anaveri/lokasyonlar/{created.json()['id']}/onayla",
        headers=_headers(other["csrf"]),
    )
    assert denied.status_code == 404
    assert own["roller"] == ["VERI_SORUMLUSU"]
