"""Apivom Atlas eKYB bağlayıcısı. Varsayılan kapalıdır. Canlı HTTP yoktur.

Rota, kimlik başlığı ve bakiye yolu yapılandırılır. Kamuya açık kılavuzdaki
yol varsayılandır; çelişen yollar olgu diye kilitlenmez. Anahtar URL'ye,
günlüğe ve dönen gövdeye yazılmaz. Sicil altın kaydı değiştirmez.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from mdorm.present import mask
from mdorm.turkish import normalize_title
from mdorm.validators import tckn_gecerli, vkn_gecerli

PROVIDER = "APIVOM_ATLAS_MERSIS"
RESERVATION_TTL = timedelta(minutes=10)
DEFAULT_CACHE_MAX_AGE = timedelta(days=30)


def provider_window_ok(timeout_sec: float, max_retries: int) -> bool:
    """Ayırmadan sonraki bakiye GET'i ve kart POST'ları birlikte TTL'nin altında kalır."""
    if isinstance(timeout_sec, bool) or not isinstance(timeout_sec, (int, float)):
        return False
    if isinstance(max_retries, bool) or not isinstance(max_retries, int):
        return False
    if max_retries < 0 or not math.isfinite(float(timeout_sec)) or float(timeout_sec) <= 0:
        return False
    return (max_retries + 2) * float(timeout_sec) < RESERVATION_TTL.total_seconds()
_GUIDE_BASE = "https://atlas.apivom.com"
_PRICES = {
    "KART01": Decimal("0.40"),
    "KART02": Decimal("0.65"),
    "KART03": Decimal("1.25"),
    "KART04": Decimal("1.55"),
    "SUBE": Decimal("0.65"),
}
_DEFAULT_ROUTES = {
    "KART01": "/mersis/api/v1/query/company-card-basic-v2",
    "KART02": "/mersis/api/v1/query/company-card-address-nace-v2",
    "KART03": "/mersis/api/v1/query/company-card-partners-v2",
    "KART04": "/mersis/api/v1/query/company-card-full-v2",
    "SUBE": "/mersis/api/v1/query/branch-card",
    "BALANCE": "/mersis/api/v1/balance",
}
_CARD_FOR = {"ONBOARDING": "KART01", "RISK": "KART03", "IMZA": "KART04", "SUBE": "SUBE"}
_RETRY = {502, 503}
_NO_RETRY = {401, 402, 403, 404}
_PII_KEYS = re.compile(r"tckimlik|tckn|pasaport|kimlikno", re.IGNORECASE)
_DIGITS = re.compile(r"(?<!\d)\d{11}(?!\d)")


class LiveCallRefused(RuntimeError):
    """Canlı Atlas çağrısı bu pakette yoktur."""


@dataclass
class ApivomSettings:
    enabled: bool = False
    base_url: str = _GUIDE_BASE
    auth_header: str = "x-api-key"
    api_key: SecretStr | None = field(default=None, repr=False)
    routes: dict[str, str] = field(default_factory=lambda: dict(_DEFAULT_ROUTES))
    daily_budget_usd: Decimal | None = None
    timeout_sec: float = 20
    max_retries: int = 2
    min_interval_sec: float = 0
    cache_max_age: timedelta = DEFAULT_CACHE_MAX_AGE
    force_on_sign: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.api_key, str):
            self.api_key = SecretStr(self.api_key) if self.api_key else None
        from mdorm.errors import ConfigError

        if not provider_window_ok(self.timeout_sec, self.max_retries) or self.cache_max_age.total_seconds() < 0 or not math.isfinite(self.cache_max_age.total_seconds()):
            raise ConfigError("Apivom zaman aşımı, yeniden deneme veya önbellek yaşı güvenli değil. Çağrı süresi ayırma süresini aşamaz.")

    def plain_key(self) -> str:
        if self.api_key is None:
            return ""
        if isinstance(self.api_key, SecretStr):
            return self.api_key.get_secret_value()
        return str(self.api_key)

    def public(self) -> dict:
        return {
            "enabled": self.enabled,
            "base_url": self.base_url,
            "auth_header": self.auth_header,
            "anahtar": "var" if self.plain_key() else "yok",
            "routes": dict(self.routes),
            "daily_budget_usd": str(self.daily_budget_usd) if self.daily_budget_usd is not None else None,
            "timeout_sec": self.timeout_sec,
            "max_retries": self.max_retries,
            "cache_max_age_days": int(self.cache_max_age.total_seconds() // 86400),
            "force_on_sign": self.force_on_sign,
        }


def _flag(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "evet", "yes"}


def _key_from_env(environ: dict[str, str]) -> str | None:
    direct = (environ.get("MDORM_APIVOM_API_KEY") or "").strip()
    if direct:
        return direct
    path = (environ.get("MDORM_APIVOM_API_KEY_FILE") or "").strip()
    if not path:
        return None
    file = Path(path)
    if not file.is_file():
        return None
    from mdorm.clm_gate import assert_secret_acl
    from mdorm.errors import ConfigError

    try:
        assert_secret_acl(file)
    except ConfigError:
        raise
    except OSError:
        raise ConfigError("Apivom anahtar dosyası okunamadı. Anahtar kapalıdır.") from None
    text = file.read_text(encoding="utf-8").strip()
    return text or None


def load_settings(environ: dict[str, str] | None = None) -> ApivomSettings:
    env = environ if environ is not None else os.environ
    routes = dict(_DEFAULT_ROUTES)
    for card, default in _DEFAULT_ROUTES.items():
        override = (env.get(f"MDORM_APIVOM_ROUTE_{card}") or "").strip()
        if override:
            routes[card] = override
    budget_raw = (env.get("MDORM_APIVOM_DAILY_BUDGET_USD") or "").strip()
    budget = Decimal(budget_raw) if budget_raw else None
    timeout = float((env.get("MDORM_APIVOM_TIMEOUT_SEC") or "20").strip() or "20")
    retries = int((env.get("MDORM_APIVOM_MAX_RETRIES") or "2").strip() or "2")
    interval = float((env.get("MDORM_APIVOM_MIN_INTERVAL_SEC") or "0").strip() or "0")
    age_raw = (env.get("MDORM_APIVOM_CACHE_MAX_AGE_DAYS") or "30").strip() or "30"
    return ApivomSettings(
        enabled=_flag(env.get("MDORM_APIVOM_ENABLED")),
        base_url=(env.get("MDORM_APIVOM_BASE_URL") or _GUIDE_BASE).rstrip("/"),
        auth_header=(env.get("MDORM_APIVOM_AUTH_HEADER") or "x-api-key").strip() or "x-api-key",
        api_key=_key_from_env(env),
        routes=routes,
        daily_budget_usd=budget,
        timeout_sec=timeout,
        max_retries=max(0, retries),
        min_interval_sec=max(0.0, interval),
        cache_max_age=timedelta(days=int(age_raw)),
        force_on_sign=_flag(env.get("MDORM_APIVOM_FORCE_ON_SIGN")),
    )


def card_for(purpose: str, settings: ApivomSettings | None = None) -> str:
    """Onboarding Kart 01, risk Kart 03, imza Kart 04, şube ayrı."""
    key = str(purpose or "").strip().upper()
    if key not in _CARD_FOR:
        raise ValueError("Kart amacı yok")
    return _CARD_FOR[key]


def price_usd(card: str) -> Decimal:
    if card not in _PRICES:
        raise ValueError("Kart fiyatı yok")
    return _PRICES[card]


class RefusingTransport:
    """Ağ açılmaz. Test taşıması enjekte edilmeden çağrı yapılamaz."""

    def request(self, method: str, url: str, headers: dict, body: dict | None, timeout: float) -> dict:
        raise LiveCallRefused("Canlı Apivom çağrısı kapalı. HTTP açılmadı.")


def _closed(reason: str, *, card: str = "", purpose: str = "") -> dict:
    return {
        "durum": "NOT_CONFIGURED",
        "saglayici": PROVIDER,
        "sentetik": False,
        "resmi_kanit": False,
        "gerekce": reason,
        "ag": False,
        "kart": card,
        "amac": purpose,
        "temsil_yetkisi": False,
        "imza_yetkisi": False,
        "maliyet_usd": "0",
        "cached": False,
        "charged": False,
    }


def _result(status: str, reason: str, *, card: str, purpose: str, synthetic: bool, extra: dict | None = None) -> dict:
    body = {
        "durum": status,
        "saglayici": PROVIDER,
        "sentetik": synthetic,
        "resmi_kanit": False,
        "gerekce": reason,
        "ag": True,
        "kart": card,
        "amac": purpose,
        "temsil_yetkisi": False,
        "imza_yetkisi": False,
    }
    if extra:
        body.update(extra)
    return body


_CLEAR_PATHS = frozenset({
    "cached", "charged", "chargeminor", "upstreamstatus", "status", "gerekce", "kart", "amac", "saglayici", "rota",
    "data.merkez.unvani", "data.merkez.unvan", "merkez.unvani", "merkez.unvan",
    "data.merkez.durumu", "data.merkez.durum", "merkez.durumu", "merkez.durum",
    "data.merkez.firmanevi", "merkez.firmanevi",
    "data.merkez.mersisno", "merkez.mersisno",
    "data.merkez.vergino", "merkez.vergino",
    "data.merkez.sicilno", "merkez.sicilno",
    "data.naceler.nacekodu", "naceler.nacekodu",
    "data.naceler.anafaaliyetmi", "naceler.anafaaliyetmi",
    "data.adresdetay.ulke", "adresdetay.ulke",
    "data.adresdetay.il", "adresdetay.il",
    "data.adresdetay.ilce", "adresdetay.ilce",
    "data.adresdetay.postakodu", "adresdetay.postakodu",
    "data.subeler.mersisno", "subeler.mersisno",
})


def _mask_text(value: str) -> str:
    if "*" in value:
        return value
    return mask(value) or "****"


def _hide_digits(value: str) -> str:
    def hide(match: re.Match) -> str:
        digits = match.group(0)
        if tckn_gecerli(digits):
            return mask(digits) or "****"
        return digits

    return _DIGITS.sub(hide, value)


def mask_payload(value: Any, *, path: tuple[str, ...] = ()) -> Any:
    """İzinli olmayan her metin ve metin listesi, derinliği ne olursa olsun, maskelenir."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            name = str(key)
            lowered = name.lower()
            if lowered in {"api_key", "x-api-key", "gibtoken", "token"} or "api_key" in lowered:
                out[name] = "[gizli]"
                continue
            out[name] = mask_payload(item, path=path + (lowered,))
        return out
    if isinstance(value, list):
        return [mask_payload(item, path=path) for item in value]
    if isinstance(value, str):
        key = path[-1] if path else ""
        full = ".".join(path)
        if _PII_KEYS.search(key):
            return _mask_text(value)
        if full in _CLEAR_PATHS:
            return _hide_digits(value)
        return _mask_text(value)
    return value


def response_hash(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _groups(data: Any, name: str) -> tuple[list, bool]:
    """Grup hem kökte hem Merkez öğesinde olabilir. Nesne gelirse liste sanılmaz."""
    if isinstance(data, dict) and isinstance(data.get(name), list):
        return list(data[name]), False
    if isinstance(data, dict) and isinstance(data.get("Merkez"), list):
        found: list = []
        object_seen = False
        for item in data["Merkez"]:
            if isinstance(item, dict) and isinstance(item.get(name), list):
                found.extend(item[name])
            elif isinstance(item, dict) and isinstance(item.get(name), dict):
                object_seen = True
        if found or object_seen:
            return found, object_seen
    if isinstance(data, dict) and isinstance(data.get(name), dict):
        return [], True
    return [], False


def extract_view(envelope: dict) -> dict:
    data = envelope.get("data")
    if isinstance(data, dict) and isinstance(data.get("Merkez"), dict):
        return {"merkez_nesne": True, "merkez": [], "gruplar": {}}
    merkez, bad = _groups(data, "Merkez")
    if bad:
        return {"merkez_nesne": True, "merkez": [], "gruplar": {}}
    groups = {}
    for name in ("AdresDetay", "Naceler", "SermayeDetay", "Ortaklar", "AktifTemsilciler", "IflasKonkordato", "Subeler"):
        rows, bad_group = _groups(data, name)
        groups[name] = {"rows": rows, "nesne": bad_group}
    if isinstance(data, dict) and "SermayeDetay" in data and not isinstance(data.get("SermayeDetay"), (dict, list)):
        groups["SermayeDetay"] = {"rows": [], "nesne": True}
    gazette = None
    if isinstance(data, dict):
        gazette = data.get("SonGazete")
    return {"merkez_nesne": False, "merkez": merkez if isinstance(merkez, list) else [], "gruplar": groups, "gazete": gazette}


def compare_registry(golden: dict, envelope: dict) -> dict:
    """Sicil altın kaydı yazmaz. Sapma dört göz görevi taslağıdır."""
    view = extract_view(envelope)
    if view["merkez_nesne"]:
        return {
            "durum": "REVIEW",
            "gerekce": "MERKEZ_NESNE",
            "gorevler": [{"konu": "merkez", "neden": "Merkez dizi değil. İlk öğe seçilmedi."}],
            "oneriler": [],
            "temsil_taslaklari": [],
            "altin_degisti": False,
        }
    merkez = view["merkez"]
    if len(merkez) != 1:
        return {
            "durum": "REVIEW",
            "gerekce": "COKLU_MERKEZ" if len(merkez) > 1 else "KAYIT_YOK",
            "gorevler": [{"konu": "merkez", "neden": "Tek sicil kaydı seçilmedi."}],
            "oneriler": [],
            "temsil_taslaklari": [],
            "altin_degisti": False,
        }
    row = merkez[0] if isinstance(merkez[0], dict) else {}
    tasks: list[dict] = []
    proposals: list[dict] = []
    title = str(row.get("Unvani") or "")
    if title and normalize_title(title) != normalize_title(str(golden.get("unvan") or "")):
        tasks.append({"konu": "unvan", "neden": "Unvan sicille aynı değil."})
    mersis = str(row.get("MersisNo") or "")
    golden_mersis = str(golden.get("mersis") or "")
    if mersis and golden_mersis and mersis != golden_mersis:
        tasks.append({"konu": "mersis", "neden": "MERSİS sicille aynı değil."})
    elif mersis and not golden_mersis:
        proposals.append({"alan": "mersis", "deger": mersis, "yazildi": False})
    durum = str(row.get("Durumu") or "")
    if durum and durum.casefold() not in {"aktif", "faal"}:
        tasks.append({"konu": "durum", "neden": "Sicil durumu faal değil. Altın durum yazılmadı."})
    nace_rows = view["gruplar"].get("Naceler", {}).get("rows") or []
    golden_nace = {str(item) for item in (golden.get("nace") or [])}
    seen_nace = {str(item.get("NACEKodu")) for item in nace_rows if isinstance(item, dict) and item.get("NACEKodu")}
    if seen_nace and golden_nace and seen_nace != golden_nace:
        tasks.append({"konu": "nace", "neden": "NACE sicille aynı değil."})
    if view["gruplar"].get("AdresDetay", {}).get("rows") and golden.get("adres") not in (None, "", []):
        tasks.append({"konu": "adres", "neden": "Adres ayrıntısı altın adresi değiştirmez."})
    capital = view["gruplar"].get("SermayeDetay", {})
    if (capital.get("rows") or capital.get("nesne")) and golden.get("sermaye") not in (None, ""):
        tasks.append({"konu": "sermaye", "neden": "Sermaye altın kaydı değiştirmez."})
    reps = view["gruplar"].get("AktifTemsilciler", {}).get("rows") or []
    if reps:
        for rep in reps:
            if not isinstance(rep, dict):
                continue
            proposals.append({"alan": "temsil", "ozet": "Temsil taslağı. Yetki yazılmadı.", "kapsam": str(rep.get("Yetki") or rep.get("Gorev") or ""), "yazildi": False})
        if golden.get("temsilciler"):
            tasks.append({"konu": "temsil", "neden": "Temsilci listesi yetki yazmadan incelemeye gider."})
    if view["gruplar"].get("IflasKonkordato", {}).get("rows"):
        tasks.append({"konu": "iflas", "neden": "İflas veya konkordato kaydı var. Bloke otomatik yazılmadı."})
    if tasks:
        return {"durum": "MISMATCH", "gerekce": "SAPMA", "gorevler": tasks, "oneriler": proposals, "temsil_taslaklari": [item for item in proposals if item["alan"] == "temsil"], "altin_degisti": False, "gorunen": row}
    return {"durum": "MATCH", "gerekce": "UYUMLU", "gorevler": [], "oneriler": proposals, "temsil_taslaklari": [], "altin_degisti": False, "gorunen": row, "sentetik_etiket": True}


def _url(settings: ApivomSettings, path: str, *, force: bool) -> str:
    base = settings.base_url.rstrip("/") + "/" + path.lstrip("/")
    if force:
        return base + ("&" if "?" in base else "?") + "force=true"
    return base


def query_card(
    settings: ApivomSettings,
    purpose: str,
    body: dict,
    *,
    force: bool = False,
    transport: Any = None,
    spent_usd: Decimal = Decimal("0"),
    now: datetime | None = None,
    last_call: datetime | None = None,
    balance_minor: int | None = None,
    golden: dict | None = None,
    kart_kodu: str | None = None,
    gate_budget: bool = True,
    ham_dondur: bool = False,
) -> dict:
    """ham_dondur: yanıtın açık gövdesi `ham_govde` anahtarıyla döner (yalnız sicil kaydı için; kanıta yazılmaz)."""
    card = kart_kodu or card_for(purpose, settings)
    if not settings.enabled:
        return _closed("KAPALI", card=card, purpose=purpose)
    anahtar = settings.plain_key()
    if not anahtar:
        return _closed("ANAHTAR_YOK", card=card, purpose=purpose)
    vkn = str(body.get("VergiNo") or "")
    if card != "SUBE" and not vkn_gecerli(vkn):
        closed = _closed("BICIM_BOZUK", card=card, purpose=purpose)
        closed["durum"] = "REVIEW"
        return closed
    use_force = force is True
    moment = now or datetime.now(timezone.utc)
    if last_call is not None and settings.min_interval_sec > 0:
        gap = (moment - last_call).total_seconds()
        if gap < settings.min_interval_sec:
            return _result("UNAVAILABLE", "HIZ", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False})
    cost = price_usd(card)
    if gate_budget and settings.daily_budget_usd is not None and spent_usd + cost > settings.daily_budget_usd:
        return _result("UNAVAILABLE", "BUTCE", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "veri_sapmasi": False})
    client = transport if transport is not None else RefusingTransport()
    path = settings.routes[card]
    url = _url(settings, path, force=use_force)
    if anahtar and anahtar in url:
        raise LiveCallRefused("Anahtar URL'ye yazılmaz.")
    headers = {settings.auth_header: anahtar, "Content-Type": "application/json"}
    try:
        balance = client.request("GET", _url(settings, settings.routes["BALANCE"], force=False), headers, None, settings.timeout_sec)
    except LiveCallRefused:
        return _result("UNAVAILABLE", "TASIMA", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "ag": False, "veri_sapmasi": False})
    except TimeoutError:
        return _result("UNAVAILABLE", "ZAMAN", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False})
    except Exception:
        return _result("UNAVAILABLE", "TASIMA", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False})
    if int(balance.get("status") or 0) == 402:
        return _result("UNAVAILABLE", "BUTCE", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "veri_sapmasi": False})
    minor = balance_minor
    if minor is None:
        try:
            minor = int(str((balance.get("body") or {}).get("balanceMinor") or "0"))
        except (TypeError, ValueError):
            minor = 0
    cost = price_usd(card)
    if gate_budget and settings.daily_budget_usd is not None and spent_usd + cost > settings.daily_budget_usd:
        return _result("UNAVAILABLE", "BUTCE", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "veri_sapmasi": False})
    if minor < int(cost * 100):
        return _result("UNAVAILABLE", "BUTCE", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "veri_sapmasi": False})
    attempt = 0
    response: dict = {}
    while True:
        attempt += 1
        try:
            outbound = {key: value for key, value in body.items() if key in {"VergiNo", "MersisNo", "gibToken"}}
            response = client.request("POST", url, headers, outbound, settings.timeout_sec)
        except LiveCallRefused:
            return _result("UNAVAILABLE", "TASIMA", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "ag": False, "veri_sapmasi": False})
        except TimeoutError:
            if attempt <= settings.max_retries:
                continue
            return _result("UNAVAILABLE", "ZAMAN", card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False})
        status = int(response.get("status") or 0)
        if status in _RETRY and attempt <= settings.max_retries:
            continue
        break
    status = int(response.get("status") or 0)
    if status in _NO_RETRY or status in _RETRY:
        reason = {401: "ANAHTAR", 402: "BUTCE", 403: "KAPALI", 404: "ROTA", 502: "YUKARI", 503: "YUKARI"}.get(status, "TASIMA")
        durum = "UNAVAILABLE" if status in {402, 502, 503} else "NOT_CONFIGURED"
        if status == 404:
            durum = "NOT_CONFIGURED"
        return _result(durum, reason, card=card, purpose=purpose, synthetic=True, extra={"maliyet_usd": "0", "cached": False, "charged": False, "veri_sapmasi": False, "http": status})
    payload = response.get("body") or {}
    cached = bool(payload.get("cached"))
    charged = bool(payload.get("charged")) and not cached
    if not charged:
        cost = Decimal("0")
    masked = mask_payload(payload)
    digest = response_hash(payload if isinstance(payload, dict) else {"govde": payload})
    compared = compare_registry(golden or {}, payload if isinstance(payload, dict) else {})
    return _result(
        compared["durum"] if compared["durum"] in {"MATCH", "MISMATCH", "REVIEW"} else "REVIEW",
        compared["gerekce"],
        card=card,
        purpose=purpose,
        synthetic=True,
        extra={
            "maliyet_usd": str(cost),
            "cached": cached,
            "charged": charged and cost > 0,
            "charge_minor": payload.get("chargeMinor"),
            "upstream_status": payload.get("upstreamStatus"),
            "kanit_sha256": digest,
            "maskeli": masked,
            "karsilastirma": compared,
            "rota": path,
            "force": use_force,
            "resmi_kanit": False,
            "altin_degisti": False,
            **({"ham_govde": payload} if ham_dondur else {}),
        },
    )


def store_evidence(session, result: dict, *, party_id: str | None, actor: str, now: datetime, evidence_id: str | None = None, clm_public: dict | None = None) -> dict:
    """Kanıt ve dört göz satırı. Parti satırı güncellenmez. official_proof yazılmaz."""
    from psycopg.types.json import Jsonb
    from sqlalchemy import text
    from ulid import ULID

    if result.get("resmi_kanit") is True:
        raise RuntimeError("official_proof açılmaz")
    evidence_id = evidence_id or str(ULID())
    masked = result.get("maskeli") or {}
    session.execute(
        text(
            """
            INSERT INTO apivom_evidence (
              id, party_id, card, provider, route, purpose, observed_at, response_sha256,
              cached, charged, charge_minor, cost_usd, upstream_status, synthetic, official_proof, masked_body,
              clm_public
            ) VALUES (
              :id, :party, :card, :provider, :route, :purpose, :now, :digest,
              :cached, :charged, :minor, :cost, :upstream, true, false, :body,
              :public
            )
            """
        ),
        {
            "id": evidence_id,
            "party": party_id,
            "card": result.get("kart") or "",
            "provider": PROVIDER,
            "route": result.get("rota") or "",
            "purpose": result.get("amac") or "",
            "now": now,
            "digest": result.get("kanit_sha256") or response_hash(masked),
            "cached": bool(result.get("cached")),
            "charged": bool(result.get("charged")),
            "minor": None if result.get("charge_minor") is None else str(result.get("charge_minor")),
            "cost": result.get("maliyet_usd") or "0",
            "upstream": result.get("upstream_status"),
            "body": Jsonb(masked),
            "public": None if clm_public is None else Jsonb(clm_public),
        },
    )
    compared = result.get("karsilastirma") or {}
    task_ids = []
    for task in compared.get("gorevler") or []:
        task_id = str(ULID())
        session.execute(
            text(
                """
                INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, reason, requested_by)
                VALUES (:id, 'apivom_sapma', :subject, :rol, 'BEKLIYOR', :now, :reason, :actor)
                """
            ),
            {"id": task_id, "subject": party_id or evidence_id, "now": now, "reason": task.get("neden") or task.get("konu"), "actor": actor, "rol": task.get("rol") or "VERI_SORUMLUSU"},
        )
        task_ids.append(task_id)
    view = extract_view(masked if isinstance(masked, dict) else {})
    groups = view.get("gruplar") or {}
    for item in groups.get("Naceler", {}).get("rows") or []:
        if not isinstance(item, dict):
            continue
        session.execute(
            text("INSERT INTO apivom_nace (id, evidence_id, nace_code, primary_activity, raw) VALUES (:id, :evidence, :code, :primary, :raw)"),
            {"id": str(ULID()), "evidence": evidence_id, "code": str(item.get("NACEKodu") or ""), "primary": str(item.get("AnaFaliyetMi") or "").lower() == "true", "raw": Jsonb(item)},
        )
    for item in groups.get("AdresDetay", {}).get("rows") or []:
        if isinstance(item, dict):
            session.execute(text("INSERT INTO apivom_address (id, evidence_id, raw) VALUES (:id, :evidence, :raw)"), {"id": str(ULID()), "evidence": evidence_id, "raw": Jsonb(item)})
    capital = groups.get("SermayeDetay", {})
    for item in capital.get("rows") or []:
        if isinstance(item, dict):
            session.execute(
                text("INSERT INTO apivom_capital (id, evidence_id, amount_text, raw) VALUES (:id, :evidence, :amount, :raw)"),
                {"id": str(ULID()), "evidence": evidence_id, "amount": None, "raw": Jsonb(item)},
            )
    for item in groups.get("Subeler", {}).get("rows") or []:
        if isinstance(item, dict):
            session.execute(
                text("INSERT INTO apivom_branch (id, evidence_id, mersis_no, raw) VALUES (:id, :evidence, :mersis, :raw)"),
                {"id": str(ULID()), "evidence": evidence_id, "mersis": item.get("MersisNo"), "raw": Jsonb(item)},
            )
    bankrupt = groups.get("IflasKonkordato", {}).get("rows") or []
    if bankrupt:
        session.execute(
            text("INSERT INTO apivom_bankruptcy (id, evidence_id, present, raw) VALUES (:id, :evidence, true, :raw)"),
            {"id": str(ULID()), "evidence": evidence_id, "raw": Jsonb(bankrupt)},
        )
    gazette = view.get("gazete")
    if isinstance(gazette, str) and gazette:
        raw_bytes = gazette.encode("utf-8")
        session.execute(
            text(
                """
                INSERT INTO apivom_gazette (id, evidence_id, content_sha256, byte_length, official_proof)
                VALUES (:id, :evidence, :digest, :length, false)
                """
            ),
            {"id": str(ULID()), "evidence": evidence_id, "digest": hashlib.sha256(raw_bytes).hexdigest(), "length": len(raw_bytes)},
        )
    for draft in compared.get("temsil_taslaklari") or []:
        proposal_id = str(ULID())
        task_id = str(ULID())
        session.execute(
            text(
                """
                INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, reason, requested_by)
                VALUES (:id, 'apivom_temsil', :subject, 'VERI_SORUMLUSU', 'BEKLIYOR', :now, :reason, :actor)
                """
            ),
            {"id": task_id, "subject": party_id or evidence_id, "now": now, "reason": "Temsil taslağı onay bekler. Yetki yazılmadı.", "actor": actor},
        )
        session.execute(
            text(
                """
                INSERT INTO apivom_representation_proposal (id, evidence_id, party_id, status, summary, scope_note, approval_task_id)
                VALUES (:id, :evidence, :party, 'BEKLIYOR', :summary, :scope, :task)
                """
            ),
            {"id": proposal_id, "evidence": evidence_id, "party": party_id, "summary": draft.get("ozet") or "Temsil taslağı", "scope": draft.get("kapsam") or "", "task": task_id},
        )
        task_ids.append(task_id)
    return {"evidence_id": evidence_id, "gorevler": task_ids, "resmi_kanit": False, "altin_degisti": False, "gun": date.fromtimestamp(now.timestamp()).isoformat()}
