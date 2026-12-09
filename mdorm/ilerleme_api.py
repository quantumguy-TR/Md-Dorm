"""İlerleyen altın kayıt uçları. Kimlik yanıtta maskelidir."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.ilerleme import (
    aday_ac,
    dogrulama_kuyruk,
    istisna_oner,
    istisna_onayla,
    dayanak_onayla,
    dayanak_oner,
    izleme_kos,
    kapi_karari,
    kimlik_bagla,
    saglayici_sec,
    sirket_liste,
    sirket_yaz,
    steward_ac,
    steward_birlestir,
    steward_birlestir_onay,
    steward_bol,
    steward_red,
    steward_sahiplen,
    yasam_iste,
)
from mdorm.ilerleme import _ops, yasam_oku
from mdorm.errors import ConfigError
from mdorm.olay_tasima import WebhookTasima, dagit
from mdorm.party import utcnow
from mdorm.security import Principal

router = APIRouter(prefix="/api/v1/taraf", tags=["ilerleme"])


def get_session(request: Request):
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _principal(request: Request) -> Principal:
    from mdorm.api import get_principal

    return get_principal(request)


def _hiz(request: Request, principal: Principal) -> None:
    if not request.app.state.yazma_rate.allow(principal.sub):
        raise MdormError("HIZ", "Yazma hız sınırı aşıldı.", 429)


def _izin(raw: str) -> frozenset[str]:
    return frozenset(parca.strip().lower() for parca in (raw or "").split(",") if parca.strip())


def _secret(request: Request) -> bytes | None:
    from pathlib import Path

    from mdorm.clm_gate import assert_secret_acl

    settings = request.app.state.settings
    file_name = settings.olay_imza_dosya
    if not file_name:
        return None
    path = Path(file_name)
    if not path.is_file():
        return None
    try:
        assert_secret_acl(path)
    except ConfigError as exc:
        raise MdormError("ACL", "İmza dosyasının erişimi uygun değil.", 403) from exc
    raw = path.read_text(encoding="utf-8")
    token = ""
    for line in raw.splitlines():
        if line.startswith("hmac="):
            token = line.split("=", 1)[1].strip()
    value = token or raw.strip()
    if len(value) < 16:
        return None
    return value.encode("utf-8")


@router.post("/aday")
def post_aday(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return aday_ac(session, principal, body, utcnow())


@router.get("/{party_id}/yasam")
def get_yasam(party_id: str, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    return yasam_oku(session, principal, party_id, utcnow())


@router.post("/{party_id}/yasam")
def post_yasam(party_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return yasam_iste(session, principal, party_id, str(body.get("durum") or ""), str(body.get("neden") or ""), utcnow())


@router.post("/{party_id}/islem-kapi")
def post_kapi(party_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    tutar = body.get("tutar")
    return kapi_karari(
        session,
        party_id,
        str(body.get("islem") or ""),
        str(body.get("kanal") or ""),
        None if tutar is None else Decimal(str(tutar)),
        body.get("para_birimi"),
        body.get("sirket_kodu"),
        utcnow(),
        principal,
    )


@router.post("/istisna")
def post_istisna(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return istisna_oner(session, principal, body, utcnow())


@router.post("/istisna/{kural_id}/onay")
def post_istisna_onay(kural_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return istisna_onayla(session, principal, kural_id, int(body.get("surum")), utcnow())


@router.post("/{party_id}/sirket-kodu")
def post_sirket(party_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return sirket_yaz(session, principal, party_id, body, utcnow())


@router.get("/{party_id}/sirket-kodu")
def get_sirket(party_id: str, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    return sirket_liste(session, principal, party_id, utcnow())


@router.post("/kimlik-bagla")
def post_kimlik(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return kimlik_bagla(session, principal, str(body.get("tur") or ""), str(body.get("deger") or ""), utcnow())


@router.post("/steward")
def post_steward(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_ac(session, principal, str(body.get("party_id") or ""), body.get("diger_party_id"), str(body.get("neden") or ""), utcnow())


@router.post("/steward/{kayit_id}/sahiplen")
def post_sahiplen(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_sahiplen(session, principal, kayit_id, utcnow())


@router.post("/steward/{kayit_id}/birlestir")
def post_birlestir(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_birlestir(session, principal, kayit_id, utcnow())


@router.post("/steward/{kayit_id}/birlestir-onay")
def post_birlestir_onay(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_birlestir_onay(session, principal, kayit_id, utcnow())


@router.post("/steward/{kayit_id}/red")
def post_red(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_red(session, principal, kayit_id, utcnow())


@router.post("/steward/{kayit_id}/bol")
def post_bol(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return steward_bol(session, principal, kayit_id, utcnow())


@router.post("/{party_id}/dogrulama-kuyruk")
def post_dogrulama(party_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    saglayici = saglayici_sec(request.app.state.settings.dogrulama_saglayici)
    return dogrulama_kuyruk(
        session,
        principal,
        party_id,
        str(body.get("tur") or ""),
        str(body.get("deger") or ""),
        str(body.get("ornek") or ""),
        saglayici,
        utcnow(),
    )


@router.post("/grup-sirket")
def post_grup(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    from mdorm.grup_sirket import oner

    _hiz(request, principal)
    return oner(session, principal, str(body.get("vkn") or ""), str(body.get("gerekce") or ""), bool(body.get("kaldir")), datetime.now(timezone.utc))


@router.post("/grup-sirket/{kayit_id}/onay")
def post_grup_onay(kayit_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    from mdorm.grup_sirket import onayla

    _hiz(request, principal)
    return onayla(session, principal, kayit_id, datetime.now(timezone.utc))


@router.post("/olay/dagit")
def post_dagit(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    _ops(principal)
    settings = request.app.state.settings
    tasima = WebhookTasima() if settings.olay_webhook_acik else None
    sonuc = dagit(
        session,
        datetime.now(timezone.utc),
        acik=settings.olay_webhook_acik,
        secret=_secret(request) if settings.olay_webhook_acik else None,
        tasima=tasima,
        izin=_izin(settings.olay_uc_izin),
    )
    from mdorm.ilerleme import _audit

    _audit(session, principal, "OLAY_DAGIT", "olay", {"neden": sonuc["neden"], "gonderilen": sonuc["gonderilen"]}, utcnow())
    return sonuc


@router.post("/izleme/dayanak")
def post_dayanak(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return dayanak_oner(session, principal, str(body.get("metin") or ""), utcnow())


@router.post("/izleme/dayanak/{dayanak_id}/onay")
def post_dayanak_onay(dayanak_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return dayanak_onayla(session, principal, dayanak_id, utcnow())


@router.post("/izleme/kos")
def post_izleme(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    _ops(principal)
    settings = request.app.state.settings
    sonuc = izleme_kos(session, utcnow(), acik=settings.izleme_acik, tckn=settings.izleme_tckn)
    from mdorm.ilerleme import _audit

    _audit(session, principal, "IZLEME_KOS", "izleme", {"neden": sonuc["neden"], "uyari": sonuc["uyari"]}, utcnow())
    return sonuc
