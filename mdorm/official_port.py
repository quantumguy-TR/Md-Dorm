"""Resmi şirket ve kişi doğrulama kapısı.

Taşıma kapalıdır. NOT_CONFIGURED, NOT_AUTHORIZED ve UNAVAILABLE başarı değildir.
Sentetik MATCH resmi kanıt değildir. Kimlik eşleşmesi temsil yetkisi değildir.
"""

from __future__ import annotations

from mdorm.validators import tckn_gecerli, vkn_gecerli

NETWORK_ATTEMPTS = 0
_SYNTHETIC = {
    "SYN-SIRKET-1": "MATCH",
    "SYN-KISI-1": "MATCH",
    "SYN-YOK": "MISMATCH",
}


def _result(purpose: str, status: str, *, provider: str, synthetic: bool, reason: str) -> dict:
    return {
        "amac": purpose,
        "durum": status,
        "saglayici": provider,
        "sentetik": synthetic,
        "resmi_kanit": False,
        "gerekce": reason,
        "ag": False,
        "temsil_yetkisi": False,
        "imza_yetkisi": False,
    }


def verify_company(request: dict | None = None, *, allow_synthetic: bool = False) -> dict:
    request = request or {}
    if request.get("saglayici") == "APIVOM":
        from mdorm.apivom import load_settings, query_card
        from decimal import Decimal

        settings = load_settings()
        spent = request.get("harcanan_usd")
        return query_card(
            settings,
            str(request.get("amac") or "ONBOARDING"),
            request,
            force=request.get("force") is True,
            transport=request.get("tasima"),
            spent_usd=Decimal(str(spent)) if spent not in (None, "") else Decimal("0"),
            golden=request.get("golden") if isinstance(request.get("golden"), dict) else None,
        )
    if request.get("transport") == "ACIK":
        return _result("SIRKET", "NOT_AUTHORIZED", provider="KAPALI", synthetic=False, reason="KURUMSAL_ERISIM_YOK")
    if allow_synthetic and request.get("fixture_id"):
        return _synthetic("SIRKET", str(request["fixture_id"]))
    return _result("SIRKET", "NOT_CONFIGURED", provider="KAPALI", synthetic=False, reason="TASIMA_YOK")


def verify_person(request: dict | None = None, *, allow_synthetic: bool = False) -> dict:
    request = request or {}
    if request.get("transport") == "ACIK":
        return _result("KISI", "NOT_AUTHORIZED", provider="KAPALI", synthetic=False, reason="KURUMSAL_ERISIM_YOK")
    if request.get("kesinti"):
        return _result("KISI", "UNAVAILABLE", provider="KAPALI", synthetic=False, reason="TASIMA_YOK")
    if allow_synthetic and request.get("fixture_id"):
        return _synthetic("KISI", str(request["fixture_id"]))
    return _result("KISI", "NOT_CONFIGURED", provider="KAPALI", synthetic=False, reason="TASIMA_YOK")


def format_check(kind: str, value: str) -> dict:
    """Biçim veya kontrol hanesi resmi MATCH değildir."""
    if kind == "VKN":
        ok = vkn_gecerli(value)
    elif kind == "TCKN":
        ok = tckn_gecerli(value)
    else:
        ok = False
    return _result(
        "SIRKET" if kind == "VKN" else "KISI",
        "REVIEW",
        provider="BICIM",
        synthetic=False,
        reason="BICIM_TUTARLI" if ok else "BICIM_BOZUK",
    )


def _synthetic(purpose: str, fixture_id: str) -> dict:
    status = _SYNTHETIC.get(fixture_id, "REVIEW")
    reason = "SENTETIK_FIKSTUR" if fixture_id in _SYNTHETIC else "SENTETIK_YOK"
    result = _result(purpose, status, provider="SENTETIK", synthetic=True, reason=reason)
    result["fixture_id"] = fixture_id
    return result
