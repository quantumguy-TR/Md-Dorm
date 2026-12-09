"""Sevk edilmiş göç baytları fikstürdeki özete uyar."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_goc_0001_0046_sha():
    pin = (ROOT / "tests" / "fixtures" / "goc-sha-0.1.144.sha256").read_text(encoding="ascii")
    for satir in pin.splitlines():
        if not satir.strip():
            continue
        ozet, rel = satir.split("  ", 1)
        govde = (ROOT / rel).read_bytes()
        assert hashlib.sha256(govde).hexdigest() == ozet, rel
