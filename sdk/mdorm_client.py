"""İnce decide istemcisi.

Servis yoksa TEMİZ veya engel uydurmaz. Kesinti politikası (A-05) yapılandırılmamıştır.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class ServisErisilemedi(RuntimeError):
    pass


class MdormClient:
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.ruleset_version: str | None = None

    def decide(self, body: dict, idempotency_key: str) -> dict:
        request = urllib.request.Request(
            self.base_url + "/v1/decide",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Idempotency-Key": idempotency_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise ServisErisilemedi("MDORM erişilemedi. Sonuç uydurulmadı.") from exc
        self.ruleset_version = payload.get("ruleset_version")
        return payload

    def anaveri_olustur(self, kaynak: str, body: dict, idempotency_key: str) -> dict:
        return self._json("POST", f"/v1/anaveri/{kaynak}", body, idempotency_key)

    def anaveri_liste(self, kaynak: str) -> dict:
        return self._json("GET", f"/v1/anaveri/{kaynak}", None, None)

    def _json(self, method: str, path: str, body: dict | None, idempotency_key: str | None) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise ServisErisilemedi("MDORM erişilemedi. Sonuç uydurulmadı.") from exc
