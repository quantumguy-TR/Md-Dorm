"""Yedek anahtarının yeri. Değer dönmez ve günlüğe yazılmaz.

Anahtar, kullanıcı profilindeki MDORM-STAGE\\secrets\\backup.key dosyasıdır.
ACL kararı clm_acl.private_acl_uygun ile aynıdır: sahip, SYSTEM ve yerel
Administrators. Users, Authenticated Users, Everyone ve devralınan ACE yoktur.
"""

from __future__ import annotations

from pathlib import Path

from mdorm.clm_acl import SID_ADMINISTRATORS, SID_SYSTEM, private_acl_uygun, sahip_kabul


def anahtar_acl_uygun(owner_sid: str, aces: list, current_sid: str) -> dict:
    """Yazan protect_private ile aynı ACL kararı."""
    return private_acl_uygun(owner_sid, aces, current_sid)


def plan_anahtar_acl_onar(owner_sid: str, current_sid: str) -> dict:
    """Var olan anahtarın ACL'ini kapatır. İçerik okunmaz ve yazdırılmaz."""
    owner = str(owner_sid or "").strip().upper()
    current = str(current_sid or "").strip().upper()
    if not sahip_kabul(owner, current):
        return {
            "uygun": False,
            "kod": "SAHIP",
            "mesaj": "Anahtar dosyası bu hesabın değil. ACL değişmedi. İçerik okunmadı.",
            "icerik_okunmaz": True,
            "loglanmaz": True,
        }
    return {
        "uygun": True,
        "kod": "ONAR",
        "mesaj": "ACL sahip, SYSTEM ve Administrators olarak kapanır. İçerik okunmaz.",
        "devralma": False,
        "icerik_okunmaz": True,
        "izinli": [current, SID_SYSTEM, SID_ADMINISTRATORS],
        "loglanmaz": True,
    }


def plan_backup_key(profile: str) -> dict:
    raw = str(profile or "").strip()
    if not raw or ".." in raw.replace("\\", "/").split("/"):
        return {"uygun": False, "kod": "PROFIL", "mesaj": "Kullanıcı profili yok. Anahtar yazılmadı.", "loglanmaz": True}
    path = Path(raw) / "MDORM-STAGE" / "secrets" / "backup.key"
    text = str(path)
    if "MDORM-STAGE" not in text or not text.endswith("backup.key"):
        return {"uygun": False, "kod": "YOL", "mesaj": "Anahtar yolu profilin dışına çıktı. Yazılmadı.", "loglanmaz": True}
    return {
        "uygun": True,
        "kod": "ANAHTAR",
        "mesaj": "Anahtar profil altında kalır. Değeri yazdırılmaz.",
        "yol": text,
        "acl": "sahip-system-administrators",
        "loglanmaz": True,
    }


def main(argv: list[str] | None = None) -> int:
    import sys

    from mdorm.machine_io import read_json_stdin, write_json

    command = (argv or sys.argv[1:])[:1]
    name = command[0] if command else ""
    facts = read_json_stdin()
    if name == "onar":
        report = plan_anahtar_acl_onar(str(facts.get("owner_sid") or ""), str(facts.get("current_sid") or ""))
    elif name == "acl":
        report = anahtar_acl_uygun(str(facts.get("owner_sid") or ""), facts.get("aces") or [], str(facts.get("current_sid") or ""))
    else:
        write_json({"uygun": False, "kod": "KOMUT", "mesaj": "Anahtar ACL komutu yok.", "loglanmaz": True})
        return 2
    write_json(report)
    return 0 if report.get("uygun") else 1


if __name__ == "__main__":
    import sys

    raise SystemExit(main())
