"""Türkçe yönetim arayüzü. Sunucu tarafında işlenir; CDN yoktur."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from mdorm.errors import MdormError
from mdorm.jsonutil import sha256_text
from mdorm.gaps import ANNEXES, UNNAMED_TOPICS
from mdorm.domain import set_retention, verify_external
from mdorm.dsar import open_request
from mdorm.gtin import validate_gtin
from mdorm.logo_read import read_sql
from mdorm.masterdata import create_product_bundle, list_locations, list_org_units, list_products
from mdorm.party import create_change_request, decide_approval, party_as_of, search_parties, submit_change_request, utcnow
from mdorm.domain import record_access
from mdorm.present import mask_tree, present_party
from mdorm.scope import can_see, task_visible
from mdorm.rulebook import create_rule, publish, run_tests, simulate, submit_rule, table_graph
from mdorm.security import FIXTURES, fixture_by_position
from mdorm.validators import sentetik_tckn, sentetik_vkn
from mdorm.decide import decide_one
from mdorm.auditlog import verify_audit, verify_trace
from psycopg.types.json import Jsonb
from sqlalchemy import text

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def _principal(request: Request):
    token = request.cookies.get("mdorm_oturum")
    if not token:
        return None
    if request.app.state.settings.network_open or "." not in token:
        if "." in token:
            return None
        from mdorm.hesap import session_principal

        db = request.app.state.session_factory()
        try:
            return session_principal(db, token)
        finally:
            db.close()
    try:
        return request.app.state.tokens.verify(token)
    except MdormError:
        return None


def _new_form_key() -> str:
    from ulid import ULID

    return str(ULID())


def _ctx(request: Request, **extra):
    principal = _principal(request)
    extra.setdefault("idem", _new_form_key())
    return {
        "request": request,
        "principal": principal,
        "hata": request.query_params.get("hata"),
        "ortam": request.app.state.settings.env,
        **extra,
    }


def _session(request: Request):
    return request.app.state.session_factory()


_PENDING = """
SELECT t.id, t.id AS gorev, t.subject_type, t.required_role, t.subject_id, t.requested_by, t.created_at,
       c.payload, c.requested_by_position, c.channel, c.entity_type, c.status AS talep_durum,
       r.title, r.sentence, r.author_position_code, r.decision_key, r.scope AS rule_scope
FROM approval_task t
LEFT JOIN change_request c ON t.subject_type = 'change_request' AND c.id = t.subject_id
LEFT JOIN rule_definition r ON t.subject_type LIKE 'rule%' AND r.rule_id = t.subject_id
WHERE t.status = 'BEKLIYOR'
ORDER BY t.created_at DESC
"""


def _visible_tasks(session, principal) -> list[dict]:
    from mdorm.scope import annotate_merge

    rows = session.execute(text(_PENDING)).mappings().all()
    return [dict(row) for row in rows if task_visible(principal, annotate_merge(session, row))]


def _onay_kuyrugu(session, principal) -> list[dict]:
    """BT iş okumaz. Ekranda yalnız onaylayabildiği görev türü kalır."""
    from mdorm.scope import bt_onay_gorevi

    if not principal.can_read_business() and not principal.has("BT_YONETICISI"):
        return []
    rows = _visible_tasks(session, principal)
    if principal.has("BT_YONETICISI") and not principal.can_read_business():
        return [row for row in rows if bt_onay_gorevi(row)]
    return rows


def _form_seen(session, principal, key: str) -> bool:
    if not key or len(key) > 200:
        raise MdormError("IDEMPOTENCY", "Form anahtarı zorunlu.", 400)
    return (
        session.execute(
            text("SELECT 1 FROM idempotency_record WHERE actor = :actor AND idem_key = :key"),
            {"actor": principal.sub, "key": key},
        ).scalar()
        is not None
    )


def _form_store(session, principal, key: str, path: str, status: int, body: dict) -> None:
    session.execute(
        text(
            """
            INSERT INTO idempotency_record (actor, idem_key, request_hash, method, path, status_code, response_json, created_at)
            VALUES (:actor, :key, :hash, 'POST', :path, :status, :body, :now)
            """
        ),
        {
            "actor": principal.sub,
            "key": key,
            "hash": sha256_text(key),
            "path": path,
            "status": status,
            "body": Jsonb(body),
            "now": utcnow(),
        },
    )


def _csrf(request: Request) -> None:
    principal = _principal(request)
    form_csrf = request.headers.get("x-csrf") 
    # Form data is read by the caller; this helper checks the already parsed value.
    if principal is None:
        raise MdormError("OTURUM_YOK", "Oturum açın.", 401)


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        bekleyen = len(_onay_kuyrugu(session, principal))
        params = session.execute(text("SELECT code, topic, value IS NULL AS bos FROM parameter_definition ORDER BY code")).mappings().all()
    return templates.TemplateResponse(request, "ana.html", _ctx(request, bekleyen=bekleyen, parametreler=list(params), ek_sayisi=len(ANNEXES)))


@router.get("/giris", response_class=HTMLResponse)
def giris(request: Request):
    if not request.app.state.settings.allow_synthetic_oidc:
        return templates.TemplateResponse(request, "giris.html", _ctx(request, pozisyonlar=[], kapali=True))
    return templates.TemplateResponse(request, "giris.html", _ctx(request, pozisyonlar=FIXTURES, kapali=False))


@router.post("/giris")
def giris_post(request: Request, position_code: str = Form(...)):
    if not request.app.state.settings.allow_synthetic_oidc:
        raise MdormError("SENTETIK_OIDC_KAPALI", "Sentetik giriş kapalı.", 403)
    fixture = fixture_by_position(position_code)
    csrf = secrets.token_urlsafe(24)
    token = request.app.state.tokens.issue(fixture, csrf)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("mdorm_oturum", token, httponly=True, samesite="lax", path="/", secure=False)
    return response


@router.post("/giris/parola")
def giris_parola(request: Request, username: str = Form(...), password: str = Form(...)):
    from mdorm.hesap import login

    with _session(request) as session:
        try:
            principal_row, session_id, _csrf = login(session, username, password, request.client.host if request.client else "yerel")
        except MdormError as exc:
            return RedirectResponse(f"/giris?hata={exc.kod}", status_code=303)
    target = "/hesap/sifre" if principal_row.must_change else "/"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie("mdorm_oturum", session_id, httponly=True, secure=True, samesite="strict", path="/")
    return response


@router.post("/cikis")
def cikis(request: Request, csrf: str = Form("")):
    principal = _principal(request)
    if principal is None:
        response = RedirectResponse("/giris", status_code=303)
        response.delete_cookie("mdorm_oturum", path="/")
        return response
    _form_csrf(principal, csrf)
    token = request.cookies.get("mdorm_oturum") or ""
    if token and "." not in token:
        from mdorm.hesap import logout

        with _session(request) as session:
            logout(session, token, request.client.host if request.client else "yerel")
    response = RedirectResponse("/giris", status_code=303)
    response.delete_cookie("mdorm_oturum", path="/")
    return response


@router.get("/hesap/sifre", response_class=HTMLResponse)
def sifre_sayfa(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "sifre.html", _ctx(request, csrf=principal.csrf))


@router.post("/hesap/sifre")
def sifre_kaydet(request: Request, password: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm.hesap import change_password

    token = request.cookies.get("mdorm_oturum") or ""
    with _session(request) as session:
        change_password(session, principal.sub, password, request.client.host if request.client else "yerel", token if "." not in token else "")
    return RedirectResponse("/", status_code=303)


def _form_csrf(principal, csrf: str) -> None:
    if principal is None or not csrf or csrf != principal.csrf:
        raise MdormError("CSRF", "Form CSRF belirteci geçersiz.", 403)


@router.get("/kullanicilar", response_class=HTMLResponse)
def kullanicilar_sayfa(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not principal.has("BT_YONETICISI"):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Kullanıcı yönetimini BT yöneticisi yapar."), status_code=403)
    from mdorm.hesap import list_users

    with _session(request) as session:
        items = list_users(session)
    return templates.TemplateResponse(request, "kullanicilar.html", _ctx(request, kullanicilar=items, csrf=principal.csrf))


@router.post("/kullanicilar/ekle")
def kullanicilar_ekle(
    request: Request,
    username: str = Form(...),
    rol: str = Form(...),
    csrf: str = Form(...),
    sektor: str = Form(""),
    firma: str = Form(""),
):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kullanıcı yönetimini BT yöneticisi yapar.", 403)
    from mdorm.hesap import AYRIK, assign_scope, create_user, grant_role_allowed, random_password

    if rol.strip().lower() in AYRIK:
        raise MdormError("GOREV", "Ayrıcalıklı hesabın parolası bu formda gösterilmez.", 403)
    password = random_password()
    with _session(request) as session:
        grant_role_allowed(principal, rol, "", session, request.client.host if request.client else "yerel")
        user_id = create_user(
            session,
            username,
            password,
            rol,
            must_change=True,
            acan=principal.position_title or principal.sub,
            ip=request.client.host if request.client else "yerel",
        )
        if sektor or firma:
            assign_scope(session, principal, user_id, sektor, firma, request.client.host if request.client else "yerel")
        else:
            session.commit()
    return templates.TemplateResponse(
        request,
        "gecici.html",
        _ctx(request, parola=password, csrf=principal.csrf),
    )


@router.post("/kullanicilar/rol")
def kullanicilar_rol(request: Request, user_id: str = Form(...), rol: str = Form(...), csrf: str = Form(...), teslim_alan: str = Form("")):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kullanıcı yönetimini BT yöneticisi yapar.", 403)
    from mdorm.hesap import rol_ver

    with _session(request) as session:
        sonuc = rol_ver(session, principal, user_id, rol, request.client.host if request.client else "yerel", teslim_alan)
    if sonuc.get("zarf_id"):
        return templates.TemplateResponse(request, "gecici.html", _ctx(request, parola="", csrf=principal.csrf, zarf=True))
    return RedirectResponse("/kullanicilar", status_code=303)


@router.post("/kullanicilar/kapat")
def kullanicilar_kapat(request: Request, user_id: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kullanıcı yönetimini BT yöneticisi yapar.", 403)
    from mdorm.hesap import set_active

    with _session(request) as session:
        set_active(session, user_id, False, principal)
    return RedirectResponse("/kullanicilar", status_code=303)


@router.post("/kullanicilar/sifirla")
def kullanicilar_sifirla(request: Request, user_id: str = Form(...), csrf: str = Form(...), teslim: str = Form("")):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kullanıcı yönetimini BT yöneticisi yapar.", 403)
    from mdorm.hesap import reset_password, teslim_dogrula, zarf_koy

    with _session(request) as session:
        roller = session.execute(text("SELECT roles FROM app_user WHERE id = :id"), {"id": user_id}).scalar()
        ayrik = bool(set(roller or []) & {"VERI_YONETIMI", "KVKK_SORUMLUSU", "ANA_VERI_BIRIMI"})
        if ayrik:
            teslim_dogrula(session, teslim, principal.sub)
            password = reset_password(session, user_id, request.client.host if request.client else "yerel", principal, commit=False)
            zarf_koy(session, principal, user_id, teslim, password)
            session.commit()
            return templates.TemplateResponse(request, "gecici.html", _ctx(request, parola="", csrf=principal.csrf, zarf=True))
        password = reset_password(session, user_id, request.client.host if request.client else "yerel", principal)
    return templates.TemplateResponse(request, "gecici.html", _ctx(request, parola=password, csrf=principal.csrf))


@router.post("/kullanicilar/kapsam")
def kullanicilar_kapsam(request: Request, user_id: str = Form(...), sektor: str = Form(...), firma: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kapsamı yalnız BT yöneticisi verir.", 403)
    from mdorm.hesap import assign_scope

    with _session(request) as session:
        assign_scope(session, principal, user_id, sektor, firma, request.client.host if request.client else "yerel")
    return RedirectResponse("/kullanicilar", status_code=303)


@router.post("/kullanicilar/kapsam-kapat")
def kullanicilar_kapsam_kapat(request: Request, scope_id: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not principal.has("BT_YONETICISI"):
        raise MdormError("YETKI", "Kapsamı yalnız BT yöneticisi kapatır.", 403)
    from mdorm.hesap import retire_scope

    with _session(request) as session:
        retire_scope(session, principal, scope_id, request.client.host if request.client else "yerel")
    return RedirectResponse("/kullanicilar", status_code=303)


@router.get("/partiler/yeni", response_class=HTMLResponse)
def yeni_parti(request: Request):
    if _principal(request) is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        sectors = session.execute(text("SELECT code, name, confirmation FROM ref_sector WHERE confirmation <> 'BOS' ORDER BY code")).mappings().all()
        firms = session.execute(text("SELECT firma_no, title, activity FROM ref_logo_firm WHERE activity = 'AKTIF' ORDER BY firma_no")).mappings().all()
    return templates.TemplateResponse(
        request,
        "parti_form.html",
        _ctx(request, sektorler=list(sectors), firmalar=list(firms), onerilen=request.query_params.get("kimlik", "")),
    )


@router.post("/araclar/kimlik")
def kimlik(request: Request, tur: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    value = sentetik_vkn() if tur == "VKN" else sentetik_tckn()
    return RedirectResponse(f"/partiler/yeni?kimlik={value}&tur={tur}", status_code=303)


@router.post("/partiler/yeni")
def parti_kaydet(
    request: Request,
    csrf: str = Form(...),
    title_raw: str = Form(...),
    party_type: str = Form(...),
    id_type: str = Form(...),
    id_value: str = Form(...),
    country: str = Form("TR"),
    data_class: str = Form("IC"),
    firma: str = Form(...),
    sektor: str = Form(...),
    valid_from: str = Form(...),
    channel: str = Form("UYGULAMA"),
    change_type: int = Form(2),
    idem: str = Form(...),
):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris?hata=Oturum", status_code=303)
    body = {
        "entity_type": "party",
        "change_type": int(change_type),
        "channel": channel,
        "source": "KULLANICI",
        "payload": {
            "party_type": party_type,
            "title_raw": title_raw,
            "country": country,
            "data_class": data_class,
            "scope_firma": [firma],
            "scope_sektor": [sektor],
            "identifiers": [{"id_type": id_type, "id_value": id_value, "country": country}],
            "roles": ["MUSTERI"] if party_type == "TUZEL" else [],
            "valid_from": valid_from,
            "critical": False,
            "changed_fields": ["title_raw"] if int(change_type) == 3 else [],
        },
    }
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/onay", status_code=303)
            try:
                created = create_change_request(session, principal, body, utcnow(), request.state.correlation_id)
                submitted = submit_change_request(session, principal, created["id"], utcnow())
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/partiler/yeni", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/partiler/yeni?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/partiler/yeni", 201, {"id": submitted["id"]})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/partiler/yeni?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/onay?talep={submitted['id']}", status_code=303)


@router.get("/onay", response_class=HTMLResponse)
def onay(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        rows = _onay_kuyrugu(session, principal)
    cleaned = []
    for row in rows:
        item = dict(row)
        item["payload"] = mask_tree(item.get("payload"), principal)
        cleaned.append(item)
    return templates.TemplateResponse(request, "onay.html", _ctx(request, gorevler=cleaned, idem=_new_form_key()))


@router.post("/onay/{task_id}")
def onay_karar(task_id: str, request: Request, csrf: str = Form(...), decision: str = Form(...), reason: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    try:
        with _session(request) as session:
            seen = session.execute(
                text("SELECT 1 FROM idempotency_record WHERE actor = :actor AND idem_key = :key"),
                {"actor": principal.sub, "key": idem},
            ).scalar()
            if seen:
                return RedirectResponse("/onay", status_code=303)
            result = decide_approval(session, principal, task_id, decision, reason, utcnow(), request.state.correlation_id)
            session.execute(
                text(
                    """
                    INSERT INTO idempotency_record (actor, idem_key, request_hash, method, path, status_code, response_json, created_at)
                    VALUES (:actor, :key, :hash, 'POST', :path, 200, :body, :now)
                    """
                ),
                {
                    "actor": principal.sub,
                    "key": idem,
                    "hash": "ui",
                    "path": f"/onay/{task_id}",
                    "body": Jsonb({"durum": result.get("durum")}),
                    "now": utcnow(),
                },
            )
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/onay?hata={exc.mesaj}", status_code=303)
    target = result.get("entity_id")
    if target and result.get("durum") == "AKTIF":
        return RedirectResponse(f"/partiler/{target}", status_code=303)
    if result.get("rule_id") and result.get("durum") == "ONAYLANDI":
        return RedirectResponse(f"/kurallar/{result['rule_id']}", status_code=303)
    return RedirectResponse("/onay", status_code=303)


@router.get("/partiler/{party_id}", response_class=HTMLResponse)
def parti(party_id: str, request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not principal.can_read_business():
        return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Kayıt yok."), status_code=404)
    with _session(request) as session:
        snapshot = party_as_of(session, party_id, None)
        if snapshot is None or not can_see(principal, snapshot["party"].get("scope_sektor"), snapshot["party"].get("scope_firma")):
            return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Kayıt yok."), status_code=404)
        view = present_party(snapshot, principal)
        if view.get("erisim_logu"):
            record_access(session, principal, f"party:{party_id}", bool(view.get("maskelendi")), snapshot, utcnow())
            session.commit()
        from mdorm import sicil as _sicil

        from mdorm import kimlik_dogrulama as _kd

        tur = snapshot["party"].get("party_type")
        # Gerçek kişide (şahıs işletmesi) sicil yalnız maskesiz görüntüleme yetkisinde gösterilir.
        sicil_kaydi = _sicil.guncel(session, party_id) if tur == "TUZEL" or (tur == "GERCEK" and not view.get("maskelendi")) else None
        akis = _kd.akis(session, party_id)
        dogrulama = _kd.guncel(session, party_id) if tur == "GERCEK" else None
        from mdorm import risk as _risk

        risk_durum = _risk.guncel(session, party_id, utcnow())
        from mdorm import kyb as _kyb

        kyb_bilgi = _kyb.kart_bilgisi(session, party_id) if tur == "TUZEL" else None
        from mdorm import altin_isaret as _ai

        altin_isaret = _ai.kart_durumu(session, party_id)
        from mdorm import kyb_aday as _ka

        kyb_aday = _ka.kart_durumu(session, party_id)
        from mdorm import tur_duzeltme as _td

        tur_duzelt = _td.kart_durumu(session, party_id)
        from mdorm import dis_dogrulama as _dd

        dis_dogrulama = _dd.kart_bilgisi(session, party_id) if _dd.gorur(principal) else []
        from mdorm import kisi_kurum as _kk
        from mdorm.present import _gercek_tam

        kurum_baglari = _kk.baglar(session, party_id, utcnow().date())
        if not _gercek_tam(principal):
            for b in kurum_baglari:
                if b["taraf"] == "kurum":
                    b["kisi_ad"] = ""
        bireysel = tur == "GERCEK" and session.execute(
            text("SELECT 1 FROM party_role WHERE party_id = :p AND role_type = 'BIREYSEL_MUSTERI'"), {"p": party_id}
        ).first() is not None
    return templates.TemplateResponse(
        request, "parti.html", _ctx(request, kayit=view, sicil=sicil_kaydi, risk=risk_durum, risk_ad=_risk.SEVIYE_AD,
                                    akis=akis, dogrulama=dogrulama, kurum_baglari=kurum_baglari, bireysel_musteri=bireysel,
                                    kyb=kyb_bilgi, altin_isaret=altin_isaret,
                                    kyb_aday=kyb_aday, tur_duzelt=tur_duzelt, dis_dogrulama=dis_dogrulama,
                                    dd_sonuc_ad=_dd.SONUC_AD, dd_kaynak=_dd.KAYNAKLAR)
    )


@router.get("/kurallar/yeni", response_class=HTMLResponse)
def yeni_kural(request: Request):
    if _principal(request) is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "kural_form.html", _ctx(request))


@router.post("/kurallar/yeni")
def kural_kaydet(
    request: Request,
    csrf: str = Form(...),
    rule_id: str = Form(...),
    title: str = Form(...),
    decision_key: str = Form(...),
    field: str = Form(...),
    when_pass: str = Form(...),
    when_fail: str = Form(...),
    outcome_fail: str = Form("KESIN_ENGEL"),
    fail_policy: str = Form(...),
    valid_from: str = Form(...),
    source_ref: str = Form(...),
    idem: str = Form(...),
):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    rows = [
        {"when": when_fail, "sonuc": outcome_fail, "gerekce": "Kosul takildi"},
        {"when": when_pass, "sonuc": "TEMIZ", "gerekce": "Kosul temiz"},
    ]
    graph = table_graph(field, rows)
    body = {
        "rule_id": rule_id,
        "family": "R8",
        "title": title,
        "decision_key": decision_key,
        "event": "diger",
        "source_type": "YONETISIM_KARARI",
        "source_ref": source_ref,
        "layer": "GRUP",
        "inputs": [field],
        "graph": graph,
        "declared_outcome": outcome_fail,
        "mode": "GOLGE",
        "fail_policy": fail_policy,
        "valid_from": valid_from,
        "tests": [
            {"kind": "GECEN", "name": "gecen", "facts": {field: False}, "expect_outcome": "TEMIZ"},
            {"kind": "TAKILAN", "name": "takilan", "facts": {field: True}, "expect_outcome": outcome_fail},
            {"kind": "SINIR", "name": "sinir", "facts": {}, "expect_outcome": "BILGI_EKSIK"},
        ],
    }
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse(f"/kurallar/{rule_id}", status_code=303)
            try:
                create_rule(session, principal, body, utcnow())
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/kurallar/yeni", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/kurallar/yeni?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/kurallar/yeni", 201, {"rule_id": rule_id})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/kurallar/yeni?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/kurallar/{rule_id}", status_code=303)


@router.get("/kurallar/{rule_id}", response_class=HTMLResponse)
def kural(rule_id: str, request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        rule = session.execute(text("SELECT * FROM rule_definition WHERE rule_id = :id"), {"id": rule_id}).mappings().one_or_none()
        tests = session.execute(text("SELECT kind, expect_outcome, last_passed FROM rule_test_case WHERE rule_id = :id ORDER BY kind"), {"id": rule_id}).mappings().all()
    if rule is None:
        return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Kural yok."), status_code=404)
    return templates.TemplateResponse(
        request,
        "kural.html",
        _ctx(
            request,
            kural=dict(rule),
            testler=list(tests),
            test_idem=_new_form_key(),
            sim_idem=_new_form_key(),
            gonder_idem=_new_form_key(),
            yayin_idem=_new_form_key(),
        ),
    )


@router.post("/kurallar/{rule_id}/test")
def kural_test(rule_id: str, request: Request, csrf: str = Form(...), idem: str = Form(...)):
    return _kural_adim(request, rule_id, csrf, idem, run_tests)


@router.post("/kurallar/{rule_id}/simule")
def kural_sim(rule_id: str, request: Request, csrf: str = Form(...), idem: str = Form(...)):
    return _kural_adim(request, rule_id, csrf, idem, simulate)


@router.post("/kurallar/{rule_id}/gonder")
def kural_gonder(rule_id: str, request: Request, csrf: str = Form(...), idem: str = Form(...)):
    return _kural_adim(request, rule_id, csrf, idem, submit_rule)


@router.post("/kurallar/{rule_id}/yayinla")
def kural_yayin(rule_id: str, request: Request, csrf: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)

    def _publish(session, who, rule, now):
        return publish(session, who, rule, now, request.state.correlation_id, request.app.state.settings.env)

    return _kural_adim(request, rule_id, csrf, idem, _publish)


def _kural_adim(request: Request, rule_id: str, csrf: str, idem: str, fn):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    path = f"/kurallar/{rule_id}"
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse(path, status_code=303)
            try:
                fn(session, principal, rule_id, utcnow())
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, path, exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"{path}?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, path, 200, {"rule_id": rule_id})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"{path}?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(path, status_code=303)


@router.get("/karar", response_class=HTMLResponse)
def karar_form(request: Request):
    if _principal(request) is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "karar.html", _ctx(request, sonuc=None))


@router.post("/karar", response_class=HTMLResponse)
def karar_calistir(
    request: Request,
    csrf: str = Form(...),
    decision_key: str = Form(...),
    transaction_ref: str = Form(...),
    field: str = Form(...),
    value: str = Form(...),
    firma: str = Form(""),
    sektor: str = Form(""),
    idem: str = Form(...),
):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    fact: bool | None
    if value == "true":
        fact = True
    elif value == "false":
        fact = False
    else:
        fact = None
    facts = {} if fact is None else {field: fact}
    body = {
        "decision_key": decision_key,
        "transaction": {"system": "sentetik", "type": "diger", "ref": transaction_ref, "at": datetime.now(timezone.utc).isoformat()},
        "context": {"firma": firma or None, "sektor": sektor or None},
        "facts": facts,
    }
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/karar", status_code=303)
            try:
                result = decide_one(session, principal, body, utcnow(), request.state.correlation_id, request.app.state.settings.env)
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/karar", exc.status, exc.govde())
                session.commit()
                return templates.TemplateResponse(request, "karar.html", _ctx(request, sonuc=None, hata=exc.mesaj))
            _form_store(session, principal, idem, "/karar", 200, {"outcome": result.get("outcome")})
            session.commit()
    except MdormError as exc:
        return templates.TemplateResponse(request, "karar.html", _ctx(request, sonuc=None, hata=exc.mesaj))
    return templates.TemplateResponse(request, "karar.html", _ctx(request, sonuc=result))


@router.get("/bosluklar", response_class=HTMLResponse)
def bosluklar(request: Request):
    if _principal(request) is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "bosluklar.html", _ctx(request, ekler=ANNEXES, konular=UNNAMED_TOPICS))


@router.get("/denetim", response_class=HTMLResponse)
def denetim(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        rapor = {"denetim": verify_audit(session), "karar": verify_trace(session)}
    return templates.TemplateResponse(request, "denetim.html", _ctx(request, rapor=rapor))


@router.get("/alanlar", response_class=HTMLResponse)
def alanlar(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    with _session(request) as session:
        products = list_products(session, principal) if principal.can_read_business() else []
        units = list_org_units(session, None, principal) if principal.can_read_business() else []
        places = list_locations(session, "ONAYLI", principal) if principal.can_read_business() else []
    return templates.TemplateResponse(request, "alanlar.html", _ctx(request, urunler=products, birimler=units, lokasyonlar=places))


@router.post("/alanlar/sku")
def alan_sku(
    request: Request,
    csrf: str = Form(...),
    product_code: str = Form(...),
    packaging_code: str = Form(...),
    title: str = Form(...),
    valid_from: str = Form(...),
    firma: str = Form(...),
    sektor: str = Form(...),
    idem: str = Form(...),
):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris?hata=Oturum", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/alanlar", status_code=303)
            try:
                create_product_bundle(
                session,
                principal,
                {
                    "product_code": product_code,
                    "packaging_code": packaging_code,
                    "title": title,
                    "valid_from": valid_from,
                    "scope_firma": [firma],
                    "scope_sektor": [sektor],
                },
                utcnow(),
                request.state.correlation_id,
            )
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/alanlar/sku", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/alanlar?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/alanlar/sku", 201, {"tamam": True})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/alanlar?hata={exc.mesaj}", status_code=303)
    return RedirectResponse("/alanlar", status_code=303)


@router.get("/yasam", response_class=HTMLResponse)
def yasam(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "yasam.html", _ctx(request, sonuc=None, saklama_idem=_new_form_key(), dogrula_idem=_new_form_key()))


@router.post("/yasam/saklama")
def yasam_saklama(request: Request, csrf: str = Form(...), data_class: str = Form(...), period_days: str = Form(...), note: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    try:
        days = int(period_days)
    except ValueError:
        return RedirectResponse("/yasam?hata=Süre gün sayısı olmalıdır", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/yasam", status_code=303)
            try:
                result = set_retention(session, principal, data_class, days, note)
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/yasam/saklama", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/yasam?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/yasam/saklama", 201, {"data_class": data_class})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/yasam?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/yasam?hata=Saklama önerisi yazıldı: {result.get('status', 'TASLAK')}", status_code=303)


@router.post("/yasam/dogrula")
def yasam_dogrula(request: Request, csrf: str = Form(...), source: str = Form(...), id_type: str = Form(...), id_value: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/yasam", status_code=303)
            try:
                result = verify_external(session, request.app.state.settings, source, id_type, id_value)
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/yasam/dogrula", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/yasam?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/yasam/dogrula", 200, {"sonuc": result.get("sonuc")})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/yasam?hata={exc.mesaj}", status_code=303)
    return templates.TemplateResponse(request, "yasam.html", _ctx(request, sonuc=result, saklama_idem=_new_form_key(), dogrula_idem=_new_form_key()))


@router.get("/islevler", response_class=HTMLResponse)
def islevler(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    return templates.TemplateResponse(request, "islevler.html", _ctx(request, sonuc=None, gtin_idem=_new_form_key(), basvuru_idem=_new_form_key(), logo_idem=_new_form_key()))


@router.post("/islevler/gtin")
def islev_gtin(request: Request, csrf: str = Form(...), gtin: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    if not principal.can_read_business():
        return RedirectResponse("/islevler?hata=Bu pozisyon iş verisini görmez", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/islevler", status_code=303)
            try:
                result = validate_gtin(gtin)
            except MdormError as exc:
                _form_store(session, principal, idem, "/islevler/gtin", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/islevler/gtin", 200, {"gtin": "gizli"})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
    return templates.TemplateResponse(request, "islevler.html", _ctx(request, sonuc=f"GTIN geçerli {result['gtin']}", gtin_idem=_new_form_key(), basvuru_idem=_new_form_key(), logo_idem=_new_form_key()))


@router.post("/islevler/basvuru")
def islev_basvuru(request: Request, csrf: str = Form(...), party_id: str = Form(""), proof: str = Form(""), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/islevler", status_code=303)
            try:
                result = open_request(session, principal, party_id or None, proof or None, utcnow())
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/islevler/basvuru", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/islevler/basvuru", 201, {"id": result.get("id")})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/islevler?hata=Başvuru {result['durum']}. Süre {result['gun']} gün.", status_code=303)


@router.post("/islevler/logo")
def islev_logo(request: Request, csrf: str = Form(...), source_object: str = Form(...), statement: str = Form(...), fixture: str = Form(...), idem: str = Form(...)):
    principal = _principal(request)
    if principal is None or principal.csrf != csrf:
        return RedirectResponse("/giris", status_code=303)
    try:
        with _session(request) as session:
            if _form_seen(session, principal, idem):
                return RedirectResponse("/islevler", status_code=303)
            try:
                result = read_sql(session, source_object, statement, fixture)
            except MdormError as exc:
                session.rollback()
                _form_store(session, principal, idem, "/islevler/logo", exc.status, exc.govde())
                session.commit()
                return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
            _form_store(session, principal, idem, "/islevler/logo", 200, {"canli": False})
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/islevler?hata={exc.mesaj}", status_code=303)
    return templates.TemplateResponse(request, "islevler.html", _ctx(request, sonuc=f"Satır okundu. Canlı={result['canli']}", gtin_idem=_new_form_key(), basvuru_idem=_new_form_key(), logo_idem=_new_form_key()))


@router.get("/ara", response_class=HTMLResponse)
def ara(request: Request, q: str = "", benzerlik: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    esik = None
    note = "Eşik boş. Eşitlik ve içerme araması. pg_trgm varsayılanı uygulanmadı."
    if benzerlik.strip():
        try:
            esik = float(benzerlik.replace(",", "."))
        except ValueError:
            return templates.TemplateResponse(request, "ara.html", _ctx(request, q=q, benzerlik=benzerlik, kayitlar=[], esik_not="Eşik sayı olmalıdır."))
        note = f"pg_trgm eşiği çağrıdan: {esik}. Varsayılan 0,3 değildir."
    items = []
    hata = None
    if principal.can_read_business():
        try:
            with _session(request) as session:
                items = search_parties(session, principal, q or None, None, None, esik)
        except MdormError as exc:
            hata = exc.mesaj
            items = []
    return templates.TemplateResponse(request, "ara.html", _ctx(request, q=q, benzerlik=benzerlik, kayitlar=items, esik_not=hata or note))


from mdorm.ui.anaveri_sayfa import kaydet as _anaveri_kaydet

_anaveri_kaydet(router)


def _aktarim_yetki(principal) -> bool:
    from mdorm.aktarim import gorur

    return gorur(principal)


@router.get("/aktarim", response_class=HTMLResponse)
def aktarim_sayfa(request: Request, parti: str = "", sorun: str = "", durum: str = "SORUNLU", sayfa: int = 1):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _aktarim_yetki(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Aktarım satırlarını tüm kapsamlı ana veri birimi görür ve düzeltir."), status_code=403)
    from mdorm import aktarim, aktarim_fark

    sayfa = max(1, sayfa)
    with _session(request) as session:
        partiler = [dict(r) for r in session.execute(text("SELECT id, kaynak, dosya, satir_sayisi, yukleyen, olusturma FROM aktarim_parti WHERE veri_seti = 'is_ortagi' ORDER BY olusturma DESC LIMIT 50")).mappings().all()]
        if not parti and partiler:
            parti = partiler[0]["id"]
        ozet = aktarim.ozet_getir(session, parti) if parti else None
        satirlar = []
        if parti:
            kosul = "parti_id = :p AND durum = :d" + (" AND :s = ANY (sorunlar)" if sorun else "")
            satirlar = [dict(r) for r in session.execute(
                text(f"SELECT id, sira, kaynak_anahtar, firma_no, sektor, tur, unvan, vkn, tckn, mersis, sorunlar, durum FROM aktarim_satir WHERE {kosul} ORDER BY sira LIMIT 50 OFFSET :o"),
                {"p": parti, "d": durum, "s": sorun, "o": (sayfa - 1) * 50},
            ).mappings().all()]
    return templates.TemplateResponse(request, "aktarim.html", _ctx(
        request, partiler=partiler, parti=parti, ozet=ozet, satirlar=satirlar, sorun=sorun, durum=durum, sayfa=sayfa,
        sorun_ad={**aktarim.SORUNLAR, **aktarim_fark.FARK_SORUNLARI}, csrf=principal.csrf))


@router.post("/aktarim/duzelt")
def aktarim_duzelt(
    request: Request, satir_id: str = Form(...), parti: str = Form(...), csrf: str = Form(...), unvan: str = Form(""), vkn: str = Form(""),
    tckn: str = Form(""), mersis: str = Form(""), firma_no: str = Form(""), sektor: str = Form(""), tur: str = Form(""), atla: str = Form(""),
    donus: str = Form(""),
):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm import aktarim

    with _session(request) as session:
        aktarim.duzelt(session, principal, satir_id, {"unvan": unvan, "vkn": vkn, "tckn": tckn, "mersis": mersis, "firma_no": firma_no, "sektor": sektor, "tur": tur or None, "atla": atla == "1"}, utcnow())
        session.commit()
    hedef = donus if donus.startswith("/aktarim?") else f"/aktarim?parti={parti}"
    return RedirectResponse(hedef, status_code=303)


@router.post("/aktarim/terfi")
def aktarim_terfi(request: Request, parti: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm import aktarim

    with _session(request) as session:
        sonuc = aktarim.terfi(session, principal, parti, utcnow(), azami=5000)
        session.commit()
    hedef = "TEMIZ" if sonuc["kalan_ortak"] else "TERFI"
    return RedirectResponse(f"/aktarim?parti={parti}&durum={hedef}", status_code=303)


@router.get("/aktarim/kodlar", response_class=HTMLResponse)
def aktarim_kod_sayfa(request: Request, parti: str = "", sorun: str = "", durum: str = "SORUNLU", sayfa: int = 1):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _aktarim_yetki(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Aktarım satırlarını tüm kapsamlı ana veri birimi görür ve düzeltir."), status_code=403)
    from mdorm import aktarim, aktarim_fark, aktarim_finans, aktarim_uretim, uretim_terfi

    sayfa = max(1, sayfa)
    with _session(request) as session:
        uretim_firmalar = uretim_terfi.firmalar(session)
        partiler = [dict(r) for r in session.execute(text("SELECT id, veri_seti, kaynak, dosya, satir_sayisi, olusturma FROM aktarim_parti WHERE veri_seti <> 'is_ortagi' ORDER BY olusturma DESC LIMIT 300")).mappings().all()]
        if not parti and partiler:
            parti = partiler[0]["id"]
        ozet = aktarim.kod_ozet(session, parti) if parti else None
        satirlar = []
        if parti:
            kosul = "parti_id = :p AND durum = :d" + (" AND :s = ANY (sorunlar)" if sorun else "")
            satirlar = [dict(r) for r in session.execute(
                text(f"SELECT id, sira, firma_no, tur, kod, ust_kod, ad, aktif, sorunlar, durum FROM aktarim_kod WHERE {kosul} ORDER BY sira LIMIT 50 OFFSET :o"),
                {"p": parti, "d": durum, "s": sorun, "o": (sayfa - 1) * 50},
            ).mappings().all()]
    return templates.TemplateResponse(request, "aktarim_kod.html", _ctx(
        request, partiler=partiler, parti=parti, ozet=ozet, satirlar=satirlar, sorun=sorun, durum=durum, sayfa=sayfa,
        sorun_ad={**aktarim.KOD_SORUNLARI, **aktarim_uretim.URETIM_SORUNLARI, **aktarim_finans.FINANS_SORUNLARI, **aktarim_fark.FARK_SORUNLARI},
        set_ad={**aktarim.KOD_SETLERI, **aktarim_uretim.URETIM_SETLERI, **aktarim_finans.FINANS_SETLERI}, csrf=principal.csrf, uretim_firmalar=uretim_firmalar))


@router.get("/aktarim/uretim", response_class=HTMLResponse)
def aktarim_uretim_sayfa(request: Request, say: str = "", tamamla_say: str = ""):
    """Üretim verisinin asıl kayda geçişi: firma başına durum, isteğe bağlı sayım (yazmaz)."""
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _aktarim_yetki(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Aktarım satırlarını tüm kapsamlı ana veri birimi görür ve düzeltir."), status_code=403)
    from mdorm import uretim_terfi

    with _session(request) as session:
        firmalar = uretim_terfi.firmalar(session)
        gecen = {}
        for firma, tablo, adet in session.execute(text("SELECT firma_no, tablo, count(DISTINCT hedef_id) FROM uretim_firma_bag GROUP BY 1, 2")).all():
            gecen.setdefault(firma, {})[tablo] = adet
        sayim = uretim_terfi.terfi(session, principal, say, utcnow(), kuru=True) if say else None
        tamamla = uretim_terfi.recete_tamamla(session, principal, tamamla_say, utcnow(), kuru=True) if tamamla_say else None
        session.rollback()
    return templates.TemplateResponse(request, "aktarim_uretim.html", _ctx(
        request, firmalar=firmalar, gecen=gecen, sayim=sayim, varsayilan=uretim_terfi.SEKTOR_VARSAYILAN, diger=uretim_terfi.SEKTOR_DIGER,
        recete_teyitli=uretim_terfi.RECETE_TEYITLI, tamamla=tamamla, csrf=principal.csrf))


@router.get("/aktarim/uretim/karar", response_class=HTMLResponse)
def aktarim_uretim_karar_sayfa(request: Request, firma: str = ""):
    """Kod çakışması yüzünden karar bekleyen malzeme satırları: firmadaki ad ile grup kaydındaki ad yan yana."""
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _aktarim_yetki(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Aktarım satırlarını tüm kapsamlı ana veri birimi görür ve düzeltir."), status_code=403)
    from mdorm import uretim_terfi

    with _session(request) as session:
        firmalar = [f for f in uretim_terfi.firmalar(session) if f["cakisma"]]
        secili = firma or (firmalar[0]["firma_no"] if firmalar else "")
        liste = uretim_terfi.karar_listesi(session, secili) if secili else None
        session.rollback()
    return templates.TemplateResponse(request, "aktarim_uretim_karar.html", _ctx(
        request, firmalar=firmalar, liste=liste, varsayilan=uretim_terfi.SEKTOR_VARSAYILAN, diger=uretim_terfi.SEKTOR_DIGER, csrf=principal.csrf))


@router.post("/aktarim/uretim/karar")
async def aktarim_uretim_karar(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    form = await request.form()
    _form_csrf(principal, str(form.get("csrf", "")))
    from mdorm import uretim_terfi

    firma = str(form.get("firma", ""))
    kararlar = {k[6:]: str(v) for k, v in form.items() if k.startswith("karar-") and str(v) in (uretim_terfi.KARAR_BAGLA, uretim_terfi.KARAR_AYRI)}
    with _session(request) as session:
        uretim_terfi.karar_ver(session, principal, firma, kararlar, utcnow(), sektor=str(form.get("sektor", "")).strip())
        session.commit()
    return RedirectResponse(f"/aktarim/uretim/karar?firma={firma}" if firma.isalnum() else "/aktarim/uretim/karar", status_code=303)


@router.post("/aktarim/uretim/recete-tamamla")
def aktarim_uretim_recete_tamamla(request: Request, firma: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm import uretim_terfi

    with _session(request) as session:
        uretim_terfi.recete_tamamla(session, principal, firma, utcnow())
        session.commit()
    return RedirectResponse(f"/aktarim/uretim#f{firma}" if firma.isalnum() else "/aktarim/uretim", status_code=303)


@router.post("/aktarim/uretim/terfi")
def aktarim_uretim_terfi(request: Request, firma: str = Form(...), csrf: str = Form(...), sektor: str = Form(""), recete: str = Form("")):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm import uretim_terfi

    if recete == "1" and not uretim_terfi.RECETE_TEYITLI:
        raise MdormError("RECETE_TEYIT_BEKLIYOR", "Ürün ağaçları, Logo satır türü teyidi gelene kadar asıl kayda geçirilemez.", 409)
    with _session(request) as session:
        uretim_terfi.terfi(session, principal, firma, utcnow(), sektor=sektor.strip(), azami=5000, recete=recete == "1")
        session.commit()
    return RedirectResponse(f"/aktarim/uretim#f{firma}" if firma.isalnum() else "/aktarim/uretim", status_code=303)


@router.post("/aktarim/kodlar/duzelt")
def aktarim_kod_duzelt(
    request: Request, satir_id: str = Form(...), parti: str = Form(...), csrf: str = Form(...), kod: str = Form(""), ad: str = Form(""),
    firma_no: str = Form(""), atla: str = Form(""), donus: str = Form(""),
):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from mdorm import aktarim

    with _session(request) as session:
        aktarim.duzelt_kod(session, principal, satir_id, {"kod": kod, "ad": ad, "firma_no": firma_no, "atla": atla == "1"}, utcnow())
        session.commit()
    hedef = donus if donus.startswith("/aktarim/kodlar?") else f"/aktarim/kodlar?parti={parti}"
    return RedirectResponse(hedef, status_code=303)


def _risk_gorur(principal) -> bool:
    from mdorm import risk as _risk

    return principal is not None and (principal.can_read_business() or _risk.karar_birimi(principal) is not None)


def _risk_unvan(principal, party_type: str, unvan: str | None) -> str | None:
    from mdorm.present import _gercek_tam, mask

    if party_type == "GERCEK" and not _gercek_tam(principal):
        return mask(unvan)
    return unvan


@router.get("/risk", response_class=HTMLResponse)
def risk_liste(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _risk_gorur(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Bu ekran risk kararı verenler içindir."), status_code=403)
    from mdorm import risk as _risk

    with _session(request) as session:
        satirlar = _risk.bekleyenler(session, principal)
        ozet = _risk.ozet(session)
    for s in satirlar:
        s["title_raw"] = _risk_unvan(principal, s["party_type"], s["title_raw"])
    return templates.TemplateResponse(
        request, "risk_liste.html", _ctx(request, satirlar=satirlar, ozet=ozet, ad=_risk.SEVIYE_AD)
    )


@router.get("/risk/kyb", response_class=HTMLResponse)
def risk_kyb(request: Request, bant: str = "", bayrak: str = "", durum: str = "", oneri: str = "", q: str = "", sayfa: int = 1):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _risk_gorur(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Bu ekran risk kararı verenler içindir."), status_code=403)
    from mdorm import kyb as _kyb
    from mdorm import risk as _risk

    bant = bant if bant in _kyb.BANT_AD else ""
    bayrak = bayrak if bayrak in _kyb.BAYRAK_AD or bayrak == "herhangi" else ""
    durum = durum if durum in ("aktif", "aktif_disi", "bulunamadi") else ""
    oneri = oneri if oneri in ("YUKSEK", "ORTA", "DUSUK") else ""
    q = (q or "")[:80]
    with _session(request) as session:
        v = _kyb.ekran(session, principal, bant=bant, bayrak=bayrak, durum=durum, oneri=oneri, q=q, sayfa=sayfa)
    for s in v["satirlar"]:
        s["title_raw"] = _risk_unvan(principal, s["party_type"], s["title_raw"])
    from urllib.parse import urlencode

    suzgec = {k: x for k, x in {"bant": bant, "bayrak": bayrak, "durum": durum, "oneri": oneri, "q": q}.items() if x}
    return templates.TemplateResponse(
        request, "risk_kyb.html",
        _ctx(request, v=v, suzgec=suzgec, sorgu=urlencode(suzgec), bant_ad=_kyb.BANT_AD, bant_sira=_kyb.BANT_SIRA,
             bayrak_ad=_kyb.BAYRAK_AD, durum_ad=_kyb.DURUM_AD, ad=_risk.SEVIYE_AD),
    )


@router.get("/risk/{party_id}", response_class=HTMLResponse)
def risk_kayit(party_id: str, request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _risk_gorur(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Kayıt yok."), status_code=404)
    from mdorm import risk as _risk
    from mdorm.party import utcnow as _now
    from mdorm.scope import scope_matches as _can_see

    with _session(request) as session:
        p = session.execute(
            text("SELECT id, code, party_type, status, title_raw, scope_sektor, scope_firma FROM party WHERE id = :p"), {"p": party_id}
        ).mappings().one_or_none()
        if p is None or not _can_see(principal, p["scope_sektor"], p["scope_firma"]):
            return templates.TemplateResponse(request, "hata.html", _ctx(request, mesaj="Kayıt yok."), status_code=404)
        now = _now()
        durum = _risk.guncel(session, party_id, now)
        bulgu = _risk.bulgular(session, party_id, now)
        gecmis = _risk.gecmis(session, party_id)
    kayit = dict(p)
    kayit["title_raw"] = _risk_unvan(principal, p["party_type"], p["title_raw"])
    return templates.TemplateResponse(
        request,
        "risk.html",
        _ctx(request, kayit=kayit, durum=durum, bulgu=bulgu, oneri=_risk.oneri(bulgu), gecmis=gecmis, ad=_risk.SEVIYE_AD,
             birim=_risk.karar_birimi(principal), csrf=principal.csrf, seviyeler=_risk.SEVIYELER),
    )


@router.post("/risk/{party_id}/karar")
def risk_karar(
    party_id: str,
    request: Request,
    csrf: str = Form(...),
    seviye: str = Form(...),
    gerekce: str = Form(...),
    gecerlilik_bitis: str = Form(""),
):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from datetime import date as _date

    from mdorm import risk as _risk
    from mdorm.party import utcnow as _now

    try:
        bitis = _date.fromisoformat(gecerlilik_bitis) if gecerlilik_bitis.strip() else None
    except ValueError:
        return RedirectResponse(f"/risk/{party_id}?hata=Tarih YYYY-AA-GG olmalıdır.", status_code=303)
    try:
        with _session(request) as session:
            _risk.karar_ver(session, principal, _now(), party_id, seviye=seviye, gerekce=gerekce, gecerlilik_bitis=bitis)
    except MdormError as exc:
        return RedirectResponse(f"/risk/{party_id}?hata={exc.mesaj}", status_code=303)
    return RedirectResponse(f"/risk/{party_id}", status_code=303)


@router.get("/altin-isaret", response_class=HTMLResponse)
def altin_isaret_sayfa(request: Request, durum: str = "ADAY", sinif: str = "", q: str = "", benzerlik: str = "",
                       sayfa: int = 1, hata: str = "", sonuc: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    from mdorm import altin_isaret as _ai

    if not _ai.onaylar(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Altın kayıt işaretini tüm kapsamlı Ana Veri Birimi görür ve onaylar."), status_code=403)
    durum = durum if durum in _ai.DURUM_AD or durum == "" else "ADAY"
    sinif = sinif if sinif in _ai.SINIF_AD else ""
    q = (q or "")[:80]
    benzerlik = benzerlik if benzerlik in _ai.BENZERLIK_ARALIK else ""
    with _session(request) as session:
        v = _ai.ekran(session, durum=durum, sinif=sinif, q=q, benzerlik=benzerlik, sayfa=sayfa)
    from urllib.parse import urlencode

    suzgec = {"durum": durum, "sinif": sinif, "q": q, "benzerlik": benzerlik}
    return templates.TemplateResponse(
        request, "altin_isaret.html",
        _ctx(request, v=v, suzgec=suzgec, sorgu=urlencode({k: x for k, x in suzgec.items() if x}), durum_ad=_ai.DURUM_AD,
             sinif_ad=_ai.SINIF_AD, kontrol_ad=_ai.KONTROL_AD, benzerlik_ad=_ai.BENZERLIK_AD, hata=hata, sonuc=sonuc),
    )


@router.post("/altin-isaret/karar")
async def altin_isaret_karar(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    form = await request.form()
    _form_csrf(principal, str(form.get("csrf") or ""))
    from urllib.parse import urlencode

    from mdorm import altin_isaret as _ai
    from mdorm.party import utcnow as _now

    islem = str(form.get("islem") or "")
    sinif = str(form.get("sinif") or "")
    sinif = sinif if sinif in _ai.SINIF_AD else ""
    q = str(form.get("q") or "")[:80]
    benzerlik = str(form.get("benzerlik") or "")
    benzerlik = benzerlik if benzerlik in _ai.BENZERLIK_ARALIK else ""
    geri = {"durum": "ADAY", "sinif": sinif, "q": q, "benzerlik": benzerlik}
    try:
        with _session(request) as session:
            if str(form.get("kapsam") or "") == "suzulen":
                ids = _ai.ekran(session, durum="ADAY", sinif=sinif, q=q, benzerlik=benzerlik, sayfa_boyu=1)["tum_idler"]
            else:
                ids = [str(x) for x in form.getlist("party_id")]
            r = _ai.karar(session, principal, _now(), ids, onay=islem == "onayla", neden=str(form.get("neden") or ""))
    except MdormError as exc:
        return RedirectResponse("/altin-isaret?" + urlencode({**geri, "hata": exc.mesaj}), status_code=303)
    ozet = f"onaylanan {r['onaylanan']}, reddedilen {r['reddedilen']}, kontrolü geçmeyen {r['kontrol_gecmedi']}, aday olmayan {r['aday_degil']}"
    return RedirectResponse("/altin-isaret?" + urlencode({**geri, "sonuc": ozet}), status_code=303)


@router.get("/tur-duzelt", response_class=HTMLResponse)
def tur_duzelt_sayfa(request: Request, durum: str = "ADAY", sinif: str = "", q: str = "", sayfa: int = 1, hata: str = "", sonuc: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    from mdorm import tur_duzeltme as _td
    from mdorm.present import _gercek_tam

    if not _td.onaylar(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Kart türü düzeltmesini tüm kapsamlı Ana Veri Birimi görür ve onaylar."), status_code=403)
    durum = durum if durum in _td.DURUM_AD or durum == "" else "ADAY"
    sinif = sinif if sinif in _td.SINIF_AD else ""
    q = (q or "")[:80]
    with _session(request) as session:
        v = _td.ekran(session, durum=durum, sinif=sinif, q=q, sayfa=sayfa)
    if not _gercek_tam(principal):
        for r in v["satirlar"]:
            if r["party_type"] == "GERCEK":
                r["title_raw"] = "(gerçek kişi)"
    from urllib.parse import urlencode

    suzgec = {"durum": durum, "sinif": sinif, "q": q}
    return templates.TemplateResponse(
        request, "tur_duzelt.html",
        _ctx(request, v=v, suzgec=suzgec, sorgu=urlencode({k: x for k, x in suzgec.items() if x}), durum_ad=_td.DURUM_AD,
             sinif_ad=_td.SINIF_AD, hata=hata, sonuc=sonuc),
    )


@router.post("/tur-duzelt/karar")
async def tur_duzelt_karar(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    form = await request.form()
    _form_csrf(principal, str(form.get("csrf") or ""))
    from urllib.parse import urlencode

    from mdorm import tur_duzeltme as _td
    from mdorm.party import utcnow as _now

    islem = str(form.get("islem") or "")
    sinif = str(form.get("sinif") or "")
    sinif = sinif if sinif in _td.SINIF_AD else ""
    q = str(form.get("q") or "")[:80]
    geri = {"durum": "ADAY", "sinif": sinif, "q": q}
    try:
        with _session(request) as session:
            if str(form.get("kapsam") or "") == "tumu":
                if not _td.onaylar(principal):
                    raise MdormError("YETKI", "Kart türü düzeltmesini tüm kapsamlı Ana Veri Birimi onaylar.", 403)
                ids = _td.ekran(session, durum="ADAY", sinif=sinif, q=q)["tum_idler"]
            else:
                ids = [str(x) for x in form.getlist("party_id")]
            r = _td.karar(session, principal, _now(), ids, onay=islem == "onayla", neden=str(form.get("neden") or ""))
    except MdormError as exc:
        return RedirectResponse("/tur-duzelt?" + urlencode({**geri, "hata": exc.mesaj}), status_code=303)
    ozet = f"onaylanan {r['onaylanan']}, reddedilen {r['reddedilen']}, kontrolü geçmeyen {r['kontrol_gecmedi']}, aday olmayan {r['aday_degil']}"
    return RedirectResponse("/tur-duzelt?" + urlencode({**geri, "sonuc": ozet}), status_code=303)


@router.get("/dis-dogrulama", response_class=HTMLResponse)
def dis_dogrulama_sayfa(request: Request, ulke: str = "", sonuc: str = "", kaynak: str = "", q: str = "", sayfa: int = 1):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    from mdorm import dis_dogrulama as _dd

    if not _dd.gorur(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Yabancı iş ortağı doğrulama sonuçlarını tüm kapsamlı Ana Veri Birimi görür."), status_code=403)
    ulke = ulke.upper() if len(ulke) == 2 and ulke.isalpha() else ""
    sonuc = sonuc if sonuc in _dd.SONUC_AD else ""
    kaynak = kaynak if kaynak in _dd.KAYNAKLAR else ""
    q = (q or "")[:80]
    with _session(request) as session:
        v = _dd.ekran(session, ulke=ulke, sonuc=sonuc, kaynak=kaynak, q=q, sayfa=sayfa)
    from urllib.parse import urlencode

    suzgec = {k: x for k, x in {"ulke": ulke, "sonuc": sonuc, "kaynak": kaynak, "q": q}.items() if x}
    return templates.TemplateResponse(
        request, "dis_dogrulama.html",
        _ctx(request, v=v, suzgec=suzgec, sorgu=urlencode(suzgec), sonuc_ad=_dd.SONUC_AD, kaynaklar=_dd.KAYNAKLAR,
             sonuc_sira=_dd.SONUCLAR),
    )


@router.get("/kyb-aday", response_class=HTMLResponse)
def kyb_aday_sayfa(request: Request, durum: str = "ADAY", q: str = "", sayfa: int = 1, hata: str = "", sonuc: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    from mdorm import kyb_aday as _ka

    if not _ka.onaylar(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="KYB unvan adaylarını tüm kapsamlı Ana Veri Birimi görür ve onaylar."), status_code=403)
    durum = durum if durum in _ka.DURUM_AD or durum == "" else "ADAY"
    q = (q or "")[:80]
    with _session(request) as session:
        v = _ka.ekran(session, durum=durum, q=q, sayfa=sayfa)
    from urllib.parse import urlencode

    suzgec = {"durum": durum, "q": q}
    return templates.TemplateResponse(
        request, "kyb_aday.html",
        _ctx(request, v=v, suzgec=suzgec, sorgu=urlencode({k: x for k, x in suzgec.items() if x}), durum_ad=_ka.DURUM_AD,
             hata=hata, sonuc=sonuc),
    )


@router.post("/kyb-aday/karar")
async def kyb_aday_karar(request: Request):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    form = await request.form()
    _form_csrf(principal, str(form.get("csrf") or ""))
    from urllib.parse import urlencode

    from mdorm import kyb_aday as _ka
    from mdorm.party import utcnow as _now

    islem = str(form.get("islem") or "")
    q = str(form.get("q") or "")[:80]
    geri = {"durum": "ADAY", "q": q}
    try:
        with _session(request) as session:
            ids = [str(x) for x in form.getlist("party_id")]
            r = _ka.karar(session, principal, _now(), ids, onay=islem == "onayla", neden=str(form.get("neden") or ""))
    except MdormError as exc:
        return RedirectResponse("/kyb-aday?" + urlencode({**geri, "hata": exc.mesaj}), status_code=303)
    ozet = f"onaylanan {r['onaylanan']}, reddedilen {r['reddedilen']}, kontrolü geçmeyen {r['kontrol_gecmedi']}, aday olmayan {r['aday_degil']}"
    return RedirectResponse("/kyb-aday?" + urlencode({**geri, "sonuc": ozet}), status_code=303)


@router.get("/grup-sirket", response_class=HTMLResponse)
def grup_sirket_sayfa(request: Request, hata: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not principal.has("VERI_YONETIMI"):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Grup şirket listesini Veri Yönetimi görür ve onaylar."), status_code=403)
    from mdorm import grup_listesi

    with _session(request) as session:
        kayitlar = grup_listesi.bekleyenler(session)
        yetki = [dict(r) for r in session.execute(text(
            """
            SELECT p.id AS party_id, p.title_raw AS title, k.gorev, k.yetki_bitis
              FROM party_sicil_kisi k JOIN party_sicil s ON s.id = k.sicil_id JOIN party p ON p.id = s.party_id
             WHERE s.kart = 'GRUP_LISTESI' AND k.yetki_bitis IS NOT NULL AND k.yetki_bitis <= CURRENT_DATE + 365
               AND s.id = (SELECT s2.id FROM party_sicil s2 WHERE s2.party_id = s.party_id ORDER BY s2.sorgu_zamani DESC, s2.id DESC LIMIT 1)
             ORDER BY k.yetki_bitis, p.title_raw
            """
        )).mappings().all()]
    return templates.TemplateResponse(request, "grup_sirket.html", _ctx(
        request, kayitlar=kayitlar, yetki=yetki, hata=hata, ben=principal.sub, csrf=principal.csrf))


@router.post("/grup-sirket/onay")
def grup_sirket_onay(request: Request, kayit_id: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    from urllib.parse import quote

    from mdorm import grup_sirket

    try:
        with _session(request) as session:
            grup_sirket.onayla(session, principal, kayit_id, utcnow())
            session.commit()
    except MdormError as exc:
        return RedirectResponse(f"/grup-sirket?hata={quote(exc.mesaj)}", status_code=303)
    return RedirectResponse("/grup-sirket", status_code=303)


def _kisi_bag_yetki(principal) -> bool:
    from mdorm import kisi_kurum
    from mdorm.scope import has_tum

    return principal is not None and bool(set(principal.roles) & kisi_kurum.KARAR_ROLLERI) and has_tum(principal)


@router.get("/kisi-bag", response_class=HTMLResponse)
def kisi_bag_sayfa(request: Request, sonuc: str = ""):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    if not _kisi_bag_yetki(principal):
        return templates.TemplateResponse(request, "hata.html", _ctx(request, kod="YETKI", mesaj="Kişi-kurum bağ önerilerini grup geneli kapsamlı ana veri birimi ya da KVKK sorumlusu görür."), status_code=403)
    from mdorm import kisi_kurum
    from mdorm.present import _gercek_tam, mask

    with _session(request) as session:
        oneriler = kisi_kurum.oneriler(session)
        ozet = dict(session.execute(text(
            "SELECT o.durum, count(*) FROM kisi_kurum_bag b JOIN LATERAL (SELECT durum FROM kisi_kurum_bag_olay WHERE bag_id = b.id ORDER BY zaman DESC, id DESC LIMIT 1) o ON true GROUP BY 1"
        )).all())
    if not _gercek_tam(principal):
        for o in oneriler:
            o["kisi_ad"] = mask(o["kisi_ad"] or "") or ""
    return templates.TemplateResponse(request, "kisi_bag.html", _ctx(
        request, oneriler=oneriler, ozet=ozet, sonuc=sonuc, rol_ad=kisi_kurum.ROL_AD, durum_ad=kisi_kurum.DURUM_AD, csrf=principal.csrf))


@router.post("/kisi-bag/oner")
def kisi_bag_oner(request: Request, csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not _kisi_bag_yetki(principal):
        return RedirectResponse("/kisi-bag", status_code=303)
    from mdorm import kisi_kurum

    with _session(request) as session:
        s = kisi_kurum.oner(session, principal, utcnow())
        session.commit()
    return RedirectResponse(f"/kisi-bag?sonuc=oneri-{s['oneri']}", status_code=303)


@router.post("/kisi-bag/karar")
def kisi_bag_karar(request: Request, bag_id: str = Form(...), karar: str = Form(...), csrf: str = Form(...)):
    principal = _principal(request)
    if principal is None:
        return RedirectResponse("/giris", status_code=303)
    _form_csrf(principal, csrf)
    if not _kisi_bag_yetki(principal):
        return RedirectResponse("/kisi-bag", status_code=303)
    from mdorm import kisi_kurum

    with _session(request) as session:
        kisi_kurum.karar(session, principal, bag_id, karar, utcnow())
        session.commit()
    return RedirectResponse("/kisi-bag", status_code=303)
