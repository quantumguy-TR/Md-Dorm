"""Ana veri yazımı. Sürüm, denetim ve dört göz. Canlı dış çağrı yok."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.jsonutil import sha256_text
from mdorm.master_rules import (
    compute_deadline,
    rule_authority_doc,
    rule_collateral,
    rule_dispute,
    rule_instrument,
    rule_ip,
    rule_kvkk_parties,
    rule_channel,
    rule_customs,
    rule_license,
    rule_life,
    rule_location,
    rule_logistics,
    rule_obligation,
    rule_party_role,
    rule_payroll,
    rule_service,
    rule_template,
)
from mdorm.security import Principal

_SYSTEM = (
    "status",
    "version",
    "recorded_at",
    "requested_by",
    "requested_by_position",
    "approved_by",
    "approved_by_position",
)


def _new_id() -> str:
    from ulid import ULID

    return str(ULID())


def _date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise MdormError("TARIH", f"{field} tarihi geçersiz.", 422) from exc


def _prepare(kind: str, payload: dict) -> dict:
    data = dict(payload)
    if kind == "finance_instrument":
        rule_instrument(data)
    elif kind == "contract_obligation":
        rule_obligation(data)
    elif kind == "license_permit":
        rule_license(data)
    elif kind == "authority_document":
        rule_authority_doc(data)
    elif kind == "kvkk_processor_agreement":
        rule_kvkk_parties(str(data.get("controller_party_id") or ""), str(data.get("processor_party_id") or ""))
    elif kind == "legal_dispute":
        rule_dispute(data)
    elif kind == "intellectual_property":
        rule_ip(data)
    elif kind == "contract_template":
        rule_template(data)
        data["body_sha256"] = sha256_text(str(data["body_text"]))
    elif kind == "collection_channel":
        rule_channel(data)
    elif kind == "logistics_service":
        rule_logistics(data)
    elif kind == "customs_file":
        rule_customs(data)
    elif kind == "shared_service":
        rule_service(data)
    elif kind == "location":
        data.setdefault("city", "Sentetik")
        data.setdefault("district", "Sentetik")
        if not str(data.get("city") or "").strip():
            data["city"] = "Sentetik"
        if not str(data.get("district") or "").strip():
            data["district"] = "Sentetik"
        rule_location(data)
    elif kind == "party_role":
        rule_party_role(data)
    elif kind == "payroll_reference":
        rule_payroll(payload)
    elif kind == "contract_critical_date":
        anchor = _date(data["anchor_on"], "anchor_on")
        notice = int(data["notice_days"])
        data["anchor_on"] = anchor.isoformat()
        data["deadline"] = compute_deadline(str(data["kind"]), anchor, notice).isoformat()
    for field in ("valid_from", "valid_to", "expires_on", "issued_on", "opened_on", "anchor_on", "deadline"):
        if data.get(field):
            data[field] = _date(data[field], field).isoformat()
    return data


_APPROVED_REF = {
    "location_id": ("location", frozenset({"ONAYLI"})),
    "org_unit_id": ("org_unit", frozenset({"ONAYLI"})),
    "party_id": ("party", frozenset({"AKTIF"})),
    "bank_party_id": ("party", frozenset({"AKTIF"})),
    "broker_party_id": ("party", frozenset({"AKTIF"})),
    "controller_party_id": ("party", frozenset({"AKTIF"})),
    "processor_party_id": ("party", frozenset({"AKTIF"})),
    "contract_id": ("contract_card", frozenset({"AKTIF", "ONAYLI", "KAPI1_BEKLIYOR", "KAPI2_BEKLIYOR", "YURURLUKTE"})),
    "instrument_id": ("finance_instrument", frozenset({"ONAYLI"})),
    "employee_id": ("hr_employee", frozenset({"ONAYLI"})),
    "position_id": ("hr_position", frozenset({"ONAYLI"})),
    "from_position_id": ("hr_position", frozenset({"ONAYLI"})),
    "to_position_id": ("hr_position", frozenset({"ONAYLI"})),
    "catalog_id": ("training_catalog", frozenset({"ONAYLI"})),
    "brand_id": ("brand", frozenset({"ONAYLI"})),
    "bank_id": ("bank_master", frozenset({"ONAYLI"})),
    "parent_id": ("price_node", frozenset({"ONAYLI"})),
}

_APPROVE_HEADER = {
    "bom_line": ("header_id", "bom_header", frozenset({"ONAYLI"})),
    "routing_operation": ("header_id", "routing_header", frozenset({"ONAYLI"})),
}


def require_approved(
    session: Session,
    table: str,
    row_id: str | None,
    allowed: frozenset[str],
    *,
    kod: str = "KAYIT_YOK",
    mesaj: str = "Bağlanan kayıt yok veya onaylı değil.",
) -> None:
    """Bağlanan ana kayıt onaylı değilse yazma 422 döner. Boş referans serbesttir."""
    if row_id is None or str(row_id).strip() == "":
        return
    status = session.execute(text(f"SELECT status FROM {table} WHERE id = :id"), {"id": row_id}).scalar()
    if status not in allowed:
        raise MdormError(kod, mesaj, 422)


def _bound_refs(entity_type: str, *, approving: bool):
    for field, spec in _APPROVED_REF.items():
        if field == "parent_id" and entity_type != "price_node":
            continue
        yield field, spec
    if approving and entity_type in _APPROVE_HEADER:
        field, ref_table, allowed = _APPROVE_HEADER[entity_type]
        yield field, (ref_table, allowed)


def _check_bound_refs(session: Session, entity_type: str, data: dict, *, approving: bool) -> None:
    kod = "REFERANS_ONAYSIZ" if approving else "KAYIT_YOK"
    mesaj = "Bağlı referans onaylı değil." if approving else "Bağlanan kayıt yok veya onaylı değil."
    for field, (ref_table, allowed) in _bound_refs(entity_type, approving=approving):
        if field in data:
            require_approved(session, ref_table, data.get(field), allowed, kod=kod, mesaj=mesaj)


def create_master(
    session: Session,
    *,
    table: str,
    entity_type: str,
    payload: dict,
    principal: Principal,
    now: datetime,
    columns: tuple[str, ...],
) -> dict:
    data = _prepare(entity_type, payload)
    if entity_type in {"location", "org_unit"}:
        _stamp_scope(session, principal, entity_type, data)
        if "scope_sektor" not in columns:
            columns = (*columns, "scope_sektor", "scope_firma")
    if "scope_sektor" in columns or "scope_firma" in columns:
        from mdorm.scope import require_write_pair

        require_write_pair(principal, data.get("scope_sektor"), data.get("scope_firma"))
    _check_bound_refs(session, entity_type, data, approving=False)
    if entity_type == "price_node" and data.get("parent_id"):
        _assert_tree(session, "price_node", str(data["parent_id"]))
    if entity_type == "reporting_node" and data.get("parent_id"):
        _assert_tree(session, "reporting_node", str(data["parent_id"]))
    if entity_type == "hr_employee":
        party_type = session.execute(text("SELECT party_type FROM party WHERE id = :id"), {"id": data.get("party_id")}).scalar()
        if party_type != "GERCEK":
            raise MdormError("KURAL", "Çalışan yalnız gerçek kişi tarafına bağlanır.", 422)
    if entity_type == "bom_line":
        product = session.execute(text("SELECT product_code FROM bom_header WHERE id = :id"), {"id": data.get("header_id")}).scalar()
        if product is None:
            raise MdormError("YOK", "Ürün ağacı yok.", 404)
        if str(data.get("component_code")) == str(product) or _bom_reaches(session, str(data.get("component_code")), str(product), set()):
            raise MdormError("KURAL", "Ürün ağacı döngü içeremez.", 422)
    if entity_type == "contract_collateral_link":
        kind = session.execute(
            text("SELECT kind FROM finance_instrument WHERE id = :id"),
            {"id": data["instrument_id"]},
        ).scalar()
        if kind is None:
            raise MdormError("YOK", "Finans aracı yok.", 404)
        rule_collateral(str(kind))
    row_id = _new_id()
    values = {name: data.get(name) for name in columns}
    values.update(
        {
            "id": row_id,
            "status": "TASLAK",
            "version": 1,
            "recorded_at": now,
            "requested_by": principal.sub,
            "requested_by_position": principal.position_code,
            "approved_by": None,
            "approved_by_position": None,
        }
    )
    names = ["id", *columns, *_SYSTEM]
    sql = f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join(':' + name for name in names)})"
    try:
        session.execute(text(sql), values)
    except IntegrityError as exc:
        raise MdormError("KAYIT", "Ana veri kaydı yazılamadı.", 409) from exc
    _version(session, entity_type, row_id, 1, values, principal, now, "olusturma")
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action=f"{entity_type}.olustur",
        object_ref=f"{entity_type}:{row_id}",
        detail={"durum": "TASLAK", "kural": entity_type},
    )
    return _public(values)


def approve_master(
    session: Session,
    *,
    table: str,
    entity_type: str,
    row_id: str,
    principal: Principal,
    now: datetime,
) -> dict:
    row = session.execute(text(f"SELECT * FROM {table} WHERE id = :id"), {"id": row_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "Kayıt yok.", 404)
    current = dict(row)
    from mdorm.scope import can_see, principal_pairs

    if not principal_pairs(principal):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    if "scope_sektor" in current or "scope_firma" in current:
        if not can_see(principal, current.get("scope_sektor"), current.get("scope_firma")):
            raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    if current["requested_by"] == principal.sub:
        raise MdormError("DORT_GOZ", "Yazan kendi kaydını onaylayamaz.", 403)
    if current["status"] != "TASLAK":
        raise MdormError("DURUM", "Yalnız taslak onaylanır.", 409)
    _check_bound_refs(session, entity_type, current, approving=True)
    version = int(current["version"]) + 1
    session.execute(
        text(
            f"""
            UPDATE {table}
               SET status = 'ONAYLI', version = :version, approved_by = :actor, approved_by_position = :position
             WHERE id = :id
            """
        ),
        {"id": row_id, "version": version, "actor": principal.sub, "position": principal.position_code},
    )
    current.update(
        {
            "status": "ONAYLI",
            "version": version,
            "approved_by": principal.sub,
            "approved_by_position": principal.position_code,
        }
    )
    _version(session, entity_type, row_id, version, current, principal, now, "onay")
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action=f"{entity_type}.onay",
        object_ref=f"{entity_type}:{row_id}",
        detail={"durum": "ONAYLI"},
    )
    return _public(current)


def _assert_tree(session: Session, table: str, parent_id: str) -> None:
    seen: set[str] = set()
    current: str | None = parent_id
    while current:
        if current in seen:
            raise MdormError("KURAL", "Hiyerarşi döngü içeremez.", 422)
        seen.add(current)
        current = session.execute(text(f"SELECT parent_id FROM {table} WHERE id = :id"), {"id": current}).scalar()


def _bom_reaches(session: Session, product_code: str, target: str, seen: set[str]) -> bool:
    if product_code in seen:
        return True
    seen.add(product_code)
    rows = session.execute(
        text(
            """
            SELECT l.component_code
              FROM bom_line l
              JOIN bom_header h ON h.id = l.header_id
             WHERE h.product_code = :code
            """
        ),
        {"code": product_code},
    )
    for (component,) in rows:
        if component == target or _bom_reaches(session, str(component), target, seen):
            return True
    return False


def request_life_transition(session: Session, row_id: str, target: str, principal: Principal, now: datetime) -> dict:
    """Geçiş isteği yaşam durumunu değiştirmez. Onay ayrı kişidedir."""
    row = session.execute(text("SELECT * FROM product_lifecycle WHERE id = :id"), {"id": row_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "Yaşam döngüsü yok.", 404)
    current = dict(row)
    _require_lifecycle_scope(session, principal, current)
    if current.get("pending_life_state"):
        raise MdormError("DURUM", "Bekleyen yaşam geçişi var.", 409)
    rule_life(str(current["life_state"]), target)
    session.execute(
        text(
            """
            UPDATE product_lifecycle
               SET pending_life_state = :target,
                   pending_requested_by = :actor,
                   pending_requested_by_position = :position
             WHERE id = :id
            """
        ),
        {"id": row_id, "target": target, "actor": principal.sub, "position": principal.position_code},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="product_lifecycle.gecis_istek",
        object_ref=f"product_lifecycle:{row_id}",
        detail={"durum": str(current["life_state"]), "istenen": target},
    )
    return {"id": row_id, "life_state": current["life_state"], "istenen": target, "durum": "BEKLIYOR"}


def approve_life_transition(session: Session, row_id: str, principal: Principal, now: datetime) -> dict:
    row = session.execute(text("SELECT * FROM product_lifecycle WHERE id = :id"), {"id": row_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "Yaşam döngüsü yok.", 404)
    current = dict(row)
    _require_lifecycle_scope(session, principal, current)
    target = current.get("pending_life_state")
    if not target:
        raise MdormError("DURUM", "Onaylanacak yaşam geçişi yok.", 409)
    if current.get("pending_requested_by") == principal.sub:
        raise MdormError("DORT_GOZ", "Yazan kendi geçişini onaylayamaz.", 403)
    rule_life(str(current["life_state"]), str(target))
    version = int(current["version"]) + 1
    session.execute(
        text(
            """
            UPDATE product_lifecycle
               SET life_state = :target, version = :version,
                   pending_life_state = NULL,
                   pending_requested_by = NULL,
                   pending_requested_by_position = NULL
             WHERE id = :id
            """
        ),
        {"id": row_id, "target": target, "version": version},
    )
    current.update(
        {
            "life_state": target,
            "version": version,
            "pending_life_state": None,
            "pending_requested_by": None,
            "pending_requested_by_position": None,
            "approved_by": principal.sub,
            "approved_by_position": principal.position_code,
        }
    )
    _version(session, "product_lifecycle", row_id, version, current, principal, now, "gecis")
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="product_lifecycle.gecis",
        object_ref=f"product_lifecycle:{row_id}",
        detail={"durum": target},
    )
    return {"id": row_id, "life_state": target}


def _stamp_scope(session: Session, principal: Principal, entity_type: str, data: dict) -> None:
    from mdorm.scope import principal_pairs

    if data.get("scope_sektor") and data.get("scope_firma"):
        return
    if entity_type == "location" and data.get("party_id"):
        party = session.execute(
            text("SELECT scope_sektor, scope_firma FROM party WHERE id = :id"),
            {"id": data["party_id"]},
        ).first()
        if party and party.scope_sektor and party.scope_firma:
            data["scope_sektor"] = list(party.scope_sektor)
            data["scope_firma"] = list(party.scope_firma)
            return
    pairs = principal_pairs(principal)
    if len(pairs) != 1:
        raise MdormError("KAPSAM", "Lokasyon veya organizasyon için tek bir sektör/firma çifti gerekir.", 422)
    data["scope_sektor"] = [pairs[0][0]]
    data["scope_firma"] = [pairs[0][1]]


def _require_lifecycle_scope(session: Session, principal: Principal, row: dict) -> None:
    from mdorm.scope import can_see, principal_pairs

    if not principal_pairs(principal):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    product = session.execute(
        text("SELECT scope_sektor, scope_firma FROM product WHERE code = :code"),
        {"code": row.get("product_code")},
    ).first()
    if product is not None and not can_see(principal, product.scope_sektor, product.scope_firma):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)


def list_master(session: Session, table: str, *, principal: Principal | None = None, contract_id: str | None = None) -> list[dict]:
    clauses: list[str] = []
    params: dict = {}
    if contract_id and _has_contract(session, table):
        clauses.append("contract_id = :id")
        params["id"] = contract_id
    if principal is not None and _has_column(session, table, "scope_sektor") and _has_column(session, table, "scope_firma"):
        from mdorm.scope import scope_sql

        fragment, scope_params = scope_sql(principal)
        clauses.append(fragment)
        params.update(scope_params)
    elif principal is not None:
        from mdorm.scope import principal_pairs

        if not principal_pairs(principal):
            clauses.append("false")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = session.execute(text(f"SELECT * FROM {table}{where} ORDER BY recorded_at"), params).mappings()
    return [_public(dict(row)) for row in rows]


def _has_column(session: Session, table: str, column: str) -> bool:
    found = session.execute(
        text(
            """
            SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'public' AND table_name = :table AND column_name = :column
            """
        ),
        {"table": table, "column": column},
    ).scalar()
    return bool(found)


def _has_contract(session: Session, table: str) -> bool:
    found = session.execute(
        text(
            """
            SELECT 1 FROM information_schema.columns
             WHERE table_name = :table AND column_name = 'contract_id'
            """
        ),
        {"table": table},
    ).scalar()
    return bool(found)


def _version(session: Session, entity_type: str, entity_id: str, version: int, snapshot: dict, principal: Principal, now: datetime, reason: str) -> None:
    session.execute(
        text(
            """
            INSERT INTO entity_version (
              entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
              approved_by, approved_by_position, source, valid_from, recorded_at
            ) VALUES (
              :entity_type, :id, :version, :snapshot, NULL, :reason, :actor, :position,
              :approved_by, :approved_position, 'KULLANICI', :valid_from, :now
            )
            """
        ),
        {
            "entity_type": entity_type,
            "id": entity_id,
            "version": version,
            "snapshot": Jsonb(_public(snapshot)),
            "reason": reason,
            "actor": principal.sub,
            "position": principal.position_code,
            "approved_by": snapshot.get("approved_by"),
            "approved_position": snapshot.get("approved_by_position"),
            "valid_from": snapshot.get("valid_from") or now.date(),
            "now": now,
        },
    )


def _public(row: dict) -> dict:
    shown = {}
    for key, value in row.items():
        if isinstance(value, (datetime, date)):
            shown[key] = value.isoformat()
        elif isinstance(value, Decimal):
            shown[key] = str(value)
        elif isinstance(value, Jsonb):
            shown[key] = value.obj
        else:
            shown[key] = value
    return shown
