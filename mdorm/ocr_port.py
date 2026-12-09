"""Taranmış sözleşme için takılabilir okuma kapısı.

Ağ ve bulut OCR yoktur. NOT_CONFIGURED başarı değildir.
"""

from __future__ import annotations

NETWORK_ATTEMPTS = 0


def read_scan(_payload: bytes) -> dict:
    return {
        "durum": "NOT_CONFIGURED",
        "saglayici": "KAPALI",
        "ag": False,
        "metin": "",
        "hukuki_gorus": False,
    }
