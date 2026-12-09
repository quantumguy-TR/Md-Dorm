"""Türkçe harf dönüşümü (G-07).

Python'un varsayılan upper/lower işlevi i/İ ve ı/I ayrımını bozar
('İ'.lower() birleşik nokta üretir). Buradaki eşleme ICU tr-TR
sonucuyla aynı olacak şekilde elle tanımlanır. Sıralama veritabanındaki
ICU collation ile yapılır; bu modül sıralama iddiası taşımaz.
"""

from __future__ import annotations

import re

_TO_UPPER = str.maketrans({"i": "İ", "ı": "I"})
_TO_LOWER = str.maketrans({"İ": "i", "I": "ı"})


def tr_upper(value: str) -> str:
    return value.translate(_TO_UPPER).upper()


def tr_lower(value: str) -> str:
    return value.translate(_TO_LOWER).lower()


_PHRASES = (
    ("ANONİM ŞİRKETİ", "AŞ"),
    ("LİMİTED ŞİRKETİ", "LTDŞTİ"),
    ("SANAYİ VE TİCARET", "SANTİC"),
)
_LTD = re.compile(r"LTD\.?\s*ŞTİ\.?")


def normalize_title(raw: str) -> str:
    """Eşleme için unvan katlama.

    Belgede açıkça yazılan dönüşümler uygulanır. Şube eki ve başa yazılmış
    cari kodu ayrımı için kural listesi ekte yoktur; uydurulmaz.
    """
    text = tr_upper(raw.strip())
    for source, target in _PHRASES:
        text = text.replace(source, target)
    text = _LTD.sub("LTDŞTİ", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = text.replace("_", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text
