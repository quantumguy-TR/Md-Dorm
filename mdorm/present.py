"""Alan maskeleme. TCKN, telefon, e-posta ve IBAN rol yoksa gizlenir.

Serbest metinde geçerli TR IBAN, TCKN kontrol hanesi, e-posta ve TR telefon da gizlenir.
"""

from __future__ import annotations

import re

from mdorm.security import Principal
from mdorm.validators import iban_gecerli, tckn_gecerli


def mask(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value)
    if len(text) <= 4:
        return "****"
    return text[:2] + ("*" * (len(text) - 4)) + text[-2:]


_MASK_TYPES = frozenset({"TCKN", "IBAN", "TELEFON", "PHONE", "EPOSTA", "EMAIL"})
_MASK_KEYS = frozenset({"tckn", "iban", "email", "e_posta", "telefon", "phone"})


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+90|0)5\d{9}")
_IBAN = re.compile(r"TR(?:\s*\d){24}", re.IGNORECASE)
_DIGITS = re.compile(r"(?<!\d)\d{11}(?!\d)")


def mask_free_text(value: str) -> str:
    def hide_iban(match: re.Match) -> str:
        compact = re.sub(r"\s+", "", match.group(0)).upper()
        if iban_gecerli(compact):
            return mask(compact) or "****"
        return match.group(0)

    def hide_tckn(match: re.Match) -> str:
        if tckn_gecerli(match.group(0)):
            return mask(match.group(0)) or "****"
        return match.group(0)

    text = _IBAN.sub(hide_iban, value)
    text = _DIGITS.sub(hide_tckn, text)
    text = _EMAIL.sub(lambda match: mask(match.group(0)) or "****", text)
    text = _PHONE.sub(lambda match: mask(match.group(0)) or "****", text)
    return text


def mask_tree(value, principal: Principal):
    if principal.can_view_sensitive():
        return value
    if isinstance(value, str):
        return mask_free_text(value)
    if isinstance(value, list):
        return [mask_tree(item, principal) for item in value]
    if isinstance(value, dict):
        masked = {}
        id_type = str(value.get("id_type") or "")
        for key, item in value.items():
            if key == "id_value" and id_type in _MASK_TYPES:
                masked[key] = mask(None if item is None else str(item))
            elif str(key).lower() in _MASK_KEYS:
                masked[key] = mask(None if item is None else str(item))
            else:
                masked[key] = mask_tree(item, principal)
        return masked
    return value


def _gercek_tam(principal: Principal) -> bool:
    return principal.has("KVKK_SORUMLUSU")


def present_party(snapshot: dict, principal: Principal) -> dict:
    data = {
        "party": dict(snapshot["party"]),
        "identifiers": [dict(item) for item in snapshot.get("identifiers") or []],
        "roles": list(snapshot.get("roles") or []),
        "company_links": [dict(item) for item in snapshot.get("company_links") or []],
    }
    sensitive = data["party"].get("data_class") in {"GIZLI", "KISISEL"}
    gercek = data["party"].get("party_type") == "GERCEK"
    if gercek and not _gercek_tam(principal):
        party = data["party"]
        for key in ("title_raw", "title_norm"):
            if party.get(key):
                party[key] = mask(str(party[key]))
        for item in data["identifiers"]:
            if item.get("id_type") == "TCKN" and item.get("id_value"):
                item["id_value"] = mask(str(item["id_value"]))
        data = mask_tree(data, principal)
        data["maskelendi"] = True
    else:
        data = mask_tree(data, principal)
        data["maskelendi"] = not principal.can_view_sensitive()
    data["erisim_logu"] = sensitive or any(item["id_type"] in _MASK_TYPES for item in snapshot.get("identifiers") or [])
    return data
