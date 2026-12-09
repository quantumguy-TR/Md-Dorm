"""Ortam kapısı. Eksik veya canlı URL sessizce geçmez."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]


def _name(url: str) -> str:
    return url.split("/")[-1].split("?")[0]


def require_migrate_database() -> str:
    url = os.environ.get("MDORM_MIGRATE_DATABASE_URL_OWNER") or ""
    if not url:
        pytest.skip("MDORM_MIGRATE_DATABASE_URL_OWNER yok. Canlı göç URL'si kullanılmadı. Atlama geçti sayılmaz.")
    name = _name(url)
    if name in {"mdorm_dev", "mdorm_test", "postgres", ""}:
        pytest.skip(f"Göç URL'si {name or 'boş'}. Yıkıcı göç bu ada yazılmaz. Atlama geçti sayılmaz.")
    try:
        engine = create_engine(url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
    except Exception as exc:
        pytest.skip(f"Göç veritabanı kapalı veya erişilmiyor: {type(exc).__name__}. Atlama geçti sayılmaz.")
    return url


def require_tool_pin() -> Path:
    """Yarım kaplamada araç özeti yoktur. Atlama geçiş değildir."""
    from mdorm import __version__

    pin = ROOT / "deploy" / "windows" / f"overlay-{__version__}.sha256"
    if not pin.is_file():
        pytest.skip(f"Araç özeti yok: {pin.name}. Yarım kaplama. Atlama geçti sayılmaz.")
    return pin
