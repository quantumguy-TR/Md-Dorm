"""Sentetik FATURA_ONAY altın vakası. Eşik kodda yok; veri kümesinden okunur.

Bantlar iç içe olduğu için vuruş politikası açıkça FIRST'tir. UNIQUE değildir.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from mdorm.errors import MdormError
from mdorm.jdmsec import build_decision_table
from mdorm.security import Principal
from sqlalchemy import text
from sqlalchemy.orm import Session

RULE_ID = "FATURA-ONAY-SENTETIK"


def load_dataset(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("etiket") != "SENTETIK" or data.get("uretim_varsayilani") is not False:
        raise MdormError("SENTETIK", "Veri kümesi SENTETIK ve üretim varsayılanı değil olarak işaretli olmalıdır.", 422)
    params = data.get("parametreler") or []
    if len(params) < 2:
        raise MdormError("SENTETIK", "Örnek eşik parametreleri veri kümesinde yok.", 422)
    return data


def save_example_parameter(session: Session, principal: Principal, code: str, value, note: str) -> dict:
    if not principal.has("KURAL_SAHIBI") and not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "Örnek parametreyi kural sahibi veya platform yazar.", 403)
    if not str(code).startswith("PRM-SENTETIK-"):
        raise MdormError("PARAMETRE", "Yalnız PRM-SENTETIK- önekli örnek parametre yazılır.", 422)
    if code in {"PRM-MDM-02", "PRM-PAY-04", "PRM-MDM-04"}:
        raise MdormError("PARAMETRE", "Üretim parametresine değer yazılmaz.", 403)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise MdormError("PARAMETRE", "Örnek eşik veri kümesindeki pozitif sayıdır.", 422)
    exists = session.execute(text("SELECT 1 FROM example_parameter WHERE code = :code"), {"code": code}).scalar()
    if exists:
        raise MdormError("PARAMETRE", "Örnek parametre zaten var. Sessizce korunmaz.", 409)
    session.execute(
        text(
            """
            INSERT INTO example_parameter (code, value, note, example, created_by, status)
            VALUES (:code, CAST(:value AS jsonb), :note, true, :actor, 'TASLAK')
            """
        ),
        {"code": code, "value": json.dumps(value), "note": note, "actor": principal.sub},
    )
    return {"kod": code, "deger": value, "example": True, "durum": "TASLAK"}


def approve_example_parameter(session: Session, principal: Principal, code: str) -> dict:
    if not principal.has("BAGIMSIZ_GOZDEN_GECIREN"):
        raise MdormError("YETKI", "Örnek parametreyi bağımsız gözden geçiren onaylar.", 403)
    row = session.execute(text("SELECT created_by, status, value FROM example_parameter WHERE code = :code"), {"code": code}).one_or_none()
    if row is None:
        raise MdormError("PARAMETRE", "Örnek parametre yok.", 404)
    if principal.sub == row.created_by:
        raise MdormError("DORT_GOZ", "Örnek parametreyi yazan onaylayamaz.", 403)
    session.execute(
        text("UPDATE example_parameter SET status = 'ONAYLI', approved_by = :actor WHERE code = :code"),
        {"actor": principal.sub, "code": code},
    )
    return {"kod": code, "durum": "ONAYLI", "deger": row.value}


def thresholds(session: Session) -> tuple[float, float]:
    rows = {
        row.code: row.value
        for row in session.execute(
            text(
                """
                SELECT code, value FROM example_parameter
                WHERE status = 'ONAYLI'
                  AND code IN ('PRM-SENTETIK-FATURA-UST', 'PRM-SENTETIK-FATURA-UYARI')
                """
            )
        )
    }
    if "PRM-SENTETIK-FATURA-UST" not in rows or "PRM-SENTETIK-FATURA-UYARI" not in rows:
        raise MdormError("PARAMETRE_YAPILANDIRILMADI", "Sentetik fatura eşikleri yok. Üretim eşiği uydurulmadı.", 409)
    upper = float(rows["PRM-SENTETIK-FATURA-UST"])
    warn = float(rows["PRM-SENTETIK-FATURA-UYARI"])
    if not upper > warn:
        raise MdormError("PARAMETRE", "Üst eşik uyarı eşiğinden büyük olmalıdır.", 422)
    return upper, warn


def rule_body(upper: float, warn: float) -> dict:
    return {
        "rule_id": RULE_ID,
        "family": "R-SENTETIK",
        "title": "SENTETIK fatura onay merdiveni. Üretim eşiği değildir.",
        "decision_key": "FATURA_ONAY",
        "event": "fatura",
        "source_type": "YONETISIM_KARARI",
        "source_ref": "PRM-SENTETIK-FATURA",
        "layer": "GRUP",
        "inputs": ["tutar_tl"],
        "field": "tutar_tl",
        "rows": [
            {"when": f"> {upper:g}", "sonuc": "UST_YETKI", "gerekce": "SENTETIK ust esik"},
            {"when": f"> {warn:g}", "sonuc": "UYARI", "gerekce": "SENTETIK uyari esigi"},
            {"when": ">= 0", "sonuc": "TEMIZ", "gerekce": "SENTETIK esik alti"},
        ],
        "declared_outcome": "UYARI",
        "mode": "GOLGE",
        "fail_policy": "CLOSED",
        "hit_policy": "FIRST",
        "shadow_note": "SENTETIK merdiven. Ust satir alt satiri goler. Uretim esigi degildir.",
        "valid_from": "2026-11-08",
        "tests": [
            {"kind": "GECEN", "facts": {"tutar_tl": 10}, "expect_outcome": "TEMIZ"},
            {"kind": "TAKILAN", "facts": {"tutar_tl": upper + 1}, "expect_outcome": "UST_YETKI"},
            {"kind": "SINIR", "facts": {}, "expect_outcome": "BILGI_EKSIK"},
        ],
    }


def graph_for(upper: float, warn: float) -> dict:
    body = rule_body(upper, warn)
    return build_decision_table(body["field"], body["rows"])


def publish_http(base_url: str, dataset_path: Path) -> dict:
    data = load_dataset(dataset_path)
    with httpx.Client(base_url=base_url, timeout=30) as client:
        _login(client, "POZ-KURAL-YAZAR-01")
        for item in data["parametreler"]:
            response = client.post(
                "/v1/example-parameters",
                headers={"Idempotency-Key": "ornek-" + item["kod"]},
                json={"kod": item["kod"], "deger": item["deger"], "not": item["not"]},
            )
            if response.status_code not in {200, 201, 409}:
                raise MdormError("PARAMETRE", response.text, response.status_code)
        _login(client, "POZ-KURAL-ONAY-01")
        for item in data["parametreler"]:
            approved = client.post(f"/v1/example-parameters/{item['kod']}/approve", headers={"Idempotency-Key": "onay-" + item["kod"]})
            if approved.status_code not in {200, 409}:
                raise MdormError("PARAMETRE", approved.text, approved.status_code)
        _login(client, "POZ-KURAL-YAZAR-01")
        upper = float(next(item["deger"] for item in data["parametreler"] if item["kod"].endswith("UST")))
        warn = float(next(item["deger"] for item in data["parametreler"] if item["kod"].endswith("UYARI")))
        created = client.post("/v1/rules", headers={"Idempotency-Key": "kural-fatura-sentetik"}, json=rule_body(upper, warn))
        if created.status_code == 409 and created.json().get("kod") == "KURAL_VAR":
            return {"durum": "ZATEN_VAR", "rule_id": RULE_ID, "ust": upper, "uyari": warn}
        if created.status_code != 201:
            raise MdormError("KURAL", created.text, created.status_code)
        for step in ("tests", "simulate", "submit"):
            done = client.post(f"/v1/rules/{RULE_ID}/{step}", headers={"Idempotency-Key": f"kural-{step}"})
            if done.status_code != 200:
                raise MdormError("KURAL", done.text, done.status_code)
        task = done.json()["gorev"]
        _login(client, "POZ-KURAL-ONAY-01")
        approved = client.post(
            f"/v1/approvals/{task}/decision",
            headers={"Idempotency-Key": "kural-onay"},
            json={"decision": "ONAY", "reason": "sentetik altin vaka"},
        )
        if approved.status_code != 200:
            raise MdormError("ONAY", approved.text, approved.status_code)
        published = client.post(f"/v1/rules/{RULE_ID}/publish", headers={"Idempotency-Key": "kural-yayin"})
        if published.status_code != 200:
            raise MdormError("YAYIN", published.text, published.status_code)
    return {"durum": "YAYINDA_DEV_SENTETIK", "rule_id": RULE_ID, "ust": upper, "uyari": warn, "yazar": "POZ-KURAL-YAZAR-01", "onay": "POZ-KURAL-ONAY-01"}


def _login(client: httpx.Client, position: str) -> None:
    client.cookies.clear()
    response = client.post("/giris", data={"position_code": position})
    if response.status_code not in {200, 303}:
        raise MdormError("OTURUM", "Sentetik oturum açılmadı.", response.status_code)
