"""FastAPI uygulaması. İçe aktarma yan etkisi yoktur; uvicorn fabrikayı çağırır."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from ulid import ULID
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from mdorm import __version__
from mdorm.api import router
from mdorm.api_hesap import router as hesap_router
from mdorm.api_anaveri import router as anaveri_router
from mdorm.api_belge import router as belge_router
from mdorm.api_draft import router as draft_router
from mdorm.api_extra import router as extra_router
from mdorm.api_katalog import router as katalog_router
from mdorm.clm_gate import ClmDogrulayiciGate, ClmServiceGate, DailyCap, NexusOkuyucuGate, RateGate
from mdorm.altin_aday import router as altin_router
from mdorm.ilerleme_api import router as ilerleme_router
from mdorm.clm_taraf import router as clm_router
from mdorm.kalite_ozeti import router as kalite_router
from mdorm.kyb_ozeti import router as kyb_ozeti_router
from mdorm.config import Settings, get_settings
from mdorm.db import assert_runtime_db, make_engine, make_session_factory
from mdorm.clm_gate import clm_path_allowed, nexus_okuyucu_yolu
from mdorm.api import identify
from mdorm.errors import ConfigError, MdormError
from mdorm.security import TokenService
from mdorm.ui import router as ui_router
from mdorm.upload_limit import UploadLimitMiddleware


def _bearer_or_cookie(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:]
    return request.cookies.get("mdorm_oturum") or ""


def apply_security_headers(response, request: Request):
    """200 ile aynı başlıklar. 401, 403 ve 429 de bunları taşır."""
    response.headers["X-Correlation-Id"] = request.state.correlation_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    if getattr(request.app.state, "settings", None) is not None and request.app.state.settings.https_enabled:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/v1/sozlesmeler/") and request.url.path.endswith("/pdf"):
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    else:
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


def _clm_blocked(request: Request):
    if clm_path_allowed(request.url.path):
        return None
    token = _bearer_or_cookie(request)
    if not token:
        return None
    nexus = getattr(request.app.state, "nexus_okuyucu", None)
    if nexus is not None and nexus.match(token) is not None:
        if nexus_okuyucu_yolu(request.method, request.url.path):
            return None
        response = JSONResponse(
            {"kod": "YETKI", "mesaj": "Nexus okuyucu belirteci yalnız kalite özetini okur.", "ayrintilar": {}},
            status_code=403,
        )
        return apply_security_headers(response, request)
    matched = request.app.state.clm_service.match(token)
    if matched is None:
        gate = getattr(request.app.state, "clm_dogrulayici", None)
        if gate is not None:
            matched = gate.match(token)
    principal = matched
    if principal is None:
        try:
            principal = request.app.state.tokens.verify(token)
        except MdormError:
            return None
    if principal.has("CLM_OKUYUCU") or principal.has("CLM_DOGRULAYICI"):
        response = JSONResponse(
            {"kod": "YETKI", "mesaj": "CLM servis belirteci yalnız kendi uçlarını kullanır.", "ayrintilar": {}},
            status_code=403,
        )
        return apply_security_headers(response, request)
    return None


_PUBLIC = {"/v1/giris", "/v1/health", "/giris", "/giris/parola"}
_NEXUS_YAZMA_IZIN = {("POST", "/v1/change-requests"), ("POST", "/v1/rule-requests"), ("POST", "/v1/decide"), ("POST", "/v1/decide:batch")}
_DOCS = {"/belgeler", "/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect", "/belgeler/oauth2-redirect"}
_MUST_UI = {"/hesap/sifre", "/cikis", "/giris", "/giris/parola"}


def _docs_path(path: str) -> bool:
    return path in _DOCS or path.startswith("/docs/") or path.startswith("/belgeler/")


def _json_auth(path: str) -> bool:
    return path.startswith("/v1") or path.startswith("/api/") or _docs_path(path)


def _nexus_yazma_engeli(request: Request, principal):
    if not principal.has("SVC_NEXUS") or request.method in {"GET", "HEAD", "OPTIONS"}:
        return None
    izin = request.url.path.rstrip("/") or "/"
    if (request.method, izin) in _NEXUS_YAZMA_IZIN:
        return None
    return JSONResponse(
        {"kod": "NEXUS_YAZMA", "mesaj": "Nexus yayınlamaz ve yazmaz.", "ayrintilar": {}},
        status_code=403,
    )


def _early_auth(request: Request):
    path = request.url.path
    if path.startswith("/static") or path.startswith("/dev-oidc"):
        return None
    settings = request.app.state.settings
    if _docs_path(path):
        if not settings.network_open:
            return None
        try:
            identify(request)
        except MdormError as exc:
            return JSONResponse(exc.govde(), status_code=exc.status)
        return None
    if path in _PUBLIC:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            try:
                principal = identify(request)
            except MdormError:
                return None
            blocked = _nexus_yazma_engeli(request, principal)
            if blocked is not None:
                return blocked
        return None
    needs = path.startswith("/v1") or path.startswith("/api/") or request.method in {"POST", "PUT", "PATCH", "DELETE"}
    if not needs:
        if request.method in {"GET", "HEAD"} and path not in _MUST_UI:
            cookie = request.cookies.get("mdorm_oturum") or ""
            if cookie and "." not in cookie:
                try:
                    principal = identify(request)
                except MdormError:
                    return None
                if principal.must_change:
                    return RedirectResponse("/hesap/sifre", status_code=303)
        return None
    try:
        principal = identify(request)
    except MdormError as exc:
        if path.startswith("/api/v1/taraf"):
            from mdorm.clm_taraf import _audit_anonymous

            bearer = request.headers.get("authorization", "")
            _audit_anonymous(request, "OTURUM_GECERSIZ" if bearer.lower().startswith("bearer ") else "OTURUM_YOK")
        if _json_auth(path):
            return JSONResponse(exc.govde(), status_code=exc.status)
        return RedirectResponse("/giris", status_code=303)
    blocked = _nexus_yazma_engeli(request, principal)
    if blocked is not None:
        return blocked
    if principal.must_change and path not in _MUST_UI and path not in {"/v1/hesap/sifre", "/v1/cikis"}:
        if _json_auth(path):
            return JSONResponse(
                {"kod": "SIFRE_DEGISTIR", "mesaj": "İlk girişte parola değiştirilir.", "ayrintilar": {}},
                status_code=403,
            )
        return RedirectResponse("/hesap/sifre", status_code=303)
    return None


def _json_guvenli(ham: str) -> bool:
    def ciftler(kayitlar):
        anahtar = []
        for ad, deger in kayitlar:
            if ad in anahtar:
                raise ValueError("cift")
            anahtar.append(ad)
        return dict(kayitlar)

    def sabit(_ad):
        raise ValueError("sayi")

    try:
        json.loads(ham, object_pairs_hook=ciftler, parse_constant=sabit)
    except (ValueError, json.JSONDecodeError):
        return False
    return True


class _IzFiltresi(logging.Filter):
    """Hata izi kimlik, parametre ve korelasyon kimliği taşımaz."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info or record.stack_info or record.exc_text:
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
            record.msg = "istek tamamlanamadi"
            record.args = ()
        return True


def _iz_filtresi() -> None:
    filtre = _IzFiltresi()
    for ad in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(ad).addFilter(filtre)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def _lifespan(app: FastAPI):
        try:
            from mdorm.clm_dogrulama import release_stale_reservations

            with app.state.session_factory() as session:
                release_stale_reservations(session)
        except Exception:
            pass
        yield
        app.state.engine.dispose()

    try:
        factory = make_session_factory(engine)
        from mdorm.apivom import load_settings

        load_settings()
        with factory() as session:
            assert_runtime_db(session, settings)
        from mdorm.grants import DEV_BILET, bilet_oku

        dosya = settings.karar_bilet_dosya
        if dosya:
            try:
                settings.karar_bilet = bilet_oku(dosya)
            except Exception as exc:
                settings.karar_bilet = ""
                neden = str(exc) if isinstance(exc, ValueError) and str(exc) in {"acl", "bilet"} else type(exc).__name__
                logging.getLogger("mdorm").warning("karar bileti okunamadi kod=%s", neden)
        if settings.karar_bilet == DEV_BILET:
            settings.karar_bilet = ""
    except Exception:
        engine.dispose()
        raise
    app = FastAPI(
        title="MDORM",
        version=__version__,
        description=(
            "Anayeri ve kural motoru, sentetik DEV dilimi. "
            "40a kabul matrisi ekte olmadığı için bu belge kabul tutanağı değildir. "
            "Canlı Logo ve Nexus yazımı kapalıdır."
        ),
        docs_url="/belgeler",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        lifespan=_lifespan,
    )
    _iz_filtresi()
    app.state.settings = settings
    app.state.session_factory = factory
    app.state.engine = engine
    app.state.tokens = TokenService(settings)
    app.state.clm_service = ClmServiceGate(settings)
    app.state.clm_dogrulayici = ClmDogrulayiciGate(settings)
    if app.state.clm_service.same_secret(app.state.clm_dogrulayici):
        engine.dispose()
        raise ConfigError("CLM okuyucu ve doğrulayıcı aynı belirteci kullanamaz.")
    app.state.nexus_okuyucu = NexusOkuyucuGate(settings)
    if app.state.nexus_okuyucu.same_secret(app.state.clm_service) or app.state.nexus_okuyucu.same_secret(app.state.clm_dogrulayici):
        engine.dispose()
        raise ConfigError("Nexus okuyucu belirteci CLM belirteçleriyle aynı olamaz.")
    app.state.nexus_okuyucu_rate = RateGate(settings.nexus_okuyucu_rate_per_minute)
    app.state.clm_rate = RateGate(settings.clm_rate_per_minute)
    app.state.yazma_rate = RateGate(settings.clm_rate_per_minute)
    app.state.clm_dogrula_rate = RateGate(settings.clm_dogrulayici_rate_per_minute)
    app.state.clm_dogrula_gun = DailyCap(settings.clm_dogrulayici_daily_cap)
    app.state.clm_anon_audit = RateGate(settings.clm_anon_audit_per_minute)
    app.include_router(router)
    app.include_router(hesap_router)
    app.include_router(anaveri_router)
    app.include_router(clm_router)
    app.include_router(kalite_router)
    app.include_router(kyb_ozeti_router)
    app.include_router(altin_router)
    app.include_router(ilerleme_router)
    app.include_router(extra_router)
    app.include_router(katalog_router)
    app.include_router(draft_router)
    app.include_router(belge_router)
    app.include_router(ui_router)
    app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "ui" / "static"), name="static")

    @app.api_route("/docs", methods=["GET", "HEAD"], include_in_schema=False)
    def docs_alias(request: Request):
        if settings.network_open:
            identify(request)
        return RedirectResponse("/belgeler", status_code=303)

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        gelen_iz = request.headers.get("x-correlation-id")
        if gelen_iz is not None and len(gelen_iz) > 200:
            request.state.correlation_id = "bicim"
            return apply_security_headers(
                JSONResponse(
                    {"kod": "BICIM", "mesaj": "correlation_id en çok 200 karakter.", "ayrintilar": {}},
                    status_code=422,
                ),
                request,
            )
        request.state.correlation_id = gelen_iz or str(ULID())
        ctype = request.headers.get("content-type") or ""
        if request.method in {"POST", "PUT", "PATCH"} and "json" in ctype.lower():
            try:
                ham = (await request.body()).decode("utf-8")
            except UnicodeDecodeError:
                return apply_security_headers(
                    JSONResponse({"kod": "BICIM", "mesaj": "Gövde JSON olmalıdır.", "ayrintilar": {}}, status_code=422),
                    request,
                )
            if ham.strip() and not _json_guvenli(ham):
                return apply_security_headers(
                    JSONResponse({"kod": "BICIM", "mesaj": "Gövde JSON olmalıdır.", "ayrintilar": {}}, status_code=422),
                    request,
                )
        if "\x00" in request.url.path:
            return apply_security_headers(
                JSONResponse({"kod": "BICIM", "mesaj": "Adreste boş karakter kabul edilmez.", "ayrintilar": {}}, status_code=422),
                request,
            )
        early = await run_in_threadpool(_early_auth, request)
        if early is not None:
            return apply_security_headers(early, request)
        blocked = await run_in_threadpool(_clm_blocked, request)
        if blocked is not None:
            return blocked
        response = await call_next(request)
        return apply_security_headers(response, request)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError):
        body = {"kod": "BICIM", "mesaj": "Gövde JSON olmalıdır.", "ayrintilar": {}}
        return apply_security_headers(JSONResponse(body, status_code=422), request)

    @app.exception_handler(json.JSONDecodeError)
    async def handle_json(request: Request, exc: json.JSONDecodeError):
        if not getattr(request.state, "correlation_id", None):
            request.state.correlation_id = request.headers.get("x-correlation-id") or str(ULID())
        return apply_security_headers(
            JSONResponse({"kod": "BICIM", "mesaj": "Gövde JSON olmalıdır.", "ayrintilar": {}}, status_code=422),
            request,
        )

    @app.exception_handler(Exception)
    async def handle_any(request: Request, exc: Exception):
        if isinstance(exc, MdormError):
            if not getattr(request.state, "correlation_id", None):
                request.state.correlation_id = request.headers.get("x-correlation-id") or str(ULID())
            return apply_security_headers(JSONResponse(exc.govde(), status_code=exc.status), request)
        if not getattr(request.state, "correlation_id", None):
            request.state.correlation_id = request.headers.get("x-correlation-id") or str(ULID())
        return apply_security_headers(
            JSONResponse(
                {
                    "kod": "HATA",
                    "mesaj": "İstek tamamlanamadı.",
                    "ayrintilar": {},
                    "korelasyon": request.state.correlation_id,
                },
                status_code=500,
            ),
            request,
        )

    @app.exception_handler(MdormError)
    async def handle_mdorm(request: Request, exc: MdormError):
        if not getattr(request.state, "correlation_id", None):
            request.state.correlation_id = request.headers.get("x-correlation-id") or str(ULID())
        return apply_security_headers(JSONResponse(exc.govde(), status_code=exc.status), request)

    app.add_middleware(UploadLimitMiddleware)

    if settings.allow_synthetic_oidc:
        @app.get("/dev-oidc/.well-known/openid-configuration")
        def discovery():
            issuer = settings.synthetic_issuer
            return {
                "issuer": issuer,
                "jwks_uri": issuer + "/jwks",
                "authorization_endpoint": issuer + "/authorize",
                "token_endpoint": issuer + "/token",
                "response_types_supported": ["code"],
                "subject_types_supported": ["public"],
                "id_token_signing_alg_values_supported": ["RS256"],
                "note": "Yalnız sentetik DEV. Üretim sağlayıcısı değildir.",
            }

        @app.get("/dev-oidc/jwks")
        def jwks():
            return {"keys": [app.state.tokens.public_jwk()]}

    return app
