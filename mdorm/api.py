"""`/v1` uçları. Yazan uçlar Idempotency-Key ister. MDM-F-013 MDM-F-024 MDM-I-014."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.account import parse_account_code
from mdorm.auditlog import append_audit, verify_audit, verify_trace
from mdorm.config import Settings
from mdorm.decide import decide_batch, decide_one
from dataclasses import replace

from mdorm.errors import MdormError
from mdorm.gaps import ANNEXES, UNNAMED_TOPICS
from mdorm.jsonutil import canonical, sha256_text
from mdorm.party import (
    create_change_request,
    deactivate_party,
    decide_approval,
    migrated_bank_window,
    party_as_of,
    payment_window,
    require_topic,
    search_parties,
    submit_change_request,
    utcnow,
)
from mdorm.present import mask, present_party
from mdorm.rulebook import (
    create_rule,
    latest_ruleset,
    open_nexus_rule_request,
    open_next_version,
    publish,
    request_retire,
    request_rollback,
    run_tests,
    simulate,
    submit_rule,
    table_graph,
)
from mdorm.scope import can_see
from mdorm.security import Principal

router = APIRouter(prefix="/v1")

KEO = (
    {"kod": "KEO-01", "akis": "Logo cari, stok, masraf merkezi okuma", "yon": "Logo → MDORM", "canli": False, "yazma": False, "durum": "SIMULE"},
    {"kod": "KEO-02", "akis": "Altın kayıt → Logo cari kartı", "yon": "MDORM → Logo", "canli": False, "yazma": False, "durum": "YAZMA_KAPALI"},
    {"kod": "KEO-03", "akis": "e-Fatura taraf verisi", "yon": "Entegratör → MDORM", "canli": False, "yazma": False, "durum": "SIMULE"},
    {"kod": "KEO-04", "akis": "MERSİS, GİB, KPS", "yon": "MDORM → kamu", "canli": False, "yazma": False, "durum": "SAHTE_SERVIS"},
    {"kod": "KEO-05", "akis": "Nexus aksiyonları", "yon": "Nexus → hedef", "canli": False, "yazma": False, "durum": "SIMULE"},
    {"kod": "KEO-06", "akis": "Kural ve anaveri olayları", "yon": "MDORM → aboneler", "canli": False, "yazma": False, "durum": "OUTBOX_SIMULE"},
    {"kod": "KEO-07", "akis": "Sözleşme portalı listesi", "yon": "Portal → MDORM", "canli": False, "yazma": False, "durum": "SIMULE"},
    {"kod": "KEO-08", "akis": "ERP işlem sinyalleri", "yon": "ERP → MDORM", "canli": False, "yazma": False, "durum": "YOK"},
)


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


_MUST_CHANGE_ALLOW = {"/v1/hesap/sifre", "/v1/cikis", "/hesap/sifre", "/cikis"}


def _session_user(request: Request, session_id: str) -> Principal:
    from mdorm.hesap import session_principal

    db = request.app.state.session_factory()
    try:
        principal = session_principal(db, session_id)
    finally:
        db.close()
    if principal is None:
        raise MdormError("OTURUM_YOK", "Oturum belirteci yok.", 401)
    return principal


def _checked(request: Request, principal: Principal) -> Principal:
    from mdorm.clm_gate import aday_gonderen_yolu, clm_path_allowed, dogrulama_yolu, nexus_okuyucu_yolu

    if principal.has("NEXUS_KALITE_OKUYUCU") and not nexus_okuyucu_yolu(request.method, request.url.path):
        raise MdormError("YETKI", "Nexus okuyucu belirteci yalnız kalite özetini okur.", 403)

    if principal.has("CLM_DOGRULAYICI") and not dogrulama_yolu(request.method, request.url.path):
        raise MdormError("YETKI", "CLM_DOGRULAYICI yalnız doğrulama uçlarını kullanır.", 403)
    if principal.has("CLM_ADAY_GONDEREN") and not principal.can_read_business() and not aday_gonderen_yolu(request.method, request.url.path):
        raise MdormError("YETKI", "CLM_ADAY_GONDEREN yalnız altın aday uçlarını kullanır.", 403)
    if principal.has("CLM_OKUYUCU") and not clm_path_allowed(request.url.path):
        raise MdormError("YETKI", "CLM_OKUYUCU yalnız /api/v1/taraf okur.", 403)
    return principal


def identify(request: Request) -> Principal:
    """Kimlik, gövde doğrulamasından önce. CSRF ve parola zorunluluğu ayrıca bakılır."""
    header = request.headers.get("authorization", "")
    bearer = header[7:] if header.lower().startswith("bearer ") else ""
    cookie = request.cookies.get("mdorm_oturum") or ""
    if bearer:
        matched = request.app.state.clm_service.match(bearer)
        if matched is None:
            gate = getattr(request.app.state, "clm_dogrulayici", None)
            if gate is not None:
                matched = gate.match(bearer)
        if matched is None:
            gate = getattr(request.app.state, "nexus_okuyucu", None)
            if gate is not None:
                matched = gate.match(bearer)
        if matched is not None:
            return _checked(request, matched)
        if request.app.state.settings.network_open:
            raise MdormError("OTURUM_YOK", "Ağ açıklığında başlık kimliği kapalıdır.", 401)
        if "." not in bearer:
            raise MdormError("OTURUM_GECERSIZ", "Oturum belirteci geçersiz.", 401)
        return _checked(request, replace(request.app.state.tokens.verify(bearer), kaynak="oidc"))
    if not cookie or (request.app.state.settings.network_open and "." in cookie):
        raise MdormError("OTURUM_YOK", "Oturum belirteci yok.", 401)
    if "." not in cookie:
        return _session_user(request, cookie)
    return _checked(request, replace(request.app.state.tokens.verify(cookie), kaynak="oidc"))


def _kimlik_yaz(request: Request, principal: Principal) -> None:
    bilet = getattr(request.app.state.settings, "karar_bilet", "") or ""
    if not bilet:
        return
    from mdorm.altin_aday import _istek

    db = request.app.state.session_factory()
    try:
        uygun = db.execute(text("SELECT mdorm_bilet_uygun(:bilet)"), {"bilet": bilet}).scalar()
        if not uygun:
            raise MdormError("BILET", "Karar bileti veritabanı kaydıyla uyuşmuyor.", 403)
        try:
            _istek(db, principal)
            db.execute(text("SELECT mdorm_kimlik_isle()"))
            db.commit()
        except Exception as exc:
            db.rollback()
            mesaj = str(getattr(exc, "orig", exc))
            if "pasif kullanici" in mesaj:
                raise MdormError("PASIF", "Pasif kullanıcı içeri alınmaz.", 403) from exc
            if "istek" in mesaj:
                raise MdormError("BILET", "Karar bileti doğrulanamadı.", 403) from exc
            raise
    finally:
        db.close()


def get_principal(request: Request) -> Principal:
    principal = identify(request)
    cookie = request.cookies.get("mdorm_oturum") or ""
    session_cookie = bool(cookie) and "." not in cookie
    if session_cookie and request.method not in {"GET", "HEAD", "OPTIONS"}:
        sent = request.headers.get("x-csrf-token") or ""
        if sent != principal.csrf:
            raise MdormError("CSRF", "Oturum çerezi için CSRF belirteci gerekir.", 403)
    if principal.must_change and request.url.path not in _MUST_CHANGE_ALLOW:
        raise MdormError("SIFRE_DEGISTIR", "İlk girişte parola değiştirilir.", 403)
    if principal.kaynak == "oidc":
        _kimlik_yaz(request, principal)
    return principal


def govde_zorunlu(body: dict, *alanlar: str) -> None:
    if not isinstance(body, dict) or any(alan not in body or body[alan] in (None, "") for alan in alanlar):
        raise MdormError("BICIM", "Gövde eksik.", 422)


def _nexus_yazamaz(principal: Principal) -> None:
    if principal.has("SVC_NEXUS"):
        raise MdormError("NEXUS_YAZMA", "Nexus yayınlamaz ve yazmaz.", 403)


def _idem(session: Session, principal: Principal, request: Request, body: dict) -> JSONResponse | None:
    key = request.headers.get("idempotency-key")
    if not key or len(key) > 200:
        raise MdormError("IDEMPOTENCY", "Yazan uç Idempotency-Key başlığı ister.", 400)
    digest = sha256_text(canonical({"method": request.method, "path": request.url.path, "body": body}))
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"{principal.sub}|{key}"},
    )
    row = session.execute(
        text("SELECT request_hash, status_code, response_json FROM idempotency_record WHERE actor = :actor AND idem_key = :key"),
        {"actor": principal.sub, "key": key},
    ).one_or_none()
    if row is None:
        request.state.idem = {"key": key, "hash": digest, "actor": principal.sub}
        return None
    if str(row.request_hash).strip() != digest:
        raise MdormError("IDEMPOTENCY_CATISMA", "Aynı Idempotency-Key farklı gövdeyle kullanılamaz.", 409)
    response = JSONResponse(row.response_json, status_code=row.status_code)
    response.headers["Idempotent-Replay"] = "true"
    return response


def _store(session: Session, request: Request, status: int, body: dict, now: datetime) -> JSONResponse:
    idem = request.state.idem
    session.execute(
        text(
            """
            INSERT INTO idempotency_record (actor, idem_key, request_hash, method, path, status_code, response_json, created_at)
            VALUES (:actor, :key, :hash, :method, :path, :status, :body, :now)
            """
        ),
        {
            "actor": idem["actor"],
            "key": idem["key"],
            "hash": idem["hash"],
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "body": Jsonb(body),
            "now": now,
        },
    )
    return JSONResponse(body, status_code=status)


def _guard_business(principal: Principal) -> None:
    if not principal.can_read_business():
        raise MdormError("YETKI", "BT yöneticisi iş verisini görmez.", 403)


def _prova_saglik_hatasi(settings: Settings) -> bool:
    """Deneme anahtarı. Yalnız bilinen dev portu ve 8741 dışı. Port bilinmiyorsa kapalı kalır."""
    import os

    if os.environ.get("MDORM_PROVA_SAGLIK_HATASI") != "1":
        return False
    if str(getattr(settings, "env", "") or "").lower() != "dev":
        return False
    try:
        port = int(settings.port)
    except (TypeError, ValueError):
        return False
    if port < 1 or port > 65535 or port == 8741:
        return False
    return True


def _bilet_hazir(request: Request) -> bool:
    bilet = str(getattr(request.app.state.settings, "karar_bilet", "") or "")
    if len(bilet) < 32:
        return False
    session = request.app.state.session_factory()
    try:
        return bool(session.execute(text("SELECT mdorm_bilet_uygun(:bilet)"), {"bilet": bilet}).scalar())
    except Exception:
        return False
    finally:
        session.close()


def _yetki_hazir(request: Request) -> bool:
    tablolar = (
        "party",
        "party_identifier",
        "audit_log",
        "approval_task",
        "change_request",
        "alan_karti",
        "oznitelik_tanimi",
        "oznitelik_deger",
        "oznitelik_karar_kaydi",
        "kural_ailesi",
        "olay_katalogu",
        "kci_kimlik",
        "katalog_bosluk",
        "altin_aday",
        "altin_aday_karar",
        "altin_sozlesme",
    )
    session = request.app.state.session_factory()
    try:
        for tablo in tablolar:
            var = session.execute(text("SELECT to_regclass(:ad)"), {"ad": f"public.{tablo}"}).scalar()
            if not var:
                continue
            ok = session.execute(
                text("SELECT has_table_privilege(current_user, :tablo, 'SELECT')"),
                {"tablo": tablo},
            ).scalar()
            if not ok:
                return False
        return True
    except Exception:
        return False
    finally:
        session.close()


def _loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    return host in {"127.0.0.1", "::1"}


def _yerel_bilet(request: Request) -> bool:
    import hmac
    from pathlib import Path

    from mdorm.dosya_acl import access_is_private

    gelen = request.headers.get("x-mdorm-yerel") or ""
    if gelen and not gelen.isascii():
        raise ValueError("bilet")
    dosya = getattr(request.app.state.settings, "saglik_bilet_dosya", None)
    if not gelen or not dosya:
        return False
    try:
        yol = Path(dosya)
        if not access_is_private(yol):
            return False
        beklenen = yol.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError, ValueError):
        return False
    if len(beklenen) < 32:
        return False
    try:
        return hmac.compare_digest(gelen, beklenen)
    except (TypeError, ValueError):
        return False


def _surum_yerel(request: Request) -> bool:
    """Sürüm kimliksize çıkmaz. Oturum, loopback veya yerel bilet yeter."""
    if not request.app.state.settings.network_open:
        return True
    if _loopback(request) or _yerel_bilet(request):
        return True
    try:
        identify(request)
    except MdormError:
        return False
    return True


def _saglik_yetkili(request: Request) -> bool:
    settings: Settings = request.app.state.settings
    if not settings.network_open:
        return True
    try:
        identify(request)
    except MdormError:
        return False
    return True


def _saglik_kod_gorur(request: Request) -> bool:
    if not request.app.state.settings.network_open:
        return True
    if _loopback(request):
        return True
    try:
        if _yerel_bilet(request):
            return True
    except ValueError:
        return False
    return _saglik_yetkili(request)


def _saglik_red(request: Request, kod: str) -> JSONResponse | Response:
    if request.app.state.settings.network_open and kod == "GRANT_EKSIK" and not _saglik_kod_gorur(request):
        return Response(status_code=503)
    if request.app.state.settings.network_open and kod == "GRANT_EKSIK" and _saglik_kod_gorur(request):
        return JSONResponse({"kod": "GRANT_EKSIK"}, status_code=503)
    if _saglik_yetkili(request):
        return JSONResponse({"durum": "yetkisiz", "kod": kod}, status_code=503)
    return JSONResponse({"durum": "yetkisiz"}, status_code=503)


@router.get("/health")
def health(request: Request):
    settings: Settings = request.app.state.settings
    from mdorm import __version__

    yerel = request.headers.get("x-mdorm-yerel") or ""
    if yerel and not yerel.isascii():
        return JSONResponse({"kod": "BILET"}, status_code=400)
    if _prova_saglik_hatasi(settings):
        raise RuntimeError("prova saglik hatasi")
    if not _bilet_hazir(request):
        return _saglik_red(request, "BILET_EKSIK")
    if not _yetki_hazir(request):
        return _saglik_red(request, "GRANT_EKSIK")
    body = {"durum": "hazir"}
    if not _surum_yerel(request):
        return body
    body["ortam"] = settings.env
    body["surum"] = __version__
    body["sentetik"] = settings.allow_synthetic_oidc
    return body


@router.get("/gaps")
def gaps(principal: Principal = Depends(get_principal)):
    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Boşluk listesini bu rol göremez.", 403)
    return {"ekler": list(ANNEXES), "parametre_konulari": list(UNNAMED_TOPICS), "kabul_iddiasi": False}


@router.get("/parameters")
def parameters(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    rows = session.execute(text("SELECT code, topic, required, value, source_note FROM parameter_definition ORDER BY code")).mappings()
    return {"parametreler": [dict(row) for row in rows]}


@router.get("/parties")
def parties(q: str | None = None, vkn: str | None = None, firma: str | None = None, benzerlik: float | None = None, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return {
        "items": search_parties(session, principal, q, vkn, firma, benzerlik),
        "esik": benzerlik,
        "not": "Benzerlik eşiği çağrıda verilmezse pg_trgm kullanılmaz. Varsayılan 0,3 uygulanmaz.",
    }


@router.get("/parties/{party_id}")
def party_detail(party_id: str, as_of: datetime | None = None, request: Request = None, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    snapshot = party_as_of(session, party_id, as_of)
    if snapshot is None:
        raise MdormError("KAYIT_YOK", "Bu zaman noktasında altın kayıt yok.", 404)
    if not can_see(principal, snapshot["party"].get("scope_sektor"), snapshot["party"].get("scope_firma")):
        raise MdormError("KAYIT_YOK", "Bu zaman noktasında altın kayıt yok.", 404)
    view = present_party(snapshot, principal)
    if view.pop("erisim_logu"):
        from mdorm.domain import record_access

        record_access(session, principal, f"party:{party_id}", bool(view["maskelendi"]), snapshot, utcnow())
        append_audit(
            session,
            at=utcnow(),
            actor=principal.sub,
            position=principal.position_code,
            action="HASSAS_OKUMA",
            object_ref=f"party:{party_id}",
            detail={"maskelendi": view["maskelendi"], "as_of": as_of.isoformat() if as_of else None},
        )
    return view


@router.post("/change-requests")
def post_change(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    now = utcnow()
    result = create_change_request(session, principal, body, now, request.state.correlation_id)
    return _store(session, request, 201, result, now)


@router.post("/change-requests/{request_id}/submit")
def post_submit(request_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    body = {"request_id": request_id}
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    now = utcnow()
    return _store(session, request, 200, submit_change_request(session, principal, request_id, now), now)


@router.post("/approvals/{task_id}/decision")
def post_decision(task_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    gate = getattr(request.app.state, "yazma_rate", None)
    if gate is not None and not gate.allow(principal.sub):
        raise MdormError("HIZ", "Yazma hız sınırı aşıldı.", 429)
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    now = utcnow()
    result = decide_approval(session, principal, task_id, body.get("decision", ""), body.get("reason", ""), now, request.state.correlation_id)
    return _store(session, request, 200, result, now)


@router.post("/parties/{party_id}/deactivate")
def post_deactivate(party_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {"party_id": party_id})
    if replay:
        return replay
    now = utcnow()
    try:
        result = deactivate_party(session, principal, party_id)
    except MdormError as exc:
        return _store(session, request, exc.status, exc.govde(), now)
    return _store(session, request, 200, result, now)


@router.post("/controls/payment-window")
def post_payment(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business():
        raise MdormError("YETKI", "Ödeme penceresini iş verisi okuru görür.", 403)
    replay = _idem(session, principal, request, {})
    if replay:
        return replay
    now = utcnow()
    try:
        result = payment_window(session)
    except MdormError as exc:
        return _store(session, request, exc.status, exc.govde(), now)
    return _store(session, request, 200, result, now)


@router.post("/controls/migrated-bank")
def post_migrated(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, {})
    if replay:
        return replay
    now = utcnow()
    try:
        result = migrated_bank_window(session)
    except MdormError as exc:
        return _store(session, request, exc.status, exc.govde(), now)
    return _store(session, request, 200, result, now)


@router.post("/validate")
def post_validate(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    from mdorm.party import _party_payload, _duplicate

    payload = _party_payload(session, body)
    _duplicate(session, payload["identifiers"], None)
    return _store(session, request, 200, {"gecerli": True, "title_norm": payload["title_norm"]}, utcnow())


@router.get("/refdata/sectors")
def sectors(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    rows = session.execute(text("SELECT code, name, logo_firm_note, nexus_vertical, confirmation FROM ref_sector ORDER BY code")).mappings()
    return {"items": [dict(row) for row in rows], "kaynak": "Tasarım paketi §1.2. koyuncu.com teyidi A-11 ile yapılmadı."}


@router.get("/refdata/firms")
def firms(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    rows = session.execute(text("SELECT firma_no, title, tax_office, note, confirmation, activity FROM ref_logo_firm ORDER BY firma_no")).mappings()
    return {"items": [dict(row) for row in rows]}


@router.get("/refdata/account-codes/parse")
def parse_code(code: str, principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return parse_account_code(code)


@router.get("/products")
def products(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.masterdata import list_products

    return {
        "items": list_products(session, principal),
        "eksik": "67b tuz kod anahtarı yok. SKU, verilen ürün ve ambalaj kodunun ayırıcısız birleşimidir.",
    }


@router.get("/org-units")
def org_units(as_of: datetime | None = None, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.masterdata import list_org_units

    return {
        "items": list_org_units(session, as_of, principal),
        "as_of": as_of.isoformat() if as_of else None,
        "eksik": "12b JVO şablonu yok. Yüklenen birim dört eksen taşır; zaman noktası geçerlilik ve kayıt anını birlikte kullanır.",
    }


@router.get("/locations")
def locations(durum: str = "ONAYLI", session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.masterdata import list_locations

    return {"items": list_locations(session, durum, principal)}


@router.get("/refdata/{list_code}")
def refdata(list_code: str, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm.masterdata import list_refdata

    return {"list_code": list_code, "items": list_refdata(session, list_code), "not": "Liste boşsa değer uydurulmadı."}


@router.get("/quality/trust")
def trust(principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    require_topic("Kalite ağırlıkları ve yeşil/sarı eşikleri")


@router.get("/matches")
def matches(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    from mdorm import esleme_esik

    esikler = esleme_esik.guncel(session)
    if not esikler:
        require_topic("Mükerrer eşlemede otomatik öneri ve inceleme eşikleri")
    return {"esikler": esikler}


@router.get("/integration-catalog")
def catalog(principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return {"akislar": list(KEO), "canli_yazma": False, "dlq": None}


@router.post("/rule-requests")
def post_rule_request(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    now = utcnow()
    result = open_nexus_rule_request(session, principal, body, now, request.state.correlation_id)
    return _store(session, request, 201, result, now)


@router.post("/rules")
def post_rule(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    now = utcnow()
    if "rows" in body and "graph" not in body:
        body = {**body, "graph": table_graph(body["field"], body["rows"], body.get("hit_policy") or "UNIQUE", body.get("shadow_note"))}
    return _store(session, request, 201, create_rule(session, principal, body, now), now)


@router.post("/rules/{rule_id}/tests")
def post_tests(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    return _store(session, request, 200, run_tests(session, principal, rule_id, utcnow()), utcnow())


@router.post("/rules/{rule_id}/simulate")
def post_sim(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    return _store(session, request, 200, simulate(session, principal, rule_id, utcnow()), utcnow())


@router.post("/rules/{rule_id}/submit")
def post_rule_submit(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    return _store(session, request, 200, submit_rule(session, principal, rule_id, utcnow()), utcnow())


@router.post("/rules/{rule_id}/publish")
def post_publish(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    settings: Settings = request.app.state.settings
    return _store(session, request, 200, publish(session, principal, rule_id, utcnow(), request.state.correlation_id, settings.env), utcnow())


@router.post("/rules/{rule_id}/versions")
def post_version(rule_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    if "rows" in body and "graph" not in body:
        body = {**body, "graph": table_graph(body["field"], body["rows"], body.get("hit_policy") or "UNIQUE", body.get("shadow_note"))}
    return _store(session, request, 201, open_next_version(session, principal, rule_id, body, utcnow()), utcnow())


@router.post("/rules/{rule_id}/rollback")
def post_rollback(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    return _store(session, request, 202, request_rollback(session, principal, rule_id, utcnow()), utcnow())


@router.post("/rules/{rule_id}/retire")
def post_retire(rule_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _nexus_yazamaz(principal)
    replay = _idem(session, principal, request, {"rule_id": rule_id})
    if replay:
        return replay
    return _store(session, request, 202, request_retire(session, principal, rule_id, utcnow()), utcnow())


@router.post("/decide")
def post_decide(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    settings: Settings = request.app.state.settings
    result = decide_one(session, principal, body, utcnow(), request.state.correlation_id, settings.env)
    return _store(session, request, 200, result, utcnow())


@router.post("/decide:batch")
def post_batch(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    replay = _idem(session, principal, request, body)
    if replay:
        return replay
    settings: Settings = request.app.state.settings
    result = decide_batch(session, principal, body.get("calls") or [], utcnow(), request.state.correlation_id, settings.env)
    return _store(session, request, 200, result, utcnow())


@router.get("/decision-traces")
def traces(transaction_ref: str | None = None, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not principal.can_read_business():
        raise MdormError("YETKI", "Karar izini bu rol okuyamaz.", 403)
    from mdorm.scope import has_tum, scope_matches

    rows = session.execute(
        text(
            """
            SELECT id, decided_at, decision_key, ruleset_version, caller_position_code, transaction_ref,
                   correlation_id, outcome, fired, mode, input
            FROM decision_trace
            WHERE (CAST(:ref AS text) IS NULL OR transaction_ref = CAST(:ref AS text))
            ORDER BY seq DESC LIMIT 50
            """
        ),
        {"ref": transaction_ref},
    ).mappings()
    items = []
    for row in rows:
        raw = row["input"] if isinstance(row["input"], dict) else {}
        context = raw.get("context") or {}
        sektor = context.get("sektor")
        firma = context.get("firma")
        if sektor or firma:
            visible = scope_matches(principal, [sektor] if sektor else [], [firma] if firma else [])
        else:
            visible = has_tum(principal)
        if not visible:
            continue
        item = dict(row)
        item.pop("input", None)
        item["decided_at"] = item["decided_at"].isoformat()
        items.append(item)
    return {"items": items}


@router.get("/audit/verify")
def audit_verify(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if not (principal.has("IC_DENETIM") or principal.has("BT_YONETICISI") or principal.has("ANA_VERI_BIRIMI")):
        raise MdormError("YETKI", "Zincir doğrulamasını denetim, kontrol veya BT görür.", 403)
    from mdorm.auditlog import verify_access, verify_certificate

    return {
        "denetim": verify_audit(session),
        "karar": verify_trace(session),
        "erisim": verify_access(session),
        "imha": verify_certificate(session),
    }


@router.get("/rulesets/current")
def current_ruleset(session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    _guard_business(principal)
    return {"ruleset": latest_ruleset(session)}


def logo_write_blocked() -> None:
    raise MdormError("LOGO_YAZMA_KAPALI", "Logo yazma kapalıdır (G-08). Nexus bu yolu kullanmaz.", 403)
