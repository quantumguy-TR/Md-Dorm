"""Ürün, organizasyon, sözleşme, birleştirme ve DMN uçları."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.api import _guard_business, _idem, _store, get_principal, get_session, govde_zorunlu
from mdorm.domain import (
    add_customer_pack,
    approve_customer_pack,
    list_customer_packs,
    add_hazard,
    assign_product_category,
    destroy_party,
    evaluate_chain,
    identity_status,
    link_succession,
    move_issue,
    persist_quality,
    place_hold,
    publish_chain_table,
    save_chain_table,
    save_external_fixture,
    save_field_card,
    set_retention,
    succession_as_of,
    verify_external,
)
from mdorm.domain import approve_retention
from mdorm.dsar import act, add_proof, open_request, overdue, review
from mdorm.errors import MdormError
from mdorm.engines import evaluate_dmn, import_dmn, quality_score
from mdorm.golden import approve_example_parameter, save_example_parameter
from mdorm.gtin import assign_gtin, configure_prefix, validate_gtin
from mdorm.logo_read import read_rest, read_sql, save_fixture, save_mapping
from mdorm.siem import deliver, export_audit
from mdorm.masterdata import (
    add_catalog_value,
    approve_org_unit,
    approve_product_bundle,
    create_category,
    create_contract,
    create_location,
    create_org_unit,
    create_product_bundle,
    map_logo_org,
    pass_gate,
    replace_clause,
    request_merge,
    unmerge,
)
from mdorm.outbox import consume_simulated
from mdorm.party import utcnow
from mdorm.sozlesme_kart import approve_contract_card
from mdorm.security import Principal
from mdorm.scope import has_tum
from pathlib import Path

router = APIRouter(prefix="/v1")


@router.post("/catalog-values")
def post_catalog(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    result = add_catalog_value(session, principal, body.get("list_code", ""), body.get("value_code", ""), body.get("label", ""), body.get("teyit", True))
    return _store(session, request, 201, result, utcnow())


@router.post("/products/sku")
def post_sku(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, create_product_bundle(session, principal, body, utcnow(), request.state.correlation_id), utcnow())


@router.post("/products/sku/{sku_id}/onayla")
def post_sku_approval(sku_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_decide():
        raise MdormError("YETKI", "SKU onayı iş kararı rolü ister.", 403)
    body = {"id": sku_id}
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, approve_product_bundle(session, sku_id, principal, utcnow()), utcnow())


@router.post("/org-units")
def post_org(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, create_org_unit(session, principal, body, utcnow(), request.state.correlation_id), utcnow())


@router.post("/org-units/{unit_id}/onayla")
def post_org_approval(unit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_decide():
        raise MdormError("YETKI", "Organizasyon onayı iş kararı rolü ister.", 403)
    body = {"id": unit_id}
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, approve_org_unit(session, unit_id, principal, utcnow()), utcnow())


@router.post("/locations")
def post_location(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, create_location(session, principal, body, utcnow()), utcnow())


@router.post("/contracts")
def post_contract(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, create_contract(session, principal, body, utcnow()), utcnow())


@router.post("/contracts/{contract_id}/onayla")
def post_contract_approval(contract_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_decide():
        raise MdormError("YETKI", "Sözleşme kartı onayı iş kararı rolü ister.", 403)
    body = {"id": contract_id}
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, approve_contract_card(session, contract_id, principal, utcnow()), utcnow())


@router.post("/contracts/{contract_id}/gates/{gate}")
def post_gate(contract_id: str, gate: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"id": contract_id, "gate": gate})
    if replay:
        return replay
    return _store(session, request, 200, pass_gate(session, principal, contract_id, gate, utcnow()), utcnow())


@router.post("/contracts/{contract_id}/clauses")
def post_clause(contract_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, replace_clause(session, principal, contract_id, body.get("excerpt") or "", utcnow()), utcnow())


@router.post("/categories")
def post_category(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, create_category(session, principal, body, utcnow()), utcnow())


@router.post("/org-units/{org_id}/logo-map")
def post_logo_map(org_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    body = {**body, "org_id": org_id}
    return _store(session, request, 201, map_logo_org(session, principal, body), utcnow())


@router.post("/merges")
def post_merge(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    govde_zorunlu(body, "survivor_id", "source_id")
    return _store(session, request, 202, request_merge(session, principal, body["survivor_id"], body["source_id"], body.get("reason", ""), utcnow()), utcnow())


@router.post("/merges/{merge_id}/unmerge")
def post_unmerge(merge_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"id": merge_id})
    if replay:
        return replay
    return _store(session, request, 200, unmerge(session, principal, merge_id, utcnow(), request.state.correlation_id), utcnow())


@router.post("/rules/dmn")
def post_dmn(body: dict, principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return import_dmn(body.get("xml") or "")


@router.post("/quality/score")
def post_quality(body: dict, principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return quality_score(body.get("dimensions") or {}, body.get("weights"), body.get("thresholds"))


@router.post("/matches/decide")
def post_match(body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm import esleme_esik

    if "auto" in body or "review" in body:
        raise MdormError("ESIK", "Eşik çağrıda verilmez; 14.12.2026 kararındaki eşikler kullanılır.", 422)
    tur = body.get("tur") or "TUZEL"
    sonuc = esleme_esik.karar(session, tur, body.get("left") or "", body.get("right") or "")
    return {"benzerlik": sonuc["benzerlik"], "karar": sonuc["karar"], "tur": tur, "esik_kimlik": sonuc["esik_kimlik"]}


@router.post("/products/{product_id}/categories")
def post_product_category(product_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    govde_zorunlu(body, "category_id")
    return _store(session, request, 201, assign_product_category(session, principal, product_id, body["category_id"], body.get("valid_from"), utcnow()), utcnow())


@router.post("/customer-packs")
def post_pack(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    govde_zorunlu(body, "party_id", "sku_id")
    return _store(session, request, 201, add_customer_pack(session, principal, body["party_id"], body["sku_id"], body.get("label") or "", utcnow()), utcnow())


@router.post("/customer-packs/{pack_id}/onayla")
def post_pack_approval(pack_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_decide():
        raise MdormError("YETKI", "Müşteri ambalajı onayı iş kararı rolü ister.", 403)
    body = {"id": pack_id}
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, approve_customer_pack(session, pack_id, principal, utcnow()), utcnow())


@router.post("/bos-kapsam/{tur}/{row_id}")
def post_bos_kapsam(tur: str, row_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm.boskapsam import iste_bos_kapsam

    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    result = iste_bos_kapsam(session, principal, tur, row_id, str(body.get("sektor") or ""), str(body.get("firma") or ""), utcnow())
    return _store(session, request, 202, result, utcnow())


@router.get("/customer-packs")
def get_packs(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return {"items": list_customer_packs(session, principal)}


@router.post("/products/{product_id}/hazards")
def post_hazard(product_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, add_hazard(session, principal, product_id, body.get("un_number") or "", body.get("hazard_class") or "", utcnow()), utcnow())


@router.post("/org-units/succession")
def post_succession(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    govde_zorunlu(body, "predecessor_id", "successor_id")
    return _store(session, request, 201, link_succession(session, principal, body["predecessor_id"], body["successor_id"], body.get("valid_from"), utcnow()), utcnow())


@router.get("/org-units/{unit_id}/succession")
def get_succession(unit_id: str, as_of: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.scope import can_see

    unit = session.execute(
        text("SELECT scope_sektor, scope_firma FROM org_unit WHERE id = :id"),
        {"id": unit_id},
    ).first()
    if unit is None or not can_see(principal, unit.scope_sektor, unit.scope_firma):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    return succession_as_of(session, unit_id, as_of)


@router.post("/field-cards")
def post_field_card(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_field_card(session, principal, body), utcnow())


@router.post("/retention-rules")
def post_retention(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, set_retention(session, principal, body.get("data_class") or "", body.get("period_days"), body.get("note") or ""), utcnow())


@router.post("/retention-rules/{data_class}/approve")
def post_retention_approve(data_class: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"data_class": data_class})
    if replay:
        return replay
    return _store(session, request, 200, approve_retention(session, principal, data_class), utcnow())


@router.post("/legal-holds")
def post_hold(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    govde_zorunlu(body, "entity_id")
    return _store(session, request, 201, place_hold(session, principal, body.get("entity_type") or "party", body["entity_id"], body.get("reason") or "", utcnow()), utcnow())


@router.post("/parties/{party_id}/destroy")
def post_destroy(party_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"id": party_id})
    if replay:
        return replay
    now = utcnow()
    try:
        result = destroy_party(session, principal, party_id, now)
    except MdormError as exc:
        return _store(session, request, exc.status, exc.govde(), now)
    return _store(session, request, 200, result, now)


@router.post("/quality/scores")
def post_score(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, persist_quality(session, principal, body, utcnow()), utcnow())


@router.post("/quality/issues/{issue_id}/status")
def post_issue(issue_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, move_issue(session, principal, issue_id, body.get("status") or "", utcnow()), utcnow())


@router.post("/external/fixtures")
def post_fixture(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_external_fixture(session, principal, body), utcnow())


@router.post("/external/verify")
def post_verify(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return verify_external(session, request.app.state.settings, body.get("source") or "", body.get("id_type") or "", body.get("id_value") or "")


@router.post("/approval-chains")
def post_chain(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_chain_table(session, principal, body, utcnow()), utcnow())


@router.post("/approval-chains/{table_id}/publish")
def post_chain_publish(table_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"id": table_id})
    if replay:
        return replay
    return _store(session, request, 200, publish_chain_table(session, principal, table_id), utcnow())


@router.post("/approval-chains/{code}/evaluate")
def post_chain_eval(code: str, body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return evaluate_chain(session, code, body.get("sektor") or "", body.get("tutar_tl"))


@router.post("/gtin/validate")
def post_gtin(body: dict, principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return validate_gtin(body.get("gtin") or "")


@router.post("/gtin/prefixes")
def post_prefix(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, configure_prefix(session, principal, body.get("prefix") or "", body.get("item_width"), body.get("note") or ""), utcnow())


@router.post("/products/{product_id}/gtin")
def post_assign(product_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, assign_gtin(session, principal, product_id, body.get("prefix") or "", utcnow()), utcnow())


@router.post("/dsar")
def post_dsar(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, open_request(session, principal, body.get("party_id"), body.get("identity_proof_ref"), utcnow()), utcnow())


@router.post("/dsar/{request_id}/proof")
def post_proof(request_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, add_proof(session, principal, request_id, body.get("identity_proof_ref") or ""), utcnow())


@router.post("/dsar/{request_id}/review")
def post_review(request_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"id": request_id})
    if replay:
        return replay
    return _store(session, request, 200, review(session, principal, request_id), utcnow())


@router.post("/dsar/{request_id}/action")
def post_action(request_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 200, act(session, principal, request_id, body.get("action") or "", body.get("reason") or "", utcnow()), utcnow())


@router.get("/dsar/overdue")
def get_overdue(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return overdue(session, utcnow(), principal)


@router.post("/rules/dmn/evaluate")
def post_dmn_eval(body: dict, principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    imported = import_dmn(body.get("xml") or "")
    return evaluate_dmn(imported, body.get("facts") or {})


@router.get("/siem/export")
def get_siem(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm.scope import has_tum

    full_audit = principal.has("IC_DENETIM") and has_tum(principal)
    if not principal.has("BT_YONETICISI") and not full_audit:
        raise MdormError("YETKI", "SIEM aktarımını BT veya tam yetkili denetim görür.", 403)
    return export_audit(session)


@router.post("/siem/deliver")
def post_siem(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Sentetik SIEM gönderimini BT yapar.", 403)
    payload = export_audit(session)
    return deliver(session, payload, body.get("endpoint"), utcnow(), request.app.state.settings.siem_port)


@router.post("/logo/mappings")
def post_logo_map(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_mapping(session, principal, body.get("source_object") or "", body.get("source_field") or "", body.get("mdorm_field") or ""), utcnow())


@router.post("/logo/fixtures")
def post_logo_fixture(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_fixture(session, principal, body.get("kind") or "", body.get("name") or "", body.get("payload") or {}), utcnow())


@router.post("/logo/read-sql")
def post_logo_sql(body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "Logo fixtür okumasını iş rolü veya platform yapar. Canlı SQL çalışmaz.", 403)
    return read_sql(session, body.get("source_object") or "", body.get("statement") or "", body.get("fixture") or "")


@router.get("/logo/read-rest/{name}")
def get_logo_rest(name: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return read_rest(session, name)


@router.post("/example-parameters")
def post_example(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, save_example_parameter(session, principal, body.get("kod") or "", body.get("deger"), body.get("not") or ""), utcnow())


@router.post("/example-parameters/{code}/approve")
def post_example_approve(code: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"kod": code})
    if replay:
        return replay
    return _store(session, request, 200, approve_example_parameter(session, principal, code), utcnow())


@router.get("/identity/provider")
def get_identity(request: Request, principal: Principal = Depends(get_principal)):
    return identity_status(request.app.state.settings)


@router.post("/outbox/consume-sim")
def post_consume(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    directory = Path(body.get("dizin") or "")
    root = Path(request.app.state.settings.sim_broker_dir or "var/sim-broker").resolve()
    target = directory.resolve() if directory.is_absolute() else (root / directory).resolve()
    if root not in target.parents and target != root:
        from mdorm.errors import MdormError

        raise MdormError("YOL", "Tüketim dizini simülasyon kökünün dışında.", 403)
    return consume_simulated(session, target, utcnow())


def _party_kapsam(session: Session, principal: Principal, party_id: str) -> None:
    from mdorm.scope import scope_matches

    row = session.execute(text("SELECT scope_sektor, scope_firma FROM party WHERE id = :p"), {"p": party_id}).one_or_none()
    if row is None or not scope_matches(principal, row.scope_sektor, row.scope_firma):
        raise MdormError("YOK", "Kayıt yok.", 404)


@router.get("/parties/{party_id}/dogrulama-akisi")
def get_dogrulama_akisi(party_id: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    _party_kapsam(session, principal, party_id)
    from mdorm import kimlik_dogrulama

    return kimlik_dogrulama.akis(session, party_id)


@router.post("/parties/{party_id}/kimlik-dogrulama")
def post_kimlik_dogrulama(party_id: str, body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _party_kapsam(session, principal, party_id)
    from mdorm import kimlik_dogrulama

    sonuc = kimlik_dogrulama.kaydet(session, principal, party_id, body, utcnow())
    session.commit()
    return sonuc


@router.get("/parties/{party_id}/kurum-baglari")
def get_kurum_baglari(party_id: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    _party_kapsam(session, principal, party_id)
    from mdorm import kisi_kurum
    from mdorm.present import _gercek_tam

    tam = _gercek_tam(principal)
    out = []
    for b in kisi_kurum.baglar(session, party_id, utcnow().date()):
        out.append({"id": b["id"], "rol": b["rol"], "durum": b["durum"], "etkin": b["etkin"], "taraf": b["taraf"],
                    "kisi_party_id": b["kisi_party_id"], "kurum_party_id": b["kurum_party_id"],
                    "kisi_ad": b["kisi_ad"] if tam else None, "kurum_ad": b["kurum_ad"],
                    "temsil_sekli": b["temsil_sekli"], "yetki_baslangic": b["yetki_baslangic"], "yetki_bitis": b["yetki_bitis"],
                    "pay_yuzde": b["pay_yuzde"], "eslesme": b["eslesme"], "neden": b["neden"]})
    return {"baglar": out}


@router.post("/kisi-bag/oner")
def post_kisi_bag_oner(body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm import kisi_kurum

    kurum = (body or {}).get("kurum_party_id") or None
    if kurum:
        _party_kapsam(session, principal, kurum)
    elif not has_tum(principal):
        raise MdormError("YETKI", "Tüm kurumlar için öneriyi grup geneli kapsamlı kullanıcı üretir.", 403)
    sonuc = kisi_kurum.oner(session, principal, utcnow(), kurum_party_id=kurum)
    session.commit()
    return sonuc


@router.post("/kisi-bag/{bag_id}/karar")
def post_kisi_bag_karar(bag_id: str, body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm import kisi_kurum

    kisi = session.execute(text("SELECT kisi_party_id FROM kisi_kurum_bag WHERE id = :b"), {"b": bag_id}).scalar()
    if kisi is None:
        raise MdormError("YOK", "Bağ yok.", 404)
    _party_kapsam(session, principal, kisi)
    sonuc = kisi_kurum.karar(session, principal, bag_id, str((body or {}).get("karar") or ""), utcnow(), neden=str((body or {}).get("neden") or ""))
    session.commit()
    return sonuc


@router.post("/kisi-bag/capraz-dogrula")
def post_kisi_capraz(body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm import kisi_kurum

    body = body or {}
    kurum = session.execute(
        text("SELECT s.party_id FROM party_sicil_kisi k JOIN party_sicil s ON s.id = k.sicil_id WHERE k.id = :k"),
        {"k": str(body.get("sicil_kisi_id") or "")},
    ).scalar()
    if kurum is None:
        raise MdormError("YOK", "Sicil satırı yok.", 404)
    _party_kapsam(session, principal, kurum)
    sonuc = kisi_kurum.capraz_dogrula(session, principal, str(body.get("sicil_kisi_id")), str(body.get("tckn") or ""),
                                      str(body.get("ad_soyad") or ""), utcnow(), dayanak_ref=str(body.get("dayanak_ref") or ""))
    session.commit()
    return sonuc


@router.post("/kisi-bag/yetki-denetle")
def post_kisi_yetki_denetle(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm import kisi_kurum

    if not has_tum(principal):
        raise MdormError("YETKI", "Yetki süresi denetimini grup geneli kapsamlı kullanıcı çalıştırır.", 403)
    sonuc = kisi_kurum.yetki_denetle(session, principal, utcnow())
    session.commit()
    return sonuc


@router.post("/parties/{party_id}/bireysel-musteri")
def post_bireysel_musteri(party_id: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _party_kapsam(session, principal, party_id)
    from mdorm import kisi_kurum

    sonuc = kisi_kurum.bireysel_musteri(session, principal, party_id, utcnow())
    session.commit()
    return sonuc
