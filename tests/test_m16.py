"""0.1.6 kod boşlukları. Katalog uydurulmaz. Logo 12 ay kanıtı değildir."""

import json
import os
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import httpx
import pytest
import yaml
from sqlalchemy import text

from mdorm.engines import evaluate_dmn, import_dmn
from mdorm.errors import MdormError
from mdorm.gtin import gtin_check_digit
from mdorm.loadrun import benchmark
from mdorm.nexusclient import NexusClient
from mdorm.simyear import apply_rule, generate, regress
from tests.test_milestone import _party, bearer


def test_gtin_saglama_ve_oneksiz_atama(client):
    body = "123456789012"
    good = body + gtin_check_digit(body)
    bad = body + ("0" if gtin_check_digit(body) != "0" else "1")
    ok = client.post("/v1/gtin/validate", json={"gtin": good}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert ok.status_code == 200
    assert ok.json()["gecerli"] is True
    broken = client.post("/v1/gtin/validate", json={"gtin": bad}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert broken.status_code == 422
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "GT1", "packaging_code": "PK", "title": "GTIN ürün", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    missing = client.post(f"/v1/products/{sku.json()['product_id']}/gtin", json={"prefix": "1234567"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert missing.status_code == 409
    assert missing.json()["kod"] == "PARAMETRE_YAPILANDIRILMADI"
    prefix = client.post(
        "/v1/gtin/prefixes",
        json={"prefix": "1234567", "item_width": 5, "note": "ÖRNEK önek"},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert prefix.status_code == 201, prefix.text
    client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assigned = client.post(
        f"/v1/products/{sku.json()['product_id']}/gtin",
        json={"prefix": "1234567"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["gecerli"] is True
    assert assigned.json()["example"] is True


def test_dmn_unique_birden_fazla_eslesme_first_olmaz():
    xml = """<definitions><decisionTable hitPolicy="UNIQUE"><input id="a"/><output id="sonuc"/>
        <rule><inputEntry>== true</inputEntry><outputEntry>KESIN_ENGEL</outputEntry></rule>
        <rule><inputEntry>== true</inputEntry><outputEntry>UYARI</outputEntry></rule>
        </decisionTable></definitions>"""
    imported = import_dmn(xml)
    assert imported["zen_hit_policy"] is None
    with pytest.raises(MdormError) as caught:
        evaluate_dmn(imported, {"a": True})
    assert caught.value.kod == "HIT_POLICY_UNIQUE"
    assert caught.value.ayrintilar["sayi"] == 2
    single = import_dmn(
        """<definitions><decisionTable hitPolicy="UNIQUE"><input id="a"/><output id="sonuc"/>
        <rule><inputEntry>== true</inputEntry><outputEntry>KESIN_ENGEL</outputEntry></rule>
        </decisionTable></definitions>"""
    )
    assert evaluate_dmn(single, {"a": True})["sonuc"] == "KESIN_ENGEL"
    with pytest.raises(MdormError) as priority:
        import_dmn('<definitions><decisionTable hitPolicy="PRIORITY"><input id="a"/><output id="sonuc"/></decisionTable></definitions>')
    assert priority.value.kod == "DMN_DESTEKLENMIYOR"


def test_dsar_otuz_gun_ve_gecikme(client):
    party = _party(client)
    opened = client.post("/v1/dsar", json={"party_id": party}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert opened.status_code == 201, opened.text
    assert opened.json()["gun"] == 30
    assert "§4.5" in opened.json()["kaynak"]
    request_id = opened.json()["id"]
    blocked = client.post(f"/v1/dsar/{request_id}/review", headers=bearer(client, "POZ-KVKK-01"))
    assert blocked.status_code == 409
    proof = client.post(f"/v1/dsar/{request_id}/proof", json={"identity_proof_ref": "REF-ORNEK-1"}, headers=bearer(client, "POZ-KVKK-01"))
    assert proof.status_code == 200
    own = client.post(f"/v1/dsar/{request_id}/review", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert own.status_code == 403
    reviewed = client.post(f"/v1/dsar/{request_id}/review", headers=bearer(client, "POZ-KVKK-01"))
    assert reviewed.status_code == 200, reviewed.text
    done = client.post(
        f"/v1/dsar/{request_id}/action",
        json={"action": "BILGI_VER", "reason": "örnek yanıt"},
        headers=bearer(client, "POZ-HUKUK-01"),
    )
    assert done.status_code == 200, done.text
    late = client.post("/v1/dsar", json={"party_id": party, "identity_proof_ref": "REF-2"}, headers=bearer(client, "POZ-KVKK-01"))
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE dsar_request SET deadline_at = '2000-01-01T00:00:00Z' WHERE id = :id"), {"id": late.json()["id"]})
    overdue = client.get("/v1/dsar/overdue", headers=bearer(client, "POZ-KVKK-01"))
    assert overdue.json()["sayi"] == 1
    assert overdue.json()["gun"] == 30


def test_siem_siralari_maskeler_ve_yeniden_dener(client):
    from mdorm.auditlog import append_audit
    from mdorm.party import utcnow

    session = client.app.state.session_factory()
    append_audit(session, at=utcnow(), actor="u-dev-denetim", position="POZ-DENETIM-01", action="DENEME", object_ref="party:x", detail={"id_value": "12345678901", "password": "gizli-deger"})
    session.commit()
    session.close()
    exported = client.get("/v1/siem/export", headers=bearer(client, "POZ-DENETIM-01"))
    blob = exported.text
    assert "12345678901" not in blob
    assert "gizli-deger" not in blob

    class Handler(BaseHTTPRequestHandler):
        calls = 0

        def do_POST(self):
            Handler.calls += 1
            length = int(self.headers.get("content-length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            assert "12345678901" not in raw
            code = 500 if Handler.calls == 1 else 200
            self.send_response(code)
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        endpoint = f"http://127.0.0.1:{server.server_address[1]}/siem"
        client.app.state.settings.siem_port = server.server_address[1]
        first = client.post("/v1/siem/deliver", json={"endpoint": endpoint}, headers=bearer(client, "POZ-BT-01"))
        second = client.post("/v1/siem/deliver", json={"endpoint": endpoint}, headers=bearer(client, "POZ-BT-01"))
    finally:
        server.shutdown()
    assert first.json()["durum"] == "YENIDEN"
    assert second.json()["durum"] == "GONDERILDI"


def test_logo_yalniz_select_ve_esleme(client):
    denied = client.post("/v1/logo/read-sql", json={"source_object": "CLCARD", "statement": "delete from clcard", "fixture": "yok"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert denied.status_code == 403
    missing = client.post("/v1/logo/read-sql", json={"source_object": "CLCARD", "statement": "select code from clcard", "fixture": "yok"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert missing.status_code == 409
    mapped = client.post(
        "/v1/logo/mappings",
        json={"source_object": "CLCARD", "source_field": "CODE", "mdorm_field": "code"},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert mapped.status_code == 201
    fixture = client.post(
        "/v1/logo/fixtures",
        json={"kind": "SQL", "name": "ornek-cari", "payload": {"satirlar": [{"CODE": "SNT-1"}]}},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert fixture.status_code == 201
    read = client.post(
        "/v1/logo/read-sql",
        json={"source_object": "CLCARD", "statement": "select code from clcard", "fixture": "ornek-cari"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert read.status_code == 200, read.text
    assert read.json()["canli"] is False
    assert read.json()["kimlik"] is None


def test_nexus_okuma_siniri_ve_onbellek():
    class Handler(BaseHTTPRequestHandler):
        calls = 0

        def do_GET(self):
            Handler.calls += 1
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with pytest.raises(MdormError):
            NexusClient("http://127.0.0.1:8800")
        fresh = NexusClient(base, ttl_seconds=None, key="sentetik-nexus-anahtar")
        assert fresh.read("/api/decisions")["onbellek"] is False
        assert fresh.read("/api/decisions")["onbellek"] is False
        cached = NexusClient(base, ttl_seconds=30, key="sentetik-nexus-anahtar")
        assert cached.read("/api/decisions")["onbellek"] is False
        assert cached.read("/api/decisions")["onbellek"] is True
        with pytest.raises(MdormError):
            cached.write("/api/write", {"x": 1})
    finally:
        server.shutdown()


def test_sentetik_oniki_ay_logo_degildir():
    rows = generate(12, 2, "04", 10)
    assert rows["logo_kaniti"] is False
    assert len(rows["satirlar"]) == 24
    low = apply_rule(rows["satirlar"], 50)
    high = apply_rule(rows["satirlar"], 5)
    assert low["sayi"] == 0
    assert high["sayi"] == 24
    diff = regress(low, high)
    assert diff["logo_kaniti"] is False
    assert len(diff["eklenen"]) == 24
    with pytest.raises(MdormError):
        apply_rule(rows["satirlar"], None)


def test_camel_sozlesmesi_calistirilmaz():
    document = yaml.safe_load(Path("deploy/camel/keo-routes.yaml").read_text(encoding="utf-8"))
    assert document["gates"]["camelRuntime"] == "CALISTIRILMADI"
    assert document["gates"]["windowsHost"] == "YAPILMADI"
    assert document["gates"]["java"] == "KURULMADI"
    for route in document["routes"]:
        assert route["readonly"] is True
        assert route["credentials"] is None
        assert route["dlq"]


def test_gece_penceresi_yoksa_kapanir():
    from mdorm.cli import main

    assert main(["jobs", "night"]) == 2
    assert main(["jobs", "night", "--window-minutes", "5"]) == 0


@pytest.fixture
def live_server():
    port = 18771
    env = os.environ.copy()
    env["MDORM_PORT"] = str(port)
    env["MDORM_HOST"] = "127.0.0.1"
    proc = subprocess.Popen([sys.executable, "-m", "mdorm.cli", "serve"], env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(40):
            try:
                if httpx.get(base + "/v1/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.25)
        else:
            raise RuntimeError("sunucu kalkmadı")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_yuk_olcum_alanlari(live_server):
    report = benchmark(live_server, 1.0)
    assert report["spec"]["p95_ms"] == 300
    assert report["spec"]["dakika"] == 10000
    assert report["p95_sonuc"] in {"PASS", "FAIL"}
    assert report["hiz_sonuc"] in {"PASS", "FAIL"}
    assert report["sla_iddiasi"] is False
    sample = Path(tempfile.gettempdir()) / "mdorm-load-sample.json"
    sample.write_text(json.dumps(report), encoding="utf-8")
