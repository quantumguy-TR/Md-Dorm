"""0.1.93: Nexus 1.15.1 okuma kimliği, dikey ve kural önerisi. Canlı Nexus çağrısı yok."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from sqlalchemy import text

from mdorm.clmprep import nexus_propose
from mdorm.config import get_settings
from mdorm.constants import NEXUS_SURUM
from mdorm.errors import ConfigError, MdormError
from mdorm.nexusclient import NexusClient
from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_tckn
from tests.test_anaveri_hukuk import headers
from tests.test_clm_taraf import _apply_secret_acl

ANAHTAR = "sentetik-nexus-anahtar"
KARAR = "abc123def456"
TCKN = sentetik_tckn()


def _server():
    class Handler(BaseHTTPRequestHandler):
        seen = []

        def do_GET(self):
            Handler.seen.append({"yol": self.path, "baslik": {k.lower(): v for k, v in self.headers.items()}})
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
    return server, Handler


def test_nexus_anahtar_basligi_ve_sirlari_yazmaz(tmp_path, monkeypatch):
    assert NEXUS_SURUM == "1.15.1"
    with pytest.raises(MdormError) as blocked:
        NexusClient("http://127.0.0.1:8800", key=ANAHTAR)
    assert blocked.value.status == 403 and ANAHTAR not in str(blocked.value)
    server, handler = _server()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        client = NexusClient(base, key=ANAHTAR, correlation_id="corr-nexus-093")
        body = client.read("/api/decisions/" + KARAR)
        assert body["yazma"] is False
        health = client.read("/health")
        assert health["ok"] is True
        with pytest.raises(MdormError) as bad:
            client.read("/api/decisions/ULIDDEGERDEGIL")
        assert bad.value.status == 422 and bad.value.kod == "BICIM"
        with pytest.raises(MdormError):
            client.read("/v1/decisions")
        with pytest.raises(MdormError):
            client.write("/api/decisions", {})
    finally:
        server.shutdown()
    assert handler.seen[0]["baslik"].get("x-nexus-key") == ANAHTAR
    assert handler.seen[0]["baslik"].get("x-correlation-id") == "corr-nexus-093"
    assert all(ANAHTAR not in row["yol"] for row in handler.seen)
    assert ANAHTAR not in str(client.kayitlar)
    path = tmp_path / "nexus.key"
    path.write_text("token=" + ANAHTAR + "\n", encoding="ascii")
    _apply_secret_acl(path, private=True)
    get_settings.cache_clear()
    monkeypatch.setenv("MDORM_NEXUS_KEY_FILE", str(path))
    monkeypatch.delenv("MDORM_NEXUS_KEY", raising=False)
    try:
        loaded = NexusClient(base, correlation_id="corr-dosya")
        assert loaded._anahtar() == ANAHTAR
        open_path = tmp_path / "acik.key"
        open_path.write_text("token=" + ANAHTAR + "\n", encoding="ascii")
        open_path.chmod(0o644)
        get_settings.cache_clear()
        monkeypatch.setenv("MDORM_NEXUS_KEY_FILE", str(open_path))
        with pytest.raises(ConfigError) as acl:
            NexusClient(base)._anahtar()
        assert ANAHTAR not in str(acl.value)
    finally:
        get_settings.cache_clear()


def test_grup_dikeyi_bos_ve_muhasebe_notu(client):
    rows = client.get("/v1/refdata/sectors", headers=headers(client, "POZ-MDM-UZMAN-01")).json()["items"]
    by_code = {row["code"]: row for row in rows}
    for code in ("07", "09", "90"):
        assert by_code[code]["nexus_vertical"] is None
    assert by_code["09"]["logo_firm_note"] == "Muhasebe teyidi bekliyor"
    assert by_code["01"]["nexus_vertical"] == "akaryakit"
    assert all(row["nexus_vertical"] != "grup" for row in rows)
    assert nexus_propose(fixture_principal(), {"golge": True, "kesinti": True, "correlation_id": "c1"})["uygulandi"] is False


def fixture_principal():
    from mdorm.security import Principal

    raw = fixture_by_position("POZ-SVC-NEXUS")
    return Principal(raw["sub"], raw["position_code"], raw["position_title"], tuple(raw["roles"]), tuple(raw["sektor"]), tuple(raw["firma"]))


def _oneri(karar=KARAR, kkdm="paket serbest metin", **extra):
    body = {"eylem": "ONERI", "karar_id": karar, "kkdm_package_id": kkdm, "baslik": "Sentetik izleme", "tckn": TCKN}
    body.update(extra)
    return body


def test_kural_onerisi_onay_yayin_ve_iz(client):
    nexus = headers(client, "POZ-SVC-NEXUS")
    denied = client.post("/v1/rule-requests", headers=headers(client, "POZ-MDM-UZMAN-01"), json=_oneri())
    assert denied.status_code == 403 and denied.json()["kod"] == "YETKI"
    publish = client.post("/v1/rules/YOK/publish", headers=headers(client, "POZ-SVC-NEXUS"))
    assert publish.status_code == 403 and publish.json()["kod"] == "NEXUS_YAZMA"
    write = client.post("/v1/rule-requests", headers=headers(client, "POZ-SVC-NEXUS"), json=_oneri(eylem="YAYIN"))
    assert write.status_code == 403 and write.json()["kod"] == "NEXUS_YAZMA"
    ulid = client.post("/v1/rule-requests", headers=headers(client, "POZ-SVC-NEXUS"), json=_oneri(karar="01ARZ3NDEKTSV4RRFFQ69G5FAV"))
    assert ulid.status_code == 422 and ulid.json()["kod"] == "BICIM"
    key = nexus["Idempotency-Key"]
    created = client.post(
        "/v1/rule-requests",
        headers={**nexus, "X-Correlation-Id": "corr-kural-093"},
        json=_oneri(),
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["status"] == "ONAY_BEKLIYOR" and payload["kaynak"] == "NEXUS_ONERI" and payload["yazma"] is False
    assert payload["kkdm_package_id"] == "paket serbest metin"
    assert payload["karar_id"] == KARAR
    assert created.headers["x-correlation-id"] == "corr-kural-093"
    assert TCKN not in created.text
    replay = client.post(
        "/v1/rule-requests",
        headers={**nexus, "X-Correlation-Id": "corr-kural-093"},
        json=_oneri(),
    )
    assert replay.status_code == 201 and replay.headers.get("idempotent-replay") == "true"
    assert replay.json()["id"] == payload["id"]
    clash = client.post(
        "/v1/rule-requests",
        headers={**nexus, "Idempotency-Key": key},
        json=_oneri(kkdm="baska metin"),
    )
    assert clash.status_code == 409 and clash.json()["kod"] == "IDEMPOTENCY_CATISMA"
    duplicate = client.post(
        "/v1/rule-requests",
        headers=headers(client, "POZ-SVC-NEXUS"),
        json=_oneri(),
    )
    assert duplicate.status_code == 409 and duplicate.json()["kod"] == "BRM18_002"
    with client.app.state.session_factory() as session:
        detail = " ".join(session.execute(text("SELECT coalesce(detail::text,'') FROM audit_log WHERE action = 'NEXUS_KURAL_ONERISI'")).scalars().all())
    assert "corr-kural-093" in detail and "kkdm_package_id" in detail and TCKN not in detail and ANAHTAR not in detail
