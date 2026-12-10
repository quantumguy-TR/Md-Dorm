"""İşlem anı kararı. MDM-F-031 MDM-F-035. Kesinti politikası varsayılmaz."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from mdorm.auditlog import append_trace
from mdorm.constants import LAYER_RANK, SEVERITY
from mdorm.errors import MdormError
from mdorm.party import _new_id
from mdorm.rulebook import effective_rules, latest_ruleset
from mdorm.jdmsec import evaluate_graph
from mdorm.security import Principal


def decide_one(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str, env: str) -> dict:
    if not principal.can_decide():
        raise MdormError("YETKI", "Karar çağrısı bu rol için kapalıdır. İç denetim izi okur, yazmaz.", 403)
    from mdorm.ilerleme import _OKUMA

    # SVC_NEXUS okuma rolü taşımaz ama karar çağırır (DECIDE_ROLES, tasarım paketi N-01…N-16).
    # 0.1.117 ile gelen okuma kapısı Nexus'un her çağrısını YETKI engeline çeviriyordu.
    if not principal.has("SVC_NEXUS") and not any(principal.has(rol) for rol in _OKUMA):
        return _okuma_engel(session, principal, body, now, correlation_id)
    if body.get("mode_override"):
        raise MdormError("MOD_OVERRIDE", "Çağıran sistem kip değiştiremez.", 422)
    context = body.get("context") or {}
    facts = body.get("facts") or {}
    transaction = body.get("transaction") or {}
    if not transaction.get("ref"):
        raise MdormError("ISLEM", "İşlem referansı zorunludur.", 422)
    ruleset = latest_ruleset(session)
    candidates = []
    for rule in effective_rules(session):
        if rule["decision_key"] != body["decision_key"]:
            continue
        if rule.get("simulation_kind") == "SENTETIK_DEV" and env != "DEV":
            continue
        candidates.append(rule)
    missing: list[str] = []
    fired: list[dict] = []
    for rule in candidates:
        scope_state = _scope_state(rule["scope"], context)
        if scope_state == "hayir":
            continue
        if scope_state == "bilinmiyor":
            missing.append("kapsam")
            continue
        absent = [name for name in rule["inputs"] if name not in facts or facts[name] is None]
        if absent:
            missing.extend(absent)
            continue
        result = evaluate_graph(rule["graph"], facts)
        outcome = str(result.get("sonuc") or "BILGI_EKSIK")
        if outcome not in SEVERITY and outcome != "BILGI_EKSIK":
            raise MdormError("SONUC", "Kural belgedeki sonuç türlerinden birini döndürmedi.", 409)
        fired.append(
            {
                "rule_id": rule["rule_id"],
                "version": rule["version"],
                "outcome": outcome,
                "reason": result.get("gerekce") or rule["sentence"],
                "source": rule["source"],
                "layer": rule["layer"],
                "mode": rule["mode"],
                "fail_policy": rule["fail_policy"],
            }
        )
    if not candidates or (not fired and not missing):
        outcome = "KURAL_YOK"
        mode = "YOK"
        fired_out: list[dict] = []
    elif missing:
        outcome = "BILGI_EKSIK"
        mode = "YOK"
        fired_out = fired
    else:
        winner = max(fired, key=lambda item: (SEVERITY[item["outcome"]], LAYER_RANK[item["layer"]]))
        outcome = winner["outcome"]
        mode = winner["mode"]
        fired_out = fired
    party_id = facts.get("altin_party_id")
    islem = facts.get("altin_islem")
    if party_id and islem:
        from decimal import Decimal

        from mdorm.ilerleme import kapi_karari

        tutar = facts.get("altin_tutar")
        try:
            kapi = kapi_karari(
                session,
                str(party_id),
                str(islem),
                str(facts.get("altin_kanal") or ""),
                None if tutar is None else Decimal(str(tutar)),
                facts.get("altin_para"),
                facts.get("altin_sirket"),
                now,
                principal,
            )
        except MdormError as exc:
            if exc.kod not in {"YOK", "KAPSAM", "YETKI"}:
                raise
            kapi = {"uygun": False, "kod": exc.kod, "durum": None}
        if not kapi["uygun"]:
            outcome = "KESIN_ENGEL"
            mode = "KESIN"
            fired_out = list(fired_out) + [
                {
                    "rule_id": "ALTIN_YASAM",
                    "version": 1,
                    "outcome": "KESIN_ENGEL",
                    "reason": kapi["kod"],
                    "source": "YONETISIM_KARARI",
                    "layer": "GRUP",
                    "mode": "KESIN",
                    "fail_policy": "DURDUR",
                }
            ]
    decision_id = _new_id()
    trace_input = {"decision_key": body["decision_key"], "transaction": transaction, "context": context, "facts": facts}
    append_trace(
        session,
        {
            "id": decision_id,
            "decided_at": now,
            "decision_key": body["decision_key"],
            "ruleset_version": ruleset,
            "caller": principal.sub,
            "caller_position_code": principal.position_code,
            "transaction_ref": transaction["ref"],
            "correlation_id": correlation_id,
            "input": trace_input,
            "outcome": outcome,
            "fired": fired_out,
            "mode": mode,
        },
    )
    return {
        "decision_id": decision_id,
        "outcome": outcome,
        "effective_mode": mode,
        "ruleset_version": ruleset,
        "fired": fired_out,
        "missing_facts": sorted(set(missing)),
        "data_trust": {
            "durum": "YAPILANDIRILMADI",
            "mesaj": "Kalite ağırlığı ve eşiği için parametre kataloğu ekte yok. Skor uydurulmadı.",
        },
        "correlation_id": correlation_id,
        "uygulama_notu": _note(outcome, mode),
    }


def _okuma_engel(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str) -> dict:
    transaction = body.get("transaction") or {}
    if not transaction.get("ref"):
        raise MdormError("ISLEM", "İşlem referansı zorunludur.", 422)
    ruleset = latest_ruleset(session)
    outcome = "KESIN_ENGEL"
    mode = "KESIN"
    fired_out = [
        {
            "rule_id": "ALTIN_YASAM",
            "version": 1,
            "outcome": "KESIN_ENGEL",
            "reason": "YETKI",
            "source": "YONETISIM_KARARI",
            "layer": "GRUP",
            "mode": "KESIN",
            "fail_policy": "DURDUR",
        }
    ]
    decision_id = _new_id()
    append_trace(
        session,
        {
            "id": decision_id,
            "decided_at": now,
            "decision_key": body.get("decision_key") or "OKUMA",
            "ruleset_version": ruleset,
            "caller": principal.sub,
            "caller_position_code": principal.position_code,
            "transaction_ref": transaction["ref"],
            "correlation_id": correlation_id,
            "input": {"decision_key": body.get("decision_key"), "transaction": transaction, "context": body.get("context") or {}, "facts": body.get("facts") or {}},
            "outcome": outcome,
            "fired": fired_out,
            "mode": mode,
        },
    )
    return {
        "decision_id": decision_id,
        "outcome": outcome,
        "effective_mode": mode,
        "ruleset_version": ruleset,
        "fired": fired_out,
        "missing_facts": [],
        "data_trust": {
            "durum": "YAPILANDIRILMADI",
            "mesaj": "Kalite ağırlığı ve eşiği için parametre kataloğu ekte yok. Skor uydurulmadı.",
        },
        "correlation_id": correlation_id,
        "uygulama_notu": _note(outcome, mode),
    }


def decide_batch(session, principal, calls: list[dict], now: datetime, correlation_id: str, env: str) -> dict:
    if not calls or len(calls) > 50:
        raise MdormError("TOPLU", "Toplu karar 1 ile 50 çağrı arasında olmalıdır. Yük testi bu uçla yapılmaz.", 422)
    return {"sonuclar": [decide_one(session, principal, call, now, correlation_id, env) for call in calls]}


def _scope_state(scope: dict, context: dict) -> str:
    for axis in ("firma", "sektor", "birim"):
        required = scope.get(axis) or []
        if not required:
            continue
        value = context.get(axis)
        if value in (None, ""):
            return "bilinmiyor"
        if value not in required:
            return "hayir"
    return "evet"


def _note(outcome: str, mode: str) -> str:
    if outcome == "KURAL_YOK":
        return "Yürürlükte kural yok. TEMİZ varsayılmadı."
    if outcome == "BILGI_EKSIK":
        return "Gerekli girdi eksik. Yanlış alarm üretilmedi."
    if mode == "GOLGE":
        return "Gölge kip. Çağıran sistem sonucu uygulamaz, yalnız kaydeder."
    if mode == "UYARI":
        return "Uyarı kipi. Kullanıcıya gösterilir."
    if mode == "KESIN":
        return "Kesin kip. KESIN_ENGEL işlemi durdurur."
    return "Sonuç kaydedildi."
