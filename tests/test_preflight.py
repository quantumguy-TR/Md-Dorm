import socket

from mdorm.preflight import listening_ports, preflight, windows_tcp_row_sizes
from mdorm.preflight import _tcp_structures


def test_port_cakismasi_varsayilmaz():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.listen(1)
    try:
        assert port in listening_ports()
        assert preflight(port)["uygun"] is False
    finally:
        sock.close()
    assert preflight(8800)["uygun"] is False
    assert "8800" in preflight(8800)["neden"]
    assert preflight(8000)["uygun"] is False
    assert "8000" in preflight(8000)["neden"]


def test_tcp_sahip_satiri_boyutu():
    sizes = windows_tcp_row_sizes()
    assert sizes["ipv4"] == 24
    assert sizes["ipv6"] == 56
    tcp4, tcp6 = _tcp_structures()
    row4 = tcp4()
    row4.dwState = 2
    row4.dwLocalPort = socket.htons(18748)
    assert socket.ntohs(row4.dwLocalPort & 0xFFFF) == 18748
    row6 = tcp6()
    row6.dwState = 2
    row6.dwOwningPid = 8820
    row6.dwLocalPort = socket.htons(55448)
    assert socket.ntohs(row6.dwLocalPort & 0xFFFF) == 55448
    assert row6.dwOwningPid == 8820
