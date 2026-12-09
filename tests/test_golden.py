"""Sentetik FATURA_ONAY altın vakası ve pg_trgm. Üretim eşiği yoktur."""

from pathlib import Path

from mdorm.fuzzybench import seed_parties
from mdorm.golden import RULE_ID, load_dataset, rule_body
from mdorm.security import fixture_by_position
from ulid import ULID


def write(client, position: str) -> dict:
    fixture = fixture_by_position(position)
    token = client.app.state.tokens.issue(fixture, "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def test_camel_kilidi():
    lock = Path("lab/camel/LOCK").read_text(encoding="ascii")
    source = Path("lab/camel/RouteLab.java").read_text(encoding="utf-8")
    assert "camel-core-engine-4.10.2.jar" in lock
    assert "direct:fatura" in source
    assert "http://" not in source


def test_veri_kumesi_uretim_varsayilani_degil():
    data = load_dataset(Path("lab/sentetik-fatura.json"))
    assert data["uretim_varsayilani"] is False
    assert all(item["kod"].startswith("PRM-SENTETIK-") for item in data["parametreler"])


def test_fatura_onay_yazar_onaylayan_ve_yollar(client):
    data = load_dataset(Path("lab/sentetik-fatura.json"))
    for item in data["parametreler"]:
        saved = client.post("/v1/example-parameters", json={"kod": item["kod"], "deger": item["deger"], "not": item["not"]}, headers=write(client, "POZ-KURAL-YAZAR-01"))
        assert saved.status_code == 201, saved.text
    refused = client.post(
        "/v1/example-parameters",
        json={"kod": "PRM-MDM-02", "deger": 12, "not": "yasak"},
        headers=write(client, "POZ-KURAL-YAZAR-01"),
    )
    assert refused.status_code == 422
    upper = next(item["deger"] for item in data["parametreler"] if item["kod"].endswith("UST"))
    warn = next(item["deger"] for item in data["parametreler"] if item["kod"].endswith("UYARI"))
    created = client.post("/v1/rules", json=rule_body(upper, warn), headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert created.status_code == 201, created.text
    assert client.post(f"/v1/rules/{RULE_ID}/tests", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["hepsi_gecti"] is True
    assert client.post(f"/v1/rules/{RULE_ID}/simulate", headers=write(client, "POZ-KURAL-YAZAR-01")).status_code == 200
    task = client.post(f"/v1/rules/{RULE_ID}/submit", headers=write(client, "POZ-KURAL-YAZAR-01")).json()["gorev"]
    own = client.post(f"/v1/approvals/{task}/decision", json={"decision": "ONAY", "reason": "yazan onaylayamaz"}, headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert own.status_code == 403
    approved = client.post(f"/v1/approvals/{task}/decision", json={"decision": "ONAY", "reason": "sentetik altin"}, headers=write(client, "POZ-KURAL-ONAY-01"))
    assert approved.status_code == 200, approved.text
    published = client.post(f"/v1/rules/{RULE_ID}/publish", headers=write(client, "POZ-KURAL-ONAY-01"))
    assert published.status_code == 200, published.text

    def decide(facts, key):
        return client.post(
            "/v1/decide",
            json={
                "decision_key": "FATURA_ONAY",
                "transaction": {"system": "sentetik", "type": "fatura", "ref": key, "at": "2026-11-08T10:00:00+03:00"},
                "context": {"firma": "702", "sektor": "04"},
                "facts": facts,
            },
            headers=write(client, "POZ-KURAL-YAZAR-01") | {"Idempotency-Key": key},
        )

    assert decide({"tutar_tl": 10}, "alt").json()["outcome"] == "TEMIZ"
    assert decide({"tutar_tl": 100}, "orta").json()["outcome"] == "UYARI"
    assert decide({"tutar_tl": 400}, "ust").json()["outcome"] == "UST_YETKI"
    assert decide({}, "eksik").json()["outcome"] == "BILGI_EKSIK"
    bad = client.post("/v1/decide", json={"decision_key": "FATURA_ONAY"}, headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert bad.status_code == 422
    denied = client.post(
        "/v1/decide",
        json={"decision_key": "FATURA_ONAY", "transaction": {"ref": "denetim"}, "facts": {"tutar_tl": 10}},
        headers=write(client, "POZ-DENETIM-01"),
    )
    assert denied.status_code == 403
    first = decide({"tutar_tl": 10}, "ayni-anahtar")
    second = decide({"tutar_tl": 10}, "ayni-anahtar")
    assert second.status_code == 200
    assert second.headers["idempotent-replay"] == "true"
    assert first.json()["decision_id"] == second.json()["decision_id"]
    traced = client.get("/v1/decision-traces", params={"transaction_ref": "ust"}, headers=write(client, "POZ-KURAL-YAZAR-01"))
    assert traced.json()["items"][0]["outcome"] == "UST_YETKI"


def test_pg_trgm_esik_cagriyla(client):
    from mdorm.party import utcnow

    session = client.app.state.session_factory()
    seed_parties(session, 40)
    session.commit()
    session.close()
    plain = client.get("/v1/parties", params={"q": "SENTETIK İstanbul"}, headers=write(client, "POZ-MDM-KONTROL-01"))
    assert plain.json()["esik"] is None
    fuzzy = client.get("/v1/parties", params={"q": "SENTETIK İstanbul", "benzerlik": 0.2}, headers=write(client, "POZ-MDM-KONTROL-01"))
    assert fuzzy.status_code == 200, fuzzy.text
    assert fuzzy.json()["esik"] == 0.2
    assert fuzzy.json()["items"]
    assert any("İstanbul" in item["title_raw"] or "ISTANBUL" in item["title_raw"].upper() for item in fuzzy.json()["items"])
    sector = client.get("/v1/parties", params={"q": "SENTETIK İstanbul", "benzerlik": 0.2}, headers=write(client, "POZ-MDM-UZMAN-02"))
    assert sector.json()["items"] == []
    seeded = client.post("/v1/lab/fuzzy-seed", json={"adet": 5}, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert seeded.status_code == 404
    assert utcnow()
