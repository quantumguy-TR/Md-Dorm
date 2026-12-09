"""Sözleşme kartı koleksiyonu. Oluşturma taslak kalır; yazan onaylayamaz."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mdorm.anaveri import _date, _new_id, _public, _version
from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal


def _like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_contracts(
    session: Session,
    *,
    durum: str | None = None,
    tur: str | None = None,
    taraf: str | None = None,
    q: str | None = None,
) -> list[dict]:
    clauses = ["TRUE"]
    params: dict = {}
    if durum:
        clauses.append("status = :durum")
        params["durum"] = durum
    if tur:
        clauses.append("type_code = :tur")
        params["tur"] = tur
    if taraf:
        clauses.append("(party_a = :taraf OR party_b = :taraf)")
        params["taraf"] = taraf
    if q:
        clauses.append("code ILIKE '%' || :q || '%' ESCAPE '\\'")
        params["q"] = _like(q.strip())
    rows = session.execute(
        text(f"SELECT * FROM contract_card WHERE {' AND '.join(clauses)} ORDER BY code"),
        params,
    ).mappings()
    return [_public(dict(row)) for row in rows]


def get_contract(session: Session, contract_id: str) -> dict:
    row = session.execute(text("SELECT * FROM contract_card WHERE id = :id"), {"id": contract_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    return _public(dict(row))


def _kart_taraf(session: Session, kimlik: str, kart_id: str) -> dict | None:
    row = session.execute(
        text(
            """
            SELECT p.status, p.grup_ici, y.durum AS yasam
            FROM party p
            LEFT JOIN altin_yasam y ON y.party_id = p.id
            WHERE p.id = :id
            """
        ),
        {"id": kimlik},
    ).one_or_none()
    if row is not None and (row.status == "AKTIF" or row.yasam in {"aday", "dogrulanmamis_aday"}):
        return {"tur": "party", "grup": row.grup_ici is True}
    aday = session.execute(
        text("SELECT contract_id FROM altin_aday WHERE id = :id"),
        {"id": kimlik},
    ).scalar()
    if aday == kart_id:
        return {"tur": "aday", "grup": False}
    return None


def create_contract_card(session: Session, body: dict, principal: Principal, now: datetime) -> dict:
    code = str(body.get("code") or "").strip()
    party_a = str(body.get("party_a") or "").strip()
    party_b = str(body.get("party_b") or "").strip()
    type_code = str(body.get("type_code") or "").strip()
    if not code or not party_a or not party_b or not type_code or not body.get("valid_from"):
        raise MdormError("KURAL", "Kod, iki taraf, tür ve başlangıç tarihi zorunludur.", 422)
    if party_a == party_b:
        raise MdormError("KURAL", "Kartın iki tarafı aynı olamaz. Joker kart açılmaz.", 422)
    valid_from = _date(body["valid_from"], "valid_from")
    valid_to = _date(body["valid_to"], "valid_to") if body.get("valid_to") else None
    if valid_to is not None and valid_to <= valid_from:
        raise MdormError("KURAL", "Bitiş tarihi başlangıçtan sonra olmalıdır.", 422)
    istenen = str(body.get("id") or "").strip()
    row_id = istenen or _new_id()
    if not row_id or len(row_id) > 80 or any(ch.isspace() for ch in row_id):
        raise MdormError("KURAL", "Kart kimliği geçersiz.", 422)
    sol = _kart_taraf(session, party_a, row_id)
    sag = _kart_taraf(session, party_b, row_id)
    if sol is None or sag is None:
        raise MdormError("PARTY_YOK", "Sözleşme tarafı onaylı altın kayıt, aday veya adlandırılmış CLM adayı olmalıdır.", 422)
    if sol["tur"] == "aday" and sag["tur"] == "aday":
        raise MdormError("KURAL", "Kartın Koyuncu tarafı yok.", 422)
    if sol["tur"] == "party" and sag["tur"] == "party":
        if sol["grup"] and sag["grup"]:
            raise MdormError("KURAL", "Kartta Koyuncu olmayan taraf yok.", 422)
        if not sol["grup"] and not sag["grup"]:
            raise MdormError("KURAL", "Koyuncu tarafı belirsiz. Kart açılmaz.", 422)
        if sol["grup"]:
            karsi, aktivasyon, aday_id = party_a, party_b, None
        else:
            karsi, aktivasyon, aday_id = party_b, party_a, None
    elif sol["tur"] == "party" and sol["grup"] and sag["tur"] == "aday":
        karsi, aktivasyon, aday_id = party_a, None, party_b
    elif sag["tur"] == "party" and sag["grup"] and sol["tur"] == "aday":
        karsi, aktivasyon, aday_id = party_b, None, party_a
    else:
        raise MdormError("KURAL", "Koyuncu tarafı belirsiz. Kart açılmaz.", 422)
    if aktivasyon == karsi:
        raise MdormError("KURAL", "Koyuncu tarafı aktivasyon tarafı olamaz.", 422)
    values = {
        "id": row_id,
        "code": code,
        "party_a": party_a,
        "party_b": party_b,
        "company_party_id": karsi,
        "karsi_taraf_id": karsi,
        "aktivasyon_party_id": None,
        "aktivasyon_aday_id": None,
        "type_code": type_code,
        "status": "TASLAK",
        "gate1": "BEKLIYOR",
        "gate2": "BEKLIYOR",
        "valid_from": valid_from,
        "valid_to": valid_to,
        "version": 1,
        "recorded_at": now,
        "requested_by": principal.sub,
        "requested_by_position": principal.position_code,
        "approved_by": None,
        "approved_by_position": None,
    }
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    try:
        session.execute(
            text(
                """
                INSERT INTO contract_card (
                  id, code, party_a, party_b, company_party_id, karsi_taraf_id, aktivasyon_party_id, aktivasyon_aday_id,
                  type_code, status, gate1, gate2,
                  valid_from, valid_to, version, recorded_at, requested_by, requested_by_position,
                  approved_by, approved_by_position
                ) VALUES (
                  :id, :code, :party_a, :party_b, :company_party_id, :karsi_taraf_id, :aktivasyon_party_id, :aktivasyon_aday_id,
                  :type_code, :status, :gate1, :gate2,
                  :valid_from, :valid_to, :version, :recorded_at, :requested_by, :requested_by_position,
                  :approved_by, :approved_by_position
                )
                """
            ),
            values,
        )
    except IntegrityError as exc:
        raise MdormError("CELISKI", "Sözleşme kartı çakıştı.", 409) from exc
    if aktivasyon or aday_id:
        from sqlalchemy.exc import DBAPIError

        try:
            session.execute(
                text("SELECT mdorm_kart_ad_yaz(:id, :party, :aday)"),
                {"id": row_id, "party": aktivasyon or "", "aday": aday_id or ""},
            )
        except DBAPIError as exc:
            raise MdormError("KURAL", "Kartın aktivasyon adı yazılamadı.", 422) from exc
        values["aktivasyon_party_id"] = aktivasyon
        values["aktivasyon_aday_id"] = aday_id
    _version(session, "contract_card", row_id, 1, values, principal, now, "olusturma")
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="contract_card.olustur",
        object_ref=f"contract_card:{row_id}",
        detail={"durum": "TASLAK"},
    )
    return _public(values)


def approve_contract_card(session: Session, contract_id: str, principal: Principal, now: datetime) -> dict:
    row = session.execute(text("SELECT * FROM contract_card WHERE id = :id"), {"id": contract_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    current = dict(row)
    if current.get("requested_by") == principal.sub:
        raise MdormError("DORT_GOZ", "Yazan kendi kaydını onaylayamaz.", 403)
    if current["status"] != "TASLAK":
        raise MdormError("DURUM", "Yalnız taslak onaylanır.", 409)
    version = int(current["version"]) + 1
    from mdorm.altin_aday import _istek
    from sqlalchemy.exc import DBAPIError

    _istek(session, principal)
    try:
        session.execute(
            text("SELECT mdorm_kart_onay(:id, :pos)"),
            {"id": contract_id, "pos": principal.position_code},
        )
    except DBAPIError as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "kart onay" in mesaj or "istek yok" in mesaj:
            raise MdormError("DURUM", "Yalnız taslak onaylanır.", 409) from exc
        raise
    current.update(
        {
            "status": "KAPI1_BEKLIYOR",
            "version": version,
            "approved_by": principal.sub,
            "approved_by_position": principal.position_code,
        }
    )
    _version(session, "contract_card", contract_id, version, current, principal, now, "onay")
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="contract_card.onay",
        object_ref=f"contract_card:{contract_id}",
        detail={"durum": "KAPI1_BEKLIYOR"},
    )
    return _public(current)
