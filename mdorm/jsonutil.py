"""Kanonik JSON ve SHA-256. Hash girdisi anahtar sırasından bağımsızdır."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        integral = value.to_integral_value()
        if value == integral:
            return int(integral)
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return value
    return value


def canonical(value: Any) -> str:
    return json.dumps(_scrub(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def chain_hash(prev_hash: str | None, payload: dict) -> str:
    """row_hash = SHA-256(prev_hash || kanonik_json). Boş önceki halka boş dizedir."""
    return sha256_text((prev_hash or "") + canonical(payload))
