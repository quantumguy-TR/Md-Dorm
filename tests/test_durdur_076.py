"""Birleşik kökte durdurma, LAN dinleme ve sağlık beklemesi."""

from pathlib import Path

from mdorm.process_tree import plan_process_stop

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
RUNTIME = r"C:\Operator\MDORM-STAGE\MDORM-0176-WS\MDORM-DEV"
VENV = RUNTIME + r"\.venv\Scripts\python.exe"
BASE = r"C:\Program Files\Python312\python.exe"
STAMP = "2026-11-08T08:51:09.480+00:00"


def _agac(address: str, port: int = 18872):
    processes = [
        {
            "pid": 5552,
            "ppid": 4,
            "exe": VENV,
            "command": f'"{VENV}" -m mdorm.cli serve',
            "started": STAMP,
            "filetime": "134386014694807205",
        },
        {
            "pid": 8732,
            "ppid": 5552,
            "exe": BASE,
            "command": f'"{BASE}" -m mdorm.cli serve',
            "started": "2026-11-08T08:51:09.674+00:00",
            "filetime": "134386014696744100",
        },
    ]
    listeners = [{"pid": 8732, "port": port, "address": address}]
    return processes, listeners


def _plan(address: str, *, stamp: str = STAMP, port: int = 18872):
    processes, listeners = _agac(address, port)
    return plan_process_stop(
        launcher_pid=5552,
        recorded_start=stamp,
        processes=processes,
        install_root=RUNTIME,
        listeners=listeners,
        expected_port=port,
        metadata_root=RUNTIME,
        metadata_port=port,
        launch_text='{"kok":"' + RUNTIME.replace("\\", "\\\\") + '","port":' + str(port) + "}",
    )


def test_lan_ve_dongu_kendi_surecini_durdurur():
    lan = _plan("192.0.2.1")
    dongu = _plan("127.0.0.1")
    assert lan["uygun"] is True and lan["durdurulacak"] == [8732, 5552]
    assert dongu["uygun"] is True and dongu["durdurulacak"] == [8732, 5552]
    assert lan["kanit"][0]["pid"] == 8732


def test_joker_adres_ve_yanlis_damga_kapali():
    joker = _plan("0.0.0.0")
    assert joker["uygun"] is False and joker["durdurulacak"] == []
    bozuk = _plan("192.0.2.1", stamp="2026-11-08T09:00:00.000+00:00")
    assert bozuk["uygun"] is False
    assert bozuk["kod"] == "PID_YENIDEN"


def test_geri_al_yerinde_paket_ve_kurtar():
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8-sig")
    assert "-YerindePaket" in geri
    assert "-Kurtar" in geri
    gerial = (ROOT / "mdorm" / "gerial.py").read_text(encoding="utf-8")
    assert "Canlı ad yerinde. Ad değiştirilmedi." in gerial
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "SaglikZamanAsimiSaniye = 120" in yukselt
    assert "API süreci yok. Sağlık beklenmedi." in yukselt


def test_birlesik_akis_api_ve_postgres():
    """Baslat PID'yi run altına yazar. Durdur aynı dosyayı okur. API-only ve IncludePostgres ayrı cümledir."""
    baslat = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    durdur = (WIN / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert 'Join-Path $run "app.pid"' in baslat
    assert 'Join-Path $run "app.pid"' in durdur
    assert "API planı bitti. PostgreSQL durdurulmadı." in durdur
    assert "API planı ve açık PostgreSQL durdurma anahtarı uygulandı." in durdur
    assert "$ayniKok" in durdur


def test_prova_pytest_mdorm_test_ve_ozet():
    prova = (WIN / "Prova-Pytest.ps1").read_text(encoding="utf-8-sig")
    assert "CREATE DATABASE mdorm_test" in prova
    assert "01_extensions.sql" in prova
    assert "Pytest cikis:" in prova
    assert "Write-Output $mdrmNative.Text" in prova
    assert "ChildEnvironment $sifre" in prova
    assert "55432 canlı PostgreSQL portudur. Prova bağlanmadı." in prova
    assert "(^|[^0-9])55432([^0-9]|$)" in prova
    assert prova.index("55432 canlı PostgreSQL portudur") < prova.index("Invoke-MdrmNative -FilePath $psql")
    note = (ROOT / "docs" / "YUKSELTME-0.1.77.md").read_text(encoding="utf-8")
    assert "192.0.2.1:8741" in note
    assert "TcpClient($dinleme, $pinPort)" in note
    assert "AuthenticateAsClient($dinleme)" in note
    assert 'TcpClient("127.0.0.1", 8741)' not in note
