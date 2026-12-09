"""0.1.94: svc-nexus yazma kapısı, kural kararı ve eşzamanlı BRM18_002."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from mdorm.errors import MdormError
from mdorm.nexusclient import NexusClient
from mdorm.party import utcnow
from mdorm.rulebook import open_nexus_rule_request
from mdorm.security import Principal, fixture_by_position
from tests.test_anaveri_hukuk import headers

IZIN = {("POST", "/v1/change-requests"), ("POST", "/v1/rule-requests"), ("POST", "/v1/decide"), ("POST", "/v1/decide:batch")}
KARAR = "abc123def456"


def _yollar(app):
    def walk(route):
        if type(route).__name__ == "_IncludedRouter":
            for child in route.original_router.routes:
                yield from walk(child)
            return
        methods = getattr(route, "methods", None) or set()
        path = getattr(route, "path", None)
        if path:
            for method in sorted(methods & {"POST", "PUT", "PATCH", "DELETE"}):
                yield method, path

    for route in app.routes:
        yield from walk(route)


def _principal() -> Principal:
    raw = fixture_by_position("POZ-SVC-NEXUS")
    return Principal(raw["sub"], raw["position_code"], raw["position_title"], tuple(raw["roles"]), tuple(raw["sektor"]), tuple(raw["firma"]))


def test_svc_nexus_yazma_varsayilan_kapali(client):
    yetki = headers(client, "POZ-SVC-NEXUS")
    okuma = client.get("/v1/refdata/sectors", headers=yetki)
    assert okuma.status_code == 200
    kalan = []
    for method, path in _yollar(client.app):
        dolu = re.sub(r"\{[^}]+\}", "ornek", path)
        yanit = client.request(method, dolu, headers=yetki, json={})
        anahtar = (method, path.rstrip("/") or "/")
        if anahtar in IZIN:
            assert not (yanit.status_code == 403 and yanit.json().get("kod") == "NEXUS_YAZMA"), path
            continue
        if yanit.status_code != 403 or yanit.json().get("kod") != "NEXUS_YAZMA":
            kalan.append(f"{method} {path} {yanit.status_code} {yanit.text[:160]}")
    assert not kalan, kalan
    anaveri = client.post("/v1/anaveri/yukumlulukler", headers=headers(client, "POZ-SVC-NEXUS"), json={})
    assert anaveri.status_code == 403 and anaveri.json()["kod"] == "NEXUS_YAZMA"


def test_bos_govde_422_ve_uzunluk(client):
    yetki = headers(client, "POZ-MDM-UZMAN-01")
    bos = client.post("/v1/change-requests", headers={**yetki, "Content-Type": "application/json"}, content=b"")
    assert bos.status_code == 422, bos.text
    assert bos.status_code != 500
    eksik = client.post("/v1/change-requests", headers=yetki, json={})
    assert eksik.status_code == 422 and eksik.json()["kod"] == "BICIM"
    nexus = headers(client, "POZ-SVC-NEXUS")
    uzun_iz = client.post(
        "/v1/rule-requests",
        headers={**nexus, "X-Correlation-Id": "c" * 201},
        json={"eylem": "ONERI", "karar_id": KARAR, "kkdm_package_id": "kisa"},
    )
    assert uzun_iz.status_code == 422 and uzun_iz.json()["kod"] == "BICIM"
    uzun_kkdm = client.post(
        "/v1/rule-requests",
        headers=headers(client, "POZ-SVC-NEXUS"),
        json={"eylem": "ONERI", "karar_id": KARAR, "kkdm_package_id": "k" * 201},
    )
    assert uzun_kkdm.status_code == 422 and uzun_kkdm.json()["kod"] == "BICIM"
    istemci = NexusClient("http://127.0.0.1:9", key="sentetik-nexus-anahtar")
    try:
        istemci.read("/api/../health")
        raised = False
    except MdormError:
        raised = True
    assert raised


def test_kural_oneri_onay_ve_iade(client):
    acik = client.post(
        "/v1/rule-requests",
        headers={**headers(client, "POZ-SVC-NEXUS"), "X-Correlation-Id": "karar-094"},
        json={"eylem": "ONERI", "karar_id": KARAR, "kkdm_package_id": "serbest paket"},
    )
    assert acik.status_code == 201, acik.text
    gorev = acik.json()["gorev"]
    kendi = client.post(
        f"/v1/approvals/{gorev}/decision",
        headers=headers(client, "POZ-SVC-NEXUS"),
        json={"decision": "ONAY", "reason": "kendi talebi"},
    )
    assert kendi.status_code == 403 and kendi.json()["kod"] == "NEXUS_YAZMA"
    iade = client.post(
        f"/v1/approvals/{gorev}/decision",
        headers={**headers(client, "POZ-KURAL-ONAY-01"), "X-Correlation-Id": "iade-094"},
        json={"decision": "IADE", "reason": "sentetik iade"},
    )
    assert iade.status_code == 200 and iade.json()["durum"] == "IADE" and iade.json()["yayin"] is False
    yeniden = client.post(
        "/v1/rule-requests",
        headers=headers(client, "POZ-SVC-NEXUS"),
        json={"eylem": "ONERI", "karar_id": KARAR, "kkdm_package_id": "ikinci serbest"},
    )
    assert yeniden.status_code == 201, yeniden.text
    onay = client.post(
        f"/v1/approvals/{yeniden.json()['gorev']}/decision",
        headers=headers(client, "POZ-KURAL-ONAY-01"),
        json={"decision": "ONAY", "reason": "sentetik onay"},
    )
    assert onay.status_code == 200 and onay.json()["durum"] == "ONAYLANDI" and onay.json()["yayin"] is False
    kapali = client.post(
        "/v1/rule-requests",
        headers=headers(client, "POZ-SVC-NEXUS"),
        json={"eylem": "ONERI", "karar_id": KARAR, "kkdm_package_id": "ucuncu"},
    )
    assert kapali.status_code == 409 and kapali.json()["kod"] == "BRM18_002"


def test_es_zamanli_karar_tek_kayit(client):
    principal = _principal()
    karar = "bbccddeeff00"

    def bir():
        with client.app.state.session_factory() as session:
            try:
                open_nexus_rule_request(
                    session,
                    principal,
                    {"eylem": "ONERI", "karar_id": karar, "kkdm_package_id": "es zaman"},
                    utcnow(),
                    "es-094",
                )
                session.commit()
                return "ok"
            except MdormError as exc:
                session.rollback()
                return exc.kod

    with ThreadPoolExecutor(max_workers=8) as pool:
        sonuclar = list(pool.map(lambda _: bir(), range(8)))
    assert sonuclar.count("ok") == 1, sonuclar
    assert sonuclar.count("BRM18_002") == 7
    with client.app.state.session_factory() as session:
        from sqlalchemy import text

        adet = session.execute(
            text("SELECT count(*) FROM change_request WHERE entity_type = 'kural_oneri' AND payload->>'karar_id' = :karar"),
            {"karar": karar},
        ).scalar()
    assert adet == 1
