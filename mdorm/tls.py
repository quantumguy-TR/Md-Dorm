"""Kendinden imzalı sertifika. Windows deposuna yazılmaz."""

from __future__ import annotations

import datetime
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def plan_sertifika(profile: str | Path, sunucu: str, ip: str) -> dict:
    root = Path(profile) / "MDORM-STAGE" / "secrets"
    return {
        "sertifika": str(root / "mdorm.crt"),
        "anahtar": str(root / "mdorm.key"),
        "sunucu": sunucu,
        "ip": ip,
        "depo": False,
        "acl": "sahip-okuma",
    }


def pfx_ayikla(pfx_path: Path, cert_path: Path, key_path: Path, password: str | None) -> None:
    from cryptography.hazmat.primitives.serialization import pkcs12

    key, cert, _extra = pkcs12.load_key_and_certificates(
        pfx_path.read_bytes(),
        password.encode("utf-8") if password else None,
    )
    if key is None or cert is None:
        raise ValueError("pfx")
    from mdorm.dosya_acl import replace_private

    replace_private(
        key_path,
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    replace_private(cert_path, cert.public_bytes(serialization.Encoding.PEM))


def san_kayitlari(sunucu: str, ip: str, dns: list[str] | None = None, ipler: list[str] | None = None, fqdn: str = "") -> dict:
    """Verilen her DNS ve IP SAN'a girer. FQDN ve 127.0.0.1 varsayılan durur."""
    adlar: list[str] = []
    adresler: list[str] = []

    def _ad(value: str) -> None:
        text = str(value or "").strip().rstrip(".")
        if text and text not in adlar:
            adlar.append(text)

    def _ip(value: str) -> None:
        text = str(value or "").strip()
        if not text:
            return
        parsed = str(ipaddress.ip_address(text))
        if parsed not in adresler:
            adresler.append(parsed)

    _ad(sunucu)
    _ad(fqdn)
    for item in dns or []:
        _ad(item)
    _ip(ip)
    _ip("127.0.0.1")
    for item in ipler or []:
        _ip(item)
    return {"dns": adlar, "ip": adresler}


def yaz_kendinden_imzali(
    cert_path: Path,
    key_path: Path,
    sunucu: str,
    ip: str,
    dns: list[str] | None = None,
    ipler: list[str] | None = None,
    fqdn: str = "",
) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, sunucu)])
    kayit = san_kayitlari(sunucu, ip, dns, ipler, fqdn)
    san = [x509.DNSName(item) for item in kayit["dns"]] + [x509.IPAddress(ipaddress.ip_address(item)) for item in kayit["ip"]]
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .sign(key, hashes.SHA256())
    )
    from mdorm.dosya_acl import replace_private

    replace_private(
        key_path,
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    replace_private(cert_path, cert.public_bytes(serialization.Encoding.PEM))
