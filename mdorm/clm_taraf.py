"""CLM taraf araması salt okunurdur. Doğrulama yazısı yalnız CLM_DOGRULAYICI rolündedir.

Kimlik eşleşmesi temsil yetkisi değildir. TCKN her yanıtta maskelenir.
Boş kapsam hiçbir kiracıyı görmez.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.present import mask
from mdorm.security import Principal

router = APIRouter(prefix="/api/v1/taraf", tags=["clm-taraf"])


class _Kiraci(BaseModel):
    firma: list[str]
    sektor: list[str]


class ClmYetki(BaseModel):
    id: str
    imza_turu: str
    kapsam_notu: str
    tutar_limiti: str | None = None
    limitsiz: bool
    para_birimi: str | None = None
    sozlesme_turu: str | None = None
    gecerlilik_baslangic: str | None = None
    gecerlilik_bitis: str | None = None
    iptal: bool
    gecerli: bool
    gecersizlik_nedeni: str | None = None
    kiraci: _Kiraci


class _Durum(BaseModel):
    durum: str
    checked_at: str | None = None


class _Yetkili(BaseModel):
    mdorm_id: str
    unvan: str
    tckn: str | None = None
    yetki: ClmYetki
    mernis: _Durum
    kimlik_eslesmesi_yetki_degildir: bool


class ClmYetkiliSayfa(BaseModel):
    kayitlar: list[_Yetkili]
    sayfa: int
    boyut: int
    toplam: int


class _Tur(BaseModel):
    code: str
    name_tr: str
    name_en: str
    catalog_version: str
    source_sha256: str


class _Madde(BaseModel):
    code: str
    title_tr: str
    title_en: str
    catalog_version: str
    source_sha256: str


class _Matris(BaseModel):
    type_code: str
    clause_code: str
    software_control: str
    catalog_version: str


class ClmTaksonomi(BaseModel):
    catalog_version: str | None = None
    source_sha256: str | None = None
    turler: list[_Tur]
    maddeler: list[_Madde]
    matris: list[_Matris]
_MERSIS = {"NOT_CONFIGURED", "MATCH", "MISMATCH", "PENDING"}
_PAGE_MAX = 50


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


def _audit_anonymous(request: Request, kod: str) -> None:
    client = request.client.host if request.client else "yok"
    if not request.app.state.clm_anon_audit.allow(client):
        return
    session = request.app.state.session_factory()
    try:
        append_audit(
            session,
            at=utcnow(),
            actor="anonim",
            position="YOK",
            action="CLM_TARAF_ANONIM",
            object_ref=request.url.path,
            detail={"kod": kod},
        )
        session.commit()
    finally:
        session.close()


def clm_principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else ""
    if not token:
        _audit_anonymous(request, "OTURUM_YOK")
        raise MdormError("OTURUM_YOK", "Oturum belirteci yok.", 401)
    matched = request.app.state.clm_service.match(token)
    if matched is None:
        gate = getattr(request.app.state, "clm_dogrulayici", None)
        if gate is not None:
            matched = gate.match(token)
    if matched is not None:
        return matched
    try:
        return request.app.state.tokens.verify(token)
    except MdormError:
        _audit_anonymous(request, "OTURUM_GECERSIZ")
        raise


def _page(sayfa: int, boyut: int) -> tuple[int, int]:
    if sayfa < 1 or boyut < 1 or boyut > _PAGE_MAX:
        raise MdormError("SAYFA", "Sayfa 1'den, boyut 1 ile 50 arasında olmalıdır.", 422)
    return sayfa, boyut


def _require(principal: Principal) -> None:
    if not principal.has("CLM_OKUYUCU"):
        raise MdormError("YETKI", "Bu okuma yalnız CLM_OKUYUCU rolündedir. Yazma yoktur.", 403)
    if not principal.sektor or not principal.firma:
        raise MdormError("KAPSAM", "Boş kapsamlı CLM hiçbir kiracıyı görmez.", 403)


def _audit(session: Session, principal: Principal, request: Request, action: str, ref: str, detail: dict) -> None:
    append_audit(
        session,
        at=utcnow(),
        actor=principal.sub,
        position=principal.position_code,
        action=action,
        object_ref=ref,
        detail=detail,
    )


def _deny(session: Session, principal: Principal, request: Request, exc: MdormError):
    _audit(session, principal, request, "CLM_TARAF_RED", request.url.path, {"kod": exc.kod})
    return JSONResponse(exc.govde(), status_code=exc.status)


def _scope(principal: Principal) -> dict:
    return {"firma": list(principal.firma), "sektor": list(principal.sektor)}


def _read_limit(request: Request, session: Session, principal: Principal):
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    return None


def _like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _mersis(session: Session, party_id: str) -> dict:
    row = session.execute(
        text(
            """
            SELECT status, observed_at FROM verification_observation
            WHERE subject_ref = :id AND purpose = 'SIRKET' AND provider = 'MERSIS'
            ORDER BY observed_at DESC
            LIMIT 1
            """
        ),
        {"id": party_id},
    ).mappings().one_or_none()
    if row is None:
        return {"durum": "NOT_CONFIGURED", "checked_at": None}
    status = str(row["status"])
    if status not in _MERSIS:
        status = "PENDING"
    return {"durum": status, "checked_at": _iso(row["observed_at"])}


def _mernis(session: Session, party_id: str) -> dict:
    row = session.execute(
        text(
            """
            SELECT status, observed_at FROM verification_observation
            WHERE subject_ref = :id AND purpose = 'KISI' AND provider = 'MERNIS'
            ORDER BY observed_at DESC
            LIMIT 1
            """
        ),
        {"id": party_id},
    ).mappings().one_or_none()
    if row is None:
        return {"durum": "NOT_CONFIGURED", "checked_at": None}
    status = str(row["status"])
    if status not in _MERSIS:
        status = "PENDING"
    return {"durum": status, "checked_at": _iso(row["observed_at"])}


def authority_validity(now: datetime, valid_from: datetime | None, valid_to: datetime | None, cancelled_at: datetime | None) -> tuple[bool, str | None]:
    """Sunucu saatine göre kayıt durumu. Kimlik eşleşmesi bu hesabın parçası değildir."""

    def aware(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=now.tzinfo)
        return value

    current = aware(now)
    cancelled = aware(cancelled_at)
    start = aware(valid_from)
    end = aware(valid_to)
    if cancelled is not None and current is not None and cancelled <= current:
        return False, "IPTAL"
    if start is not None and current is not None and current < start:
        return False, "HENUZ_BASLAMADI"
    if end is not None and current is not None and current >= end:
        return False, "SURESI_DOLDU"
    return True, None


def apply_terms(
    current: bool,
    reason: str | None,
    *,
    unlimited: bool,
    amount_limit,
    currency: str | None,
    contract_type: str | None,
    tutar: float | None,
    para_birimi: str | None,
    sozlesme_turu: str | None,
) -> tuple[bool, str | None]:
    """Tutar verilmişse bilinmeyen tavan kapatır. Limitsiz kayıt tavan tutmaz."""
    if not current:
        return current, reason
    stored_type = (contract_type or "").strip()
    if sozlesme_turu is not None and (not stored_type or sozlesme_turu != stored_type):
        return False, "SOZLESME_TURU"
    if tutar is None:
        return True, None
    if unlimited:
        return True, None
    if amount_limit is None:
        return False, "LIMIT_BILINMIYOR"
    if not currency or (para_birimi or "") != currency:
        return False, "PARA_BIRIMI"
    if float(tutar) > float(amount_limit):
        return False, "LIMIT_ASILDI"
    return True, None


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _company_visible(session: Session, principal: Principal, party_id: str) -> bool:
    row = session.execute(
        text(
            """
            SELECT 1 FROM party
            WHERE id = :id AND party_type = 'TUZEL'
              AND scope_firma && CAST(:firma AS text[])
              AND scope_sektor && CAST(:sektor AS text[])
            """
        ),
        {"id": party_id, **_scope(principal)},
    ).first()
    return row is not None


@router.get("/sirketler")
def companies(
    request: Request,
    q: str | None = None,
    vkn: str | None = None,
    mersis: str | None = None,
    sayfa: int = Query(1),
    boyut: int = Query(20),
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """Şirket araması. Yazma yoktur. Boş kapsam reddedilir."""
    try:
        _page(sayfa, boyut)
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    clauses = [
        "p.party_type = 'TUZEL'",
        "p.scope_firma && CAST(:firma AS text[])",
        "p.scope_sektor && CAST(:sektor AS text[])",
    ]
    params: dict = {**_scope(principal), "limit": boyut, "offset": (sayfa - 1) * boyut}
    if q:
        params["q"] = _like(q.strip())
        clauses.append("(p.title_norm ILIKE '%' || :q || '%' ESCAPE '\\' OR p.title_raw ILIKE '%' || :q || '%' ESCAPE '\\')")
    if vkn:
        params["vkn"] = vkn.strip()
        clauses.append(
            "EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.id_type = 'VKN' AND i.id_value = :vkn AND i.active)"
        )
    if mersis:
        params["mersis"] = mersis.strip()
        clauses.append(
            "EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.id_type = 'MERSIS' AND i.id_value = :mersis AND i.active)"
        )
    where = " AND ".join(clauses)
    total = session.execute(text(f"SELECT count(*) FROM party p WHERE {where}"), params).scalar()
    rows = session.execute(
        text(
            f"""
            SELECT p.id, p.title_raw, p.scope_firma, p.scope_sektor,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'VKN' AND i.active
                     ORDER BY i.country LIMIT 1) AS vkn,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'MERSIS' AND i.active
                     ORDER BY i.country LIMIT 1) AS mersis_no
            FROM party p
            WHERE {where}
            ORDER BY p.code
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings()
    records = []
    for row in rows:
        records.append(
            {
                "mdorm_id": row["id"],
                "unvan": row["title_raw"],
                "vkn": row["vkn"],
                "mersis_no": row["mersis_no"],
                "mersis": _mersis(session, row["id"]),
                "kiraci": {"firma": list(row["scope_firma"] or []), "sektor": list(row["scope_sektor"] or [])},
            }
        )
    _audit(
        session,
        principal,
        request,
        "CLM_TARAF_OKU",
        "/api/v1/taraf/sirketler",
        {"sayfa": sayfa, "boyut": boyut, "adet": len(records), "toplam": int(total or 0)},
    )
    return {"kayitlar": records, "sayfa": sayfa, "boyut": boyut, "toplam": int(total or 0)}


@router.get("/kisiler")
def persons(
    request: Request,
    q: str | None = None,
    tckn: str | None = None,
    sayfa: int = Query(1),
    boyut: int = Query(20),
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """Gerçek kişi araması. Yazma yoktur. TCKN yanıtta maskelenir. MERNİS eşleşmesi yetki değildir."""
    try:
        _page(sayfa, boyut)
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    clauses = [
        "p.party_type = 'GERCEK'",
        "p.scope_firma && CAST(:firma AS text[])",
        "p.scope_sektor && CAST(:sektor AS text[])",
    ]
    params: dict = {**_scope(principal), "limit": boyut, "offset": (sayfa - 1) * boyut}
    if q:
        params["q"] = _like(q.strip())
        clauses.append("(p.title_norm ILIKE '%' || :q || '%' ESCAPE '\\' OR p.title_raw ILIKE '%' || :q || '%' ESCAPE '\\')")
    if tckn:
        params["tckn"] = tckn.strip()
        clauses.append(
            "EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.id_type = 'TCKN' AND i.id_value = :tckn AND i.active)"
        )
    where = " AND ".join(clauses)
    total = session.execute(text(f"SELECT count(*) FROM party p WHERE {where}"), params).scalar()
    rows = session.execute(
        text(
            f"""
            SELECT p.id, p.title_raw, p.scope_firma, p.scope_sektor,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'TCKN' AND i.active
                     ORDER BY i.country LIMIT 1) AS tckn
            FROM party p
            WHERE {where}
            ORDER BY p.code
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings()
    records = []
    for row in rows:
        records.append(
            {
                "mdorm_id": row["id"],
                "unvan": row["title_raw"] if principal.has("KVKK_SORUMLUSU") else mask(row["title_raw"]),
                "tckn": mask(row["tckn"]),
                "mernis": _mernis(session, row["id"]),
                "kimlik_eslesmesi_yetki_degildir": True,
                "kiraci": {"firma": list(row["scope_firma"] or []), "sektor": list(row["scope_sektor"] or [])},
            }
        )
    _audit(
        session,
        principal,
        request,
        "CLM_TARAF_OKU",
        "/api/v1/taraf/kisiler",
        {"sayfa": sayfa, "boyut": boyut, "adet": len(records), "toplam": int(total or 0)},
    )
    return {"kayitlar": records, "sayfa": sayfa, "boyut": boyut, "toplam": int(total or 0)}


@router.get("/sirketler/{party_id}/yetkililer", response_model=ClmYetkiliSayfa)
def officers(
    party_id: str,
    request: Request,
    sayfa: int = Query(1),
    boyut: int = Query(20),
    tutar: float | None = None,
    para_birimi: str | None = None,
    sozlesme_turu: str | None = None,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """Temsil kaydındaki kişiler. Kimlik MATCH yetki üretmez. TCKN maskelidir."""
    try:
        _page(sayfa, boyut)
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    if not _company_visible(session, principal, party_id):
        _audit(session, principal, request, "CLM_TARAF_RED", f"party:{party_id}", {"kod": "YOK"})
        return JSONResponse({"kod": "YOK", "mesaj": "Şirket bu kapsamda yok.", "ayrintilar": {}}, status_code=404)
    params = {"id": party_id, "limit": boyut, "offset": (sayfa - 1) * boyut}
    total = session.execute(
        text(
            """
            SELECT count(*)
            FROM representation_member m
            JOIN representation_authority a ON a.id = m.authority_id
            WHERE a.company_party_id = :id
            """
        ),
        params,
    ).scalar()
    rows = session.execute(
        text(
            """
            SELECT a.id AS authority_id, a.signature_mode, a.scope_note, a.amount_limit, a.unlimited, a.currency,
                   a.contract_type, a.valid_from, a.valid_to, a.scope_firma, a.scope_sektor,
                   c.cancelled_at, p.id AS person_id, p.title_raw,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'TCKN' AND i.active
                     ORDER BY i.country LIMIT 1) AS tckn
            FROM representation_member m
            JOIN representation_authority a ON a.id = m.authority_id
            JOIN party p ON p.id = m.person_party_id
            LEFT JOIN representation_cancel c ON c.authority_id = a.id
            WHERE a.company_party_id = :id
            ORDER BY a.id, p.id
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings()
    now = utcnow()
    records = []
    for row in rows:
        current, reason = authority_validity(now, row["valid_from"], row["valid_to"], row["cancelled_at"])
        current, reason = apply_terms(
            current,
            reason,
            unlimited=bool(row["unlimited"]),
            amount_limit=row["amount_limit"],
            currency=row["currency"],
            contract_type=row["contract_type"],
            tutar=tutar,
            para_birimi=para_birimi,
            sozlesme_turu=sozlesme_turu,
        )
        records.append(
            {
                "mdorm_id": row["person_id"],
                "unvan": row["title_raw"] if principal.has("KVKK_SORUMLUSU") else mask(row["title_raw"]),
                "tckn": mask(row["tckn"]),
                "yetki": {
                    "id": row["authority_id"],
                    "imza_turu": row["signature_mode"],
                    "kapsam_notu": row["scope_note"],
                    "tutar_limiti": None if row["amount_limit"] is None else str(row["amount_limit"]),
                    "limitsiz": bool(row["unlimited"]),
                    "para_birimi": row["currency"],
                    "sozlesme_turu": row["contract_type"],
                    "gecerlilik_baslangic": _iso(row["valid_from"]),
                    "gecerlilik_bitis": _iso(row["valid_to"]),
                    "iptal": row["cancelled_at"] is not None,
                    "gecerli": current,
                    "gecersizlik_nedeni": reason,
                    "kiraci": {"firma": list(row["scope_firma"] or []), "sektor": list(row["scope_sektor"] or [])},
                },
                "mernis": _mernis(session, row["person_id"]),
                "kimlik_eslesmesi_yetki_degildir": True,
            }
        )
    _audit(
        session,
        principal,
        request,
        "CLM_TARAF_OKU",
        f"party:{party_id}",
        {"sayfa": sayfa, "boyut": boyut, "adet": len(records)},
    )
    return {"kayitlar": records, "sayfa": sayfa, "boyut": boyut, "toplam": int(total or 0)}


@router.get("/taksonomi", response_model=ClmTaksonomi)
def taxonomy(
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """Sözleşme türü kataloğu ve kaynak özeti. Yazma yoktur."""
    try:
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    def _clean(row) -> dict:
        item = dict(row)
        if item.get("source_sha256") is not None:
            item["source_sha256"] = str(item["source_sha256"]).strip()
        return item

    types = [
        _clean(row)
        for row in session.execute(
            text(
                """
                SELECT code, name_tr, name_en, catalog_version, source_sha256
                FROM contract_type ORDER BY code
                """
            )
        ).mappings()
    ]
    clauses = [
        _clean(row)
        for row in session.execute(
            text(
                """
                SELECT code, title_tr, title_en, catalog_version, source_sha256
                FROM clause_library ORDER BY code
                """
            )
        ).mappings()
    ]
    matrix = [
        dict(row)
        for row in session.execute(
            text(
                """
                SELECT type_code, clause_code, software_control, catalog_version
                FROM contract_type_clause ORDER BY type_code, clause_code
                """
            )
        ).mappings()
    ]
    version = types[0]["catalog_version"] if types else None
    digest = str(types[0]["source_sha256"]).strip() if types else None
    _audit(session, principal, request, "CLM_TARAF_OKU", "/api/v1/taraf/taksonomi", {"tur": len(types), "madde": len(clauses)})
    return {
        "catalog_version": version,
        "source_sha256": digest,
        "turler": types,
        "maddeler": clauses,
        "matris": matrix,
    }


@router.get("/malzeme")
def materials(
    request: Request,
    q: str | None = None,
    sayfa: int = Query(1),
    boyut: int = Query(20),
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """Mal ve hizmet kodu araması. Yazma yoktur."""
    try:
        _page(sayfa, boyut)
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    if not request.app.state.clm_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_TARAF_SINIR", request.url.path, {"kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "CLM okuma hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    clauses = ["scope_firma && CAST(:firma AS text[])"]
    params: dict = {**_scope(principal), "limit": boyut, "offset": (sayfa - 1) * boyut}
    if q:
        params["q"] = _like(q.strip())
        params["kind"] = q.strip()
        clauses.append("(code ILIKE '%' || :q || '%' ESCAPE '\\' OR kind = :kind)")
    where = " AND ".join(clauses)
    total = session.execute(text(f"SELECT count(*) FROM material_source_code WHERE {where}"), params).scalar()
    rows = session.execute(
        text(
            f"""
            SELECT id, code, kind, source_system, tenant, active
            FROM material_source_code
            WHERE {where}
            ORDER BY code, source_version
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings()
    records = [
        {
            "mdorm_id": row["id"],
            "kod": row["code"],
            "tur": row["kind"],
            "kaynak": row["source_system"],
            "kiraci": row["tenant"],
            "aktif": bool(row["active"]),
        }
        for row in rows
    ]
    _audit(session, principal, request, "CLM_TARAF_OKU", "/api/v1/taraf/malzeme", {"sayfa": sayfa, "adet": len(records)})
    return {"kayitlar": records, "sayfa": sayfa, "boyut": boyut, "toplam": int(total or 0)}


def _clm_contract_rows(session: Session, table: str, contract_id: str) -> list[dict]:
    rows = session.execute(
        text(f"SELECT * FROM {table} WHERE contract_id = :id ORDER BY recorded_at"),
        {"id": contract_id},
    ).mappings()
    found = []
    for row in rows:
        item = {}
        for key, value in dict(row).items():
            item[key] = value.isoformat() if hasattr(value, "isoformat") else value
        found.append(item)
    return found


def _contract_in_scope(session: Session, principal: Principal, contract_id: str) -> bool:
    row = session.execute(
        text(
            """
            SELECT 1 FROM contract_card c
            WHERE c.id = :id
              AND EXISTS (
                SELECT 1 FROM party p
                WHERE p.id IN (c.party_a, c.party_b, c.company_party_id)
                  AND p.scope_firma && CAST(:firma AS text[])
                  AND p.scope_sektor && CAST(:sektor AS text[])
              )
            """
        ),
        {"id": contract_id, **_scope(principal)},
    ).first()
    return row is not None


def _deny_contract(session: Session, principal: Principal, request: Request, contract_id: str):
    _audit(session, principal, request, "CLM_TARAF_RED", f"contract:{contract_id}", {"kod": "YOK"})
    return JSONResponse({"kod": "YOK", "mesaj": "Sözleşme bu kapsamda yok.", "ayrintilar": {}}, status_code=404)


@router.get("/sablonlar")
def clm_templates(
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    try:
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    limited = _read_limit(request, session, principal)
    if limited is not None:
        return limited
    rows = session.execute(text("SELECT id, code, title, version_no, status FROM contract_template ORDER BY code, version_no")).mappings()
    records = [dict(row) for row in rows]
    _audit(session, principal, request, "CLM_TARAF_OKU", "/api/v1/taraf/sablonlar", {"adet": len(records)})
    return {"kayitlar": records}


@router.get("/sozlesmeler/{contract_id}/yukumlulukler")
def clm_obligations(
    contract_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    try:
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    limited = _read_limit(request, session, principal)
    if limited is not None:
        return limited
    if not _contract_in_scope(session, principal, contract_id):
        return _deny_contract(session, principal, request, contract_id)
    rows = _clm_contract_rows(session, "contract_obligation", contract_id)
    _audit(session, principal, request, "CLM_TARAF_OKU", f"contract:{contract_id}", {"adet": len(rows), "tur": "yukumluluk"})
    return {"kayitlar": rows}


@router.get("/sozlesmeler/{contract_id}/kritik-tarihler")
def clm_dates(
    contract_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    try:
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    limited = _read_limit(request, session, principal)
    if limited is not None:
        return limited
    if not _contract_in_scope(session, principal, contract_id):
        return _deny_contract(session, principal, request, contract_id)
    rows = _clm_contract_rows(session, "contract_critical_date", contract_id)
    _audit(session, principal, request, "CLM_TARAF_OKU", f"contract:{contract_id}", {"adet": len(rows), "tur": "kritik_tarih"})
    return {"kayitlar": rows}


_Kart = Literal["SirketKarti01", "SirketKarti02", "SirketKarti03", "SirketKarti04", "SubeKarti01"]
_Gerekce = Literal["ONBOARDING", "IMZA_ONCESI", "YENILEME", "RISK"]
_Dogrulama = Literal["DOGRULANDI", "INCELEME", "BULUNAMADI", "KAPSAM_DISI", "SAGLAYICI_KAPALI", "HATA"]


def _normalize_force(data: dict) -> dict:
    """`force_gerekce` kanonik `force_neden` alanına taşınır. Farklı çift 422 CELISKI döner.

    `null` değer yok sayılır. Yalnız dolu ve farklı metinler çelişir.
    """
    from mdorm.constants import FORCE_NEDEN_AZAMI

    body = dict(data)
    neden = body.get("force_neden") if "force_neden" in body else None
    gerekce = body.get("force_gerekce") if "force_gerekce" in body else None
    neden_var = isinstance(neden, str) and neden.strip() != ""
    gerekce_var = isinstance(gerekce, str) and gerekce.strip() != ""
    if "force_neden" in body and not neden_var:
        body.pop("force_neden", None)
    if neden_var and gerekce_var and neden.strip() != gerekce.strip():
        raise MdormError("CELISKI", "force_neden ve force_gerekce farklı.", 422)
    if gerekce_var and not neden_var:
        body["force_neden"] = gerekce
    if "force_gerekce" in body:
        body.pop("force_gerekce", None)
    metin = body.get("force_neden")
    if isinstance(metin, str) and len(metin) > FORCE_NEDEN_AZAMI:
        raise MdormError("BICIM", "force_neden en çok 500 karakter.", 422)
    return body


class ClmDogrulamaIstegi(BaseModel):
    """Kanonik gerekçe `force_neden`. `force_gerekce` aynı değerin takma adıdır."""

    model_config = ConfigDict(extra="forbid")
    kart: _Kart
    gerekce: _Gerekce
    force: bool = False
    force_neden: str = Field(default="", description="Kanonik force gerekçesi. force_gerekce aynı değerin takma adıdır.")
    force_gerekce: str | None = Field(default=None, description="force_neden takma adı. İkisi farklıysa 422 ve CELISKI.")

    @model_validator(mode="before")
    @classmethod
    def _force_alias(cls, data):
        if not isinstance(data, dict):
            return data
        return _normalize_force(data)


class ClmDogrulamaYanit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    party_id: str = Field(min_length=1)
    vkn_maskeli: str
    mersis_no: str | None = None
    unvan: str | None = None
    firma_nevi: str | None = None
    durum: str | None = None
    iflas_konkordato: bool | None = None
    kart: _Kart
    kaynak: Literal["APIVOM_ATLAS/MERSIS"]
    sorgu_zamani: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
    kanit_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    kanit_id: Annotated[str, Field(min_length=1)] | None = None
    onbellekten: bool
    resmi_belge: Literal[False]
    dogrulama: _Dogrulama
    inceleme_nedenleri: list[str] = Field(default_factory=list)
    manuel_kyc_gerekli: bool


def _json_govde(request: Request) -> dict:
    """İş parçacığında gövde okunur. Olay döngüsü veritabanı beklemez."""
    import anyio
    import json

    try:
        raw = anyio.from_thread.run(request.body)
        data = json.loads(raw.decode("utf-8") if raw else "")
    except Exception:
        raise MdormError("BICIM", "Kart ve gerekçe zorunludur.", 422) from None
    if not isinstance(data, dict):
        raise MdormError("BICIM", "Kart ve gerekçe zorunludur.", 422)
    return data


@router.post("/{party_id}/dogrulama", response_model=ClmDogrulamaYanit, openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": ClmDogrulamaIstegi.model_json_schema()}}}})
def clm_dogrulama(
    party_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """CLM doğrulama ister. Rol, gövde doğrulamasından önce bakılır. İş parçacığında çalışır."""
    if not principal.has("CLM_DOGRULAYICI"):
        return _deny(session, principal, request, MdormError("YETKI", "CLM_OKUYUCU yazamaz.", 403))
    if not principal.sektor or not principal.firma:
        return _deny(session, principal, request, MdormError("KAPSAM", "Boş kapsamlı CLM hiçbir kiracıyı görmez.", 403))
    try:
        raw = _normalize_force(_json_govde(request))
        body = ClmDogrulamaIstegi.model_validate(raw)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    except ValidationError:
        return _deny(session, principal, request, MdormError("BICIM", "Kart ve gerekçe zorunludur.", 422))
    if body.force is True and not str(body.force_neden or "").strip():
        return _deny(session, principal, request, MdormError("BICIM", "force açık gerekçe ister.", 422))
    if not request.app.state.clm_dogrula_rate.allow(principal.sub):
        _audit(session, principal, request, "CLM_DOGRULAMA", party_id, {"rol": "CLM_DOGRULAYICI", "kod": "HIZ"})
        return JSONResponse({"kod": "HIZ", "mesaj": "Doğrulama hız sınırı aşıldı.", "ayrintilar": {}}, status_code=429)
    if not request.app.state.clm_dogrula_gun.allow(principal.sub):
        _audit(session, principal, request, "CLM_DOGRULAMA", party_id, {"rol": "CLM_DOGRULAYICI", "kod": "KOTA"})
        return JSONResponse({"kod": "KOTA", "mesaj": "Doğrulama günlük sınırı doldu.", "ayrintilar": {}}, status_code=429)
    from mdorm.clm_dogrulama import dogrula

    try:
        public = dogrula(
            session,
            principal,
            party_id,
            body.kart,
            body.gerekce,
            body.force is True,
            settings=getattr(request.app.state, "apivom_settings", None),
            transport=getattr(request.app.state, "apivom_transport", None),
            force_neden=str(body.force_neden or "").strip(),
        )
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    ayrinti = {
        "dogrulama": public["dogrulama"],
        "kart": body.kart,
        "rol": "CLM_DOGRULAYICI",
        "force": body.force is True,
        "force_neden": str(body.force_neden or "").strip(),
    }
    if "KANIT_YAZILAMADI" in (public.get("inceleme_nedenleri") or []):
        ayrinti["kanit"] = "YAZILAMADI"
        ayrinti["ucret"] = "KALDI"
        ayrinti["kanit_id"] = None
    _audit(session, principal, request, "CLM_DOGRULAMA", party_id, ayrinti)
    return public


@router.get("/{party_id}/dogrulama/son")
def clm_dogrulama_son(
    party_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    if not (principal.has("CLM_OKUYUCU") or principal.has("CLM_DOGRULAYICI")):
        return _deny(session, principal, request, MdormError("YETKI", "Doğrulama okuması CLM rolü ister.", 403))
    if not principal.sektor or not principal.firma:
        return _deny(session, principal, request, MdormError("KAPSAM", "Boş kapsamlı CLM hiçbir kiracıyı görmez.", 403))
    from mdorm.clm_dogrulama import son

    try:
        public = son(session, principal, party_id)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    _audit(session, principal, request, "CLM_DOGRULAMA_OKU", party_id, {"dogrulama": public["dogrulama"]})
    return public


@router.get("/risk/{party_id}")
def party_risk(
    party_id: str,
    request: Request,
    session: Session = Depends(get_session),
    principal: Principal = Depends(clm_principal),
):
    """İş ortağı riski. Geçerli seviye yalnız birim kararıdır; kural sonucu öneri olarak ayrı döner. Gerekçe metni dönmez."""
    try:
        _require(principal)
    except MdormError as exc:
        return _deny(session, principal, request, exc)
    limited = _read_limit(request, session, principal)
    if limited is not None:
        return limited
    row = session.execute(
        text(
            """
            SELECT 1 FROM party
            WHERE id = :id AND scope_firma && CAST(:firma AS text[]) AND scope_sektor && CAST(:sektor AS text[])
            """
        ),
        {"id": party_id, **_scope(principal)},
    ).first()
    if row is None:
        _audit(session, principal, request, "CLM_TARAF_RED", f"party:{party_id}", {"kod": "YOK"})
        return JSONResponse({"kod": "YOK", "mesaj": "Kayıt bu kapsamda yok.", "ayrintilar": {}}, status_code=404)
    from mdorm import risk as _risk

    durum = _risk.guncel(session, party_id, utcnow())
    _audit(session, principal, request, "CLM_TARAF_OKU", f"/api/v1/taraf/risk/{party_id}", {"seviye": durum["seviye"]})
    return {"mdorm_id": party_id, **durum}
