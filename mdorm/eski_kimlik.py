"""Eski sürümün kimliği. Veritabanına yazılmaz, oturum açılmaz.

Linux: dinleyen sürecin kendisi ya da ebeveyni app.pid'dir. Sürüm, sağlık
gövdesindeki surum alanıdır. Sürüm dosyası ve bellek haritası okunmaz.
Windows dalı PowerShell'dedir.
"""

from __future__ import annotations

import os
from pathlib import Path


def _ppid(pid: int) -> int:
    try:
        metin = Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    for satir in metin.splitlines():
        if satir.startswith("PPid:"):
            try:
                return int(satir.split(":", 1)[1].strip())
            except ValueError:
                return 0
    return 0


def _dinliyor(pid: int, port: int) -> bool:
    fd = Path(f"/proc/{pid}/fd")
    if not fd.is_dir():
        return False
    inodes: set[str] = set()
    try:
        kayitlar = list(fd.iterdir())
    except OSError:
        return False
    for kayit in kayitlar:
        try:
            hedef = os.readlink(kayit)
        except OSError:
            continue
        if hedef.startswith("socket:[") and hedef.endswith("]"):
            inodes.add(hedef[8:-1])
    if not inodes:
        return False
    for ad in ("tcp", "tcp6"):
        tablo = Path("/proc/net") / ad
        if not tablo.is_file():
            continue
        for satir in tablo.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
            parca = satir.split()
            if len(parca) < 10 or parca[3] != "0A":
                continue
            yerel = parca[1].rsplit(":", 1)
            if len(yerel) != 2:
                continue
            try:
                yerel_port = int(yerel[1], 16)
            except ValueError:
                continue
            if yerel_port == port and parca[9] in inodes:
                return True
    return False


def _dinleyenler(port: int) -> list[int]:
    kok = Path("/proc")
    if not kok.is_dir():
        return []
    bulunan: list[int] = []
    try:
        adlar = list(kok.iterdir())
    except OSError:
        return []
    for kayit in adlar:
        if not kayit.name.isdigit():
            continue
        pid = int(kayit.name)
        if _dinliyor(pid, port):
            bulunan.append(pid)
    return bulunan


def _yuklenen_kok(pid: int) -> Path | None:
    """Sürecin PYTHONPATH ile yüklediği ağaç. maps okunmaz."""
    cevre = Path(f"/proc/{pid}/environ")
    if not cevre.is_file():
        return None
    try:
        ham = cevre.read_bytes().split(b"\0")
    except OSError:
        return None
    for kayit in ham:
        if not kayit.startswith(b"PYTHONPATH="):
            continue
        for parca in kayit.split(b"=", 1)[1].decode("utf-8", "replace").split(os.pathsep):
            if not parca:
                continue
            aday = Path(parca)
            if (aday / "mdorm" / "__init__.py").is_file():
                return aday.resolve()
    return None


def surum_uygun(beklenen: str, saglik_surum: str, saglik_durum: str) -> bool:
    gelen = (saglik_surum or "").strip()
    if gelen:
        return gelen == (beklenen or "")
    return (saglik_durum or "").strip() == "hazir" and (beklenen or "").startswith("0.1.100")


def kanitla_linux(
    pid: int,
    kok: str,
    port: int,
    surum: str,
    saglik_surum: str = "",
    saglik_durum: str = "",
) -> dict:
    """Dinleyen süreç app.pid zincirinde ve sağlık sürümü beklenenle aynı."""
    neden: list[str] = []
    try:
        pid = int(pid)
        port = int(port)
    except (TypeError, ValueError):
        return {"uygun": False, "neden": ["PID"], "dal": "linux", "sir_yok": True}
    if pid <= 0 or not Path(f"/proc/{pid}").exists():
        neden.append("PID")
        return {"uygun": False, "neden": neden, "dal": "linux", "sir_yok": True}
    try:
        kok_yol = Path(kok).resolve()
    except OSError:
        kok_yol = Path(kok)
    dinleyenler = _dinleyenler(port)
    secilen = 0
    if not dinleyenler:
        neden.append("PORT")
    else:
        for aday in dinleyenler:
            if aday == pid or _ppid(aday) == pid:
                secilen = aday
                break
        if secilen <= 0:
            neden.append("YOL")
        else:
            yuklenen = _yuklenen_kok(secilen)
            if yuklenen is None or yuklenen != kok_yol:
                neden.append("YOL")
    if not surum_uygun(surum, saglik_surum, saglik_durum):
        neden.append("SURUM")
    return {"uygun": not neden, "neden": neden, "dal": "linux", "sir_yok": True}


def kanitla(
    pid: int,
    kok: str,
    port: int,
    surum: str,
    saglik_surum: str = "",
    saglik_durum: str = "",
) -> dict:
    if os.name == "nt":
        return {
            "uygun": False,
            "neden": ["WINDOWS"],
            "dal": "windows",
            "mesaj": "Windows kaniti Get-NetTCPConnection ile okunur.",
            "sir_yok": True,
        }
    return kanitla_linux(pid, kok, port, surum, saglik_surum, saglik_durum)


def main(argv: list[str] | None = None) -> int:
    from mdorm.machine_io import read_json_stdin, write_json

    del argv
    ham = read_json_stdin()
    rapor = kanitla(
        ham.get("pid"),
        str(ham.get("kok") or ""),
        ham.get("port"),
        str(ham.get("surum") or ""),
        str(ham.get("saglik_surum") or ""),
        str(ham.get("saglik_durum") or ""),
    )
    write_json(rapor)
    return 0 if rapor["uygun"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
