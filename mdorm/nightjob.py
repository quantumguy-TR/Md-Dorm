"""Gece işi. Pencere çağrıda verilir. SLA süresi uydurulmaz. MDM-F-014."""

from __future__ import annotations

import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError


def run(session: Session, window_minutes: int | None) -> dict:
    if window_minutes is None or not isinstance(window_minutes, int) or isinstance(window_minutes, bool) or window_minutes <= 0:
        raise MdormError("PARAMETRE_YAPILANDIRILMADI", "Gece penceresi dakika olarak verilmedi. Süre uydurulmadı.", 409)
    started = time.perf_counter()
    parties = session.execute(text("SELECT COUNT(*) FROM party")).scalar()
    issues = session.execute(text("SELECT COUNT(*) FROM quality_issue WHERE status <> 'KAPALI'")).scalar()
    elapsed = time.perf_counter() - started
    return {
        "pencere_dakika": window_minutes,
        "sure_saniye": round(elapsed, 4),
        "party_sayisi": int(parties or 0),
        "acik_sorun": int(issues or 0),
        "pencere_asildi": elapsed > window_minutes * 60,
        "sla_uyduruldu": False,
    }
