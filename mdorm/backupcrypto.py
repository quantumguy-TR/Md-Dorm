"""Yedek şifreleme. Anahtar argümanda ve günlükte görünmez.

Geri yükleme canlı mdorm_dev adına yazılmaz. Yalnız mdorm_restore_ kopyası planlanır.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

_NONCE = 12
_HEX = re.compile(rb"^[0-9a-fA-F]{64}$")
BAGIMLILIK = "Bagimlilik yok: cryptography. Kurulum .venv icinde yok."


def bagimlilik_metni(yukleyici=None) -> str | None:
    """cryptography yoksa açık metin. Varsa None."""
    load = yukleyici or __import__
    try:
        load("cryptography")
    except ImportError:
        return BAGIMLILIK
    return None


def _aesgcm():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM


def yedek_kimligi(yol: str, govde: bytes) -> dict:
    """Tam yol ve SHA-256. Anahtar ve düz metin yoktur."""
    return {"yol": yol, "sha256": hashlib.sha256(govde).hexdigest()}


def sha_karsilastir(govde: bytes, beklenen: str) -> dict:
    """Kayıtlı özet ile baytlar uyuşmazsa KALDI."""
    actual = hashlib.sha256(govde).hexdigest()
    if actual != (beklenen or "").strip().lower() or len(actual) != 64:
        return {"uygun": False, "sonuc": "KALDI", "kod": "KALDI", "mesaj": "KALDI. Yedek SHA uyuşmuyor."}
    return {"uygun": True, "sonuc": "SHA", "kod": "SHA", "sha256": actual}


def coz_anahtar(data: bytes) -> bytes:
    """32 ham bayt ya da 64 hex karakter. Baştaki tam EF BB BF atılır. Sonda yalnız LF veya CRLF olabilir."""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if len(data) == 32:
        return bytes(data)
    body = data
    if body.endswith(b"\r\n"):
        body = body[:-2]
    elif body.endswith(b"\n"):
        body = body[:-1]
    if _HEX.fullmatch(body):
        return bytes.fromhex(body.decode("ascii"))
    raise ValueError("anahtar bicimi")


def dump_sonucu(blob: bytes, key: bytes) -> str:
    """Düz metni diske yazmaz. Yalnız ACILDI ya da ACILMADI."""
    if len(key) != 32 or len(blob) <= _NONCE:
        return "ACILMADI"
    try:
        _aesgcm()(key).decrypt(blob[:_NONCE], blob[_NONCE:], None)
    except Exception:
        return "ACILMADI"
    return "ACILDI"


def encrypt_file(source: Path, target: Path, key: bytes) -> None:
    if len(key) != 32:
        raise ValueError("anahtar")
    data = source.read_bytes()
    nonce = os.urandom(_NONCE)
    target.write_bytes(nonce + _aesgcm()(key).encrypt(nonce, data, None))


def decrypt_file(source: Path, target: Path, key: bytes) -> None:
    if len(key) != 32:
        raise ValueError("anahtar")
    blob = source.read_bytes()
    nonce, cipher = blob[:_NONCE], blob[_NONCE:]
    target.write_bytes(_aesgcm()(key).decrypt(nonce, cipher, None))


def main(argv: list[str] | None = None) -> int:
    """Anahtar stdin'in ilk 32 baytıdır. Ortam değişkenine yazılmaz."""
    import sys

    command = (argv or sys.argv[1:])
    name = command[0] if command else ""
    blob = sys.stdin.buffer.read()
    os.environ.pop("MDORM_BACKUP_KEY", None)
    if name in {"dogrula", "encrypt", "decrypt"}:
        missing = bagimlilik_metni()
        if missing:
            sys.stderr.write(missing + "\n")
            return 3
    if name == "coz":
        try:
            key = coz_anahtar(blob)
        except ValueError:
            sys.stderr.write("Yedek anahtarı biçimi değil.\n")
            return 1
        sys.stdout.buffer.write(key)
        return 0
    if name == "dogrula":
        if len(command) < 2:
            sys.stdout.write("ACILMADI")
            return 1
        try:
            key = coz_anahtar(blob)
            sonuc = dump_sonucu(Path(command[1]).read_bytes(), key)
        except Exception:
            sonuc = "ACILMADI"
        sys.stdout.write(sonuc)
        return 0 if sonuc == "ACILDI" else 1
    if name not in {"encrypt", "decrypt"}:
        return 2
    try:
        key = coz_anahtar(blob)
    except ValueError:
        return 1
    source = Path(os.environ.get("MDORM_BACKUP_IN") or "")
    target = Path(os.environ.get("MDORM_BACKUP_OUT") or "")
    try:
        if name == "encrypt":
            encrypt_file(source, target, key)
        else:
            decrypt_file(source, target, key)
    except Exception:
        return 1
    return 0


def plan_restore(database: str) -> dict:
    if database in {"mdorm_dev", "mdorm_test", "postgres"}:
        return {"uygun": False, "kod": "CANLI_YASAK", "mesaj": "Geri yükleme canlı veya test veritabanının üzerine yazılmaz."}
    if not re.fullmatch(r"mdorm_restore_[a-z0-9_]{1,24}", database or ""):
        return {"uygun": False, "kod": "AD", "mesaj": "Kopya adı mdorm_restore_ ile başlamalıdır."}
    return {"uygun": True, "kod": "KOPYA", "mesaj": "Yalnız yeni kopya veritabanı."}


if __name__ == "__main__":
    import sys

    raise SystemExit(main())
