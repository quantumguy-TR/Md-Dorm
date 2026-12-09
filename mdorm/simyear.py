"""Sentetik işlem üretimi. Logo'nun 12 aylık kopyası değildir.

Rapor etiketi SENTETIK_URETIM. Gerçek fatura kanıtı yoktur.
"""

from __future__ import annotations

from datetime import date, timedelta

from mdorm.errors import MdormError


def generate(months: int, per_month: int, sector: str, amount: float) -> dict:
    if months != 12:
        raise MdormError("SIMULASYON", "Pencere spec'teki 12 aydır. Başka pencere Logo kanıtı sayılmaz.", 422)
    if per_month < 1 or per_month > 50:
        raise MdormError("SIMULASYON", "Aylık sentetik işlem adedi 1 ile 50 arasındadır. Gerçek hacim uydurulmadı.", 422)
    if amount <= 0:
        raise MdormError("SIMULASYON", "Tutar testin verdiği pozitif sayıdır. Varsayılan tutar yok.", 422)
    start = date(2026, 1, 1)
    rows = []
    for month in range(months):
        day = start + timedelta(days=30 * month)
        for index in range(per_month):
            rows.append(
                {
                    "id": f"SENTETIK-{month + 1:02d}-{index + 1:02d}",
                    "gun": day.isoformat(),
                    "sektor": sector,
                    "tutar": amount,
                    "etiket": "SENTETIK_URETIM",
                }
            )
    return {"satirlar": rows, "logo_kaniti": False, "kaynak": "SENTETIK_URETIM"}


def apply_rule(rows: list[dict], threshold: float | None) -> dict:
    if threshold is None:
        raise MdormError("PARAMETRE_YAPILANDIRILMADI", "Simülasyon eşiği verilmedi. Eşik uydurulmadı.", 409)
    blocked = [row["id"] for row in rows if float(row["tutar"]) > float(threshold)]
    return {
        "engel": blocked,
        "sayi": len(blocked),
        "toplam": len(rows),
        "logo_kaniti": False,
        "kaynak": "SENTETIK_URETIM",
    }


def regress(before: dict, after: dict) -> dict:
    left = set(before.get("engel") or [])
    right = set(after.get("engel") or [])
    return {
        "eklenen": sorted(right - left),
        "cikan": sorted(left - right),
        "logo_kaniti": False,
        "kaynak": "SENTETIK_URETIM",
    }
