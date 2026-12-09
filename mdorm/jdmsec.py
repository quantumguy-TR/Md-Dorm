"""JDM doğrulayıcı. Function düğümü ve serbest kod reddedilir (G, §5.4)."""

from __future__ import annotations

import json
import re
from typing import Any

import zen

from mdorm.errors import MdormError
from mdorm.jsonutil import canonical, sha256_text

_ALLOWED = {"inputNode", "outputNode", "decisionTableNode", "switchNode", "expressionNode"}
_FORBIDDEN_TYPES = re.compile(r"function", re.IGNORECASE)


def _walk(value: Any, trail: str = "$") -> None:
    if isinstance(value, dict):
        node_type = value.get("type")
        if isinstance(node_type, str):
            if _FORBIDDEN_TYPES.search(node_type) or node_type not in _ALLOWED:
                raise MdormError(
                    "JDM_YASAK_DUGUM",
                    "JDM grafiğinde yasak veya desteklenmeyen düğüm var. Function düğümü kullanılamaz.",
                    422,
                    {"yol": trail, "tur": node_type},
                )
        for key, child in value.items():
            if key.lower() in {"javascript", "script", "sourcecode"}:
                raise MdormError("JDM_YASAK_DUGUM", "JDM grafiğinde serbest kod alanı var.", 422, {"yol": trail})
            _walk(child, f"{trail}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _walk(child, f"{trail}[{index}]")
    elif isinstance(value, str):
        _reject_call(value, trail)


def _reject_call(expression: str, trail: str) -> None:
    if _FORBIDDEN_TYPES.search(expression):
        raise MdormError("JDM_YASAK_IFADE", "İfade Function veya serbest kod içeriyor.", 422, {"yol": trail})
    depth = 0
    quote = ""
    for char in expression:
        if quote:
            if char == quote:
                quote = ""
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char == "(":
            depth += 1
    if depth:
        raise MdormError(
            "JDM_YASAK_IFADE",
            "İfade içinde işlev çağrısı yasak. Türkçe harf dönüşümü kural motoruna bırakılmaz.",
            422,
            {"yol": trail},
        )


def graph_sha256(graph: dict) -> str:
    return sha256_text(canonical(graph))


def validate_graph(graph: dict) -> str:
    if not isinstance(graph, dict) or "nodes" not in graph or "edges" not in graph:
        raise MdormError("JDM_GECERSIZ", "JDM grafiği nodes ve edges alanlarını taşımalıdır.", 422)
    _walk(graph)
    types = [node.get("type") for node in graph["nodes"] if isinstance(node, dict)]
    if "inputNode" not in types or "outputNode" not in types:
        raise MdormError("JDM_GECERSIZ", "Grafikte girdi ve çıktı düğümü zorunludur.", 422)
    content = _table_content(graph) or {}
    if content.get("explicitFirst") is True and not _explicit_first(content):
        raise MdormError("HIT_POLICY", "FIRST için gölge notu, boşluklar kırpıldıktan sonra en az 8 karakter olmalıdır.", 422)
    try:
        decision = zen.ZenEngine().create_decision(json.dumps(graph))
        decision.validate()
    except MdormError:
        raise
    except Exception as exc:
        raise MdormError("JDM_GECERSIZ", "zen-engine grafiği kabul etmedi.", 422, {"motor": str(exc)[:300]}) from exc
    return graph_sha256(graph)


def _table_content(graph: dict) -> dict | None:
    for node in graph.get("nodes") or []:
        if isinstance(node, dict) and node.get("type") == "decisionTableNode":
            return node.get("content") or {}
    return None


def _explicit_first(content: dict) -> bool:
    note = content.get("shadowNote")
    if content.get("explicitFirst") is not True or not isinstance(note, str):
        return False
    return len(note.strip()) >= 8


def evaluate_graph(graph: dict, facts: dict) -> dict:
    validate_graph(graph)
    content = _table_content(graph) or {}
    explicit = _explicit_first(content)
    working = json.loads(json.dumps(graph))
    if not explicit:
        for node in working.get("nodes") or []:
            if isinstance(node, dict) and node.get("type") == "decisionTableNode":
                node.setdefault("content", {})["hitPolicy"] = "collect"
    try:
        result = zen.ZenEngine().create_decision(json.dumps(working)).evaluate(facts)
    except Exception as exc:
        raise MdormError("KURAL_DEGERLENDIRME_HATASI", "Kural değerlendirilemedi. TEMİZ varsayılmadı.", 409, {"motor": str(exc)[:300]}) from exc
    payload = result.get("result") if isinstance(result, dict) else None
    if not explicit and isinstance(payload, list):
        if len(payload) > 1:
            raise MdormError(
                "HIT_POLICY_UNIQUE",
                "Birden fazla satır eşledi. FIRST açıkça seçilmedikçe ilk satır uygulanmaz.",
                409,
                {"sayi": len(payload)},
            )
        payload = payload[0] if payload else {}
    if not isinstance(payload, dict):
        raise MdormError("KURAL_DEGERLENDIRME_HATASI", "Kural motoru sözlük döndürmedi.", 409)
    return payload


def zen_string(value: str) -> str:
    if not re.fullmatch(r"[0-9A-Za-zÇĞİÖŞÜçğıöşü][0-9A-Za-zÇĞİÖŞÜçğıöşü ._-]{0,180}", value):
        raise MdormError("JDM_GECERSIZ", "Karar tablosu metni güvenli sözlük dışındadır.", 422)
    return "'" + value + "'"


def build_decision_table(field: str, rows: list[dict], hit_policy: str = "UNIQUE", shadow_note: str | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,40}", field):
        raise MdormError("JDM_GECERSIZ", "Girdi alan adı geçersiz.", 422)
    policy = (hit_policy or "UNIQUE").upper()
    if policy not in {"UNIQUE", "FIRST"}:
        raise MdormError("HIT_POLICY", "Yazar tablosu UNIQUE veya açık FIRST olabilir.", 422)
    if policy == "FIRST" and not (shadow_note and len(shadow_note.strip()) >= 8):
        raise MdormError("HIT_POLICY", "FIRST için gölgelenen satırların notu zorunludur. Sessiz FIRST yoktur.", 422)
    content_rows = []
    for index, row in enumerate(rows, start=1):
        when = row["when"]
        _reject_call(when, f"satir[{index}]")
        content_rows.append(
            {
                "_id": f"r{index}",
                "i1": when,
                "o1": zen_string(row["sonuc"]),
                "o2": zen_string(row["gerekce"]),
            }
        )
    return {
        "nodes": [
            {"id": "input1", "type": "inputNode", "position": {"x": 0, "y": 0}, "name": "Girdi"},
            {
                "id": "dt1",
                "type": "decisionTableNode",
                "position": {"x": 240, "y": 0},
                "name": "Karar tablosu",
                "content": {
                    "hitPolicy": "first" if policy == "FIRST" else "collect",
                    "explicitFirst": policy == "FIRST",
                    "shadowNote": shadow_note if policy == "FIRST" else None,
                    "mdormHitPolicy": policy,
                    "inputs": [{"id": "i1", "name": field, "field": field}],
                    "outputs": [
                        {"id": "o1", "name": "Sonuç", "field": "sonuc"},
                        {"id": "o2", "name": "Gerekçe", "field": "gerekce"},
                    ],
                    "rules": content_rows,
                },
            },
            {"id": "output1", "type": "outputNode", "position": {"x": 520, "y": 0}, "name": "Çıktı"},
        ],
        "edges": [
            {"id": "e1", "sourceId": "input1", "targetId": "dt1"},
            {"id": "e2", "sourceId": "dt1", "targetId": "output1"},
        ],
    }
