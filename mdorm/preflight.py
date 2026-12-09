"""Salt okunur ön kontrol. Süreç argümanı, ortam değişkeni ve sır toplanmaz."""

from __future__ import annotations

import os
import platform
import socket
from pathlib import Path


def listening_ports() -> set[int]:
    if os.name == "nt":
        return _windows_listening_ports()
    ports: set[int] = set()
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        path = Path(name)
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4 or parts[3] != "0A":
                continue
            port = int(parts[1].rsplit(":", 1)[1], 16)
            ports.add(port)
    return ports


def _tcp_structures():
    import ctypes

    uint32 = ctypes.c_uint32

    class Tcp4(ctypes.Structure):
        """MIB_TCPROW_OWNER_PID. Altı adet 32 bit alan, 24 bayt."""

        _fields_ = [
            ("dwState", uint32),
            ("dwLocalAddr", uint32),
            ("dwLocalPort", uint32),
            ("dwRemoteAddr", uint32),
            ("dwRemotePort", uint32),
            ("dwOwningPid", uint32),
        ]

    class Tcp6(ctypes.Structure):
        """MIB_TCP6ROW_OWNER_PID. Durum sonda, PID son alan. 56 bayt."""

        _fields_ = [
            ("ucLocalAddr", ctypes.c_ubyte * 16),
            ("dwLocalScopeId", uint32),
            ("dwLocalPort", uint32),
            ("ucRemoteAddr", ctypes.c_ubyte * 16),
            ("dwRemoteScopeId", uint32),
            ("dwRemotePort", uint32),
            ("dwState", uint32),
            ("dwOwningPid", uint32),
        ]

    return Tcp4, Tcp6


def windows_tcp_row_sizes() -> dict:
    tcp4, tcp6 = _tcp_structures()
    import ctypes

    return {"ipv4": ctypes.sizeof(tcp4), "ipv6": ctypes.sizeof(tcp6)}


def _windows_listening_ports() -> set[int]:
    """Dinleyen TCP portları. Gözlenemezse boş küme yerine hata. Fail-open değildir.

    IPv6, BASIC_LISTENER ile ERROR_INVALID_PARAMETER (87) verir.
    İki aile de TCP_TABLE_OWNER_PID_LISTENER ve kendi satır yapısını kullanır.
    """
    import ctypes
    from ctypes import wintypes

    tcp4, tcp6 = _tcp_structures()
    iphlpapi = ctypes.WinDLL("iphlpapi")
    iphlpapi.GetExtendedTcpTable.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_ulong,
    ]
    iphlpapi.GetExtendedTcpTable.restype = ctypes.c_ulong
    error_insufficient = 122
    listen_state = 2
    owner_pid_listener = 3

    def collect(family: int, row_type: type, state_name: str) -> set[int]:
        size = wintypes.DWORD(0)
        buffer = None
        result = error_insufficient
        for _ in range(6):
            pointer = None if buffer is None else ctypes.cast(buffer, ctypes.c_void_p)
            result = int(iphlpapi.GetExtendedTcpTable(pointer, ctypes.byref(size), False, family, owner_pid_listener, 0))
            if result == 0:
                break
            if result != error_insufficient:
                raise OSError(f"GetExtendedTcpTable {result}")
            if size.value < ctypes.sizeof(wintypes.DWORD):
                return set()
            buffer = ctypes.create_string_buffer(size.value)
        else:
            raise OSError(f"GetExtendedTcpTable {result}")
        if buffer is None or size.value < ctypes.sizeof(wintypes.DWORD):
            return set()
        count = ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD)).contents.value
        row_size = ctypes.sizeof(row_type)
        base = ctypes.addressof(buffer) + ctypes.sizeof(wintypes.DWORD)
        if count < 0 or base + count * row_size > ctypes.addressof(buffer) + size.value:
            raise OSError("GetExtendedTcpTable satır sayısı sığmıyor")
        found: set[int] = set()
        for index in range(count):
            row = row_type.from_address(base + index * row_size)
            if int(getattr(row, state_name)) != listen_state:
                continue
            found.add(socket.ntohs(int(row.dwLocalPort) & 0xFFFF))
        return found

    return collect(2, tcp4, "dwState") | collect(23, tcp6, "dwState")


def os_summary() -> dict:
    mem_total = None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                mem_total = line.split()[1] + " kB"
                break
    return {
        "sistem": platform.system(),
        "surum": platform.release(),
        "makine": platform.machine(),
        "hostname": socket.gethostname(),
        "cpu": os.cpu_count(),
        "bellek": mem_total,
    }


def path_collisions(paths: list[str]) -> list[dict]:
    found = []
    for raw in paths:
        path = Path(raw)
        if path.exists():
            found.append({"yol": str(path), "dosya": path.is_file(), "bos": path.is_dir() and not any(path.iterdir())})
    return found


# Hedefte ölçülen veya paylaşılan portlar. Kurulum bunları seçemez.
RESERVED_PORTS = {
    8000: "8000 hedef kayıtta mevcut bir dinleyiciye aittir. Süreç durdurulmaz, port alınmaz.",
    8800: "8800 Nexus portudur.",
}


def preflight(port: int, paths: list[str] | None = None) -> dict:
    if port in RESERVED_PORTS:
        return {
            "uygun": False,
            "neden": RESERVED_PORTS[port],
            "dinlenen_portlar": sorted(listening_ports()),
        }
    busy = port in listening_ports()
    collisions = path_collisions(paths or [])
    return {
        "uygun": not busy and not any(not item["bos"] for item in collisions),
        "port": port,
        "port_dolu": busy,
        "cakismalar": collisions,
        "ortam": os_summary(),
        "dinlenen_port_sayisi": len(listening_ports()),
    }
