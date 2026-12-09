"""RabbitMQ laboratuvar pin, port ve durdurma planı."""

from pathlib import Path

import pytest

from mdorm.rabbit_lab import WINDOWS_ARCHIVES, choose_ports, erl_ini_text, load_pins, main, plan_cookie_restart, plan_orphan_stop, plan_rabbit_stop, read_pins, verify_archives

ROOT = Path(__file__).resolve().parents[1]


def test_pin_dosyasi_windows_ve_unix_arşivini_tutar():
    pins = read_pins()
    assert set(WINDOWS_ARCHIVES) <= set(pins)
    assert "rabbitmq-server-generic-unix-4.1.4.tar.xz" in pins
    assert all(len(value) == 64 for value in pins.values())
    text = (ROOT / "requirements-lab.lock").read_text(encoding="utf-8")
    pin = (ROOT / "deploy" / "pika.sha256").read_text(encoding="utf-8").split()[0]
    assert pin in text
    assert "pika==1.4.4" in (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert "--hash=" not in (ROOT / "requirements.lock").read_text(encoding="utf-8")


def test_ozet_uyusmazsa_acilmaz(tmp_path: Path):
    pins = {"ornek.zip": "ab" * 32}
    (tmp_path / "ornek.zip").write_bytes(b"degil")
    with pytest.raises(ValueError, match="uyuşmuyor"):
        verify_archives(tmp_path, ("ornek.zip",), pins)
    with pytest.raises(ValueError, match="Arşiv yok"):
        verify_archives(tmp_path, ("yok.zip",), {"yok.zip": "cd" * 32})
    with pytest.raises(ValueError):
        load_pins("not-a-hash  dosya.zip")


def test_ayrilmis_ve_dolu_port_secilmez():
    refused = choose_ports([], amqp=5672)
    assert refused["uygun"] is False and refused["amqp_kod"] == "AYIRILMIS"
    busy = choose_ports([35672], amqp=35672)
    assert busy["uygun"] is False and busy["amqp_kod"] == "DOLU"
    nexus = choose_ports([], amqp=8800)
    assert nexus["uygun"] is False
    chosen = choose_ports([35672, 80, 5672])
    assert chosen["uygun"] is True
    assert chosen["amqp"] not in {80, 443, 8000, 8741, 8800, 55432, 5672, 15672, 4369, 35672}
    assert len({chosen["amqp"], chosen["epmd"], chosen["dagitim"]}) == 3


def test_bayat_kayit_kimseyi_secmez_ve_yabanci_yol_durmaz():
    stale = plan_rabbit_stop(
        {
            "pid": 4242,
            "pid_alive": False,
            "base_eslesir": True,
            "base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "recorded_base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "exe": "",
            "recorded_exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe",
        }
    )
    assert stale["bayat"] is True and stale["arsivle"] is True and stale["durdur"] is False and stale["pids"] == []
    assert stale["app_started_yaz"] is False
    foreign = plan_rabbit_stop(
        {
            "pid": 50,
            "pid_alive": True,
            "recorded_start": "2026-11-12T00:00:00+00:00",
            "live_start": "2026-11-12T00:00:00+00:00",
            "base_eslesir": True,
            "base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "recorded_base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "exe": r"C:\Windows\System32\cmd.exe",
            "recorded_exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe",
            "command": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\server\rabbitmq-server.bat",
            "processes": [{"pid": 50, "ppid": 1, "exe": r"C:\Windows\System32\cmd.exe", "command": ""}],
        }
    )
    assert foreign["uygun"] is False and foreign["durdur"] is False and foreign["pids"] == []
    own = plan_rabbit_stop(
        {
            "pid": 50,
            "pid_alive": True,
            "recorded_start": "2026-11-12T00:00:00+00:00",
            "live_start": "2026-11-12T00:00:00+00:00",
            "base_eslesir": True,
            "base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "recorded_base": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\base",
            "exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe",
            "recorded_exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe",
            "command": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe",
            "processes": [
                {"pid": 50, "ppid": 1, "exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe", "command": ""},
                {"pid": 51, "ppid": 50, "exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\erts\bin\erl.exe", "command": ""},
                {"pid": 3884, "ppid": 50, "exe": r"C:\TEMP\MDORM-DEV\lab\rabbitmq\erlang\bin\erl.exe", "command": ""},
                {"pid": 52, "ppid": 50, "exe": r"C:\Windows\System32\cmd.exe", "command": ""},
            ],
        }
    )
    assert own["durdur"] is True
    assert own["pids"] == [50, 51]
    assert 3884 not in own["pids"]


def test_yetim_epmd_yalniz_laboratuvar_portu_ve_otp():
    root = r"C:\Operator\MDORM-STAGE\MDORM-0139-RT\MDORM-DEV\lab\rabbitmq\erlang"
    base = r"C:\Operator\MDORM-STAGE\MDORM-0139-RT\MDORM-DEV\lab\rabbitmq\base"
    own_epmd = root + r"\erts-15.2.7\bin\epmd.exe"
    plan = plan_orphan_stop(
        {
            "erlang_root": root,
            "base": base,
            "epmd_port": 41790,
            "node": "mdormlab@127.0.0.1",
            "processes": [
                {"pid": 6412, "exe": own_epmd, "command": "epmd.exe -address 127.0.0.1 -port 41790"},
                {"pid": 9, "exe": r"C:\Program Files\Erlang OTP\erts-15.2.7\bin\epmd.exe", "command": "epmd.exe -address 127.0.0.1 -port 41790"},
                {"pid": 10, "exe": own_epmd, "command": "epmd.exe -address 127.0.0.1 -port 4369"},
                {"pid": 3884, "exe": own_epmd, "command": "epmd.exe -address 127.0.0.1 -port 41790"},
                {"pid": 71, "exe": root + r"\bin\erl.exe", "command": "erl.exe -noinput -s rabbit boot"},
                {"pid": 72, "exe": root + r"\bin\erl.exe", "command": ""},
                {"pid": 73, "exe": r"C:\Program Files\Erlang OTP\bin\erl.exe", "command": "erl.exe -s rabbit boot"},
            ],
        }
    )
    assert plan["durdur"] is True
    assert plan["pids"] == [6412, 71]
    assert plan["yabanci"] >= 1
    single = plan_orphan_stop(
        {
            "erlang_root": root,
            "epmd_port": 41790,
            "node": "mdormlab@127.0.0.1",
            "base": base,
            "processes": {"pid": 6412, "exe": own_epmd, "command": "epmd.exe -address 127.0.0.1 -port 41790"},
        }
    )
    assert single["pids"] == [6412]


def _unescape_ini(value: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\":
            assert value[index + 1] == "\\"
            out.append("\\")
            index += 2
            continue
        out.append(value[index])
        index += 1
    return "".join(out)


def test_erl_ini_ters_egik_ciftlenir(tmp_path: Path):
    bindir = r"C:\Operator\MDORM-STAGE\MDORM-0140-RT\MDORM-DEV\lab\rabbitmq\erlang\erts-15.2.7\bin"
    root = r"C:\Operator\MDORM-STAGE\MDORM-0140-RT\MDORM-DEV\lab\rabbitmq\erlang"
    text = erl_ini_text(bindir, root)
    raw = text.encode("ascii")
    assert not raw.startswith(b"\xef\xbb\xbf")
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    assert list(fields) == ["Bindir", "Progname", "Rootdir"]
    assert fields["Progname"] == "erl"
    assert _unescape_ini(fields["Bindir"]) == bindir
    assert _unescape_ini(fields["Rootdir"]) == root
    same = erl_ini_text(bindir.replace("\\", "/"), root.replace("\\", "/"))
    assert same == text
    with pytest.raises(ValueError):
        erl_ini_text(bindir + "ş", root)
    target = tmp_path / "erl.ini"
    assert main(["erlini", "--bindir", bindir, "--rootdir", root, "--cikti", str(target)]) == 0
    assert target.read_bytes() == raw


def test_baslat_durdur_baslat_cerezi_korur():
    owner = "S-1-5-21-3510358337-1743709018-1044278495-1000"
    cookie = "ab" * 32
    owner_ace = [{"sid": owner, "access": "Allow", "rights": "Read"}]

    def row(exists: bool, text: str = "", aces: list | None = None):
        return {"exists": exists, "text": text, "owner_sid": owner if exists else "", "aces": aces or []}

    first = plan_cookie_restart({"files": [row(False), row(False), row(False)]})
    assert first["eylem"] == "yenile" and first["yaz"] is True
    assert "ab" not in first["mesaj"]
    kept = [row(True, cookie, owner_ace) for _ in range(3)]
    second = plan_cookie_restart({"files": kept})
    assert second["eylem"] == "kullan" and second["yaz"] is False and second["yenile"] == []
    assert "cookie" not in second
    everyone = [row(True, cookie, owner_ace + [{"sid": "S-1-1-0", "access": "Allow", "rights": "Read"}]) for _ in range(3)]
    assert plan_cookie_restart({"files": everyone})["eylem"] == "yenile"
    users = [row(True, cookie, owner_ace + [{"sid": "S-1-5-32-545", "access": "Allow", "rights": "Read"}]) for _ in range(3)]
    assert plan_cookie_restart({"files": users})["eylem"] == "yenile"
