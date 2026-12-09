"""Proje sürecini durdurma planı.

0.1.3 app.started yazmaz. Eksik damga otomatik durdurma değildir.
Windows venv başlatıcısı proje .venv python.exe, dinleyici çocuğu ise
taban yorumlayıcı olabilir. Çocuk komut belirteçleri, ebeveyn ve daha yeni
FILETIME ile seçilir. FILETIME yoksa aynı ofsetli iki ham DMTF oluşturma
damgası kullanılır. Kültür dizgisi ve farklı ofset seçmez. Belirsizlikte kimse seçilmez.
PID 3884 sabittir. 8000 dinleyicisi ve C:\\BPCLM altı her çağrıda korunur.
Durdurma yalnız kayıtlı başlatıcının kurulum ağacındadır. Gözlenen PID sabit istisna değildir.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

PROTECTED_PIDS = frozenset({3884})
BPCLM_ROOT = r"C:\BPCLM"
REFUSED_PORTS = frozenset({80, 443, 8000, 8800})
OWNERSHIP_REFUSED = frozenset({80, 443, 8000, 8741, 8800, 55432})
_SERVE = ("-m", "mdorm.cli", "serve")

_OPERATOR = (
    "Sahiplik kurulamadı. app.started yoksa durdurma yapılmaz. "
    "Kurulum manifestindeki kök ve port, app.pid sürecinin .venv yürütülebilir dosyası, "
    "ebeveyn zinciri ve o portu dinleyen süreç birlikte gerekir. Kimse durdurulmadı. "
    "Operatör süreci kendisi doğrulasın. Betik PID tahmin etmez."
)


def _stamp(value: str | None) -> str:
    if not value:
        return ""
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:23]


def _under_root(path: str | None, root: str) -> bool:
    normalized = _norm(path).casefold()
    base = _norm(root).casefold()
    if not normalized or not base:
        return False
    return normalized == base or normalized.startswith(base + "\\")


def _under_bpclm(path: str | None) -> bool:
    return _under_root(path, BPCLM_ROOT)


def dynamic_protected(pid: int, exe: str | None, listeners: list[dict] | None = None, command: str | None = None) -> bool:
    """3884, 8000 dinleyicisi ve C:\\BPCLM altındaki süreç durdurulmaz."""
    if int(pid) in PROTECTED_PIDS:
        return True
    paths = [str(exe or "")]
    tokens = _tokens(command)
    if tokens:
        paths.append(tokens[0])
    if any(_under_bpclm(path) for path in paths):
        return True
    for item in listeners or []:
        try:
            if int(item.get("pid") or 0) == int(pid) and int(item.get("port") or 0) == 8000:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _norm(path: str | None) -> str:
    if not path:
        return ""
    text = str(path).replace("/", "\\")
    raw_parts = text.split("\\")
    if any(part == ".." for part in raw_parts):
        return ""
    parts: list[str] = []
    for part in raw_parts:
        if part in {"", "."}:
            continue
        parts.append(part)
    return "\\".join(parts)


def _tokens(command: str | None) -> list[str]:
    text = str(command or "").strip()
    found: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if char == '"':
            end = text.find('"', index + 1)
            if end < 0:
                return []
            found.append(text[index + 1 : end])
            index = end + 1
            continue
        end = index
        while end < len(text) and not text[end].isspace():
            end += 1
        found.append(text[index:end])
        index = end
    return found


def _serve_command(exe: str | None, command: str | None) -> bool:
    tokens = _tokens(command)
    if len(tokens) != 4 or tuple(tokens[1:]) != _SERVE:
        return False
    return _norm(tokens[0]).lower() == _norm(exe).lower() and bool(_norm(exe))


def _dmtf_utc_stamp(value: str) -> str:
    """Ham DMTF damgasını UTC milisaniye karşılaştırmasına çevirir. Kültür dizgisi kabul edilmez."""
    if not _DMTF.fullmatch(value):
        return ""
    local = datetime(
        int(value[0:4]),
        int(value[4:6]),
        int(value[6:8]),
        int(value[8:10]),
        int(value[10:12]),
        int(value[12:14]),
        int(value[15:21]),
    )
    sign = value[21]
    minutes = int(value[22:25])
    if sign == "+":
        utc = local - timedelta(minutes=minutes)
    else:
        utc = local + timedelta(minutes=minutes)
    return _stamp(utc.replace(tzinfo=timezone.utc).isoformat())


def _moment(item: dict) -> str:
    raw_started = str(item.get("started") or "").strip()
    if raw_started:
        return _stamp(raw_started)
    return _dmtf_utc_stamp(str(item.get("created") or "").strip())


def _ordered(parent: dict, child: dict) -> bool:
    parent_file = str(parent.get("filetime") or "").strip()
    child_file = str(child.get("filetime") or "").strip()
    if parent_file.isdigit() and child_file.isdigit():
        return int(child_file) > int(parent_file)
    parent_created = str(parent.get("created") or "").strip()
    child_created = str(child.get("created") or "").strip()
    if parent_created or child_created:
        if not _DMTF.fullmatch(parent_created) or not _DMTF.fullmatch(child_created):
            return False
        if parent_created[-4:] != child_created[-4:]:
            return False
        return child_created > parent_created
    parent_stamp = _moment(parent)
    child_stamp = _moment(child)
    if len(parent_stamp) >= 23 and len(child_stamp) >= 23 and parent_stamp[4] == "-":
        return child_stamp > parent_stamp
    return False


def _python_exe(exe: str | None) -> bool:
    name = _norm(exe).lower().split("\\")[-1]
    return name == "python.exe" and "~" not in _norm(exe)


def _base_child(launcher: dict, child: dict) -> bool:
    if child.get("reparse") or not _python_exe(child.get("exe")):
        return False
    if not _serve_command(child.get("exe"), child.get("command")):
        return False
    if not _serve_command(launcher.get("exe"), launcher.get("command")):
        return False
    return _ordered(launcher, child)


def _component_python(exe: str | None, root: str) -> bool:
    normalized_exe = _norm(exe).lower()
    normalized_root = _norm(root).lower()
    if not normalized_exe or not normalized_root:
        return False
    prefix = normalized_root + "\\"
    if not normalized_exe.startswith(prefix):
        return False
    rest = normalized_exe[len(prefix) :].split("\\")
    return len(rest) >= 2 and rest[0] == ".venv"


def _owned_tree(launcher_pid: int, processes: list[dict], install_root: str) -> list[int] | None:
    by_pid = {int(item["pid"]): item for item in processes}
    launcher = by_pid.get(int(launcher_pid))
    if launcher is None:
        return []
    if launcher.get("reparse"):
        return None
    if not _component_python(launcher.get("exe"), install_root):
        return None
    ordered: list[int] = []

    def walk(pid: int) -> None:
        for item in processes:
            child = int(item["pid"])
            if int(item.get("ppid") or 0) != pid or child in PROTECTED_PIDS:
                continue
            if item.get("reparse"):
                continue
            if not (_component_python(item.get("exe"), install_root) or _base_child(launcher, item)):
                continue
            walk(child)
            ordered.append(child)

    walk(int(launcher_pid))
    ordered.append(int(launcher_pid))
    return ordered


def _concrete_address(address: str) -> bool:
    text = address.strip().strip("[]")
    return bool(text) and text not in {"0.0.0.0", "::", "*"}


def _listens(listeners: list[dict], pids: set[int], port: int, *, require_loopback: bool) -> bool:
    """Sahiplenilmiş süreç 127.0.0.1 veya somut bir LAN adresinde dinleyebilir.

    0.0.0.0 ve :: kabul edilmez. require_loopback artık joker adresi elemek
    için durur; meşru sürecin LAN adresi durdurmayı kapatmaz.
    """
    for item in listeners:
        try:
            if int(item.get("port")) != int(port) or int(item.get("pid")) not in pids:
                continue
        except (TypeError, ValueError):
            continue
        address = str(item.get("address") or "")
        if address in {"0.0.0.0", "::", "[::]", "*"}:
            continue
        if require_loopback and address not in {"127.0.0.1", "::1"} and not _concrete_address(address):
            continue
        return True
    return False


def _evidence(processes: list[dict], pids: list[int]) -> list[dict]:
    by_pid = {int(item["pid"]): item for item in processes}
    rows = []
    for pid in pids:
        item = by_pid.get(int(pid)) or {}
        rows.append(
            {
                "pid": int(pid),
                "exe": item.get("exe") or "",
                "command": item.get("command") or "",
                "filetime": str(item.get("filetime") or ""),
                "started": _stamp(item.get("started")) if item.get("started") else "",
                "ppid": int(item.get("ppid") or 0),
            }
        )
    return rows


def plan_command_scope(
    *,
    launcher_pid: int,
    processes: list[dict],
    install_root: str,
    metadata_root: str | None = None,
    expected_port: int | None = None,
    reparse: bool = False,
    listeners: list[dict] | None = None,
) -> dict:
    """Komut satırı okunacak PID kümesi. Envanterde komut yoktur.

    Başlatıcı bu runtime .venv içinde değilse, manifest uymuyorsa veya port
    yasaksa hiçbir sürecin komut satırı okunmaz.
    """
    empty = {"oku": False, "kod": "KAPALI", "mesaj": "Komut satırı okunmadı.", "pids": []}
    if reparse or _under_bpclm(install_root):
        return empty
    if not metadata_root or _norm(metadata_root) != _norm(install_root):
        return empty
    if not expected_port or int(expected_port) in REFUSED_PORTS:
        return empty
    by_pid = {int(item["pid"]): item for item in processes}
    launcher = by_pid.get(int(launcher_pid))
    if launcher is None or launcher.get("reparse") or not _component_python(launcher.get("exe"), install_root):
        return empty
    if dynamic_protected(int(launcher_pid), launcher.get("exe"), listeners, launcher.get("command")):
        return empty
    chosen = [int(launcher_pid)]

    def walk(pid: int) -> None:
        for item in processes:
            child = int(item["pid"])
            if int(item.get("ppid") or 0) != pid or child in chosen:
                continue
            if dynamic_protected(child, item.get("exe"), listeners, item.get("command")):
                continue
            if item.get("reparse"):
                continue
            if _component_python(item.get("exe"), install_root):
                chosen.append(child)
                walk(child)
                continue
            if _python_exe(item.get("exe")) and _ordered(launcher, item):
                chosen.append(child)

    walk(int(launcher_pid))
    return {
        "oku": True,
        "kod": "ADAY",
        "mesaj": "Komut satırı yalnız kanıtlanan runtime adaylarında okunur.",
        "pids": chosen,
    }


def global_process_query() -> str:
    return "SELECT ProcessId, ParentProcessId, Name, ExecutablePath, CreationDate FROM Win32_Process"


_DMTF = re.compile(r"^\d{14}\.\d{6}[+-]\d{3}$")


def _wql_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _identity_numbers(pid, ppid) -> tuple[int, int] | None:
    if isinstance(pid, bool) or isinstance(ppid, bool):
        return None
    try:
        pid_text = str(pid).strip()
        ppid_text = str(ppid).strip()
        pid_i = int(pid_text)
        ppid_i = int(ppid_text)
    except (TypeError, ValueError):
        return None
    if str(pid_i) != pid_text or str(ppid_i) != ppid_text:
        return None
    if pid_i <= 0 or ppid_i < 0:
        return None
    return pid_i, ppid_i


def command_process_query(pid, ppid, exe, created) -> str | None:
    """Komut satırı sorgusu. Kimlik eksik veya bozuksa sorgu yoktur.

    WHERE ProcessId ile birlikte ebeveyn, yürütülebilir yol ve sağlayıcının
    DMTF CreationDate değerini ister. PID yenilense de diğer kimlik tutmazsa
    sağlayıcı satır döndürmez. Yalnız PID'ye düşen yedek sorgu üretilmez.
    """
    numbers = _identity_numbers(pid, ppid)
    if numbers is None:
        return None
    pid_i, ppid_i = numbers
    path = str(exe or "")
    if (
        not re.fullmatch(r"[A-Za-z]:\\[^\r\n\x00']*", path)
        or ".." in path.split("\\")
        or "~" in path
        or path.endswith("\\")
    ):
        return None
    stamp = str(created or "").strip()
    if not _DMTF.fullmatch(stamp):
        return None
    literal = _wql_literal(path)
    return (
        "SELECT ProcessId, CommandLine FROM Win32_Process WHERE "
        f"ProcessId = {pid_i} AND ParentProcessId = {ppid_i} AND "
        f"ExecutablePath = '{literal}' AND CreationDate = '{stamp}'"
    )


def confirm_stop_target(expected: dict, observed: dict) -> dict:
    """Stop öncesi ikinci okuma. FILETIME değiştiyse kimse durdurulmaz."""
    if int(expected.get("pid") or 0) != int(observed.get("pid") or 0):
        return {"uygun": False, "kod": "TOCTOU", "mesaj": "PID kanıtı değişti. Kimse durdurulmadı."}
    if dynamic_protected(int(expected.get("pid") or 0), expected.get("exe"), None, expected.get("command")):
        return {"uygun": False, "kod": "KORUNAN_PID", "mesaj": "Korunan süreç durdurulmaz."}
    if str(expected.get("filetime") or "") != str(observed.get("filetime") or "") or not str(expected.get("filetime") or "").isdigit():
        return {"uygun": False, "kod": "TOCTOU", "mesaj": "FILETIME yeniden okuması uymuyor. Kimse durdurulmadı."}
    if _norm(expected.get("exe")).lower() != _norm(observed.get("exe")).lower():
        return {"uygun": False, "kod": "TOCTOU", "mesaj": "Yürütülebilir yol değişti. Kimse durdurulmadı."}
    return {"uygun": True, "kod": "AYNI", "mesaj": "İkinci okuma aynı süreci gösteriyor."}


def _port_number(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if str(number) != str(value).strip():
        return None
    if number < 1 or number > 65535:
        return None
    return number


def _parse_launch(text: str, runtime_root: str, *, allow_live: bool = False) -> dict:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {"uygun": False, "kod": "PORT", "mesaj": "Başlangıç kaydı JSON değil. Kimse durdurulmadı."}
    if not isinstance(payload, dict) or set(payload) != {"kok", "port"}:
        return {"uygun": False, "kod": "PORT", "mesaj": "Başlangıç kaydı kök ve port dışında alan taşıyor. Kimse durdurulmadı."}
    port = payload.get("port")
    if isinstance(port, bool) or not isinstance(port, int):
        return {"uygun": False, "kod": "PORT", "mesaj": "Başlangıç kaydındaki port sayı değil. Kimse durdurulmadı."}
    refused = OWNERSHIP_REFUSED
    if allow_live:
        refused = OWNERSHIP_REFUSED - {8741}
    if port in refused or port < 1 or port > 65535:
        return {"uygun": False, "kod": "PORT", "mesaj": "Başlangıç kaydındaki port durdurma hedefi değil. Kimse durdurulmadı."}
    if _norm(str(payload.get("kok") or "")) != _norm(runtime_root):
        return {"uygun": False, "kod": "PORT", "mesaj": "Başlangıç kaydının kökü runtime ile aynı değil. Kimse durdurulmadı."}
    return {"uygun": True, "kod": "PORT", "port": port}


def plan_start_port(
    *,
    manifest_port: int,
    requested_port: int,
    manifest_root: str,
    runtime_root: str,
    yerinde_manifest: dict | None = None,
    onceki_canli: bool = False,
) -> dict:
    """İstenen port süreçten önce kayda bağlanır. Kayıt yazılamıyorsa süreç açılmaz."""
    if _norm(manifest_root) != _norm(runtime_root) or not _norm(runtime_root):
        return {"uygun": False, "kod": "KOK", "mesaj": "Manifest kökü ile runtime aynı değil. Süreç açılmadı.", "metin": ""}
    requested = _port_number(requested_port)
    recorded = _port_number(manifest_port)
    from mdorm.yerinde import uygulama_portu, yerinde_manifest_allows

    live = yerinde_manifest_allows(yerinde_manifest, runtime_root) and requested == 8741 and recorded == 8741
    onceki = bool(onceki_canli) and requested == 8741 and recorded == 8741
    isolated = (
        isinstance(yerinde_manifest, dict)
        and yerinde_manifest.get("yerinde_yukseltme") is True
        and not live
        and not onceki
        and uygulama_portu(yerinde_manifest, canli=False).get("uygun") is True
    )
    if isinstance(yerinde_manifest, dict) and yerinde_manifest.get("yerinde_yukseltme") is True and requested != recorded:
        return {"uygun": False, "kod": "PORT", "mesaj": "İzole istek kayıtlı portla aynı değil. Süreç açılmadı.", "metin": ""}
    refused = OWNERSHIP_REFUSED - {8741} if live or onceki else OWNERSHIP_REFUSED
    if requested is None or requested in refused or recorded is None:
        return {"uygun": False, "kod": "PORT", "mesaj": "İstenen port başlangıç hedefi değil. Süreç açılmadı.", "metin": ""}
    metin = json.dumps({"kok": runtime_root, "port": requested}, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return {"uygun": True, "kod": "PORT", "mesaj": "Başlangıç portu kayda bağlandı.", "port": requested, "metin": metin, "manifest_port": recorded}


def _refuse(kod: str, mesaj: str) -> dict:
    return {"uygun": False, "kod": kod, "mesaj": mesaj, "durdurulacak": [], "operator": True}


def plan_process_stop(
    *,
    launcher_pid: int,
    recorded_start: str | None,
    processes: list[dict],
    install_root: str,
    listeners: list[dict] | None = None,
    expected_port: int | None = None,
    metadata_root: str | None = None,
    metadata_port: int | None = None,
    reparse: bool = False,
    legacy_transition: bool = False,
    launch_text: str | None = None,
    port_witness: int | None = None,
    yerinde_manifest: dict | None = None,
    manifest_pid: int | None = None,
) -> dict:
    if reparse:
        return _refuse("REPARSE", "Kurulum kökü yeniden ayrıştırma noktası. Kimse durdurulmadı.")
    if _under_bpclm(install_root):
        return _refuse("BPCLM", "C:\\BPCLM altı durdurulmaz.")
    if manifest_pid is not None and int(manifest_pid) != int(launcher_pid):
        return _refuse("KAYIT", "Manifestodaki PID kayıtlı başlatıcı değil. Kimse durdurulmadı.")
    if int(launcher_pid) in PROTECTED_PIDS:
        return _refuse("KORUNAN_PID", "Korunan süreç durdurulmaz.")
    by_pid = {int(item["pid"]): item for item in processes}
    launcher = by_pid.get(int(launcher_pid))
    if launcher is None:
        return {"uygun": True, "kod": "YOK", "mesaj": "Başlatıcı süreç yok.", "durdurulacak": [], "operator": False}
    if not metadata_root or _norm(metadata_root) != _norm(install_root):
        return _refuse("SAHIPLIK", _OPERATOR + " Manifest kökü ile kurulum kökü aynı yazılmalıdır. Harf farkı da reddedilir.")
    launch_raw = str(launch_text or "").strip()
    if launch_raw:
        from mdorm.yerinde import yerinde_manifest_allows

        parsed = _parse_launch(
            launch_raw,
            install_root,
            allow_live=yerinde_manifest_allows(yerinde_manifest, install_root),
        )
        if not parsed["uygun"]:
            return _refuse(parsed["kod"], parsed["mesaj"])
        if port_witness is not None:
            return _refuse("PORT", "Kayıtlı başlangıç portu varken tanık kabul edilmez. Manifest elle değiştirilmez. Kimse durdurulmadı.")
        expected_port = int(parsed["port"])
    elif port_witness is not None:
        witness = _port_number(port_witness)
        if witness is None or witness in OWNERSHIP_REFUSED:
            return _refuse("PORT", "Tanık portu durdurma hedefi değil. PID veya port serbest bırakılmaz. Kimse durdurulmadı.")
        expected_port = witness
    else:
        if not expected_port or int(expected_port) in REFUSED_PORTS:
            return _refuse("SAHIPLIK", _OPERATOR + " Port 8000 ve diğer uygulama portları durdurma hedefi değildir.")
        if metadata_port is not None and int(metadata_port) != int(expected_port):
            return _refuse("SAHIPLIK", _OPERATOR + " Manifest portu ile doğrulanan port aynı değil.")
    owned = _owned_tree(int(launcher_pid), processes, install_root)
    if not owned:
        return _refuse("DIS_SUREC", "Başlatıcı proje .venv bileşeninde değil. Durdurulmadı.")
    owned = [
        pid
        for pid in owned
        if not dynamic_protected(pid, (by_pid.get(pid) or {}).get("exe"), listeners, (by_pid.get(pid) or {}).get("command"))
    ]
    if int(launcher_pid) not in owned:
        return _refuse("KORUNAN_PID", "Korunan süreç durdurulmaz.")
    base_child = any(not _component_python(by_pid[pid].get("exe"), install_root) for pid in owned if pid != int(launcher_pid) and pid in by_pid)
    if not _listens(listeners or [], set(owned), int(expected_port), require_loopback=base_child):
        return _refuse("SAHIPLIK", _OPERATOR)
    if recorded_start is not None and not isinstance(recorded_start, str):
        return _refuse(
            "DAMGA_TURU",
            "app.started skaler metin olarak gelmedi. Damga nesnesi veya tarih dönüşümü kabul edilmez. Kimse durdurulmadı.",
        )
    if not recorded_start and not legacy_transition:
        return _refuse(
            "SAHIPLIK",
            _OPERATOR
            + " app.started yok. Otomatik durdurma yapılmaz. Operatör, yürütülebilir dosyanın kurulum .venv altında olduğunu, "
            + "üst sürecin kayıtlı PID ile aynı olduğunu ve dinlenen portun manifest ile aynı olduğunu kendisi doğrular. Betik PID öldürmez.",
        )
    launcher_moment = _moment(launcher)
    if recorded_start and (not launcher_moment or _stamp(recorded_start) != launcher_moment):
        return _refuse("PID_YENIDEN", "PID yeniden kullanılmış veya başlangıç zamanı milisaniye olarak uyuşmuyor. Durdurulmadı.")
    if legacy_transition and not recorded_start:
        if not base_child or not _serve_command(launcher.get("exe"), launcher.get("command")):
            return _refuse(
                "SAHIPLIK",
                _OPERATOR + " Legacy geçiş yalnız kanıtlı venv başlatıcı ve taban yorumlayıcı çocuğu ile açılır. app.started üretilmedi.",
            )
        evidence = _evidence(processes, owned)
        if any(not row["filetime"] for row in evidence):
            return _refuse("SAHIPLIK", _OPERATOR + " FILETIME okunamadı. Kimse durdurulmadı.")
        return {
            "uygun": True,
            "kod": "LEGACY_API",
            "mesaj": "Yalnız kanıtlanan API başlatıcı ve dinleyici. PostgreSQL ve ata süreçler seçilmedi. app.started üretilmedi.",
            "durdurulacak": owned,
            "kanit": evidence,
            "postgres": False,
            "operator": True,
        }
    evidence = _evidence(processes, owned)
    return {
        "uygun": True,
        "kod": "TAMAM",
        "mesaj": "Yalnız doğrulanan proje süreçleri.",
        "durdurulacak": owned,
        "kanit": evidence,
        "postgres": False,
        "operator": False,
    }


def _instant(value: str) -> datetime | None:
    text = str(value or "").strip().replace("Z", "+00:00")
    if not text:
        return None
    if re.fullmatch(r"\d{11,}", text):
        return datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=int(text) / 10)
    text = re.sub(r"(\.\d{6})\d+", r"\1", text)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def plan_stale_record(*, pid_alive: bool, recorded_start: str = "", live_start: str = "") -> dict:
    """Ölü veya yeniden kullanılan PID bayattır. Başka süreç seçilmez. Damga üretilmez."""
    empty = {"bayat": False, "arsivle": False, "durdurulacak": [], "app_started_yaz": False, "baska_surec": False}
    if not pid_alive:
        return {**empty, "bayat": True, "arsivle": True, "neden": "PID_YOK"}
    recorded = _instant(recorded_start)
    live = _instant(live_start)
    if recorded and live:
        if abs((recorded - live).total_seconds()) <= 2:
            return {**empty, "neden": "ESLESTI"}
        return {**empty, "bayat": True, "arsivle": True, "neden": "FILETIME"}
    if str(recorded_start or "").strip() and not live:
        return {**empty, "bayat": True, "arsivle": True, "neden": "FILETIME"}
    return {**empty, "neden": "KAYIT_SURER"}


def main() -> int:
    import sys
    from pathlib import Path

    from mdorm.machine_io import read_json_stdin, write_json

    try:
        facts = read_json_stdin()
        if facts.get("asama") == "baslangic":
            report = plan_start_port(
                manifest_port=facts.get("manifest_port"),
                requested_port=facts.get("istenen_port"),
                manifest_root=str(facts.get("manifest_kok") or ""),
                runtime_root=str(facts.get("runtime_kok") or ""),
                yerinde_manifest=facts.get("manifest") if isinstance(facts.get("manifest"), dict) else None,
                onceki_canli=bool(facts.get("onceki_canli")),
            )
            report["modul"] = str(Path(__file__).resolve())
            write_json(report)
            return 0 if report["uygun"] else 2
        if facts.get("asama") == "sorgu":
            query = command_process_query(facts.get("pid"), facts.get("ppid"), facts.get("exe"), facts.get("created"))
            sys.stdout.write(query or "")
            return 0 if query else 2
        port = facts.get("expected_port")
        if facts.get("asama") == "kapsam":
            report = plan_command_scope(
                launcher_pid=int(facts["launcher_pid"]),
                processes=facts.get("processes") or [],
                install_root=str(facts.get("install_root") or ""),
                metadata_root=facts.get("metadata_root") or None,
                expected_port=int(port) if port else None,
                reparse=bool(facts.get("reparse")),
                listeners=facts.get("listeners") or None,
            )
            report["modul"] = str(Path(__file__).resolve())
            write_json(report)
            return 0
        report = plan_process_stop(
            launcher_pid=int(facts["launcher_pid"]),
            recorded_start=facts.get("recorded_start") or None,
            processes=facts.get("processes") or [],
            install_root=str(facts.get("install_root") or ""),
            listeners=facts.get("listeners") or [],
            expected_port=int(port) if port else None,
            metadata_root=facts.get("metadata_root") or None,
            metadata_port=int(facts["metadata_port"]) if facts.get("metadata_port") else None,
            reparse=bool(facts.get("reparse")),
            legacy_transition=bool(facts.get("legacy_transition")),
            launch_text=facts.get("launch_metin") or None,
            port_witness=facts.get("port_tanigi"),
            yerinde_manifest=facts.get("manifest") if isinstance(facts.get("manifest"), dict) else None,
            manifest_pid=int(facts["manifest_pid"]) if facts.get("manifest_pid") else None,
        )
    except Exception as exc:
        write_json({"uygun": False, "kod": "PLAN", "mesaj": str(exc), "durdurulacak": [], "operator": True, "modul": str(Path(__file__).resolve())})
        return 2
    report["modul"] = str(Path(__file__).resolve())
    write_json(report)
    return 0 if report["uygun"] else 2


if __name__ == "__main__":
    import sys

    sys.exit(main())
