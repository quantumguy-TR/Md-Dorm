"""CLM doğrulama sözleşmesi. CLM Apivom'u çağırmaz; yalnız bu yanıtı görür.

Ham sicil, ortak ve temsilci kişi verisi bu gövdede yoktur.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.apivom import RESERVATION_TTL, extract_view, load_settings, provider_window_ok, query_card, store_evidence
from mdorm.errors import MdormError
from mdorm.present import mask

KAYNAK = "APIVOM_ATLAS/MERSIS"
KARTLAR = {
    "SirketKarti01": "KART01",
    "SirketKarti02": "KART02",
    "SirketKarti03": "KART03",
    "SirketKarti04": "KART04",
    "SubeKarti01": "SUBE",
}
GEREKCELER = {"ONBOARDING": "ONBOARDING", "IMZA_ONCESI": "IMZA", "YENILEME": "ONBOARDING", "RISK": "RISK"}
_AMAC = {code: name for name, code in KARTLAR.items()}
_NEDEN = {
    "unvan": "UNVAN_SAPMA",
    "mersis": "MERSIS_SAPMA",
    "durum": "DURUM_AKTIF_DEGIL",
    "nace": "NACE_SAPMA",
    "adres": "ADRES_SAPMA",
    "sermaye": "SERMAYE_SAPMA",
    "temsil": "TEMSIL_SAPMA",
    "iflas": "IFLAS_KONKORDATO",
    "merkez": "COKLU_MERKEZ",
}
_PUBLIC_KEYS = (
    "party_id",
    "vkn_maskeli",
    "mersis_no",
    "unvan",
    "firma_nevi",
    "durum",
    "iflas_konkordato",
    "kart",
    "kaynak",
    "sorgu_zamani",
    "kanit_hash",
    "kanit_id",
    "onbellekten",
    "resmi_belge",
    "dogrulama",
    "inceleme_nedenleri",
    "manuel_kyc_gerekli",
)


def _iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _party(session: Session, party_id: str, principal) -> dict | None:
    row = session.execute(
        text(
            """
            SELECT p.id, p.party_type, p.title_raw,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'VKN' AND i.active
                     ORDER BY i.country LIMIT 1) AS vkn,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'MERSIS' AND i.active
                     ORDER BY i.country LIMIT 1) AS mersis,
                   (SELECT i.id_value FROM party_identifier i
                     WHERE i.party_id = p.id AND i.id_type = 'TCKN' AND i.active
                     ORDER BY i.country LIMIT 1) AS tckn
            FROM party p
            WHERE p.id = :id
              AND p.scope_firma && CAST(:firma AS text[])
              AND p.scope_sektor && CAST(:sektor AS text[])
            """
        ),
        {"id": party_id, "firma": list(principal.firma), "sektor": list(principal.sektor)},
    ).mappings().one_or_none()
    return dict(row) if row else None


def _empty_hash() -> str:
    return hashlib.sha256(b"").hexdigest()


def _public(party: dict, kart: str, dogrulama: str, nedenler: list[str], *, manuel: bool, mersis: str | None, unvan: str | None, nevi: str | None, durum: str | None, iflas, cached: bool, digest: str, kanit_id: str | None, moment: datetime) -> dict:
    body = {
        "party_id": party["id"],
        "vkn_maskeli": mask(party.get("vkn")) if party.get("vkn") else "",
        "mersis_no": mersis,
        "unvan": unvan,
        "firma_nevi": nevi,
        "durum": durum,
        "iflas_konkordato": iflas,
        "kart": kart,
        "kaynak": KAYNAK,
        "sorgu_zamani": _iso(moment),
        "kanit_hash": digest,
        "kanit_id": kanit_id,
        "onbellekten": cached,
        "resmi_belge": False,
        "dogrulama": dogrulama,
        "inceleme_nedenleri": nedenler,
        "manuel_kyc_gerekli": manuel,
    }
    if set(body) != set(_PUBLIC_KEYS) or body["resmi_belge"] is not False or body["kaynak"] != KAYNAK:
        raise MdormError("SOZLESME", "Doğrulama sözleşmesi bozuldu.", 500)
    return body


def _closed_result(purpose: str, card: str, reason: str, digest: str) -> dict:
    return {
        "durum": "NOT_CONFIGURED",
        "saglayici": "APIVOM_ATLAS_MERSIS",
        "sentetik": True,
        "resmi_kanit": False,
        "gerekce": reason,
        "kart": card,
        "amac": purpose,
        "maliyet_usd": "0",
        "cached": False,
        "charged": False,
        "kanit_sha256": digest,
        "maskeli": {},
        "rota": "",
        "karsilastirma": {"gorevler": [], "temsil_taslaklari": []},
    }


def decide(party: dict, kart: str, gerekce: str, force: bool, settings, transport, *, spent_usd: Decimal = Decimal("0"), gate_budget: bool = True) -> tuple[dict, dict | None]:
    """Sözleşme değeri ve saklanacak bağlayıcı sonucu. Kişi verisi dönmez."""
    if party["party_type"] == "GERCEK" and not party.get("vkn"):
        return {"dogrulama": "KAPSAM_DISI", "nedenler": ["TCKN_YALNIZ"], "manuel": True, "cagri": False}, None
    if not settings.enabled or not settings.plain_key():
        return {"dogrulama": "SAGLAYICI_KAPALI", "nedenler": [], "manuel": False, "cagri": False}, None
    purpose = "SUBE" if kart == "SubeKarti01" else GEREKCELER[gerekce]
    body = {"MersisNo": party.get("mersis") or ""} if kart == "SubeKarti01" else {"VergiNo": party.get("vkn") or ""}
    if kart != "SubeKarti01" and not party.get("vkn"):
        return {"dogrulama": "HATA", "nedenler": ["VKN_YOK"], "manuel": False, "cagri": False}, None
    golden = {"unvan": party["title_raw"], "mersis": party.get("mersis") or "", "nace": [], "temsilciler": []}
    result = query_card(
        settings,
        purpose,
        body,
        force=True if force else False,
        transport=transport,
        golden=golden,
        spent_usd=spent_usd,
        kart_kodu=KARTLAR[kart],
        gate_budget=gate_budget,
    )
    compared = result.get("karsilastirma") or {}
    view = extract_view(result.get("maskeli") or {})
    merkez = view.get("merkez") or []
    row = merkez[0] if len(merkez) == 1 and isinstance(merkez[0], dict) else {}
    nedenler = []
    for task in compared.get("gorevler") or []:
        code = _NEDEN.get(str(task.get("konu") or ""), "INCELENECEK")
        if compared.get("gerekce") == "COKLU_MERKEZ":
            code = "COKLU_MERKEZ"
        if compared.get("gerekce") == "MERKEZ_NESNE":
            code = "MERKEZ_NESNE"
        if code not in nedenler:
            nedenler.append(code)
    iflas_rows = (view.get("gruplar") or {}).get("IflasKonkordato", {}).get("rows") or []
    iflas = None
    if "IflasKonkordato" in ((result.get("maskeli") or {}).get("data") or {}):
        iflas = bool(iflas_rows)
    elif iflas_rows:
        iflas = True
    durum = str(row.get("Durumu") or "") or None
    if durum is not None and durum != "Aktif":
        if "DURUM_AKTIF_DEGIL" not in nedenler:
            nedenler.append("DURUM_AKTIF_DEGIL")
        compared.setdefault("gorevler", []).append({"konu": "durum", "neden": "Sicil durumu Aktif değil. Ret yok.", "rol": "HUKUK"})
    if iflas:
        if "IFLAS_KONKORDATO" not in nedenler:
            nedenler.append("IFLAS_KONKORDATO")
        gorevler = [task for task in (compared.get("gorevler") or []) if task.get("konu") != "iflas"]
        gorevler.append({"konu": "iflas", "neden": "İflas veya konkordato kaydı var. Ret yok.", "rol": "HUKUK"})
        compared["gorevler"] = gorevler
    gerekce_kod = compared.get("gerekce")
    if result.get("gerekce") == "BICIM_BOZUK" or result.get("durum") == "UNAVAILABLE" or result.get("gerekce") in {"ZAMAN", "TASIMA", "BUTCE", "YUKARI", "ANAHTAR", "HATA"}:
        decision = "HATA"
        nedenler = [result.get("gerekce") or "HATA"]
        compared["gorevler"] = []
        compared["temsil_taslaklari"] = []
    elif gerekce_kod == "KAYIT_YOK":
        decision = "BULUNAMADI"
        nedenler = []
        compared["gorevler"] = []
        compared["temsil_taslaklari"] = []
    elif gerekce_kod in {"KAPALI", "ANAHTAR_YOK"} or result.get("durum") == "NOT_CONFIGURED" and not result.get("ag"):
        decision = "SAGLAYICI_KAPALI"
        nedenler = []
    elif nedenler or result.get("durum") in {"MISMATCH", "REVIEW"}:
        decision = "INCELEME"
    else:
        decision = "DOGRULANDI"
        nedenler = []
    result["karsilastirma"] = compared
    return {
        "dogrulama": decision,
        "nedenler": nedenler,
        "manuel": False,
        "cagri": bool(result.get("ag")),
        "mersis": None if gerekce_kod == "COKLU_MERKEZ" else (str(row.get("MersisNo")) if row.get("MersisNo") else party.get("mersis")),
        "unvan": str(row.get("Unvani")) if row.get("Unvani") else party["title_raw"],
        "nevi": str(row.get("FirmaNevi")) if row.get("FirmaNevi") else None,
        "durum": durum,
        "iflas": iflas,
        "cached": bool(result.get("cached")),
        "digest": result.get("kanit_sha256") or _empty_hash(),
        "result": result,
    }, result


def dogrula(session: Session, principal, party_id: str, kart: str, gerekce: str, force: bool, *, settings=None, transport=None, now: datetime | None = None, force_neden: str = "") -> dict:
    if kart not in KARTLAR or gerekce not in GEREKCELER:
        raise MdormError("BICIM", "Kart veya gerekçe sözleşmede yok.", 422)
    if force and not str(force_neden or "").strip():
        raise MdormError("BICIM", "force açık gerekçe ister.", 422)
    party = _party(session, party_id, principal)
    if party is None:
        raise MdormError("YOK", "Taraf bu kapsamda yok.", 404)
    moment = now or datetime.now(timezone.utc)
    chosen = settings if settings is not None else load_settings()
    if not provider_window_ok(chosen.timeout_sec, chosen.max_retries):
        from mdorm.errors import ConfigError

        raise ConfigError("Apivom çağrı süresi ayırma süresini aşıyor. Zaman aşımı veya yeniden deneme düşürülmelidir.")
    from mdorm.apivom import price_usd
    from ulid import ULID

    external = _external_call(party, kart, chosen)
    cost = price_usd(KARTLAR[kart])
    _release_stale_reservations(session, moment)
    if external and not force and not _budget_room(session, moment.date(), cost, chosen.daily_budget_usd, moment):
        cached = _stored_cache(session, party["id"], kart, moment=moment, max_age=chosen.cache_max_age)
        if cached is not None:
            session.commit()
            return cached
    hold_id = None
    if external:
        hold_id = _reserve_budget(session, moment.date(), cost, chosen.daily_budget_usd, moment)
        if hold_id is None:
            raise MdormError("BUTCE", "Günlük doğrulama bütçesi doldu.", 429)
    try:
        decision, result = decide(party, kart, gerekce, force, chosen, transport, spent_usd=Decimal("0"), gate_budget=False)
        amount = _paid_amount(decision, result)
        if hold_id and amount is None:
            _release_hold(session, hold_id)
            hold_id = None
        elif hold_id and amount is not None:
            _confirm_hold(session, moment.date(), cost, hold_id)
            hold_id = None
        payload = result or _closed_result(GEREKCELER.get(gerekce, "ONBOARDING"), KARTLAR[kart], decision["dogrulama"], decision.get("digest") or _empty_hash())
        if "kanit_sha256" not in payload:
            payload["kanit_sha256"] = decision.get("digest") or _empty_hash()
        if "maskeli" not in payload:
            payload["maskeli"] = {}
        if "karsilastirma" not in payload:
            payload["karsilastirma"] = {"gorevler": [], "temsil_taslaklari": []}
        evidence_id = str(ULID())
        public = _public(
            party,
            kart,
            decision["dogrulama"],
            list(decision.get("nedenler") or []),
            manuel=bool(decision.get("manuel")),
            mersis=decision.get("mersis") if result else (None if decision["dogrulama"] == "KAPSAM_DISI" else party.get("mersis")),
            unvan=decision.get("unvan") if result else party["title_raw"],
            nevi=decision.get("nevi"),
            durum=decision.get("durum"),
            iflas=decision.get("iflas"),
            cached=bool(decision.get("cached")),
            digest=payload["kanit_sha256"],
            kanit_id=evidence_id,
            moment=moment,
        )
        try:
            store_evidence(session, payload, party_id=party["id"], actor=principal.sub, now=moment, evidence_id=evidence_id, clm_public=public)
        except Exception:
            session.rollback()
            public["dogrulama"] = "HATA"
            public["kanit_id"] = None
            public["inceleme_nedenleri"] = ["KANIT_YAZILAMADI"]
            public["manuel_kyc_gerekli"] = True
            return public
        return public
    finally:
        if hold_id:
            _release_hold(session, hold_id)


def _external_call(party: dict, kart: str, settings) -> bool:
    """Ücretli dış çağrı ihtimali. Kapalı sağlayıcı ve TCKN kapsamı bütçeye girmez."""
    if party["party_type"] == "GERCEK" and not party.get("vkn"):
        return False
    if not settings.enabled or not settings.plain_key():
        return False
    if kart != "SubeKarti01" and not party.get("vkn"):
        return False
    return True


def _paid_amount(decision: dict, result: dict | None) -> Decimal | None:
    if not result or result.get("cached") or decision.get("dogrulama") == "BULUNAMADI" or not result.get("charged"):
        return None
    amount = Decimal(str(result.get("maliyet_usd") or "0"))
    if amount <= 0:
        return None
    return amount


def _stored_cache(session: Session, party_id: str, kart: str, *, moment: datetime, max_age: timedelta) -> dict | None:
    """Ücretsiz önbellek, ayırmadan önce. Yaş sınırını aşan kayıt bütçe doluyken dönmez."""
    row = session.execute(
        text(
            """
            SELECT clm_public FROM apivom_evidence
            WHERE party_id = :party AND card = :card AND cached IS TRUE AND clm_public IS NOT NULL
              AND observed_at >= :oldest
            ORDER BY observed_at DESC
            LIMIT 1
            """
        ),
        {"party": party_id, "card": KARTLAR[kart], "oldest": moment - max_age},
    ).scalar()
    if isinstance(row, str):
        import json

        row = json.loads(row)
    if not isinstance(row, dict) or set(row) != set(_PUBLIC_KEYS):
        return None
    found = dict(row)
    found["onbellekten"] = True
    return found


def _release_stale_reservations(session: Session, moment: datetime) -> None:
    """Yalnız TTL'i aşmış ayırma satırları düşer. Taze satır durur."""
    session.execute(
        text(
            """
            UPDATE apivom_budget_hold
            SET state = 'DUSEN'
            WHERE state = 'ACIK' AND reserved_at < :limit
            """
        ),
        {"limit": moment - RESERVATION_TTL},
    )


def release_stale_reservations(session: Session, moment: datetime | None = None) -> None:
    _release_stale_reservations(session, moment or datetime.now(timezone.utc))
    session.commit()


def _budget_room(session: Session, day, cost: Decimal, limit: Decimal | None, moment: datetime) -> bool:
    """Ayırma yazmadan yer var mı. Bayat satır bu bakışta sayılmaz."""
    if limit is None:
        return True
    spent = Decimal(str(session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :day"), {"day": day}).scalar() or 0))
    held = Decimal(
        str(
            session.execute(
                text(
                    """
                    SELECT COALESCE(SUM(amount_usd), 0) FROM apivom_budget_hold
                    WHERE day = :day AND state = 'ACIK' AND reserved_at >= :limit
                    """
                ),
                {"day": day, "limit": moment - RESERVATION_TTL},
            ).scalar()
            or 0
        )
    )
    return spent + held + cost <= limit


def _reserve_budget(session: Session, day, cost: Decimal, limit: Decimal | None, moment: datetime) -> str | None:
    """Her ayırmanın kendi satırı ve zamanı vardır. Gün satırı çağrı boyunca kilitli kalmaz."""
    from ulid import ULID

    session.execute(
        text(
            """
            INSERT INTO apivom_budget_day (day, spent_usd)
            VALUES (:day, 0)
            ON CONFLICT (day) DO NOTHING
            """
        ),
        {"day": day},
    )
    session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :day FOR UPDATE"), {"day": day})
    _release_stale_reservations(session, moment)
    spent = Decimal(str(session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :day"), {"day": day}).scalar() or 0))
    held = Decimal(
        str(
            session.execute(
                text("SELECT COALESCE(SUM(amount_usd), 0) FROM apivom_budget_hold WHERE day = :day AND state = 'ACIK'"),
                {"day": day},
            ).scalar()
            or 0
        )
    )
    if limit is not None and spent + held + cost > limit:
        session.commit()
        return None
    hold_id = str(ULID())
    session.execute(
        text(
            """
            INSERT INTO apivom_budget_hold (id, day, amount_usd, reserved_at, state)
            VALUES (:id, :day, :cost, :moment, 'ACIK')
            """
        ),
        {"id": hold_id, "day": day, "cost": cost, "moment": moment},
    )
    session.commit()
    return hold_id


def _run_budget(session: Session, statements: list[tuple]) -> None:
    """Bozuk oturumda bütçe yazısı yeni bağlantıyla da tamamlanır."""

    def apply(execute) -> None:
        for statement, params in statements:
            execute(statement, params)

    try:
        if not session.is_active:
            session.rollback()
        apply(session.execute)
        session.commit()
        return
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
    with session.get_bind().begin() as conn:
        apply(conn.execute)


def _release_hold(session: Session, hold_id: str) -> None:
    _run_budget(
        session,
        [
            (
                text("UPDATE apivom_budget_hold SET state = 'DUSEN' WHERE id = :id AND state = 'ACIK'"),
                {"id": hold_id},
            )
        ],
    )


def _confirm_hold(session: Session, day, cost: Decimal, hold_id: str) -> None:
    """Ücretli çağrı harcamaya yazılır. Kanıt hatasında geri alınmaz."""
    _run_budget(
        session,
        [
            (
                text("UPDATE apivom_budget_day SET spent_usd = spent_usd + :cost WHERE day = :day"),
                {"day": day, "cost": cost},
            ),
            (
                text("UPDATE apivom_budget_hold SET state = 'HARCANAN' WHERE id = :id AND state = 'ACIK'"),
                {"id": hold_id},
            ),
        ],
    )


def _adjust_budget(session: Session, day, delta: Decimal) -> None:
    session.execute(
        text("UPDATE apivom_budget_day SET spent_usd = GREATEST(0, spent_usd + :delta) WHERE day = :day"),
        {"day": day, "delta": delta},
    )
    session.commit()


def son(session: Session, principal, party_id: str) -> dict:
    party = _party(session, party_id, principal)
    if party is None:
        raise MdormError("YOK", "Taraf bu kapsamda yok.", 404)
    row = session.execute(
        text(
            """
            SELECT clm_public FROM apivom_evidence
            WHERE party_id = :id AND clm_public IS NOT NULL
            ORDER BY observed_at DESC
            LIMIT 1
            """
        ),
        {"id": party_id},
    ).scalar()
    if not isinstance(row, dict):
        raise MdormError("YOK", "Doğrulama yok.", 404)
    if set(row) != set(_PUBLIC_KEYS):
        raise MdormError("SOZLESME", "Kayıtlı doğrulama sözleşmesi bozuldu.", 500)
    return row
