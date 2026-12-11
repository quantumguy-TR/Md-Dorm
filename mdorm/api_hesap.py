"""Yerel kullanıcı girişi ve yönetici ekranının uçları."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mdorm.api import get_principal, get_session
from mdorm.errors import MdormError
from mdorm.hesap import (
    change_password,
    create_user,
    grant_role_allowed,
    list_users,
    login,
    logout,
    assign_scope,
    random_password,
    reset_password,
    retire_scope,
    set_active,
    set_role,
)
from mdorm.security import Principal

router = APIRouter(prefix="/v1")


def _ip(request: Request) -> str:
    return request.client.host if request.client else "yerel"


def _bt(principal: Principal) -> None:
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kullanıcı yönetimini BT yöneticisi yapar.", 403)


@router.post("/giris")
def giris(body: dict, request: Request, session: Session = Depends(get_session)):
    principal, session_id, csrf = login(session, str(body.get("username") or ""), str(body.get("password") or ""), _ip(request))
    response = JSONResponse(
        {"kullanici": principal.position_title, "csrf": csrf, "sifre_degistir": principal.must_change, "roller": list(principal.roles)}
    )
    response.set_cookie("mdorm_oturum", session_id, httponly=True, secure=True, samesite="strict", path="/")
    return response


@router.post("/cikis")
def cikis(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    cookie = request.cookies.get("mdorm_oturum") or ""
    if "." not in cookie:
        logout(session, cookie, _ip(request))
    response = JSONResponse({"cikis": True})
    response.delete_cookie("mdorm_oturum", path="/")
    return response


@router.post("/hesap/sifre")
def sifre(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    cookie = request.cookies.get("mdorm_oturum") or ""
    keep = cookie if "." not in cookie else ""
    change_password(session, principal.sub, str(body.get("password") or ""), _ip(request), keep)
    return {"degisti": True}


@router.get("/kullanicilar")
def kullanicilar(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    return {"items": list_users(session)}


@router.post("/kullanicilar")
def kullanici_ekle(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    grant_role_allowed(principal, str(body.get("rol") or ""), "", session, _ip(request))
    from mdorm.hesap import AYRIK, issue_secret, teslim_dogrula, zarf_koy

    supplied = str(body.get("password") or "")
    rol = str(body.get("rol") or "").strip().lower()
    ayrik = rol in AYRIK
    teslim = str(body.get("teslim_alan") or "").strip()
    if ayrik and supplied:
        raise MdormError("GOREV", "Ayrıcalıklı hesapta parola gövdesi kabul edilmez.", 422)
    if ayrik:
        teslim_dogrula(session, teslim, principal.sub)
    password = supplied or random_password()
    try:
        user_id = create_user(
            session,
            str(body.get("username") or ""),
            password,
            rol,
            must_change=True,
            acan=principal.position_title or principal.sub,
            ip=_ip(request),
        )
        zarf = zarf_koy(session, principal, user_id, teslim, password) if ayrik else None
        for item in body.get("kapsam") or []:
            assign_scope(session, principal, user_id, str(item.get("sektor") or ""), str(item.get("firma") or ""), _ip(request))
    except IntegrityError as exc:
        raise MdormError("KULLANICI", "Bu kullanıcı adı kayıtlı.", 409) from exc
    payload = {"id": user_id, "sifre_degistir": True}
    if ayrik:
        payload["zarf_id"] = zarf
        payload["teslim_alan"] = teslim
    elif not supplied:
        payload["bilet"] = issue_secret(password)
    return JSONResponse(payload, status_code=201)


@router.post("/kullanicilar/{user_id}/rol")
def kullanici_rol(user_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    from mdorm.hesap import rol_ver

    return rol_ver(session, principal, user_id, str(body.get("rol") or ""), _ip(request), str(body.get("teslim_alan") or ""))


@router.post("/kullanicilar/{user_id}/durum")
def kullanici_durum(user_id: str, body: dict, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    set_active(session, user_id, bool(body.get("active")), principal)
    return {"id": user_id, "active": bool(body.get("active"))}


@router.post("/kullanicilar/{user_id}/kapsam")
def kullanici_kapsam(user_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    scope_id = assign_scope(session, principal, user_id, str(body.get("sektor") or ""), str(body.get("firma") or ""), _ip(request))
    return {"id": scope_id}


@router.post("/kullanicilar/{user_id}/kapsam/{scope_id}/kapat")
def kullanici_kapsam_kapat(user_id: str, scope_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _bt(principal)
    row = session.execute(text("SELECT user_id FROM app_user_scope WHERE id = :id"), {"id": scope_id}).first()
    if row is None or row.user_id != user_id:
        raise MdormError("KAYIT_YOK", "Kapsam yok.", 404)
    retire_scope(session, principal, scope_id, _ip(request))
    return {"id": scope_id, "active": False}


@router.post("/kullanicilar/{user_id}/sifre-sifirla")
def kullanici_sifre(user_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm.hesap import AYRIK, issue_secret, reset_password, teslim_dogrula, zarf_koy

    _bt(principal)
    roller = session.execute(text("SELECT roles FROM app_user WHERE id = :id"), {"id": user_id}).scalar()
    ayrik = bool(set(roller or []) & {"VERI_YONETIMI", "KVKK_SORUMLUSU", "ANA_VERI_BIRIMI"})
    if ayrik:
        teslim = teslim_dogrula(session, request.query_params.get("teslim_alan", "").strip(), principal.sub)
        password = reset_password(session, user_id, _ip(request), principal, commit=False)
        zarf = zarf_koy(session, principal, user_id, teslim, password)
        session.commit()
        return {"id": user_id, "zarf_id": zarf, "teslim_alan": teslim}
    password = reset_password(session, user_id, _ip(request), principal)
    ticket = issue_secret(password)
    return {"id": user_id, "bilet": ticket}


@router.post("/kullanicilar/zarf/{zarf_id}/al")
def kullanici_zarf(zarf_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    from mdorm.altin_aday import _istek
    from sqlalchemy.exc import DBAPIError

    _istek(session, principal)
    try:
        gizli = session.execute(text("SELECT mdorm_parola_al(:id)"), {"id": zarf_id}).scalar()
    except DBAPIError as exc:
        raise MdormError("GOREV", "Bu parola zarfı size ait değil.", 403) from exc
    return {"gecici": gizli}


@router.get("/kullanicilar/gecici/{ticket}")
def kullanici_gecici(ticket: str, principal: Principal = Depends(get_principal)):
    from mdorm.hesap import take_secret

    _bt(principal)
    password = take_secret(ticket)
    if password is None:
        raise MdormError("KAYIT_YOK", "Geçici parola artık yok.", 404)
    return {"gecici": password}
