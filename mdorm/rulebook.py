"""Kural taslağı, ayrı onay, sentetik yayın ve geri alma.

MDM-F-031 MDM-F-032 MDM-F-034 MDM-F-035
12 aylık Logo simülasyonu yoktur. DEV yayını YAYINDA_DEV_SENTETIK olarak işaretlenir.
"""

from __future__ import annotations

import re
from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.constants import EVENTS, LAYER_RANK, OUTCOMES, SOURCE_TYPES
from mdorm.errors import MdormError
from mdorm.jdmsec import build_decision_table, evaluate_graph, graph_sha256, validate_graph
from mdorm.party import _new_id, _outbox, require_topic
from mdorm.security import Principal

_RULE_ID = re.compile(r"^[A-Z0-9][A-Z0-9._-]{2,48}$")
_DEV_STATUS = "YAYINDA_DEV_SENTETIK"


def create_rule(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not isinstance(body, dict) or "rule_id" not in body:
        raise MdormError("BICIM", "Gövde eksik.", 422)
    if not principal.has("KURAL_SAHIBI"):
        raise MdormError("YETKI", "Kural taslağını kural sahibi açar.", 403)
    rule_id = body["rule_id"]
    if not _RULE_ID.fullmatch(rule_id):
        raise MdormError("KURAL_KIMLIGI", "Kural kimliği büyük harf, rakam, nokta veya alt çizgi olmalıdır.", 422)
    if session.execute(text("SELECT 1 FROM rule_definition WHERE rule_id = :id"), {"id": rule_id}).scalar():
        raise MdormError("KURAL_VAR", "Bu kural kimliği var. Yeni sürüm ucunu kullanın.", 409)
    definition = _definition(body, principal, version=1)
    _insert_definition(session, definition, now)
    _replace_tests(session, rule_id, 1, body.get("tests") or [])
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="KURAL_TASLAGI",
        object_ref=f"rule:{rule_id}",
        detail={"version": 1},
    )
    return {"rule_id": rule_id, "version": 1, "status": "TASLAK", "cumle": definition["sentence"]}


def _definition(body: dict, principal: Principal, version: int) -> dict:
    if body.get("event") not in EVENTS:
        raise MdormError("OLAY", "Olay sınıfı tasarım paketindeki listede yok.", 422)
    if body.get("declared_outcome") not in OUTCOMES or body["declared_outcome"] == "BILGI_EKSIK":
        raise MdormError("SONUC", "İlan edilen sonuç, birleşme sırasındaki sonuçlardan biri olmalıdır.", 422)
    if body.get("layer") not in LAYER_RANK:
        raise MdormError("KATMAN", "Katman SOZLESME, IS_KOLU veya GRUP olmalıdır.", 422)
    source_type = body.get("source_type")
    if source_type not in SOURCE_TYPES:
        raise MdormError("KAYNAK", "Kural kaynağı geçersiz.", 422)
    if not str(body.get("source_ref") or "").strip():
        raise MdormError("KAYNAK", "Kaynak referansı olmadan kural açılmaz.", 422)
    if source_type == "SOZLESME" and not (body.get("clause") and body.get("quote_sha256") and body.get("doc_version")):
        raise MdormError("SOZLESME_KAYNAGI", "Sözleşme kuralında madde, alıntı özeti ve belge sürümü zorunludur.", 422)
    if source_type == "KKDM_ONERISI" and not body.get("kkdm_package_id"):
        raise MdormError("KKDM", "KKDM önerisi karar paketi kimliği olmadan açılmaz.", 422)
    if body.get("visibility", "STANDART") == "SOZLESME_YETKILI":
        require_topic("Sözleşme yetkilisi pozisyon listesi")
    if body.get("visibility", "STANDART") != "STANDART":
        raise MdormError("GORUNURLUK", "Görünürlük STANDART veya SOZLESME_YETKILI olabilir.", 422)
    mode = body.get("mode")
    if mode != "GOLGE":
        require_topic("Gölge/uyarı ölçüm penceresi ve yanlış engel eşiği (YK-10, A-06)")
    fail_policy = body.get("fail_policy")
    if fail_policy not in {"CLOSED", "OPEN"}:
        raise MdormError("FAIL_POLICY_YOK", "fail_policy bu kural için açıkça CLOSED veya OPEN seçilmelidir. Varsayılan atanmaz.", 422)
    inputs = body.get("inputs") or []
    if not inputs or not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,40}", item) for item in inputs):
        raise MdormError("GIRDI", "Kural girdileri adlandırılmalıdır.", 422)
    graph = body["graph"]
    digest = validate_graph(graph)
    valid_from = body.get("valid_from")
    if not valid_from:
        raise MdormError("TARIH", "Yürürlük başlangıcı zorunludur.", 422)
    source = {
        "type": source_type,
        "ref": body["source_ref"],
        "clause": body.get("clause"),
        "quote_sha256": body.get("quote_sha256"),
        "doc_version": body.get("doc_version"),
    }
    scope = {
        "firma": body.get("scope_firma") or [],
        "sektor": body.get("scope_sektor") or [],
        "birim": body.get("scope_birim") or [],
    }
    return {
        "rule_id": body["rule_id"],
        "version": version,
        "family": body["family"],
        "title": body["title"],
        "decision_key": body["decision_key"],
        "event": body["event"],
        "owner_position_code": principal.position_code,
        "source": source,
        "scope": scope,
        "layer": body["layer"],
        "inputs": inputs,
        "graph": graph,
        "graph_sha256": digest,
        "declared_outcome": body["declared_outcome"],
        "mode": mode,
        "fail_policy": fail_policy,
        "valid_from": valid_from,
        "valid_to": body.get("valid_to"),
        "status": "TASLAK",
        "visibility": "STANDART",
        "author_subject": principal.sub,
        "author_position_code": principal.position_code,
        "sentence": _sentence(body["decision_key"], inputs, graph, body["declared_outcome"], mode),
        "kkdm_package_id": body.get("kkdm_package_id"),
    }


def _sentence(decision_key: str, inputs: list[str], graph: dict, outcome: str, mode: str) -> str:
    bits = [f"{decision_key} işleminde {', '.join(inputs)} girdileri değerlendirilir."]
    for node in graph.get("nodes") or []:
        if node.get("type") != "decisionTableNode":
            continue
        for rule in node.get("content", {}).get("rules") or []:
            bits.append(f"Koşul {rule.get('i1')} ise sonuç {rule.get('o1')} olur.")
    bits.append(f"İlan edilen sonuç {outcome}; kip {mode}. İş kullanıcısı bu cümleyi onaylar.")
    return " ".join(bits)


def _insert_definition(session, definition: dict, now: datetime) -> None:
    session.execute(
        text(
            """
            INSERT INTO rule_definition (
              rule_id, version, family, title, decision_key, event, owner_position_code, source, scope,
              layer, inputs, graph, graph_sha256, declared_outcome, mode, fail_policy, valid_from, valid_to,
              status, visibility, author_subject, author_position_code, sentence, kkdm_package_id, created_at, updated_at
            ) VALUES (
              :rule_id, :version, :family, :title, :decision_key, :event, :owner_position_code, :source, :scope,
              :layer, :inputs, :graph, :graph_sha256, :declared_outcome, :mode, :fail_policy, :valid_from, :valid_to,
              :status, :visibility, :author_subject, :author_position_code, :sentence, :kkdm_package_id, :now, :now
            )
            """
        ),
        {**definition, "source": Jsonb(definition["source"]), "scope": Jsonb(definition["scope"]), "inputs": Jsonb(definition["inputs"]), "graph": Jsonb(definition["graph"]), "now": now},
    )


def _replace_tests(session, rule_id: str, version: int, tests: list[dict]) -> None:
    for item in tests:
        if item.get("kind") not in {"GECEN", "TAKILAN", "SINIR"}:
            raise MdormError("TEST", "Test türü GECEN, TAKILAN veya SINIR olmalıdır.", 422)
        if item.get("expect_outcome") not in OUTCOMES:
            raise MdormError("TEST", "Beklenen sonuç geçersiz.", 422)
        session.execute(
            text(
                """
                INSERT INTO rule_test_case (id, rule_id, version, name, kind, facts, expect_outcome)
                VALUES (:id, :rule_id, :version, :name, :kind, :facts, :expect_outcome)
                ON CONFLICT (rule_id, version, kind)
                DO UPDATE SET name = EXCLUDED.name, facts = EXCLUDED.facts, expect_outcome = EXCLUDED.expect_outcome,
                              last_passed = NULL, last_detail = NULL
                """
            ),
            {
                "id": _new_id(),
                "rule_id": rule_id,
                "version": version,
                "name": item.get("name") or item["kind"],
                "kind": item["kind"],
                "facts": Jsonb(item.get("facts") or {}),
                "expect_outcome": item["expect_outcome"],
            },
        )


def run_tests(session: Session, principal: Principal, rule_id: str, now: datetime) -> dict:
    rule = _editable(session, principal, rule_id)
    cases = session.execute(
        text("SELECT * FROM rule_test_case WHERE rule_id = :id AND version = :version"),
        {"id": rule_id, "version": rule["version"]},
    ).mappings().all()
    if len({row["kind"] for row in cases}) < 3:
        raise MdormError("TEST", "En az bir geçen, bir takılan ve bir sınır vakası gerekir.", 422)
    results = []
    for case in cases:
        actual = _evaluate_outcome(rule["graph"], rule["inputs"], case["facts"])
        passed = actual == case["expect_outcome"]
        session.execute(
            text("UPDATE rule_test_case SET last_passed = :passed, last_detail = :detail WHERE id = :id"),
            {"passed": passed, "detail": Jsonb({"gerceklesen": actual}), "id": case["id"]},
        )
        results.append({"kind": case["kind"], "beklenen": case["expect_outcome"], "gerceklesen": actual, "gecti": passed})
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_TEST", object_ref=f"rule:{rule_id}", detail={"sonuclar": results})
    return {"rule_id": rule_id, "sonuclar": results, "hepsi_gecti": all(item["gecti"] for item in results)}


def simulate(session: Session, principal: Principal, rule_id: str, now: datetime) -> dict:
    rule = _editable(session, principal, rule_id)
    cases = session.execute(
        text("SELECT facts, expect_outcome, last_passed FROM rule_test_case WHERE rule_id = :id AND version = :version"),
        {"id": rule_id, "version": rule["version"]},
    ).mappings().all()
    if not cases or any(row["last_passed"] is not True for row in cases):
        raise MdormError("TEST", "Simülasyondan önce test vakaları geçmelidir.", 409)
    fired = []
    for case in cases:
        fired.append(_evaluate_outcome(rule["graph"], rule["inputs"], case["facts"]))
    summary = {
        "tur": "SENTETIK_DEV",
        "uyari": "12 aylık Logo replikası yok. Bu çalıştırma Logo simülasyonu değildir ve YK-04 kanıtı sayılmaz.",
        "vaka_sayisi": len(cases),
        "sonuclar": fired,
    }
    sim_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO rule_simulation (id, rule_id, version, kind, summary, created_by, created_by_position, created_at)
            VALUES (:id, :rule_id, :version, 'SENTETIK_DEV', :summary, :actor, :position, :now)
            """
        ),
        {"id": sim_id, "rule_id": rule_id, "version": rule["version"], "summary": Jsonb(summary), "actor": principal.sub, "position": principal.position_code, "now": now},
    )
    return {"simulation_ref": sim_id, "ozet": summary}


def submit_rule(session: Session, principal: Principal, rule_id: str, now: datetime) -> dict:
    rule = _editable(session, principal, rule_id)
    cases = session.execute(
        text("SELECT kind, last_passed FROM rule_test_case WHERE rule_id = :id AND version = :version"),
        {"id": rule_id, "version": rule["version"]},
    ).mappings().all()
    if len({row["kind"] for row in cases}) < 3 or any(row["last_passed"] is not True for row in cases):
        raise MdormError("TEST", "Üç vaka da geçmeden onaya gönderilmez.", 409)
    sim = session.execute(
        text("SELECT id FROM rule_simulation WHERE rule_id = :id AND version = :version AND kind = 'SENTETIK_DEV' ORDER BY created_at DESC LIMIT 1"),
        {"id": rule_id, "version": rule["version"]},
    ).scalar()
    if not sim:
        raise MdormError("SIMULASYON_YOK", "Sentetik simülasyon kaydı olmadan onaya gönderilmez. 12 aylık Logo simülasyonu da yoktur.", 409)
    task_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, requested_by)
            VALUES (:id, 'rule', :subject, 'BAGIMSIZ_GOZDEN_GECIREN', 'BEKLIYOR', :now, :actor)
            """
        ),
        {"id": task_id, "subject": rule_id, "now": now, "actor": principal.sub},
    )
    session.execute(text("UPDATE rule_definition SET status = 'ONAY_BEKLIYOR', updated_at = :now WHERE rule_id = :id"), {"now": now, "id": rule_id})
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_ONAYA_GONDERILDI", object_ref=f"rule:{rule_id}", detail={"gorev": task_id})
    return {"rule_id": rule_id, "gorev": task_id, "status": "ONAY_BEKLIYOR"}


def decide_rule_task(session, principal, task, decision, reason, now, correlation_id) -> dict:
    rule = session.execute(text("SELECT * FROM rule_definition WHERE rule_id = :id"), {"id": task["subject_id"]}).mappings().one()
    if principal.sub == rule["author_subject"] or principal.sub == task.get("requested_by"):
        raise MdormError("DORT_GOZ", "Kuralı yazan veya talebi açan aynı kaydı onaylayamaz.", 403, {"kural": "YK-03"})
    if decision == "IADE":
        _close_task(session, task["id"], "IADE", reason, principal, now)
        if task["subject_type"] == "rule":
            session.execute(text("UPDATE rule_definition SET status = 'TASLAK', updated_at = :now WHERE rule_id = :id"), {"now": now, "id": rule["rule_id"]})
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_IADE", object_ref=f"rule:{rule['rule_id']}", detail={"gorev_turu": task["subject_type"]})
        return {"durum": "IADE", "rule_id": rule["rule_id"]}
    if task["subject_type"] == "rule":
        _close_task(session, task["id"], "ONAYLANDI", reason, principal, now)
        session.execute(text("UPDATE rule_definition SET status = 'ONAYLANDI', updated_at = :now WHERE rule_id = :id"), {"now": now, "id": rule["rule_id"]})
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_ONAYLANDI", object_ref=f"rule:{rule['rule_id']}", detail={"gorev": task["id"]})
        return {"durum": "ONAYLANDI", "rule_id": rule["rule_id"], "yayin": "ayri_adim"}
    if task["subject_type"] == "rule_rollback":
        return _apply_rollback(session, principal, rule, task, reason, now, correlation_id)
    return _apply_retire(session, principal, rule, task, reason, now, correlation_id)


def publish(session, principal, rule_id: str, now: datetime, correlation_id: str, env: str) -> dict:
    if not principal.has("BAGIMSIZ_GOZDEN_GECIREN"):
        raise MdormError("YETKI", "Yayını bağımsız gözden geçiren yapar.", 403)
    rule = session.execute(text("SELECT * FROM rule_definition WHERE rule_id = :id"), {"id": rule_id}).mappings().one_or_none()
    if rule is None or rule["status"] != "ONAYLANDI":
        raise MdormError("DURUM", "Yayın için kuralın ayrı onaydan geçmiş olması gerekir.", 409)
    if principal.sub == rule["author_subject"]:
        raise MdormError("DORT_GOZ", "Kuralı yazan yayınlayamaz.", 403, {"kural": "YK-03"})
    approved = session.execute(
        text(
            """
            SELECT decided_by FROM approval_task
            WHERE subject_type = 'rule' AND subject_id = :id AND status = 'ONAYLANDI'
            ORDER BY decided_at DESC LIMIT 1
            """
        ),
        {"id": rule_id},
    ).scalar()
    if not approved or approved == rule["author_subject"]:
        raise MdormError("DORT_GOZ", "Yazan dışında bir onay kaydı yok.", 403)
    if env != "DEV":
        raise MdormError("SIMULASYON_YOK", "12 aylık Logo replikası simülasyonu yoktur. DEV dışı yayın kapalı.", 409)
    sim = session.execute(
        text("SELECT id, kind FROM rule_simulation WHERE rule_id = :id AND version = :version ORDER BY created_at DESC LIMIT 1"),
        {"id": rule_id, "version": rule["version"]},
    ).one()
    _conflict(session, rule)
    validate_graph(rule["graph"])
    session.execute(
        text(
            """
            INSERT INTO rule_version (
              rule_id, version, definition, graph_sha256, mode, fail_policy, status, valid_from, valid_to,
              author_subject, author_position_code, approver_subject, approver_position_code,
              simulation_ref, simulation_kind, published_at
            ) VALUES (
              :rule_id, :version, :definition, :graph_sha256, :mode, :fail_policy, :status, :valid_from, :valid_to,
              :author_subject, :author_position_code, :approver_subject, :approver_position_code,
              :simulation_ref, :simulation_kind, :now
            )
            """
        ),
        {
            "rule_id": rule_id,
            "version": rule["version"],
            "definition": Jsonb(_public_definition(rule)),
            "graph_sha256": str(rule["graph_sha256"]).strip(),
            "mode": rule["mode"],
            "fail_policy": rule["fail_policy"],
            "status": _DEV_STATUS,
            "valid_from": rule["valid_from"],
            "valid_to": rule["valid_to"],
            "author_subject": rule["author_subject"],
            "author_position_code": rule["author_position_code"],
            "approver_subject": approved,
            "approver_position_code": principal.position_code,
            "simulation_ref": sim.id,
            "simulation_kind": sim.kind,
            "now": now,
        },
    )
    _effect(session, rule_id, int(rule["version"]), "YAYIN", now, rule["author_subject"], rule["author_position_code"], approved, principal.position_code, "Sentetik DEV yayını. Logo 12 ay simülasyonu değildir.")
    session.execute(text("UPDATE rule_definition SET status = :status, updated_at = :now WHERE rule_id = :id"), {"status": _DEV_STATUS, "now": now, "id": rule_id})
    label = _ruleset(session, now)
    _outbox(session, "rule.published", rule_id, {"rule_id": rule_id, "version": rule["version"], "ruleset": label, "mode": rule["mode"], "sentetik": True}, correlation_id, now)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_YAYINLANDI", object_ref=f"rule:{rule_id}", detail={"version": rule["version"], "ruleset": label, "tur": _DEV_STATUS})
    return {"rule_id": rule_id, "version": rule["version"], "status": _DEV_STATUS, "ruleset": label, "uyari": "Sentetik DEV yayını. Kesin kip ve Logo simülasyonu yoktur."}


def open_next_version(session, principal, rule_id: str, body: dict, now: datetime) -> dict:
    if not principal.has("KURAL_SAHIBI"):
        raise MdormError("YETKI", "Yeni sürümü kural sahibi açar.", 403)
    current = session.execute(text("SELECT MAX(version) FROM rule_version WHERE rule_id = :id"), {"id": rule_id}).scalar()
    if not current:
        raise MdormError("KURAL_YOK", "Yayınlanmış sürüm yok.", 404)
    body["rule_id"] = rule_id
    definition = _definition(body, principal, version=int(current) + 1)
    session.execute(
        text(
            """
            UPDATE rule_definition SET
              version = :version, family = :family, title = :title, decision_key = :decision_key, event = :event,
              owner_position_code = :owner_position_code, source = :source, scope = :scope, layer = :layer,
              inputs = :inputs, graph = :graph, graph_sha256 = :graph_sha256, declared_outcome = :declared_outcome,
              mode = :mode, fail_policy = :fail_policy, valid_from = :valid_from, valid_to = :valid_to,
              status = 'TASLAK', author_subject = :author_subject, author_position_code = :author_position_code,
              sentence = :sentence, kkdm_package_id = :kkdm_package_id, updated_at = :now
            WHERE rule_id = :rule_id
            """
        ),
        {**definition, "source": Jsonb(definition["source"]), "scope": Jsonb(definition["scope"]), "inputs": Jsonb(definition["inputs"]), "graph": Jsonb(definition["graph"]), "now": now},
    )
    _replace_tests(session, rule_id, definition["version"], body.get("tests") or [])
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_YENI_SURUM", object_ref=f"rule:{rule_id}", detail={"version": definition["version"]})
    return {"rule_id": rule_id, "version": definition["version"], "status": "TASLAK"}


def request_rollback(session, principal, rule_id: str, now: datetime) -> dict:
    if not (principal.has("KURAL_SAHIBI") or principal.has("BAGIMSIZ_GOZDEN_GECIREN")):
        raise MdormError("YETKI", "Geri alma talebi kural rollerinden biri tarafından açılır.", 403)
    effective = _effective_version(session, rule_id)
    if effective is None:
        raise MdormError("KURAL_YOK", "Geri alınacak yürürlükte sürüm yok.", 409)
    previous = session.execute(
        text(
            """
            SELECT version FROM rule_version
            WHERE rule_id = :id AND version < :version
            ORDER BY version DESC LIMIT 1
            """
        ),
        {"id": rule_id, "version": effective},
    ).scalar()
    if previous is None:
        raise MdormError("ONCEKI_SURUM_YOK", "Tek adım geri alınacak önceki sürüm yok.", 409)
    task_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, reason, requested_by)
            VALUES (:id, 'rule_rollback', :subject, 'BAGIMSIZ_GOZDEN_GECIREN', 'BEKLIYOR', :now, :reason, :actor)
            """
        ),
        {"id": task_id, "subject": rule_id, "now": now, "reason": f"hedef:{previous}", "actor": principal.sub},
    )
    return {"gorev": task_id, "yururluk": effective, "hedef": previous}


def _apply_rollback(session, principal, rule, task, reason, now, correlation_id) -> dict:
    effective = _effective_version(session, rule["rule_id"])
    target = int(str(task["reason"]).split(":")[1])
    _effect(session, rule["rule_id"], int(effective), "GERI_AL", now, rule["author_subject"], rule["author_position_code"], principal.sub, principal.position_code, reason)
    _close_task(session, task["id"], "ONAYLANDI", reason, principal, now)
    label = _ruleset(session, now)
    _outbox(session, "rule.rolled_back", rule["rule_id"], {"rule_id": rule["rule_id"], "geri_alinan": effective, "hedef": target, "ruleset": label}, correlation_id, now)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KURAL_GERI_ALINDI", object_ref=f"rule:{rule['rule_id']}", detail={"hedef": target})
    return {"durum": "GERI_ALINDI", "rule_id": rule["rule_id"], "yururlukteki_surum": target, "ruleset": label}


def request_retire(session, principal, rule_id: str, now: datetime) -> dict:
    if not principal.has("KURAL_SAHIBI"):
        raise MdormError("YETKI", "Emeklilik talebini kural sahibi açar.", 403)
    if _effective_version(session, rule_id) is None:
        raise MdormError("KURAL_YOK", "Yürürlükte kural yok.", 409)
    task_id = _new_id()
    session.execute(
        text("INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, requested_by) VALUES (:id, 'rule_retire', :subject, 'BAGIMSIZ_GOZDEN_GECIREN', 'BEKLIYOR', :now, :actor)"),
        {"id": task_id, "subject": rule_id, "now": now, "actor": principal.sub},
    )
    return {"gorev": task_id}


def _apply_retire(session, principal, rule, task, reason, now, correlation_id) -> dict:
    effective = _effective_version(session, rule["rule_id"])
    _effect(session, rule["rule_id"], int(effective), "EMEKLI", now, rule["author_subject"], rule["author_position_code"], principal.sub, principal.position_code, reason)
    _close_task(session, task["id"], "ONAYLANDI", reason, principal, now)
    label = _ruleset(session, now)
    _outbox(session, "rule.retired", rule["rule_id"], {"rule_id": rule["rule_id"], "version": effective, "ruleset": label}, correlation_id, now)
    return {"durum": "EMEKLI", "rule_id": rule["rule_id"], "ruleset": label}


def _editable(session, principal, rule_id: str):
    rule = session.execute(text("SELECT * FROM rule_definition WHERE rule_id = :id"), {"id": rule_id}).mappings().one_or_none()
    if rule is None:
        raise MdormError("KURAL_YOK", "Kural yok.", 404)
    if principal.sub != rule["author_subject"]:
        raise MdormError("YETKI", "Taslağı yazan pozisyon test eder.", 403)
    if rule["status"] != "TASLAK":
        raise MdormError("DURUM", "Yalnız taslak kural test edilir.", 409)
    return rule


def _evaluate_outcome(graph: dict, inputs: list[str], facts: dict) -> str:
    if any(name not in facts for name in inputs):
        return "BILGI_EKSIK"
    result = evaluate_graph(graph, facts)
    return str(result.get("sonuc") or "BILGI_EKSIK")


def _conflict(session, rule) -> None:
    others = effective_rules(session)
    for other in others:
        if other["rule_id"] == rule["rule_id"] or other["decision_key"] != rule["decision_key"]:
            continue
        if other["layer"] != rule["layer"]:
            continue
        if not _scope_overlaps(other["scope"], rule["scope"]):
            continue
        if other["declared_outcome"] != rule["declared_outcome"]:
            raise MdormError(
                "CATISMA",
                "Aynı katmanda, kesişen kapsamda ve aynı karar anahtarında farklı sonuçlu kural var. Yayın engellendi.",
                409,
                {"kural": "MDM-F-034", "diger": other["rule_id"]},
            )


def _scope_overlaps(left: dict, right: dict) -> bool:
    return _axis(left.get("firma"), right.get("firma")) and _axis(left.get("sektor"), right.get("sektor")) and _axis(left.get("birim"), right.get("birim"))


def _axis(left, right) -> bool:
    left = left or []
    right = right or []
    if not left or not right:
        return True
    return bool(set(left) & set(right))


def effective_rules(session) -> list[dict]:
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (e.rule_id, e.version)
                   e.rule_id, e.version, e.effect, v.definition, v.mode, v.fail_policy,
                   v.graph_sha256, v.simulation_kind
            FROM rule_effect e
            JOIN rule_version v ON v.rule_id = e.rule_id AND v.version = e.version
            ORDER BY e.rule_id, e.version, e.seq DESC
            """
        )
    ).mappings()
    best: dict[str, dict] = {}
    for row in rows:
        if row["effect"] != "YAYIN":
            continue
        current = best.get(row["rule_id"])
        if current and int(current["version"]) > int(row["version"]):
            continue
        definition = dict(row["definition"])
        definition.update(
            {
                "mode": row["mode"],
                "fail_policy": row["fail_policy"],
                "graph_sha256": str(row["graph_sha256"]).strip(),
                "simulation_kind": row["simulation_kind"],
                "version": int(row["version"]),
            }
        )
        best[row["rule_id"]] = definition
    return list(best.values())


def _effective_version(session, rule_id: str) -> int | None:
    for item in effective_rules(session):
        if item["rule_id"] == rule_id:
            return int(item["version"])
    return None


def _effect(session, rule_id, version, effect, now, actor, actor_position, approver, approver_position, note) -> None:
    session.execute(text("SELECT pg_advisory_xact_lock(71004)"))
    seq = session.execute(text("SELECT COALESCE(MAX(seq), 0) + 1 FROM rule_effect")).scalar()
    session.execute(
        text(
            """
            INSERT INTO rule_effect (
              seq, rule_id, version, effect, at, actor_subject, actor_position_code,
              approver_subject, approver_position_code, note
            ) VALUES (
              :seq, :rule_id, :version, :effect, :at, :actor, :actor_position, :approver, :approver_position, :note
            )
            """
        ),
        {
            "seq": seq,
            "rule_id": rule_id,
            "version": version,
            "effect": effect,
            "at": now,
            "actor": actor,
            "actor_position": actor_position,
            "approver": approver,
            "approver_position": approver_position,
            "note": note,
        },
    )


def _ruleset(session, now: datetime) -> str:
    from zoneinfo import ZoneInfo

    day = now.astimezone(ZoneInfo("Europe/Istanbul")).date().isoformat()
    count = session.execute(text("SELECT count(*) FROM ruleset_release WHERE label LIKE :prefix"), {"prefix": f"rs-{day}.%"}).scalar()
    label = f"rs-{day}.{int(count) + 1}"
    entries = [
        {"rule_id": item["rule_id"], "version": item["version"], "graph_sha256": item["graph_sha256"]}
        for item in effective_rules(session)
    ]
    session.execute(
        text("INSERT INTO ruleset_release (label, released_at, entries) VALUES (:label, :at, :entries)"),
        {"label": label, "at": now, "entries": Jsonb(entries)},
    )
    return label


def latest_ruleset(session) -> str:
    label = session.execute(text("SELECT label FROM ruleset_release ORDER BY released_at DESC LIMIT 1")).scalar()
    return label or "yok"


def _public_definition(rule) -> dict:
    return {
        "rule_id": rule["rule_id"],
        "version": rule["version"],
        "family": rule["family"],
        "title": rule["title"],
        "decision_key": rule["decision_key"],
        "event": rule["event"],
        "owner_position_code": rule["owner_position_code"],
        "source": rule["source"],
        "scope": rule["scope"],
        "layer": rule["layer"],
        "inputs": rule["inputs"],
        "graph": rule["graph"],
        "declared_outcome": rule["declared_outcome"],
        "mode": rule["mode"],
        "fail_policy": rule["fail_policy"],
        "valid_from": rule["valid_from"].isoformat() if hasattr(rule["valid_from"], "isoformat") else rule["valid_from"],
        "visibility": rule["visibility"],
        "sentence": rule["sentence"],
    }


def _close_task(session, task_id, status, reason, principal, now) -> None:
    session.execute(
        text(
            """
            UPDATE approval_task
            SET status = :status, decision = :status, reason = :reason, decided_by = :actor,
                decided_by_position = :position, decided_at = :now
            WHERE id = :id
            """
        ),
        {"status": status, "reason": reason, "actor": principal.sub, "position": principal.position_code, "now": now, "id": task_id},
    )


def table_graph(field: str, rows: list[dict], hit_policy: str = "UNIQUE", shadow_note: str | None = None) -> dict:
    graph = build_decision_table(field, rows, hit_policy, shadow_note)
    validate_graph(graph)
    return graph


def open_nexus_rule_request(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str) -> dict:
    """Nexus yalnız öneri açar. Yayın ve yazma yoktur. Kaynak NEXUS_ONERI dört göze düşer."""
    from mdorm.nexusclient import karar_kimligi

    from mdorm.constants import CORRELATION_AZAMI, KKDM_AZAMI
    from sqlalchemy.exc import IntegrityError

    if not isinstance(body, dict):
        raise MdormError("BICIM", "Gövde JSON nesnesi olmalıdır.", 422)
    if not principal.has("SVC_NEXUS"):
        raise MdormError("YETKI", "Kural önerisini yalnız svc-nexus açar.", 403)
    if len(correlation_id or "") > CORRELATION_AZAMI:
        raise MdormError("BICIM", "correlation_id en çok 200 karakter.", 422)
    action = str(body.get("eylem") or "ONERI")
    if action != "ONERI":
        raise MdormError("NEXUS_YAZMA", "Nexus yayınlamaz ve yazmaz.", 403)
    karar = karar_kimligi(str(body.get("karar_id") or ""))
    kkdm = body.get("kkdm_package_id")
    if not isinstance(kkdm, str) or not kkdm.strip():
        raise MdormError("BICIM", "kkdm_package_id serbest metin olarak zorunludur.", 422)
    if len(kkdm) > KKDM_AZAMI:
        raise MdormError("BICIM", "kkdm_package_id en çok 200 karakter.", 422)
    kkdm = kkdm.strip()
    baslik = str(body.get("baslik") or "Nexus kural önerisi").strip()[:200]
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": "nexus-karar:" + karar})
    pending = session.execute(
        text(
            """
            SELECT id FROM change_request
            WHERE entity_type = 'kural_oneri'
              AND status IN ('TASLAK', 'ONAY_BEKLIYOR', 'ONAYLANDI')
              AND payload->>'karar_id' = :karar
            """
        ),
        {"karar": karar},
    ).scalar()
    if pending:
        raise MdormError("BRM18_002", "Aynı karar kimliği onay bekleyen başka bir taleptedir.", 409, {"kural": "BRM18-002"})
    request_id = _new_id()
    task_id = _new_id()
    payload = {"karar_id": karar, "baslik": baslik, "kaynak": "NEXUS_ONERI", "yayin": False}
    try:
        session.execute(
            text(
                """
                INSERT INTO change_request (
                  id, entity_type, entity_id, change_type, critical, payload, channel,
                  requested_by, requested_by_position, last_modified_by, status,
                  kkdm_package_id, source, created_at, updated_at
                ) VALUES (
                  :id, 'kural_oneri', NULL, 2, false, :payload, 'API',
                  :actor, :position, :actor, 'ONAY_BEKLIYOR',
                  :kkdm, 'NEXUS_ONERI', :now, :now
                )
                """
            ),
            {
                "id": request_id,
                "payload": Jsonb(payload),
                "actor": principal.sub,
                "position": principal.position_code,
                "kkdm": kkdm,
                "now": now,
            },
        )
        session.flush()
    except IntegrityError:
        raise MdormError("BRM18_002", "Aynı karar kimliği onay bekleyen başka bir taleptedir.", 409, {"kural": "BRM18-002"}) from None
    session.execute(
        text(
            """
            INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, requested_by)
            VALUES (:id, 'rule_request', :subject, 'BAGIMSIZ_GOZDEN_GECIREN', 'BEKLIYOR', :now, :actor)
            """
        ),
        {"id": task_id, "subject": request_id, "now": now, "actor": principal.sub},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="NEXUS_KURAL_ONERISI",
        object_ref=f"change_request:{request_id}",
        detail={"kaynak": "NEXUS_ONERI", "karar_id": karar, "kkdm_package_id": kkdm, "correlation_id": correlation_id, "gorev": task_id},
    )
    return {
        "id": request_id,
        "status": "ONAY_BEKLIYOR",
        "kaynak": "NEXUS_ONERI",
        "karar_id": karar,
        "kkdm_package_id": kkdm,
        "gorev": task_id,
        "yazma": False,
        "yayin": False,
        "correlation_id": correlation_id,
    }


def decide_nexus_rule_request(session, principal, task, decision, reason, now, correlation_id) -> dict:
    """Öneri ONAY veya IADE ile kapanır. Yayın yoktur. IADE aynı karar kimliğini yeniden açar."""
    from mdorm.constants import CORRELATION_AZAMI

    if len(correlation_id or "") > CORRELATION_AZAMI:
        raise MdormError("BICIM", "correlation_id en çok 200 karakter.", 422)
    request = session.execute(text("SELECT * FROM change_request WHERE id = :id"), {"id": task["subject_id"]}).mappings().one()
    if principal.sub in {request["requested_by"], request["last_modified_by"], task.get("requested_by")}:
        raise MdormError("DORT_GOZ", "Talebi açan aynı kaydı onaylayamaz.", 403, {"kural": "BRM18-007"})
    status = "ONAYLANDI" if decision == "ONAY" else "IADE"
    session.execute(
        text("UPDATE change_request SET status = :status, updated_at = :now WHERE id = :id"),
        {"status": status, "now": now, "id": request["id"]},
    )
    _close_task(session, task["id"], status, reason, principal, now)
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="NEXUS_KURAL_KARAR",
        object_ref=f"change_request:{request['id']}",
        detail={"durum": status, "karar_id": (request["payload"] or {}).get("karar_id"), "correlation_id": correlation_id, "yayin": False},
    )
    return {"durum": status, "id": request["id"], "yayin": False, "correlation_id": correlation_id}


def dmn_import() -> None:
    raise MdormError("DMN_DONUSTURUCU_YOK", "DMN içe aktarma bu dilimde yok. Desteklenmeyen belge sessizce geçilmez.", 501)
