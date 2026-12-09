"""Yerinde kurulumda ağa açma planı. Varsayılan dinleme 127.0.0.1'dir."""

from __future__ import annotations

import ipaddress

from mdorm.yerinde import uygulama_portu, yerinde_kaydi_uygun, yerinde_manifest_allows

RULE_NAME = "MDORM-8741-SirketAgi"


def _test_dinleme(address: str) -> bool:
    """127.0.0.2 yalnız test kancasıyla. Üretimde ve kanca yokken ağ adresi değildir."""
    import os

    if os.environ.get("MDORM_TEST_DINLEME") != "1":
        return False
    if os.environ.get("MDORM_ENV", "").strip().upper() != "TEST":
        return False
    return address == "127.0.0.2"


PROFILES = ("Domain", "Private")


def _cidrs(raw: str | list[str]) -> list[str]:
    items = raw if isinstance(raw, list) else [part.strip() for part in str(raw).split(",") if part.strip()]
    out: list[str] = []
    for item in items:
        if item == "LocalSubnet":
            out.append(item)
            continue
        network = ipaddress.ip_network(item, strict=False)
        if network.version != 4:
            raise ValueError(item)
        out.append(str(network))
    return out


def plan_ag_ac(
    manifest: dict | None,
    dinleme: str,
    izinli_ag: str | list[str],
    *,
    kimlik: bool,
    https: bool,
    program: str,
    sifir_ag: bool = False,
) -> dict:
    """Kimlik doğrulama veya HTTPS yoksa ağa açmayı reddeder."""
    reasons: list[str] = []
    root = str((manifest or {}).get("kok") or "")
    if not yerinde_kaydi_uygun(manifest, root):
        reasons.append("YERINDE")
    if not kimlik or not https:
        reasons.append("KAPALI")
    if not program:
        reasons.append("PROGRAM")
    address = (dinleme or "127.0.0.1").strip()
    if address in {"127.0.0.1", "localhost", "::1"}:
        reasons.append("DINLEME")
    if address == "0.0.0.0" and not sifir_ag:
        reasons.append("SIFIR_AG")
    elif address != "0.0.0.0":
        try:
            ip = ipaddress.ip_address(address)
            if ip.is_loopback or ip.version != 4:
                if not _test_dinleme(address):
                    reasons.append("DINLEME")
        except ValueError:
            reasons.append("DINLEME")
    try:
        cidrs = _cidrs(izinli_ag)
        if not cidrs:
            reasons.append("CIDR")
    except ValueError:
        cidrs = []
        reasons.append("CIDR")
    return {
        "uygun": not reasons,
        "neden": reasons,
        "kural": RULE_NAME,
        "dinleme": address,
        "izinli_ag": cidrs,
        "profil": list(PROFILES),
        "protokol": "TCP",
        "port": int(uygulama_portu(manifest, canli=yerinde_manifest_allows(manifest, root)).get("port") or 0),
        "program": program,
        "public": False,
    }
