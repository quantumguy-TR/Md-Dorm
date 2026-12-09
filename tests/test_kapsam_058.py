"""Yazma yolları tam çift ister. Çapraz çift 403 veya 404 döner."""

import inspect

from sqlalchemy import text
from ulid import ULID

from mdorm.scope import require_write_pair, write_pair_ok
from mdorm.security import Principal
from mdorm.validators import sentetik_vkn
from mdorm.yerinde import bos_kapsam_uygun
from tests.test_milestone import bearer


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _login(client, username):
    response = client.post("/v1/giris", json={"username": username, "password": "parola-kapsam-1"})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _headers(csrf):
    return {"X-CSRF-Token": csrf, "Idempotency-Key": str(ULID())}


def _names(func, depth=0, seen=None):
    seen = seen or set()
    if not inspect.isfunction(func) or id(func) in seen or depth > 6:
        return set()
    seen.add(id(func))
    found = set(func.__code__.co_names)
    for name in list(found):
        target = func.__globals__.get(name)
        if inspect.isfunction(target):
            found |= _names(target, depth + 1, seen)
    return found


def _routes(app):
    def walk(route):
        if type(route).__name__ == "_IncludedRouter":
            for child in route.original_router.routes:
                yield from walk(child)
            return
        methods = getattr(route, "methods", None) or set()
        endpoint = getattr(route, "endpoint", None)
        path = getattr(route, "path", None)
        if path and endpoint and "POST" in methods:
            yield path, inspect.unwrap(endpoint)

    for route in app.routes:
        yield from walk(route)


def test_yazma_yollari_cift_yardimcisini_cagirir(client):
    wanted = {
        "/v1/products/sku",
        "/v1/locations",
        "/v1/org-units",
        "/v1/customer-packs",
        "/v1/change-requests",
        "/v1/anaveri/lokasyonlar",
    }
    found = {path: endpoint for path, endpoint in _routes(client.app) if path in wanted}
    assert found.keys() == wanted
    missing = [path for path, endpoint in found.items() if "require_write_pair" not in _names(endpoint)]
    assert not missing, missing
    owner = Principal("y", "POZ", "yazar", ("VERI_SORUMLUSU",), ("04", "01"), ("701", "702"), kapsam=(("04", "701"), ("01", "702")))
    assert write_pair_ok(owner, ["04"], ["701"]) is True
    assert write_pair_ok(owner, ["04"], ["702"]) is False
    assert write_pair_ok(owner, ["04", "01"], ["702", "701"]) is False


def test_capraz_cift_yazilamaz(client):
    from mdorm.hesap import assign_scope, create_user

    actor = Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ())
    with client.app.state.session_factory() as session:
        user_id = create_user(session, "yazar.capraz", "parola-kapsam-1", "yazar", must_change=False)
        session.commit()
        assign_scope(session, actor, user_id, "04", "701", "test")
        assign_scope(session, actor, user_id, "01", "702", "test")
    writer = _login(client, "yazar.capraz")
    cross = {"scope_sektor": ["04"], "scope_firma": ["702"]}
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "CAP058", "packaging_code": "PK", "title": "Çapraz", "valid_from": "2026-01-01", **cross},
        headers=_headers(writer["csrf"]),
    )
    assert sku.status_code == 403, sku.text
    own = client.post(
        "/v1/products/sku",
        json={"product_code": "IC058", "packaging_code": "PK", "title": "Kendi", "valid_from": "2026-01-01", "scope_sektor": ["04"], "scope_firma": ["701"]},
        headers=_headers(writer["csrf"]),
    )
    assert own.status_code == 201, own.text
    place = client.post(
        "/v1/locations",
        json={"code": "LOK-CAP-058", "city": "Sentetik", "district": "Sentetik", **cross},
        headers=_headers(writer["csrf"]),
    )
    assert place.status_code == 403, place.text
    unit = client.post(
        "/v1/org-units",
        json={"title": "Çapraz birim", "valid_from": "2026-01-01", **cross},
        headers=_headers(writer["csrf"]),
    )
    assert unit.status_code == 403, unit.text
    master = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-ANV-058", "location_kind": "DIGER", "city": "Sentetik", "district": "Sentetik", **cross},
        headers=_headers(writer["csrf"]),
    )
    assert master.status_code == 403, master.text
    party = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Çapraz Sanayi Limited Sirketi",
                "country": "TR",
                "data_class": "IC",
                **cross,
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=_headers(writer["csrf"]),
    )
    assert party.status_code == 403, party.text
    client.cookies.clear()
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Dogru Sanayi Limited Sirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_sektor": ["04"],
                "scope_firma": ["702"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01")).json()["gorev"]
    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "capraz taraf"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200, approved.text
    sku_ok = client.post(
        "/v1/products/sku",
        json={"product_code": "AMB058", "packaging_code": "PK2", "title": "Ambalaj ürün", "valid_from": "2026-01-01", "scope_sektor": ["04"], "scope_firma": ["702"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert sku_ok.status_code == 201, sku_ok.text
    client.post(f"/v1/products/sku/{sku_ok.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    writer = _login(client, "yazar.capraz")
    pack = client.post(
        "/v1/customer-packs",
        json={"party_id": approved.json()["entity_id"], "sku_id": sku_ok.json()["sku_id"], "label": "Çapraz ambalaj"},
        headers=_headers(writer["csrf"]),
    )
    assert pack.status_code in {403, 404}, pack.text


def test_bos_kapsam_envanteri_ve_dort_goz_atama(client):
    place_id = str(ULID())
    unit_id = str(ULID())
    with client.app.state.session_factory() as session:
        session.execute(
            text("INSERT INTO location (id, code, city, district, status) VALUES (:id, 'LOK-BOS-058', 'Sentetik', 'Sentetik', 'ONAYLI')"),
            {"id": place_id},
        )
        session.execute(
            text(
                """
                INSERT INTO org_unit (id, code, title, status, version, valid_from, recorded_at)
                VALUES (:id, 'ORG-BOS-058', 'Bos birim', 'ONAYLI', 1, '2026-01-01', now())
                """
            ),
            {"id": unit_id},
        )
        session.commit()
        from mdorm.boskapsam import envanter_oku

        inventory = envanter_oku(session)
    assert inventory["lokasyon_sayisi"] == len(inventory["lokasyon_kodlari"])
    assert "LOK-BOS-058" in inventory["lokasyon_kodlari"]
    assert "ORG-BOS-058" in inventory["org_kodlari"]
    assert "unvan" not in inventory and "ad" not in inventory
    bad = bos_kapsam_uygun({"lokasyon_sayisi": 1, "lokasyon_kodlari": ["12345678901"], "org_sayisi": 0, "org_kodlari": []})
    assert bad["uygun"] is False
    denied = client.post(
        f"/v1/bos-kapsam/lokasyon/{place_id}",
        json={"sektor": "04", "firma": "702"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert denied.status_code == 404
    opened = client.post(
        f"/v1/bos-kapsam/lokasyon/{place_id}",
        json={"sektor": "04", "firma": "702"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert opened.status_code == 202, opened.text
    assert opened.json()["kod"] == "LOK-BOS-058"
    own = client.post(
        f"/v1/approvals/{opened.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "acan onaylayamaz"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert own.status_code == 403 and own.json()["kod"] == "DORT_GOZ"
    approved = client.post(
        f"/v1/approvals/{opened.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "bos lokasyon cifti"},
        headers=bearer(client, "POZ-BT-01"),
    )
    assert approved.status_code == 200, approved.text
    hidden = client.get("/v1/locations", headers=bearer(client, "POZ-MDM-UZMAN-02"))
    assert all(item["code"] != "LOK-BOS-058" for item in hidden.json()["items"])
    shown = client.get("/v1/locations", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert any(item["code"] == "LOK-BOS-058" for item in shown.json()["items"])
    org = client.post(
        f"/v1/bos-kapsam/org/{unit_id}",
        json={"sektor": "01", "firma": "701"},
        headers=bearer(client, "POZ-BT-01"),
    )
    assert org.status_code == 202, org.text
    done = client.post(
        f"/v1/approvals/{org.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "bos org cifti"},
        headers=bearer(client, "POZ-MDM-KONTROL-02"),
    )
    assert done.status_code == 200, done.text
    assert require_write_pair
