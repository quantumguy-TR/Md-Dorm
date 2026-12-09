"""Sözleşme belgesi uçları. CLM ve Nexus yazımı yoktur."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy.orm import Session

from mdorm.api import _guard_business, _idem, _store, get_principal, get_session
from mdorm.auditlog import append_audit
from mdorm.ayristir import (
    accept_clause,
    analyse,
    decide_proposal,
    field_map,
    legal_queue,
    list_extracts,
    list_proposals,
)
from mdorm.belge import load_verified, read_bounded, slice_range, store_pdf
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.security import Principal
from mdorm.sozlesme_kart import approve_contract_card, create_contract_card, get_contract, list_contracts

router = APIRouter(prefix="/v1/sozlesmeler", tags=["sozlesme-belge"])


def _root(request: Request) -> Path:
    return Path(request.app.state.settings.blob_root)


@router.get("/alan-esleme")
def get_map(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("HUKUK"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "Alan eşlemesini iş verisi okuru görür.", 403)
    return {"urun": "SECILMEDI", "hukuki_gorus": False, "alanlar": field_map(session)}


@router.get("/hukuk-kuyrugu")
def get_queue(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    return {"karar": False, "kayitlar": legal_queue(session, principal)}


@router.post("/{contract_id}/belgeler")
async def post_pdf(
    contract_id: str,
    request: Request,
    dosya: UploadFile = File(...),
    veri_sinifi: str = Form("TICARI"),
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    data = await read_bounded(dosya, request.headers.get("content-length"))
    stored = await run_in_threadpool(store_pdf, session, principal, contract_id, data, veri_sinifi, utcnow(), _root(request))
    return {**stored, "taslak": True, "karar": False}


@router.get("/{contract_id}/oneriler")
def get_proposals(contract_id: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    return {"karar": False, "oneriler": list_proposals(session, principal, contract_id)}


@router.post("/belgeler/{document_id}/ayristir")
def post_analyse(
    document_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    return analyse(session, principal, document_id, utcnow(), _root(request))


@router.get("/belgeler/{document_id}/maddeler")
def get_extracts(
    document_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    return {"karar": False, "maddeler": list_extracts(session, principal, document_id, _root(request), utcnow())}


@router.get("/belgeler/{document_id}/pdf")
def get_pdf(
    document_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    now = utcnow()
    row, data = load_verified(session, principal, document_id, _root(request), now)
    status, chunk, content_range = slice_range(data, request.headers.get("range"))
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="BELGE_OKUNDU",
        object_ref=f"document:{document_id}",
        detail={"sha256": row["sha256"], "aralik": content_range or "tam", "sinif": row["data_class"]},
    )
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": f'inline; filename="{document_id}.pdf"',
        "X-Content-SHA256": row["sha256"],
    }
    if content_range:
        headers["Content-Range"] = content_range
    return Response(content=chunk, status_code=status, media_type="application/pdf", headers=headers)


@router.post("/oneriler/{proposal_id}")
def post_decision(
    proposal_id: str,
    body: dict,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    return decide_proposal(session, principal, proposal_id, body, utcnow())


@router.post("/maddeler/{extract_id}/kabul")
def post_clause(
    extract_id: str,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    return accept_clause(session, principal, extract_id, utcnow())


def _writer(principal: Principal) -> None:
    if not principal.can_decide():
        raise MdormError("YETKI", "Sözleşme kartı yazımı iş kararı rolü ister.", 403)


@router.get("")
def list_cards(
    durum: str | None = None,
    tur: str | None = None,
    taraf: str | None = None,
    q: str | None = None,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _guard_business(principal)
    from mdorm.scope import principal_pairs

    if not principal_pairs(principal):
        return {"kayitlar": [], "toplam": 0}
    rows = list_contracts(session, durum=durum, tur=tur, taraf=taraf, q=q)
    return {"kayitlar": rows, "toplam": len(rows)}


@router.post("")
def post_card(
    request: Request,
    body: dict,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _writer(principal)
    replay = _idem(session, principal, request, body)
    if replay is not None:
        return replay
    created = create_contract_card(session, body, principal, utcnow())
    return _store(session, request, 201, created, utcnow())


@router.get("/{contract_id}")
def get_card(
    contract_id: str,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _guard_business(principal)
    from mdorm.scope import principal_pairs

    if not principal_pairs(principal):
        raise MdormError("KAYIT_YOK", "Sözleşme kartı yok.", 404)
    return get_contract(session, contract_id)


@router.post("/{contract_id}/onayla")
def approve_card(
    contract_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    _writer(principal)
    body = {"id": contract_id}
    replay = _idem(session, principal, request, body)
    if replay is not None:
        return replay
    approved = approve_contract_card(session, contract_id, principal, utcnow())
    return _store(session, request, 200, approved, utcnow())
