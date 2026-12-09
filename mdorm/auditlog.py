"""Salt eklemeli SHA-256 denetim ve karar izi. MDM-N-006, MDM-F-035."""

from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.jsonutil import chain_hash


def append_audit(
    session: Session,
    *,
    at: datetime,
    actor: str,
    position: str,
    action: str,
    object_ref: str | None,
    detail: dict | None,
) -> str:
    session.execute(text("SELECT pg_advisory_xact_lock(71001)"))
    last = session.execute(text("SELECT seq, row_hash FROM audit_log ORDER BY seq DESC LIMIT 1")).one_or_none()
    seq = 1 if last is None else int(last.seq) + 1
    prev = None if last is None else str(last.row_hash).strip()
    payload = {
        "action": action,
        "actor": actor,
        "actor_position_code": position,
        "at": at,
        "detail": detail,
        "object_ref": object_ref,
        "seq": seq,
    }
    digest = chain_hash(prev, payload)
    session.execute(
        text(
            """
            INSERT INTO audit_log (seq, at, actor, actor_position_code, action, object_ref, detail, prev_hash, row_hash)
            VALUES (:seq, :at, :actor, :position, :action, :object_ref, :detail, :prev, :digest)
            """
        ),
        {
            "seq": seq,
            "at": at,
            "actor": actor,
            "position": position,
            "action": action,
            "object_ref": object_ref,
            "detail": Jsonb(detail) if detail is not None else None,
            "prev": prev,
            "digest": digest,
        },
    )
    return digest


def verify_audit(session: Session) -> dict:
    rows = session.execute(
        text(
            """
            SELECT seq, at, actor, actor_position_code, action, object_ref, detail, prev_hash, row_hash
            FROM audit_log ORDER BY seq
            """
        )
    ).mappings()
    return _verify(rows, "audit_log")


def verify_access(session: Session) -> dict:
    rows = session.execute(
        text(
            """
            SELECT seq, id, actor, position_code, object_ref, masked, detail, created_at, prev_hash, row_hash
            FROM access_audit ORDER BY seq
            """
        )
    ).mappings()
    return _verify(rows, "access_audit", access=True)


def verify_certificate(session: Session) -> dict:
    rows = session.execute(
        text(
            """
            SELECT seq, id, entity_type, entity_id, method, fields, actor, created_at, prev_hash, row_hash
            FROM destruction_certificate ORDER BY seq
            """
        )
    ).mappings()
    return _verify(rows, "destruction_certificate", certificate=True)


def append_trace(session: Session, row: dict) -> str:
    session.execute(text("SELECT pg_advisory_xact_lock(71002)"))
    last = session.execute(text("SELECT seq, row_hash FROM decision_trace ORDER BY seq DESC LIMIT 1")).one_or_none()
    seq = 1 if last is None else int(last.seq) + 1
    prev = None if last is None else str(last.row_hash).strip()
    payload = {
        "caller": row["caller"],
        "caller_position_code": row["caller_position_code"],
        "correlation_id": row["correlation_id"],
        "decided_at": row["decided_at"],
        "decision_key": row["decision_key"],
        "fired": row["fired"],
        "id": row["id"],
        "input": row["input"],
        "mode": row["mode"],
        "outcome": row["outcome"],
        "ruleset_version": row["ruleset_version"],
        "seq": seq,
        "transaction_ref": row["transaction_ref"],
    }
    digest = chain_hash(prev, payload)
    session.execute(
        text(
            """
            INSERT INTO decision_trace (
              seq, id, decided_at, decision_key, ruleset_version, caller, caller_position_code,
              transaction_ref, correlation_id, input, outcome, fired, mode, prev_hash, row_hash
            ) VALUES (
              :seq, :id, :decided_at, :decision_key, :ruleset_version, :caller, :caller_position_code,
              :transaction_ref, :correlation_id, :input, :outcome, :fired, :mode, :prev, :digest
            )
            """
        ),
        {
            **row,
            "seq": seq,
            "input": Jsonb(row["input"]),
            "fired": Jsonb(row["fired"]),
            "prev": prev,
            "digest": digest,
        },
    )
    return digest


def verify_trace(session: Session) -> dict:
    rows = session.execute(
        text(
            """
            SELECT seq, id, decided_at, decision_key, ruleset_version, caller, caller_position_code,
                   transaction_ref, correlation_id, input, outcome, fired, mode, prev_hash, row_hash
            FROM decision_trace ORDER BY seq
            """
        )
    ).mappings()
    return _verify(rows, "decision_trace", trace=True)


def _verify(rows, name: str, trace: bool = False, access: bool = False, certificate: bool = False) -> dict:
    previous = None
    count = 0
    for row in rows:
        count += 1
        item = dict(row)
        stored_prev = item.pop("prev_hash")
        stored_hash = str(item.pop("row_hash")).strip()
        stored_prev = str(stored_prev).strip() if stored_prev else None
        expected_prev = previous
        payload = _payload(item, trace, access, certificate)
        digest = chain_hash(expected_prev, payload)
        if stored_prev != expected_prev or digest != stored_hash or int(item["seq"]) != count:
            return {
                "tamam": False,
                "tablo": name,
                "satir": count,
                "mesaj": "Hash zinciri kopuk veya satır değişmiş.",
            }
        previous = stored_hash
    return {"tamam": True, "tablo": name, "satir": count, "son_ozet": previous, "mesaj": "Zincir doğrulandı."}


def _payload(item: dict, trace: bool, access: bool = False, certificate: bool = False) -> dict:
    if access:
        return {
            "actor": item["actor"],
            "created_at": item["created_at"],
            "detail": item["detail"],
            "id": item["id"],
            "masked": bool(item["masked"]),
            "object_ref": item["object_ref"],
            "position_code": item["position_code"],
            "seq": int(item["seq"]),
        }
    if certificate:
        fields = item["fields"]
        return {
            "actor": item["actor"],
            "created_at": item["created_at"],
            "entity_id": item["entity_id"],
            "entity_type": item["entity_type"],
            "fields": list(fields) if fields is not None else [],
            "id": item["id"],
            "method": item["method"],
            "seq": int(item["seq"]),
        }
    if trace:
        return {
            "caller": item["caller"],
            "caller_position_code": item["caller_position_code"],
            "correlation_id": item["correlation_id"],
            "decided_at": item["decided_at"],
            "decision_key": item["decision_key"],
            "fired": item["fired"],
            "id": item["id"],
            "input": item["input"],
            "mode": item["mode"],
            "outcome": item["outcome"],
            "ruleset_version": item["ruleset_version"],
            "seq": int(item["seq"]),
            "transaction_ref": item["transaction_ref"],
        }
    return {
        "action": item["action"],
        "actor": item["actor"],
        "actor_position_code": item["actor_position_code"],
        "at": item["at"],
        "detail": item["detail"],
        "object_ref": item["object_ref"],
        "seq": int(item["seq"]),
    }
