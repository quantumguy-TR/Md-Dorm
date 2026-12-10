"""Sentetik DEV uçtan uca dilim.

MDM-F-002 MDM-F-013 MDM-F-017 MDM-F-020 MDM-F-021 MDM-F-024 MDM-F-031 MDM-F-032 MDM-F-034 MDM-F-035
BRM18-002 BRM18-003 BRM18-007 YK-03
Kabul matrisi 40a olmadığı için bu test kabul tutanağı değildir.
"""

from ulid import ULID

from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_tckn, sentetik_vkn


def bearer(client, position: str) -> dict:
    fixture = fixture_by_position(position)
    token = client.app.state.tokens.issue(fixture, "csrf-test")
    return {"Authorization": f"Bearer {token}"}


def write(client, position: str) -> dict:
    headers = bearer(client, position)
    headers["Idempotency-Key"] = str(ULID())
    return headers


def party_body(vkn: str, sektor: str = "04", firma: str = "702") -> dict:
    return {
        "entity_type": "party",
        "change_type": 2,
        "channel": "UYGULAMA",
        "source": "KULLANICI",
        "payload": {
            "party_type": "TUZEL",
            "title_raw": "Sentetik Sanayi ve Ticaret Limited Şirketi",
            "country": "TR",
            "data_class": "KISISEL",
            "scope_firma": [firma],
            "scope_sektor": [sektor],
            "identifiers": [{"id_type": "VKN", "id_value": vkn, "country": "TR"}],
            "roles": ["TEDARIKCI"],
            "valid_from": "2026-01-01",
        },
    }


def rule_body(rule_id: str = "R8-TEKILLIK-001") -> dict:
    return {
        "rule_id": rule_id,
        "family": "R8",
        "title": "Aynı resmi kimlik ikinci kaydı engeller",
        "decision_key": "PARTY_GIRIS",
        "event": "diger",
        "source_type": "YONETISIM_KARARI",
        "source_ref": "BRM18-002",
        "layer": "GRUP",
        "inputs": ["mukerrer_resmi_kimlik"],
        "field": "mukerrer_resmi_kimlik",
        "rows": [
            {"when": "== true", "sonuc": "KESIN_ENGEL", "gerekce": "Ayni resmi kimlik"},
            {"when": "== false", "sonuc": "TEMIZ", "gerekce": "Tekil kimlik"},
        ],
        "declared_outcome": "KESIN_ENGEL",
        "mode": "GOLGE",
        "fail_policy": "CLOSED",
        "valid_from": "2026-11-08",
        "tests": [
            {"kind": "GECEN", "facts": {"mukerrer_resmi_kimlik": False}, "expect_outcome": "TEMIZ"},
            {"kind": "TAKILAN", "facts": {"mukerrer_resmi_kimlik": True}, "expect_outcome": "KESIN_ENGEL"},
            {"kind": "SINIR", "facts": {}, "expect_outcome": "BILGI_EKSIK"},
        ],
    }


def test_mdm_f017_altin_kayit_dort_goz_ve_karar(client):
    vkn = sentetik_vkn()
    opened = client.post("/v1/change-requests", json=party_body(vkn), headers=write(client, "POZ-MDM-UZMAN-01"))
    assert opened.status_code == 201, opened.text
    request_id = opened.json()["id"]
    submitted = client.post(f"/v1/change-requests/{request_id}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert submitted.status_code == 200, submitted.text
    task = submitted.json()["gorev"]

    opener = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "acan onaylayamaz"},
        headers=write(client, "POZ-MDM-UZMAN-01"),
    )
    assert opener.status_code == 403

    own_open = client.post("/v1/change-requests", json=party_body(sentetik_vkn()), headers=write(client, "POZ-MDM-CIFT-01"))
    own_task = client.post(
        f"/v1/change-requests/{own_open.json()['id']}/submit",
        headers=write(client, "POZ-MDM-CIFT-01"),
    ).json()["gorev"]
    own = client.post(
        f"/v1/approvals/{own_task}/decision",
        json={"decision": "ONAY", "reason": "kendi kaydim"},
        headers=write(client, "POZ-MDM-CIFT-01"),
    )
    assert own.status_code == 403
    assert own.json()["kod"] == "DORT_GOZ"

    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "kayit tekil ve kapsam dogru"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200, approved.text
    party_id = approved.json()["entity_id"]
    assert approved.json()["version"] == 1
    assert approved.json()["code"].startswith("BP-")

    found = client.get("/v1/parties", params={"q": "sentetik"}, headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert any(item["id"] == party_id for item in found.json()["items"])
    invalid = client.post(
        "/v1/validate",
        json={**party_body(vkn)["payload"], "identifiers": [{"id_type": "VKN", "id_value": "0000000000", "country": "TR"}]},
        headers=write(client, "POZ-MDM-UZMAN-01"),
    )
    assert invalid.status_code == 422

    detail = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert detail.status_code == 200
    assert detail.json()["party"]["status"] == "AKTIF"
    assert detail.json()["party"]["title_norm"] == "SENTETİK SANTİC LTDŞTİ"
    assert detail.json()["party"]["grup_ici"] is None

    hidden = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-MDM-UZMAN-02"))
    assert hidden.status_code == 404

    nexus = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-SVC-NEXUS"))
    assert nexus.status_code == 200
    assert nexus.json()["maskelendi"] is True

    again = client.post("/v1/change-requests", json=party_body(vkn), headers=write(client, "POZ-MDM-UZMAN-01"))
    assert again.status_code == 409
    assert again.json()["kod"] == "BRM18_002"

    tip1 = client.post(
        "/v1/change-requests",
        json={**party_body(sentetik_vkn()), "change_type": 1},
        headers=write(client, "POZ-MDM-UZMAN-01"),
    )
    assert tip1.status_code == 201, tip1.text
    tip1_submit = client.post(f"/v1/change-requests/{tip1.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert tip1_submit.status_code == 200, tip1_submit.text
    assert tip1_submit.json()["tip"] == 1

    rule = client.post("/v1/rules", json=rule_body(), headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert rule.status_code == 201, rule.text
    tested = client.post("/v1/rules/R8-TEKILLIK-001/tests", headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert tested.json()["hepsi_gecti"] is True
    sim = client.post("/v1/rules/R8-TEKILLIK-001/simulate", headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert sim.status_code == 200
    assert "12 aylık Logo" in sim.json()["ozet"]["uyari"]
    sent = client.post("/v1/rules/R8-TEKILLIK-001/submit", headers=write(client, "POZ-KURAL-YAZAR-01"))
    rule_task = sent.json()["gorev"]
    author = client.post(
        f"/v1/approvals/{rule_task}/decision",
        json={"decision": "ONAY", "reason": "yazan onaylayamaz"},
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    assert author.status_code == 403
    reviewed = client.post(
        f"/v1/approvals/{rule_task}/decision",
        json={"decision": "ONAY", "reason": "vakalar gecti, sentetik simülasyon kayitli"},
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    assert reviewed.status_code == 200, reviewed.text
    published = client.post("/v1/rules/R8-TEKILLIK-001/publish", headers=write(client, "POZ-KURAL-ONAY-01"))
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "YAYINDA_DEV_SENTETIK"

    author_pub = client.post("/v1/rules/R8-TEKILLIK-001/publish", headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert author_pub.status_code == 403

    def call(position, value):
        facts = {} if value is None else {"mukerrer_resmi_kimlik": value}
        return client.post(
            "/v1/decide",
            json={
                "decision_key": "PARTY_GIRIS",
                "transaction": {"system": "sentetik", "type": "diger", "ref": "SENTETIK-778", "at": "2026-11-08T10:00:00+03:00"},
                "context": {},
                "facts": facts,
            },
            headers=write(client, position),
        )

    blocked = call("POZ-KURAL-YAZAR-01", True)
    clean = call("POZ-KURAL-ONAY-01", True)
    nexus_decide = call("POZ-SVC-NEXUS", True)
    # Nexus servis kimliği kuralın kendi sonucunu alır; okuma kapısının YETKI engelini değil.
    assert nexus_decide.status_code == 200, nexus_decide.text
    assert nexus_decide.json()["outcome"] == "KESIN_ENGEL"
    assert nexus_decide.json()["effective_mode"] == "GOLGE"
    assert nexus_decide.json()["fired"][0]["rule_id"] == "R8-TEKILLIK-001"
    assert nexus_decide.json()["fired"][0]["reason"] != "YETKI"
    assert call("POZ-SVC-NEXUS", False).json()["outcome"] == "TEMIZ"
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["outcome"] == "KESIN_ENGEL"
    assert blocked.json()["effective_mode"] == "GOLGE"
    assert clean.json()["outcome"] == blocked.json()["outcome"]
    assert clean.json()["fired"][0]["rule_id"] == blocked.json()["fired"][0]["rule_id"]
    assert call("POZ-KURAL-YAZAR-01", False).json()["outcome"] == "TEMIZ"
    assert call("POZ-KURAL-YAZAR-01", None).json()["outcome"] == "BILGI_EKSIK"
    missing_key = call("POZ-KURAL-YAZAR-01", False)
    # farklı anahtar
    none = client.post(
        "/v1/decide",
        json={
            "decision_key": "FATURA_ONAY",
            "transaction": {"system": "sentetik", "type": "fatura", "ref": "YOK-1", "at": "2026-11-08T10:00:00+03:00"},
            "context": {},
            "facts": {},
        },
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    assert none.json()["outcome"] == "KURAL_YOK"

    chain = client.get("/v1/audit/verify", headers=bearer(client, "POZ-DENETIM-01"))
    assert chain.json()["denetim"]["tamam"] is True
    assert chain.json()["karar"]["tamam"] is True
    assert chain.json()["karar"]["satir"] >= 4

    denied = client.get("/v1/parties", headers=bearer(client, "POZ-BT-01"))
    assert denied.status_code == 403
    trust = client.get("/v1/quality/trust", headers=bearer(client, "POZ-SVC-NEXUS"))
    assert trust.status_code == 409
    assert trust.json()["kod"] == "PARAMETRE_KATALOGU_YOK"
    passive = client.post(f"/v1/parties/{party_id}/deactivate", headers=write(client, "POZ-MDM-KONTROL-01"))
    assert passive.status_code == 409
    assert passive.json()["kod"] == "PARAMETRE_YAPILANDIRILMADI"

    as_of = client.get("/v1/parties/" + party_id, params={"as_of": "2026-06-01T00:00:00Z"}, headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert as_of.status_code == 404

    replay_headers = write(client, "POZ-MDM-UZMAN-01")
    replay_body = party_body(sentetik_vkn())
    first = client.post("/v1/change-requests", json=replay_body, headers=replay_headers)
    second = client.post("/v1/change-requests", json=replay_body, headers=replay_headers)
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.headers["idempotent-replay"] == "true"
    assert first.json()["id"] == second.json()["id"]


def test_mdm_f032_geri_alma_ve_catisma(client):
    created = client.post("/v1/rules", json=rule_body("R8-GERI-001"), headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert created.status_code == 201, created.text
    assert client.post("/v1/rules/R8-GERI-001/tests", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["hepsi_gecti"]
    client.post("/v1/rules/R8-GERI-001/simulate", headers=write(client, "POZ-KURAL-YAZAR-01"))
    task = client.post("/v1/rules/R8-GERI-001/submit", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["gorev"]
    client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "ilk surum"},
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    assert client.post("/v1/rules/R8-GERI-001/publish", headers=write(client, "POZ-KURAL-ONAY-01")).status_code == 200
    nxt = rule_body("R8-GERI-001")
    nxt["title"] = "İkinci sürüm aynı sonuç"
    opened = client.post("/v1/rules/R8-GERI-001/versions", json=nxt, headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert opened.status_code == 201, opened.text
    assert opened.json()["version"] == 2
    client.post("/v1/rules/R8-GERI-001/tests", headers=write(client, "POZ-KURAL-YAZAR-01"))
    client.post("/v1/rules/R8-GERI-001/simulate", headers=write(client, "POZ-KURAL-YAZAR-01"))
    task2 = client.post("/v1/rules/R8-GERI-001/submit", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["gorev"]
    client.post(
        f"/v1/approvals/{task2}/decision",
        json={"decision": "ONAY", "reason": "ikinci surum"},
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    assert client.post("/v1/rules/R8-GERI-001/publish", headers=write(client, "POZ-KURAL-ONAY-01")).status_code == 200
    decision = client.post(
        "/v1/decide",
        json={
            "decision_key": "PARTY_GIRIS",
            "transaction": {"system": "sentetik", "type": "diger", "ref": "SURUM", "at": "2026-11-08T12:00:00Z"},
            "context": {},
            "facts": {"mukerrer_resmi_kimlik": True},
        },
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    assert decision.json()["fired"][0]["version"] == 2
    rolled = client.post("/v1/rules/R8-GERI-001/rollback", headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert rolled.status_code == 202, rolled.text
    denied = client.post(
        f"/v1/approvals/{rolled.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "yazan geri alamaz"},
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    assert denied.status_code == 403
    done = client.post(
        f"/v1/approvals/{rolled.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "onceki surume don"},
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    assert done.status_code == 200, done.text
    assert done.json()["yururlukteki_surum"] == 1
    again = client.post(
        "/v1/decide",
        json={
            "decision_key": "PARTY_GIRIS",
            "transaction": {"system": "sentetik", "type": "diger", "ref": "SURUM-2", "at": "2026-11-08T12:10:00Z"},
            "context": {},
            "facts": {"mukerrer_resmi_kimlik": True},
        },
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    assert again.json()["fired"][0]["version"] == 1
    assert client.post(
        "/v1/decide",
        json={
            "decision_key": "PARTY_GIRIS",
            "transaction": {"system": "sentetik", "type": "diger", "ref": "SURUM-NEXUS", "at": "2026-11-08T12:10:00Z"},
            "context": {},
            "facts": {"mukerrer_resmi_kimlik": True},
        },
        headers=write(client, "POZ-SVC-NEXUS"),
    ).json()["outcome"] == "KESIN_ENGEL"
    other = rule_body("R8-CATISMA-001")
    other["declared_outcome"] = "UYARI"
    other["rows"][0]["sonuc"] = "UYARI"
    other["tests"][1]["expect_outcome"] = "UYARI"
    assert client.post("/v1/rules", json=other, headers=write(client, "POZ-KURAL-YAZAR-01")).status_code == 201
    client.post("/v1/rules/R8-CATISMA-001/tests", headers=write(client, "POZ-KURAL-YAZAR-01"))
    client.post("/v1/rules/R8-CATISMA-001/simulate", headers=write(client, "POZ-KURAL-YAZAR-01"))
    conflict_task = client.post("/v1/rules/R8-CATISMA-001/submit", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["gorev"]
    client.post(
        f"/v1/approvals/{conflict_task}/decision",
        json={"decision": "ONAY", "reason": "catisma denemesi"},
        headers=write(client, "POZ-KURAL-ONAY-01"),
    )
    blocked = client.post("/v1/rules/R8-CATISMA-001/publish", headers=write(client, "POZ-KURAL-ONAY-01"))
    assert blocked.status_code == 409
    assert blocked.json()["kod"] == "CATISMA"


def test_brm18_banka_kanali_ve_function_dugumu(client):
    """MDM-F-019 banka kanalı e-posta ile açılamaz."""
    vkn = sentetik_vkn()
    opened = client.post("/v1/change-requests", json=party_body(vkn), headers=write(client, "POZ-MDM-UZMAN-01"))
    request_id = opened.json()["id"]
    task = client.post(f"/v1/change-requests/{request_id}/submit", headers=write(client, "POZ-MDM-UZMAN-01")).json()["gorev"]
    party_id = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "banka testi icin"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    ).json()["entity_id"]
    bank = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "bank_account",
            "change_type": 2,
            "channel": "EPOSTA",
            "source": "KULLANICI",
            "payload": {"party_id": party_id, "iban": "TR330006100519786457841326", "currency": "TRY", "activate": True, "verified_channel": "YAZILI"},
        },
        headers=write(client, "POZ-MDM-UZMAN-01"),
    )
    assert bank.status_code == 422
    assert bank.json()["kod"] == "BRM18_003"

    bad = client.post(
        "/v1/rules",
        json={
            **rule_body("R-FUNCTION-001"),
            "graph": {"nodes": [{"id": "fn", "type": "functionNode", "content": "1"}], "edges": []},
            "rows": None,
        },
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    # rows None still builds? only if rows in body and graph not in body. graph is present.
    assert bad.status_code == 422
    assert bad.json()["kod"] == "JDM_YASAK_DUGUM"


def test_nexus_onaylayamaz_ve_katalog(client):
    response = client.post(
        "/v1/approvals/yok/decision",
        json={"decision": "ONAY", "reason": "nexus yazamaz"},
        headers=write(client, "POZ-SVC-NEXUS"),
    )
    assert response.status_code == 403 and response.json()["kod"] == "NEXUS_YAZMA"
    catalog = client.get("/v1/integration-catalog", headers=bearer(client, "POZ-SVC-NEXUS"))
    assert catalog.json()["canli_yazma"] is False
    assert all(item["yazma"] is False for item in catalog.json()["akislar"])
    products = client.get("/v1/products", headers=bearer(client, "POZ-SVC-NEXUS"))
    assert products.json()["items"] == []
    account = client.get("/v1/refdata/account-codes/parse", params={"code": "760.04.0601.20.001.005"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert account.json()["sektor"] == "04"
    tckn_party = {
        "entity_type": "party",
        "change_type": 2,
        "channel": "UYGULAMA",
        "source": "KULLANICI",
        "payload": {
            "party_type": "GERCEK",
            "title_raw": "Sentetik Kişi",
            "country": "TR",
            "data_class": "KISISEL",
            "scope_firma": ["701"],
            "scope_sektor": ["01"],
            "identifiers": [{"id_type": "TCKN", "id_value": sentetik_tckn(), "country": "TR"}],
            "valid_from": "2026-02-01",
        },
    }
    opened = client.post("/v1/change-requests", json=tckn_party, headers=write(client, "POZ-MDM-UZMAN-02"))
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-02")).json()["gorev"]
    party_id = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "gercek kisi sentetik"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    ).json()["entity_id"]
    masked = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-SVC-NEXUS")).json()
    assert "*" in masked["identifiers"][0]["id_value"]
    denetim = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-DENETIM-01")).json()
    assert "*" in denetim["identifiers"][0]["id_value"]
    assert "Sentetik Kişi" not in denetim["party"]["title_raw"]
    open_value = client.get(f"/v1/parties/{party_id}", headers=bearer(client, "POZ-KVKK-01")).json()
    assert "*" not in open_value["identifiers"][0]["id_value"]
