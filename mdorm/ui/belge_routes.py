"""Sözleşme kartı ve PDF görüntüleyici. CDN yoktur."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from mdorm.ayristir import analyse, decide_proposal, list_extracts, list_proposals
from mdorm.belge import contract_visible, read_bounded_sync, store_pdf
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.ui.routes import _principal, _session
from sqlalchemy import text

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def _ctx(request: Request, **extra):
    return {"request": request, "principal": _principal(request), "hata": request.query_params.get("hata"), **extra}


@router.get("/sozlesmeler", response_class=HTMLResponse)
def liste(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        rows = session.execute(
            text(
                """
                SELECT c.id, c.code, c.type_code, c.status, p.scope_firma, p.scope_sektor
                FROM contract_card c
                LEFT JOIN party p ON p.id = COALESCE(c.company_party_id, c.party_a)
                ORDER BY c.code
                """
            )
        ).mappings().all()
        visible = [
            {"id": row["id"], "code": row["code"], "type_code": row["type_code"], "status": row["status"]}
            for row in rows
            if contract_visible(principal, row["scope_sektor"], row["scope_firma"])
        ][:40]
        # BP-CLM sözleşmeleri: asıl kayıt BP-CLM'de, MD-DORM salt okunur okur.
        from mdorm import clm_okuma
        from mdorm.present import _gercek_tam

        ayar = request.app.state.settings
        ara = request.query_params.get("ara", "")
        yalniz_bagli = request.query_params.get("bagli") == "1"
        clm, clm_hata = None, None
        if principal.can_read_business():
            try:
                con = clm_okuma.baglan(ayar.clm_db_path)
                try:
                    clm = clm_okuma.liste(con, session, principal, ara=ara, yalniz_bagli=yalniz_bagli,
                                          gercek_tam=_gercek_tam(principal))
                finally:
                    con.close()
            except MdormError as exc:
                clm_hata = exc.mesaj
            except Exception:
                clm_hata = "BP-CLM veritabanı okunamadı."
    return templates.TemplateResponse(
        request, "sozlesme_liste.html",
        _ctx(request, kartlar=visible, clm=clm, clm_hata=clm_hata, clm_url=request.app.state.settings.clm_ui_url.rstrip("/"),
             ara=ara, yalniz_bagli=yalniz_bagli),
    )


@router.get("/sozlesmeler/{contract_id}", response_class=HTMLResponse)
def kart(request: Request, contract_id: str):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        try:
            proposals = list_proposals(session, principal, contract_id)
            docs = session.execute(
                text("SELECT id, sha256, data_class, page_count, ocr_status FROM contract_document WHERE contract_id = :id ORDER BY uploaded_at"),
                {"id": contract_id},
            ).mappings().all()
            extracts = []
            if docs:
                extracts = list_extracts(session, principal, docs[0]["id"], Path(request.app.state.settings.blob_root), utcnow())
        except MdormError as exc:
            return RedirectResponse(f"/sozlesmeler?hata={exc.mesaj}", status_code=303)
    return templates.TemplateResponse(
        request,
        "sozlesme.html",
        _ctx(request, contract_id=contract_id, belgeler=list(docs), maddeler=extracts, oneriler=proposals),
    )


@router.post("/sozlesmeler/{contract_id}/belge")
def yukle(request: Request, contract_id: str, dosya: UploadFile = File(...), veri_sinifi: str = Form("TICARI")):
    """Düz işlev. Kimlik, kayıt ve commit iş parçacığındadır."""
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    data = read_bounded_sync(dosya, request.headers.get("content-length"))
    with _session(request) as session:
        try:
            store_pdf(session, principal, contract_id, data, veri_sinifi, utcnow(), Path(request.app.state.settings.blob_root))
            session.commit()
        except MdormError as exc:
            session.rollback()
            return RedirectResponse(f"/sozlesmeler/{contract_id}?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/sozlesmeler/{contract_id}", status_code=303)


@router.post("/sozlesmeler/{contract_id}/ayristir")
def ayristir(request: Request, contract_id: str, belge: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        try:
            analyse(session, principal, belge, utcnow(), Path(request.app.state.settings.blob_root))
            session.commit()
        except MdormError as exc:
            session.rollback()
            return RedirectResponse(f"/sozlesmeler/{contract_id}?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/sozlesmeler/{contract_id}", status_code=303)


@router.post("/sozlesmeler/oneri/{proposal_id}")
def karar(request: Request, proposal_id: str, contract_id: str = Form(...), karar_deger: str = Form(...), deger: str = Form("")):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        try:
            decide_proposal(session, principal, proposal_id, {"karar": karar_deger, "deger": deger}, utcnow())
            session.commit()
        except MdormError as exc:
            session.rollback()
            return RedirectResponse(f"/sozlesmeler/{contract_id}?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/sozlesmeler/{contract_id}", status_code=303)
