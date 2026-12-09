"""Alan kartı, öznitelik yayını ve 41/41a katalog okuması."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from mdorm.api import _idem, _store, get_principal, get_session, govde_zorunlu
from mdorm.errors import MdormError
from mdorm.katalog import (
    deger_oku,
    deger_yaz,
    liste_alan,
    liste_kci,
    liste_kural,
    liste_olay,
    liste_oznitelik,
    oznitelik_talebi,
    oznitelik_yayin,
    ozet,
)
from mdorm.party import utcnow
from mdorm.security import Principal

router = APIRouter(prefix="/v1")


def _hiz(request: Request, principal: Principal) -> None:
    gate = getattr(request.app.state, "yazma_rate", None)
    if gate is not None and not gate.allow(principal.sub):
        raise MdormError("HIZ", "Yazma hız sınırı aşıldı.", 429)


@router.get("/katalog")
def get_katalog(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "Kataloğu bu rol göremez.", 403)
    return ozet(session)


@router.get("/alan-kartlari")
def get_alanlar(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "Alan kartını bu rol göremez.", 403)
    return {"alanlar": liste_alan(session)}


@router.get("/oznitelikler")
def get_oznitelikler(alan_ad: str = "", session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if "\x00" in alan_ad:
        raise MdormError("BICIM", "Alan adı boş karakter içeremez.", 422)
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Öznitelik listesini bu rol göremez.", 403)
    return {"oznitelikler": liste_oznitelik(session, alan_ad or None)}


@router.get("/kural-aileleri")
def get_kurallar(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "Kural ailesini bu rol göremez.", 403)
    return {"kurallar": liste_kural(session)}


@router.get("/olay-katalogu")
def get_olaylar(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "Olay kataloğunu bu rol göremez.", 403)
    return {"olaylar": liste_olay(session)}


@router.get("/kci-kimlikleri")
def get_kci(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        from mdorm.errors import MdormError

        raise MdormError("YETKI", "KCI kimliklerini bu rol göremez.", 403)
    return {"kimlikler": liste_kci(session)}


@router.post("/oznitelikler")
def post_oznitelik(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _hiz(request, principal)
    govde_zorunlu(body, "alan_ad", "ad", "tip")
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 202, oznitelik_talebi(session, principal, body, utcnow()), utcnow())


@router.post("/oznitelikler/{oznitelik_id}/yayin")
def post_yayin(oznitelik_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _hiz(request, principal)
    replay = _idem(session, principal, request, {"oznitelik_id": oznitelik_id})
    if replay:
        return replay
    return _store(session, request, 200, oznitelik_yayin(session, principal, oznitelik_id, utcnow()), utcnow())


@router.post("/oznitelik-degerleri")
def post_deger(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _hiz(request, principal)
    govde_zorunlu(body, "oznitelik_id", "varlik_turu", "varlik_id")
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    return _store(session, request, 201, deger_yaz(session, principal, body, utcnow()), utcnow())


@router.get("/oznitelik-degerleri")
def get_degerler(
    varlik_turu: str,
    varlik_id: str,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
):
    if not principal.can_read_business():
        raise MdormError("YETKI", "Öznitelik değerini bu rol okuyamaz.", 403)
    return deger_oku(session, principal, varlik_turu, varlik_id)
