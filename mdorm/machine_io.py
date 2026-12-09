"""Makine arayüzü. Genel yerel ayar değiştirilmez.

JSON standart çıktısı yalnız ASCII olur. Türkçe metin \\u kaçışlarıyla korunur.
Windows PowerShell 5.1 borusu cp1252 olsa da UnicodeEncodeError oluşmaz.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def read_json_stdin() -> Any:
    """stdin JSON. BOM ayıklanır. Boş giriş ve bozuk gövde açık hata verir."""
    raw = sys.stdin.buffer.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        raw = raw[3:]
    if not raw.strip():
        if bom:
            raise ValueError("stdin yalniz BOM. JSON okunmadi.")
        raise ValueError("stdin bos. JSON okunmadi.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("stdin JSON degil.") from exc


def write_json(payload: Any, stream=None) -> None:
    target = stream or sys.stdout
    encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
    buffer = getattr(target, "buffer", None)
    if buffer is None:
        target.write(encoded.decode("ascii"))
        target.flush()
        return
    buffer.write(encoded)
    buffer.flush()


def write_text_utf8(text: str, stream=None) -> None:
    target = stream or sys.stdout
    encoded = text.encode("utf-8")
    if not encoded.endswith(b"\n"):
        encoded += b"\n"
    buffer = getattr(target, "buffer", None)
    if buffer is None:
        target.write(encoded.decode("utf-8"))
        target.flush()
        return
    buffer.write(encoded)
    buffer.flush()
