"""İlgili kişi başvurusu. Süre tasarım paketi §4.5 cümlesidir.

«İlgili kişi başvurusu 30 günde cevaplanır (MDM-F-022).»
Bu 30 gün saklama süresi değildir. Saklama süresi ayrıca yapılandırılır ve uydurulmaz.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.party import _new_id
from mdorm.security import Principal

SPEC_GUN = 30
SOURCE_NOTE = "Tasarım paketi §4.5: İlgili kişi başvurusu 30 günde cevaplanır (MDM-F-022)."


def open_request(session: Session, principal: Principal, party_id: str | None, proof_ref: str | None, now: datetime) -> dict:
    if not principal.has("KVKK_SORUMLUSU") and not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Başvuruyu KVKK sorumlusu veya veri sorumlusu açar.", 403)
    status = "INCELENIYOR" if proof_ref else "KIMLIK_BEKLIYOR"
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO dsar_request (
              id, party_id, received_at, deadline_at, status, identity_proof_ref, opened_by, source_note
            ) VALUES (
              :id, :party, :now, :deadline, :status, :proof, :actor, :note
            )
            """
        ),
        {
            "id": row_id,
            "party": party_id,
            "now": now,
            "deadline": now + timedelta(days=SPEC_GUN),
            "status": status,
            "proof": proof_ref or None,
            "actor": principal.sub,
            "note": SOURCE_NOTE,
        },
    )
    return {"id": row_id, "durum": status, "gun": SPEC_GUN, "kaynak": SOURCE_NOTE}


def _dsar_role(principal: Principal) -> None:
    if not principal.has("KVKK_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Başvuru adımını KVKK veya hukuk yürütür.", 403)


def add_proof(session: Session, principal: Principal, request_id: str, proof_ref: str) -> dict:
    _dsar_role(principal)
    if not proof_ref or len(proof_ref.strip()) < 3:
        raise MdormError("KIMLIK_KAYDI", "Kimlik kanıtı referansı zorunlu. Belge içeriği saklanmaz.", 422)
    row = session.execute(text("SELECT status FROM dsar_request WHERE id = :id"), {"id": request_id}).one_or_none()
    if row is None:
        raise MdormError("BASVURU_YOK", "Başvuru yok.", 404)
    session.execute(
        text("UPDATE dsar_request SET identity_proof_ref = :proof, status = 'INCELENIYOR' WHERE id = :id"),
        {"proof": proof_ref.strip(), "id": request_id},
    )
    return {"id": request_id, "durum": "INCELENIYOR"}


def review(session: Session, principal: Principal, request_id: str) -> dict:
    _dsar_role(principal)
    row = session.execute(text("SELECT opened_by, identity_proof_ref, status FROM dsar_request WHERE id = :id"), {"id": request_id}).one_or_none()
    if row is None:
        raise MdormError("BASVURU_YOK", "Başvuru yok.", 404)
    if principal.sub == row.opened_by:
        raise MdormError("DORT_GOZ", "Başvuruyu açan inceleyemez.", 403)
    if not row.identity_proof_ref:
        raise MdormError("KIMLIK_KAYDI", "Kimlik kanıtı referansı olmadan inceleme kapanmaz.", 409)
    session.execute(
        text("UPDATE dsar_request SET reviewer = :actor, status = 'INCELENDI' WHERE id = :id"),
        {"actor": principal.sub, "id": request_id},
    )
    return {"id": request_id, "durum": "INCELENDI"}


def act(session: Session, principal: Principal, request_id: str, action: str, reason: str, now: datetime) -> dict:
    _dsar_role(principal)
    if action not in {"BILGI_VER", "REDDET"}:
        raise MdormError("EYLEM", "Eylem BILGI_VER veya REDDET olmalıdır. İmha ayrı tutanaktır.", 422)
    if not reason or len(reason.strip()) < 3:
        raise MdormError("GEREKCE", "Gerekçe zorunlu.", 422)
    row = session.execute(text("SELECT * FROM dsar_request WHERE id = :id"), {"id": request_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("BASVURU_YOK", "Başvuru yok.", 404)
    if row["status"] != "INCELENDI":
        raise MdormError("DURUM", "Eylem incelemeden sonra yazılır.", 409)
    if principal.sub == row["opened_by"]:
        raise MdormError("DORT_GOZ", "Başvuruyu açan eylemi yazamaz.", 403)
    if not row["identity_proof_ref"]:
        raise MdormError("KIMLIK_KAYDI", "Kimlik kanıtı referansı yok.", 409)
    session.execute(
        text(
            """
            UPDATE dsar_request
            SET action = :action, reason = :reason, status = 'YANITLANDI', closed_at = :now, closed_by = :actor
            WHERE id = :id
            """
        ),
        {"action": action, "reason": reason.strip(), "now": now, "id": request_id, "actor": principal.sub},
    )
    return {"id": request_id, "durum": "YANITLANDI"}


def overdue(session: Session, now: datetime, principal=None) -> dict:
    from mdorm.scope import can_see, has_tum

    rows = session.execute(
        text(
            """
            SELECT d.id, d.deadline_at, d.status, d.party_id, p.scope_sektor, p.scope_firma
            FROM dsar_request d
            LEFT JOIN party p ON p.id = d.party_id
            WHERE d.status NOT IN ('YANITLANDI', 'REDDEDILDI') AND d.deadline_at < :now
            ORDER BY d.deadline_at
            """
        ),
        {"now": now},
    ).mappings()
    items = []
    for row in rows:
        if principal is None:
            visible = True
        elif row["party_id"] is None:
            visible = has_tum(principal)
        else:
            visible = can_see(principal, row["scope_sektor"], row["scope_firma"])
        if visible:
            items.append({"id": row["id"], "son_gun": row["deadline_at"].isoformat(), "durum": row["status"]})
    return {"geciken": items, "sayi": len(items), "gun": SPEC_GUN, "kaynak": SOURCE_NOTE}
