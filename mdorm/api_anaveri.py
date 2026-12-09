"""Ana veri uçları. Yazma Idempotency-Key ve dört göz ister."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from mdorm.anaveri import approve_life_transition, approve_master, create_master, list_master, request_life_transition
from mdorm.api import _guard_business, _idem, _store, get_principal, get_session, govde_zorunlu
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.security import Principal
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/v1/anaveri", tags=["anaveri"])

_COMMON = (
    "valid_from",
    "valid_to",
)

SPECS = {
    "finans-araclari": {
        "table": "finance_instrument",
        "entity": "finance_instrument",
        "columns": ("kind", "party_id", "bank_party_id", "contract_id", "reference_code", "amount", "currency", *_COMMON),
    },
    "yukumlulukler": {
        "table": "contract_obligation",
        "entity": "contract_obligation",
        "columns": ("contract_id", "kind", "title", "amount", "currency", *_COMMON),
    },
    "teminat-baglari": {
        "table": "contract_collateral_link",
        "entity": "contract_collateral_link",
        "columns": ("contract_id", "instrument_id", *_COMMON),
    },
    "kritik-tarihler": {
        "table": "contract_critical_date",
        "entity": "contract_critical_date",
        "columns": ("contract_id", "kind", "anchor_on", "notice_days", "deadline", *_COMMON),
    },
    "lisanslar": {
        "table": "license_permit",
        "entity": "license_permit",
        "columns": ("party_id", "org_unit_id", "location_id", "kind", "reference_code", "expires_on", *_COMMON),
    },
    "yetki-belgeleri": {
        "table": "authority_document",
        "entity": "authority_document",
        "columns": ("authority_id", "kind", "reference_code", "issued_on", "expires_on", *_COMMON),
    },
    "kvkk-verbis": {
        "table": "kvkk_verbis",
        "entity": "kvkk_verbis",
        "columns": ("party_id", "registry_ref", *_COMMON),
    },
    "kvkk-sozlesmeler": {
        "table": "kvkk_processor_agreement",
        "entity": "kvkk_processor_agreement",
        "columns": ("controller_party_id", "processor_party_id", "contract_id", "verbis_id", *_COMMON),
    },
    "uyusmazliklar": {
        "table": "legal_dispute",
        "entity": "legal_dispute",
        "columns": ("party_id", "contract_id", "kind", "reference_code", "opened_on", *_COMMON),
    },
    "fikri-mulkiyet": {
        "table": "intellectual_property",
        "entity": "intellectual_property",
        "columns": ("party_id", "kind", "title", "registry_ref", "expires_on", *_COMMON),
    },
    "sablonlar": {
        "table": "contract_template",
        "entity": "contract_template",
        "columns": ("code", "contract_type_code", "title", "version_no", "body_text", "body_sha256", *_COMMON),
    },
    "bankalar": {
        "table": "bank_master",
        "entity": "bank_master",
        "columns": ("code", "name", *_COMMON),
    },
    "tahsilat-kanallari": {
        "table": "collection_channel",
        "entity": "collection_channel",
        "columns": ("bank_id", "party_id", "kind", "name", *_COMMON),
    },
    "nakit": {
        "table": "cash_position",
        "entity": "cash_position",
        "columns": ("party_id", "reference_code", "currency", *_COMMON),
    },
    "canli-maliyet": {
        "table": "cost_snapshot",
        "entity": "cost_snapshot",
        "columns": ("party_id", "title", "amount", "currency", *_COMMON),
    },
    "fiyatlama-agaci": {
        "table": "price_node",
        "entity": "price_node",
        "columns": ("parent_id", "code", "title", "amount", "currency", *_COMMON),
    },
    "marka-baglari": {
        "table": "brand_link",
        "entity": "brand_link",
        "columns": ("brand_id", "org_unit_id", "party_id", "contract_id", *_COMMON),
    },
    "lojistik": {
        "table": "logistics_service",
        "entity": "logistics_service",
        "columns": ("party_id", "kind", "title", *_COMMON),
    },
    "gumruk": {
        "table": "customs_file",
        "entity": "customs_file",
        "columns": ("direction", "broker_party_id", "gtip_code", "material_code", *_COMMON),
    },
    "markalar": {
        "table": "brand",
        "entity": "brand",
        "columns": ("code", "name", *_COMMON),
    },
    "kalite-standartlari": {
        "table": "quality_standard",
        "entity": "quality_standard",
        "columns": ("party_id", "org_unit_id", "location_id", "standard_code", "expires_on", *_COMMON),
    },
    "urun-agaci": {
        "table": "bom_header",
        "entity": "bom_header",
        "columns": ("product_code", "version_no", "title", *_COMMON),
    },
    "urun-agaci-satirlari": {
        "table": "bom_line",
        "entity": "bom_line",
        "columns": ("header_id", "component_code", "quantity", *_COMMON),
    },
    "rota": {
        "table": "routing_header",
        "entity": "routing_header",
        "columns": ("code", "version_no", "title", *_COMMON),
    },
    "rota-adimlari": {
        "table": "routing_operation",
        "entity": "routing_operation",
        "columns": ("header_id", "seq", "name", *_COMMON),
    },
    "yasam-dongusu": {
        "table": "product_lifecycle",
        "entity": "product_lifecycle",
        "columns": ("product_code", *_COMMON),
    },
    "duran-varliklar": {
        "table": "fixed_asset",
        "entity": "fixed_asset",
        "columns": ("code", "title", "location_id", "org_unit_id", *_COMMON),
    },
    "ik-pozisyon": {
        "table": "hr_position",
        "entity": "hr_position",
        "columns": ("code", "title", "org_unit_id", *_COMMON),
    },
    "ik": {
        "table": "hr_employee",
        "entity": "hr_employee",
        "columns": ("party_id", "position_id", *_COMMON),
    },
    "egitim-katalogu": {
        "table": "training_catalog",
        "entity": "training_catalog",
        "columns": ("code", "title", *_COMMON),
    },
    "egitim-kayitlari": {
        "table": "training_record",
        "entity": "training_record",
        "columns": ("employee_id", "catalog_id", "completed_on", *_COMMON),
    },
    "rotasyon": {
        "table": "rotation_record",
        "entity": "rotation_record",
        "columns": ("employee_id", "from_position_id", "to_position_id", "rotated_on", *_COMMON),
    },
    "bordro-referans": {
        "table": "payroll_reference",
        "entity": "payroll_reference",
        "columns": ("employee_id", "period_code", "reference_code", *_COMMON),
    },
    "ortak-hizmetler": {
        "table": "shared_service",
        "entity": "shared_service",
        "columns": ("kind", "title", "org_unit_id", "location_id", "contract_id", *_COMMON),
    },
    "raporlama-hiyerarsi": {
        "table": "reporting_node",
        "entity": "reporting_node",
        "columns": ("org_unit_id", "parent_id", "title", *_COMMON),
    },
    "lokasyonlar": {
        "table": "location",
        "entity": "location",
        "columns": ("code", "city", "district", "location_kind", "party_id", "org_unit_id"),
    },
    "taraf-rolleri": {
        "table": "party_role",
        "entity": "party_role",
        "columns": ("party_id", "role_type"),
    },
}


def _require_writer(principal: Principal) -> None:
    if not principal.can_decide():
        raise MdormError("YETKI", "Ana veri yazımı iş kararı rolü ister.", 403)


def _bind(path: str, spec: dict) -> None:
    @router.post(path, name=f"olustur_{spec['table']}")
    def create(
        request: Request,
        body: dict,
        session: Session = Depends(get_session),
        principal: Principal = Depends(get_principal),
    ):
        _require_writer(principal)
        if spec["table"] == "contract_critical_date":
            govde_zorunlu(body, "contract_id", "kind", "anchor_on", "notice_days")
        elif spec["table"] == "contract_collateral_link":
            govde_zorunlu(body, "contract_id", "instrument_id")
        replay = _idem(session, principal, request, body)
        if replay is not None:
            return replay
        clauses = list(body.pop("clause_codes", []) or [])
        created = create_master(
            session,
            table=spec["table"],
            entity_type=spec["entity"],
            payload=body,
            principal=principal,
            now=utcnow(),
            columns=spec["columns"],
        )
        if spec["table"] == "contract_template" and clauses:
            for code in clauses:
                session.execute(
                    text("INSERT INTO contract_template_clause (template_id, clause_code) VALUES (:id, :code)"),
                    {"id": created["id"], "code": code},
                )
            created["clause_codes"] = clauses
        return _store(session, request, 201, created, utcnow())

    @router.get(path, name=f"liste_{spec['table']}")
    def listed(
        session: Session = Depends(get_session),
        principal: Principal = Depends(get_principal),
    ):
        _guard_business(principal)
        return {"kayitlar": list_master(session, spec["table"], principal=principal)}

    @router.post(path + "/{row_id}/onayla", name=f"onay_{spec['table']}")
    def approve(
        row_id: str,
        request: Request,
        session: Session = Depends(get_session),
        principal: Principal = Depends(get_principal),
    ):
        _require_writer(principal)
        body = {"id": row_id}
        replay = _idem(session, principal, request, body)
        if replay is not None:
            return replay
        approved = approve_master(
            session,
            table=spec["table"],
            entity_type=spec["entity"],
            row_id=row_id,
            principal=principal,
            now=utcnow(),
        )
        return _store(session, request, 200, approved, utcnow())


@router.get("")
def catalog(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    """Ana veri yollarının dizini. Kabul tutanağı değildir."""
    _guard_business(principal)
    domains = [{"yol": "/v1/anaveri/" + path, "tablo": spec["table"]} for path, spec in SPECS.items()]
    domains.append({"yol": "/v1/anaveri/malzeme", "tablo": "product"})
    count = session.execute(text("SELECT count(*) FROM entity_version")).scalar()
    return {"kayitlar": domains, "surum_kaydi": int(count or 0)}


for _path, _spec in SPECS.items():
    _bind("/" + _path, _spec)


@router.post("/yasam-dongusu/{row_id}/gecis")
def life_transition(
    row_id: str,
    request: Request,
    body: dict,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _require_writer(principal)
    replay = _idem(session, principal, request, body)
    if replay is not None:
        return replay
    asked = request_life_transition(session, row_id, str(body.get("life_state") or ""), principal, utcnow())
    return _store(session, request, 200, asked, utcnow())


@router.post("/yasam-dongusu/{row_id}/gecis/onayla")
def life_approve(
    row_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _require_writer(principal)
    body = {"id": row_id, "adim": "gecis-onay"}
    replay = _idem(session, principal, request, body)
    if replay is not None:
        return replay
    approved = approve_life_transition(session, row_id, principal, utcnow())
    return _store(session, request, 200, approved, utcnow())


@router.get("/malzeme")
def materials(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.scope import scope_sql

    fragment, params = scope_sql(principal)
    rows = session.execute(
        text(f"SELECT id, code, status FROM product WHERE status = 'ONAYLI' AND {fragment} ORDER BY code"),
        params,
    ).mappings()
    return {"kayitlar": [dict(row) for row in rows]}
