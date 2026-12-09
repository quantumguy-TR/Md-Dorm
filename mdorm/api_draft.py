"""Sözleşme entegrasyonu taslak uçları. Canlı taşıma yoktur."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from mdorm.api import _idem, _store, get_principal, get_session
from mdorm.clmprep import (
    CONTRACT_DRAFT,
    accept_event,
    add_material,
    add_representation,
    draft_event_map,
    intake_clm,
    nexus_propose,
    observe_company,
    observe_person,
)
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.security import Principal

router = APIRouter(prefix="/v1/taslak/sozlesme-entegrasyon", tags=["taslak"])


def _mark(body: dict) -> dict:
    return {**body, "taslak": True, "sozlesme": CONTRACT_DRAFT}


@router.post("/dogrula/sirket")
def post_company(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    result = observe_company(session, body, str(body.get("subject_ref") or "yok"), utcnow())
    return _store(session, request, 200, _mark(result), utcnow())


@router.post("/dogrula/kisi")
def post_person(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    result = observe_person(session, body, str(body.get("subject_ref") or "yok"), utcnow())
    return _store(session, request, 200, _mark(result), utcnow())


@router.post("/temsil")
def post_representation(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, add_representation(session, principal, body, utcnow()), utcnow())


@router.post("/malzeme")
def post_material(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, add_material(session, principal, body, utcnow()), utcnow())


@router.post("/olay")
def post_event(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 202, accept_event(session, body, utcnow()), utcnow())


@router.get("/olay-esleme")
def get_map(principal: Principal = Depends(get_principal)):
    if not principal.can_read_business():
        raise MdormError("YETKI", "Olay eşleme taslağını iş verisi okuru görür.", 403)
    return draft_event_map()


@router.post("/nexus/oneri")
def post_nexus(body: dict, principal: Principal = Depends(get_principal)):
    return _mark(nexus_propose(principal, body))


@router.post("/clm/olay")
def post_clm(body: dict, principal: Principal = Depends(get_principal)):
    if not principal.can_read_business():
        raise MdormError("YETKI", "CLM fixtür taslağını iş verisi okuru görür.", 403)
    return intake_clm(body)
