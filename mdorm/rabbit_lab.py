"""Taşınabilir RabbitMQ laboratuvarı. Hizmet ve genel ortam değişmez.

Windows arşivleri ve generic-unix özeti deploy/rabbitmq.sha256 içindedir.
Uyuşmazlıkta kurulum durur. Parola bu modülden yazdırılmaz.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

from mdorm.process_tree import PROTECTED_PIDS, plan_stale_record

REFUSED_PORTS = frozenset({80, 443, 8000, 8741, 8800, 55432, 5672, 15672, 4369})
WINDOWS_ARCHIVES = ("otp_win64_27.3.4.zip", "rabbitmq-server-windows-4.1.4.zip")
UNIX_ARCHIVE = "rabbitmq-server-generic-unix-4.1.4.tar.xz"
_ROOT = Path(__file__).resolve().parents[1]
_PIN = _ROOT / "deploy" / "rabbitmq.sha256"


def load_pins(text: str) -> dict[str, str]:
    pins: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError("pin satırı iki alandır")
        digest, name = parts[0].lower(), parts[1]
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("pin özeti 64 onaltılık karakterdir")
        if name in pins:
            raise ValueError("pin adı yineleniyor")
        pins[name] = digest
    return pins


def read_pins(path: Path | None = None) -> dict[str, str]:
    source = path or _PIN
    return load_pins(source.read_text(encoding="utf-8"))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_archives(directory: Path, names: tuple[str, ...], pins: dict[str, str] | None = None) -> dict[str, str]:
    table = pins if pins is not None else read_pins()
    found: dict[str, str] = {}
    for name in names:
        expected = table.get(name)
        if not expected:
            raise ValueError(f"Manifestte yok: {name}")
        path = directory / name
        if not path.is_file():
            raise ValueError(f"Arşiv yok: {name}. İndirme yok.")
        actual = file_sha256(path)
        if actual != expected:
            raise ValueError(f"Özet uyuşmuyor: {name}. Açılmadı.")
        found[name] = actual
    return found


def linux_listening_ports() -> list[int]:
    ports: set[int] = set()
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        path = Path(name)
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 2:
                continue
            ports.add(int(parts[1].rsplit(":", 1)[1], 16))
    return sorted(ports)


def process_start_iso(pid: int) -> str:
    from datetime import datetime, timezone

    stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    fields = stat[stat.rfind(")") + 2 :].split()
    ticks = int(fields[19])
    btime = 0
    for line in Path("/proc/stat").read_text(encoding="utf-8").splitlines():
        if line.startswith("btime "):
            btime = int(line.split()[1])
            break
    started = btime + ticks / os.sysconf("SC_CLK_TCK")
    return datetime.fromtimestamp(started, timezone.utc).isoformat()


def choose_ports(listening, amqp: int = 0, epmd: int = 0, dist: int = 0) -> dict:
    busy = {int(port) for port in listening}
    used = set(busy) | set(REFUSED_PORTS)

    def one(requested: int, start: int) -> tuple[int | None, str]:
        if requested:
            if requested in REFUSED_PORTS:
                return None, "AYIRILMIS"
            if requested in used or not (1 <= requested <= 65535):
                return None, "DOLU"
            used.add(requested)
            return requested, "TAMAM"
        for port in range(start, start + 300):
            if port not in used:
                used.add(port)
                return port, "TAMAM"
        return None, "YOK"

    amqp_port, amqp_kod = one(int(amqp or 0), 41772)
    epmd_port, epmd_kod = one(int(epmd or 0), 41790)
    dist_port, dist_kod = one(int(dist or 0), 41820)
    ports = [amqp_port, epmd_port, dist_port]
    uygun = all(ports) and len(set(ports)) == 3
    return {
        "uygun": bool(uygun),
        "kod": "PORT" if uygun else "PORT_YOK",
        "amqp": amqp_port,
        "epmd": epmd_port,
        "dagitim": dist_port,
        "amqp_kod": amqp_kod,
        "epmd_kod": epmd_kod,
        "dagitim_kod": dist_kod,
        "mesaj": "Dinleyici 127.0.0.1. Ayrılmış ve dolu port seçilmedi." if uygun else "Boş laboratuvar portu yok.",
    }


def _norm(path: str | None) -> str:
    text = str(path or "").replace("/", "\\")
    parts = [part for part in text.split("\\") if part not in {"", "."}]
    if any(part == ".." for part in parts):
        return ""
    return "\\".join(parts)


def _under(path: str, root: str) -> bool:
    if not path or not root:
        return False
    left, base = path.lower(), root.lower()
    return left == base or left.startswith(base + "\\")


def _tied(exe: str, command: str, base: str) -> bool:
    if _under(exe, base):
        return True
    folded = _norm(command).lower()
    return bool(folded) and _under(folded, base)


def plan_rabbit_stop(facts: dict) -> dict:
    """Kayıtlı PID, yürütülebilir ve kök eşleşmeden kimse seçilmez."""
    empty = {
        "uygun": False,
        "durdur": False,
        "arsivle": False,
        "bayat": False,
        "pids": [],
        "app_started_yaz": False,
        "baska_surec": False,
    }
    if not facts.get("base_eslesir"):
        return {**empty, "kod": "KOK", "mesaj": "Kök eşleşmedi. Kimse durdurulmadı."}
    base = _norm(facts.get("base"))
    recorded_base = _norm(facts.get("recorded_base"))
    exe = _norm(facts.get("exe"))
    recorded_exe = _norm(facts.get("recorded_exe"))
    if not base or base != recorded_base:
        return {**empty, "kod": "KOK", "mesaj": "Kayıtlı kök eşleşmedi. Kimse durdurulmadı."}
    stale = plan_stale_record(
        pid_alive=bool(facts.get("pid_alive")),
        recorded_start=str(facts.get("recorded_start") or ""),
        live_start=str(facts.get("live_start") or ""),
    )
    if stale["bayat"]:
        return {
            **empty,
            "uygun": True,
            "arsivle": True,
            "bayat": True,
            "kod": stale.get("neden") or "BAYAT",
            "mesaj": "Bayat kayıt arşivlenir. Yeni damga yazılmaz. Kimse durdurulmadı.",
            "app_started_yaz": False,
        }
    if not exe or exe != recorded_exe:
        return {**empty, "kod": "YOL", "mesaj": "Yürütülebilir laboratuvar kaydıyla eşleşmedi. Kimse durdurulmadı."}
    recorded_pid = int(facts.get("pid") or 0)
    if recorded_pid in PROTECTED_PIDS or recorded_pid <= 0:
        return {**empty, "kod": "KORUMA", "mesaj": "Korunan PID durdurulmaz."}
    lab = _norm(facts.get("kok"))
    if not lab and "\\" in base:
        lab = base.rsplit("\\", 1)[0]
    selected = [recorded_pid]
    rows = list(facts.get("processes") or [])
    by_pid = {int(row.get("pid") or 0): row for row in rows}
    pending = [recorded_pid]
    seen = set(pending)
    while pending:
        parent = pending.pop()
        for row in rows:
            child = int(row.get("pid") or 0)
            if child in seen or child in PROTECTED_PIDS or int(row.get("ppid") or 0) != parent:
                continue
            child_exe = _norm(row.get("exe"))
            if not _tied(child_exe, str(row.get("command") or ""), lab):
                continue
            seen.add(child)
            selected.append(child)
            pending.append(child)
    if recorded_pid not in by_pid and rows:
        return {**empty, "kod": "KAYIT", "mesaj": "Kayıtlı PID listede yok. Kimse durdurulmadı."}
    return {
        "uygun": True,
        "durdur": True,
        "arsivle": False,
        "bayat": False,
        "pids": selected,
        "kod": "DURDUR",
        "mesaj": "Yalnız kayıtlı laboratuvar ağacı durdurulur.",
        "app_started_yaz": False,
        "baska_surec": False,
    }


_PORT_RE = re.compile(r"(?:^|\s)-port\s+(\d+)(?:\s|$)")
_BOOT_RE = re.compile(r"-s\s+rabbit\s+boot")


def _exe_name(path: str) -> str:
    return _norm(path).rsplit("\\", 1)[-1].lower()


def _command_port(command: str) -> int | None:
    match = _PORT_RE.search(command or "")
    if not match:
        return None
    return int(match.group(1))


def _lab_erl(exe: str, command: str, root: str, node: str, base: str) -> bool:
    if not _under(exe, root):
        return False
    folded = command or ""
    if node and node.casefold() in folded.casefold():
        return True
    if _BOOT_RE.search(folded.casefold()):
        return True
    if base and base.casefold() in _norm(folded).casefold():
        return True
    return False


def plan_orphan_stop(facts: dict) -> dict:
    """rabbit.pid yokken yalnız bu laboratuvarın epmd/erl'i. Yabancı epmd seçilmez."""
    root = _norm(str(facts.get("erlang_root") or ""))
    base = _norm(str(facts.get("base") or ""))
    node = str(facts.get("node") or "")
    try:
        port = int(facts.get("epmd_port") or 0)
    except (TypeError, ValueError):
        port = 0
    rows = facts.get("processes") or []
    if isinstance(rows, dict):
        rows = [rows]
    selected: list[int] = []
    foreign = 0
    for row in rows:
        try:
            pid = int(row.get("pid") or 0)
        except (TypeError, ValueError):
            continue
        exe = _norm(str(row.get("exe") or ""))
        command = str(row.get("command") or "")
        name = _exe_name(exe)
        if pid in PROTECTED_PIDS or pid <= 0 or not exe:
            continue
        if name == "epmd.exe":
            own = _under(exe, root) and port > 0 and _command_port(command) == port and "127.0.0.1" in command
            if own:
                selected.append(pid)
            else:
                foreign += 1
            continue
        if name in {"erl.exe", "werl.exe"} and _lab_erl(exe, command, root, node, base):
            selected.append(pid)
    unique: list[int] = []
    for pid in selected:
        if pid not in unique:
            unique.append(pid)
    if not root:
        return {
            "uygun": False,
            "durdur": False,
            "pids": [],
            "yabanci": foreign,
            "kod": "KOK",
            "mesaj": "OTP kökü yok. Kimse durdurulmadı.",
        }
    if not unique:
        message = "Kayıtlı broker yok. Kimse durdurulmadı."
        if foreign:
            message = "Yabancı epmd durdurulmadı. Kimse durdurulmadı."
        return {"uygun": True, "durdur": False, "pids": [], "yabanci": foreign, "kod": "YOK", "mesaj": message}
    return {
        "uygun": True,
        "durdur": True,
        "pids": unique,
        "yabanci": foreign,
        "kod": "YETIM",
        "mesaj": "Yalnız laboratuvar OTP ağacındaki epmd veya erl durdurulur.",
    }


_COOKIE_RE = re.compile(r"^[0-9a-f]{20,256}$")
_COOKIE_DENIED = frozenset({"S-1-1-0", "S-1-5-32-545", "S-1-5-11"})


def cookie_text_valid(text: str) -> bool:
    return bool(_COOKIE_RE.fullmatch(str(text or "").strip().lower()))


def _cookie_allows_read(ace: dict) -> bool:
    access = str(ace.get("access") or "").casefold()
    if ace.get("allow") is True:
        access = "allow"
    if access != "allow":
        return False
    if ace.get("read") is True:
        return True
    rights = str(ace.get("rights") or "")
    folded = rights.casefold()
    if any(token in folded for token in ("read", "fullcontrol", "modify")):
        return True
    try:
        bits = int(rights, 10) & 0xFFFFFFFF
    except ValueError:
        return False
    return bool(bits & (0x1 | 0x00020000 | 0x80000000))


def cookie_owner_only(owner_sid: str, aces: list) -> bool:
    """Yalnız sahip okur. Everyone, Users ve Authenticated Users açık ACE ise değil."""
    owner = str(owner_sid or "").strip().upper()
    if not owner:
        return False
    rows = aces or []
    if isinstance(rows, dict):
        rows = [rows]
    saw_owner = False
    for ace in rows:
        if not _cookie_allows_read(ace):
            continue
        sid = str(ace.get("sid") or "").strip().upper()
        if sid in _COOKIE_DENIED or sid != owner:
            return False
        saw_owner = True
    return saw_owner


def plan_cookie_restart(payload: dict | list) -> dict:
    """Baslat, Durdur, Baslat. Geçerli sahip-yalnız çerez yeniden yazılmaz."""
    files = payload.get("files") if isinstance(payload, dict) else payload
    if isinstance(files, dict):
        files = [files]
    rows = list(files or [])
    usable: list[tuple[int, str]] = []
    for index, item in enumerate(rows):
        text = str(item.get("text") or "").strip().lower()
        if item.get("exists") and cookie_text_valid(text) and cookie_owner_only(str(item.get("owner_sid") or ""), item.get("aces") or []):
            usable.append((index, text))
    values = {text for _, text in usable}
    if len(values) == 1:
        keep_index = usable[0][0]
        rewrite = [index for index in range(len(rows)) if index not in {item[0] for item in usable}]
        return {
            "uygun": True,
            "kod": "CEREZ",
            "eylem": "kullan",
            "yaz": bool(rewrite),
            "kaynak": keep_index,
            "yenile": rewrite,
            "mesaj": "Geçerli çerez korunur. Dosya yeniden yazılmadı." if not rewrite else "Geçerli çerez eksik dosyaya kopyalanır.",
        }
    return {
        "uygun": True,
        "kod": "CEREZ",
        "eylem": "yenile",
        "yaz": True,
        "kaynak": None,
        "yenile": list(range(len(rows))),
        "mesaj": "Çerez yok veya sahip-yalnız değil. Güvenli değiştirme gerekir.",
    }


def erl_ini_text(bindir: str, rootdir: str) -> str:
    """OTP erl.exe ini satırında tek ters eğik çizgiyi kaçış sayar. Kurulumcu \\\\ yazar."""

    def field(path: str) -> str:
        text = str(path).replace("/", "\\").rstrip("\\")
        if not text or any(ord(char) > 127 for char in text) or "\n" in text or "\r" in text:
            raise ValueError("erl.ini yolu ASCII ve tek satır olmalıdır.")
        return text.replace("\\", "\\\\")

    body = (
        "[erlang]\r\n"
        "Bindir=" + field(bindir) + "\r\n"
        "Progname=erl\r\n"
        "Rootdir=" + field(rootdir) + "\r\n"
    )
    body.encode("ascii")
    return body


def secret_candidates(root: Path | None = None) -> list[Path]:
    raw = os.environ.get("MDORM_RABBIT_SECRET")
    found: list[Path] = []
    if raw:
        found.append(Path(raw))
    base = root or _ROOT
    found.append(base / "lab" / "rabbitmq" / "secrets" / "connection.env")
    found.append(base / "var" / "lab" / "rabbitmq" / "secrets" / "connection.env")
    return found


def read_connection(root: Path | None = None) -> str | None:
    url = (os.environ.get("MDORM_RABBIT_URL") or "").strip()
    if url:
        return url
    for path in secret_candidates(root):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("MDORM_RABBIT_URL="):
                value = line.split("=", 1)[1].strip()
                return value or None
    return None


def main(argv: list[str] | None = None) -> int:
    from mdorm.machine_io import read_json_stdin, write_json

    parser = argparse.ArgumentParser(prog="mdorm.rabbit_lab")
    sub = parser.add_subparsers(dest="komut", required=True)
    ports = sub.add_parser("portlar")
    ports.add_argument("--dinlenen", default="")
    ports.add_argument("--amqp", type=int, default=0)
    ports.add_argument("--epmd", type=int, default=0)
    ports.add_argument("--dagitim", type=int, default=0)
    started = sub.add_parser("baslangic")
    started.add_argument("--pid", type=int, required=True)
    sub.add_parser("durdur")
    sub.add_parser("yetim")
    sub.add_parser("cerez")
    ini = sub.add_parser("erlini")
    ini.add_argument("--bindir", required=True)
    ini.add_argument("--rootdir", required=True)
    ini.add_argument("--cikti", required=True)
    pins = sub.add_parser("pin")
    pins.add_argument("--dizin", required=True)
    pins.add_argument("--ad", action="append", required=True)
    args = parser.parse_args(argv)
    try:
        if args.komut == "portlar":
            if args.dinlenen.strip():
                listening = [int(item) for item in args.dinlenen.split(",") if item.strip()]
            elif os.name == "nt":
                report = {"uygun": False, "kod": "PORT_YOK", "mesaj": "Dinleyen port listesi yok. Port boş varsayılmadı."}
                write_json(report)
                return 2
            else:
                listening = linux_listening_ports()
            report = choose_ports(listening, args.amqp, args.epmd, args.dagitim)
        elif args.komut == "baslangic":
            report = {"uygun": True, "kod": "BASLANGIC", "baslangic": process_start_iso(args.pid)}
        elif args.komut == "durdur":
            report = plan_rabbit_stop(read_json_stdin())
        elif args.komut == "yetim":
            report = plan_orphan_stop(read_json_stdin())
        elif args.komut == "cerez":
            report = plan_cookie_restart(read_json_stdin())
        elif args.komut == "erlini":
            text = erl_ini_text(args.bindir, args.rootdir)
            target = Path(args.cikti)
            if target.name.lower() != "erl.ini":
                raise ValueError("çıktı erl.ini olmalıdır")
            target.write_bytes(text.encode("ascii"))
            report = {"uygun": True, "kod": "ERLINI", "mesaj": "erl.ini ASCII. Tek ters eğik çizgi yok."}
        else:
            verified = verify_archives(Path(args.dizin), tuple(args.ad))
            report = {"uygun": True, "kod": "PIN", "mesaj": "Özetler eşleşti.", "adlar": sorted(verified)}
    except Exception as exc:
        write_json({"uygun": False, "kod": "PIN", "mesaj": str(exc)})
        return 2
    write_json(report)
    return 0 if report.get("uygun") else 2


if __name__ == "__main__":
    sys.exit(main())
