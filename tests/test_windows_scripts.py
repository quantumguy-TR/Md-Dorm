"""Windows betikleri yasak yan etki içermez ve resmi PostgreSQL özetine bağlanır."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "windows"
FORBIDDEN = (
    "New-Service",
    "Register-ScheduledTask",
    "SetEnvironmentVariable",
    "netsh",
    "advfirewall",
    "sqlite",
    "0.0.0.0",
    "Stop-Process -Name python",
    "taskkill",
)


def test_betikler_izolasyon_metnini_korur():
    texts = {path.name: path.read_text(encoding="utf-8") for path in ROOT.glob("*.ps1")}
    joined = "\n".join(texts.values())
    for token in FORBIDDEN:
        assert token not in joined
    assert "WorkspaceRoot" in texts["Kur-MDORM.ps1"]
    assert "MDORM-STAGE" in texts["Kur-MDORM.ps1"]
    assert "C:\\TEMP" not in joined
    assert "Join-Path $env:USERPROFILE \"MDORM-STAGE\"" in texts["Kur-MDORM.ps1"]
    assert "deploy\\pypdf.sha256" in texts["Kur-MDORM.ps1"]
    assert "deploy\\pika.sha256" in texts["Kur-MDORM.ps1"]
    assert "Get-FileHash" in texts["Kur-MDORM.ps1"]
    assert "--require-hashes" not in texts["Kur-MDORM.ps1"]
    rabbit = texts["RabbitLab-MDORM.ps1"]
    assert "ValidateSet(\"Kur\", \"Baslat\", \"Durdur\", \"Durum\")" in rabbit
    assert "EnvironmentVariables" in rabbit
    assert "$env:ERLANG_HOME" not in rabbit
    assert "msiexec" not in rabbit.lower()
    assert "listeners.tcp.default = 127.0.0.1" in rabbit
    assert "distribution.listener.port_range.min" in rabbit
    assert "distribution.listener.interface = 127.0.0.1" in rabbit
    assert '"delete_user"' in rabbit and '"guest"' in rabbit
    assert "--timeout" in rabbit
    assert "HOMEDRIVE" in rabbit
    assert "connection.env yazılmadı" in rabbit or "connection.env yazilmadi" in rabbit
    assert "BaslatSaniye" in rabbit
    assert "broker-start.bat" in rabbit
    assert "erl.ini" in rabbit
    assert '"mdorm.rabbit_lab","erlini"' in rabbit
    assert "Bindir=$ertsBin" not in rabbit
    assert "erlexec.dll" in rabbit
    assert "epmd.port" in rabbit
    assert '"mdorm.rabbit_lab","yetim"' in rabbit
    assert '"mdorm.rabbit_lab","cerez"' in rabbit
    assert "${user}:(M)" in rabbit
    assert "${user}:(R)" in rabbit
    assert "*S-1-1-0:(" not in rabbit
    assert "*S-1-5-32-545:(" not in rabbit
    assert "'/d /c \"'" not in rabbit
    assert "scram-sha-256" in texts["Kur-TasinabilirPostgreSQL.ps1"]
    assert "127.0.0.1" in texts["Kur-TasinabilirPostgreSQL.ps1"]
    assert "3884" in texts["Mdrm-Ortak.ps1"]
    assert "AllowDownload" in texts["Kur-TasinabilirPostgreSQL.ps1"]
    assert '"mdorm.pg_artifact"' in texts["Kur-TasinabilirPostgreSQL.ps1"]
    assert "sys.path.insert" not in texts["Kur-TasinabilirPostgreSQL.ps1"]
    assert "0.1.1-" not in texts["Guncelle-Betik.ps1"] or "0.1.1-20261108004200" in texts["Guncelle-Betik.ps1"]
