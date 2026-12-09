"""Gerçek HTTP. TestClient değildir."""

import os
import tempfile
import time
from pathlib import Path

import httpx
import pytest

from mdorm.grants import bilet_dosyaya, bilet_kur_sahip, bilet_uret
from mdorm.validators import sentetik_vkn


@pytest.fixture
def live_base(clean):
    port = 18765
    bilet = bilet_uret()
    dosya = Path(tempfile.mkdtemp(prefix="mdorm-canli-")) / "karar.bilet"
    bilet_dosyaya(dosya, bilet)
    bilet_kur_sahip(os.environ["MDORM_DATABASE_URL_OWNER"], bilet)
    env = os.environ.copy()
    env["MDORM_PORT"] = str(port)
    env["MDORM_HOST"] = "127.0.0.1"
    env["MDORM_KARAR_BILET_DOSYA"] = str(dosya)
    import subprocess
    import sys

    proc = subprocess.Popen([sys.executable, "-m", "mdorm.cli", "serve"], env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(40):
            try:
                response = httpx.get(base + "/v1/health", timeout=0.5)
                if response.status_code == 200:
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


def test_canli_http_saglik_ve_sektor_yalitimi(live_base):
    with httpx.Client(base_url=live_base, timeout=10) as client:
        health = client.get("/v1/health")
        assert health.status_code == 200
        assert health.json()["surum"].startswith("0.1.")
        assert health.json()["ortam"] == "DEV"
        login = client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
        assert login.status_code in {200, 303}
        opened = client.post(
            "/v1/change-requests",
            headers={"Idempotency-Key": "canli-1"},
            json={
                "entity_type": "party",
                "change_type": 2,
                "channel": "UYGULAMA",
                "source": "KULLANICI",
                "payload": {
                    "party_type": "TUZEL",
                    "title_raw": "Canlı Hat Sanayi Limited Şirketi",
                    "country": "TR",
                    "data_class": "IC",
                    "scope_firma": ["702"],
                    "scope_sektor": ["04"],
                    "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                    "valid_from": "2026-01-01",
                },
            },
        )
        assert opened.status_code == 201, opened.text
        other = httpx.Client(base_url=live_base, timeout=10)
        other.post("/giris", data={"position_code": "POZ-MDM-UZMAN-02"})
        hidden = other.get("/v1/parties", params={"q": "Canlı Hat"})
        assert hidden.status_code == 200
        assert hidden.json()["items"] == []
        other.close()
