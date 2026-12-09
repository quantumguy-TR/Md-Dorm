"""Kimlik biçim doğrulayıcıları.

VKN ve TCKN algoritmaları tasarım paketi §3.3 ile aynıdır.
Gerçek numara sabiti yoktur. MERSİS kontrol basamağı belgede yoktur.
"""

from __future__ import annotations

import re
import unicodedata
import secrets

from mdorm.errors import MdormError


def denetim_karakteri(value: str) -> bool:
    """Kontrol, biçim, özel kullanım, satır ayırıcı ve görünmez işaret. 422 olur."""
    for ch in value or "":
        kod = ord(ch)
        if kod in {0x00A0, 0x115F, 0x1160, 0x1680, 0x17B4, 0x17B5, 0x2800, 0x3000, 0x3164, 0xFFA0}:
            return True
        if unicodedata.category(ch) in {"Cc", "Cf", "Co", "Zl", "Zp"}:
            return True
        if 0xFDD0 <= kod <= 0xFDEF or (kod & 0xFFFE) == 0xFFFE:
            return True
        if 0xFE00 <= kod <= 0xFE0F or 0xE0100 <= kod <= 0xE01EF:
            return True
        ad = unicodedata.name(ch, "")
        if "INVISIBLE" in ad or "VARIATION SELECTOR" in ad or ad.endswith("JOINER"):
            return True
    return False


def tckn_gecerli(value: str) -> bool:
    if not re.fullmatch(r"[1-9]\d{10}", value or ""):
        return False
    digits = [int(ch) for ch in value]
    tenth = ((digits[0] + digits[2] + digits[4] + digits[6] + digits[8]) * 7 - (digits[1] + digits[3] + digits[5] + digits[7])) % 10
    eleventh = sum(digits[:10]) % 10
    return digits[9] == tenth and digits[10] == eleventh


def vkn_kontrol_hanesi(first9: str) -> str:
    if not re.fullmatch(r"\d{9}", first9):
        raise MdormError("GECERSIZ_VKN", "VKN ilk 9 hanesi rakam olmalıdır.", 422)
    total = 0
    for index, ch in enumerate(first9, start=1):
        digit = int(ch)
        folded = (digit + 10 - index) % 10
        if folded == 9:
            piece = 9
        else:
            piece = (folded * pow(2, 10 - index, 9)) % 9
        total += piece
    return str((10 - (total % 10)) % 10)


def vkn_gecerli(value: str) -> bool:
    if not re.fullmatch(r"\d{10}", value or ""):
        return False
    return value[9] == vkn_kontrol_hanesi(value[:9])


def mersis_bicim_uygun(value: str) -> bool:
    """Yalnız 16 hane. Kontrol basamağı Finans/Hukuk eki olmadan yazılmadı."""
    return bool(re.fullmatch(r"\d{16}", value or ""))


def iban_gecerli(value: str) -> bool:
    compact = re.sub(r"\s+", "", value or "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact):
        return False
    if compact.startswith("TR") and len(compact) != 26:
        return False
    rearranged = compact[4:] + compact[:4]
    digits = []
    for char in rearranged:
        if char.isdigit():
            digits.append(char)
        else:
            digits.append(str(ord(char) - 55))
    return int("".join(digits)) % 97 == 1


def sentetik_tckn() -> str:
    while True:
        body = [secrets.randbelow(9) + 1]
        body.extend(secrets.randbelow(10) for _ in range(8))
        tenth = ((body[0] + body[2] + body[4] + body[6] + body[8]) * 7 - (body[1] + body[3] + body[5] + body[7])) % 10
        eleven_base = body + [tenth]
        eleventh = sum(eleven_base) % 10
        value = "".join(str(d) for d in eleven_base + [eleventh])
        if tckn_gecerli(value):
            return value


def sentetik_vkn() -> str:
    first9 = "".join(str(secrets.randbelow(10)) for _ in range(9))
    return first9 + vkn_kontrol_hanesi(first9)


def sentetik_iban_tr() -> str:
    bank = f"{secrets.randbelow(100000):05d}"
    account = f"{secrets.randbelow(10**17):017d}"
    raw = f"TR00{bank}{account}"
    rearranged = raw[4:] + "TR00"
    digits = []
    for char in rearranged:
        digits.append(char if char.isdigit() else str(ord(char) - 55))
    check = 98 - (int("".join(digits)) % 97)
    return f"TR{check:02d}{bank}{account}"


def sentetik_kimlik(tur: str, sira: int) -> str:
    """Ayrılmış sentetik kimlik. Gerçek TCKN, VKN, MERSİS veya IBAN biçiminde değildir."""
    if tur not in {"TCKN", "VKN", "MERSIS", "IBAN"} or sira < 1 or sira > 99999:
        raise MdormError("BICIM", "Sentetik kimlik türü veya sırası geçersiz.", 422)
    return f"SENTETIK-{tur}-{sira:05d}"


def sentetik_kimlik_mi(value: str, tur: str) -> bool:
    return bool(re.fullmatch(rf"SENTETIK-{tur}-[0-9]{{5}}", value or ""))


def sentetik_ortam() -> bool:
    """Ayrılmış kimlik yalnız DEV ve TEST ortamında geçerlidir."""
    import os

    return os.environ.get("MDORM_ENV") in {"DEV", "TEST"}


def kimlik_dogrula(id_type: str, value: str, country: str) -> None:
    country = (country or "").upper()
    if sentetik_kimlik_mi(value, id_type) and sentetik_ortam() and country == "TR" and id_type in {"TCKN", "VKN", "MERSIS"}:
        return
    if id_type == "TCKN":
        if country != "TR" or not tckn_gecerli(value):
            raise MdormError("GECERSIZ_TCKN", "TCKN biçimi veya kontrol hanesi geçersiz.", 422)
    elif id_type == "VKN":
        if country != "TR" or not vkn_gecerli(value):
            raise MdormError("GECERSIZ_VKN", "VKN biçimi veya kontrol hanesi geçersiz.", 422)
    elif id_type == "MERSIS":
        if not mersis_bicim_uygun(value):
            raise MdormError("GECERSIZ_MERSIS", "MERSİS 16 hane olmalıdır. Kontrol basamağı kataloğu ekte yok.", 422)
    elif id_type == "YABANCI_VERGI":
        if country == "TR" or not value or len(value) > 40:
            raise MdormError("GECERSIZ_YABANCI_VERGI", "Yabancı vergi numarası TR dışı ülke ile birlikte verilmelidir.", 422)
    else:
        raise MdormError("GECERSIZ_KIMLIK_TURU", "Kimlik türü tanınmıyor.", 422)
