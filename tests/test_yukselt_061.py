"""0.1.61 canlı geçiş fazı, anahtar ACL'i ve durdurma koruması."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from mdorm.backupcrypto import decrypt_file, encrypt_file
from mdorm.backupkey import anahtar_acl_uygun, plan_anahtar_acl_onar
from mdorm.clm_acl import SID_ADMINISTRATORS, SID_SYSTEM, private_acl_uygun
from mdorm.gerial import uygula
from mdorm.process_tree import plan_process_stop
from mdorm.yerinde import karar_yukselt_hata, plan_onceki_canli

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
RUNTIME = r"C:\Operator\MDORM-DEV"


def test_yukseltme_fazlari_geri_almayi_goc_sonrasina_birakir():
    assert karar_yukselt_hata("hazir", True)["kod"] == "DOKUNMA"
    assert karar_yukselt_hata("hazir", True)["geri_al"] is False
    assert karar_yukselt_hata("hazir", True)["baslat"] is False
    durdu = karar_yukselt_hata("hazir", False)
    assert durdu["kod"] == "YENIDEN" and durdu["geri_al"] is False and durdu["baslat"] is True
    assert durdu["surum"] == "0.1.3.dev0"
    port = karar_yukselt_hata("port", True)
    assert port["geri_al"] is False and port["baslat"] is False and "8741" in port["mesaj"]
    assert karar_yukselt_hata("port_acik", False)["uygun"] is False
    onkontrol = karar_yukselt_hata("onkontrol", False)
    assert onkontrol["geri_al"] is False and onkontrol["baslat"] is True and onkontrol["kod"] == "ONKONTROL"
    assert "Göç yok" in onkontrol["mesaj"]
    for faz in ("kaplama", "goc", "baslat", "saglik"):
        esit = karar_yukselt_hata(faz, False, "ESIT")
        kaldi = karar_yukselt_hata(faz, False, "KALDI")
        assert esit["geri_al"] is True and esit["baslat"] is True and esit["surum"] == "0.1.3.dev0"
        assert kaldi["geri_al"] is True and kaldi["baslat"] is False and kaldi["kurtar"] is True
        assert "Kurtar" in kaldi["mesaj"]
        assert karar_yukselt_hata(faz, False, "HATA")["baslat"] is False
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    for faz in ("hazir", "port", "onkontrol", "kaplama", "goc", "baslat", "saglik"):
        assert f'$faz = "{faz}"' in yukselt
    assert yukselt.index('$faz = "onkontrol"') < yukselt.index('$faz = "goc"')
    assert '$faz = "port_acik"' not in yukselt
    gate = yukselt.index("if ($onKarar.geri_al)")
    assert gate < yukselt.index("GeriAl-Yerinde.ps1")
    assert "-OncekiCanli" in yukselt
    assert "0.1.3.dev0" in yukselt
    assert "-Kurtar" in yukselt
    manifest = {"urun": "mdorm", "surum": "0.1.3.dev0", "kok": RUNTIME, "port": 8741}
    assert plan_onceki_canli({"manifest": manifest, "runtime_root": RUNTIME})["uygun"] is True
    yeni = dict(manifest)
    yeni["surum"] = "0.1.62.dev0"
    assert plan_onceki_canli({"manifest": yeni, "runtime_root": RUNTIME})["uygun"] is True
    yeni["surum"] = "0.1.2.dev0"
    assert plan_onceki_canli({"manifest": yeni, "runtime_root": RUNTIME})["uygun"] is False


def _yazilan_acl(owner: str) -> list[dict]:
    return [
        {"sid": owner, "allow": True, "rights": "Read", "inherited": False},
        {"sid": SID_SYSTEM, "allow": True, "rights": "Read", "inherited": False},
        {"sid": SID_ADMINISTRATORS, "allow": True, "rights": "Read", "inherited": False},
    ]


def test_anahtar_acl_ve_stdin(tmp_path: Path):
    owner = "S-1-5-21-1"
    yazilan = _yazilan_acl(owner)
    assert anahtar_acl_uygun(owner, yazilan, owner)["uygun"] is True
    assert private_acl_uygun(owner, yazilan, owner)["uygun"] is True
    assert anahtar_acl_uygun(owner, yazilan, "S-1-5-21-2")["kod"] == "SAHIP"
    users = list(yazilan) + [{"sid": "S-1-5-32-545", "allow": True, "rights": "Read", "inherited": False}]
    assert anahtar_acl_uygun(owner, users, owner)["uygun"] is False
    devralinan = list(yazilan) + [{"sid": SID_SYSTEM, "allow": True, "rights": "Read", "inherited": True}]
    assert anahtar_acl_uygun(owner, devralinan, owner)["uygun"] is False
    onar = plan_anahtar_acl_onar(owner, owner)
    assert onar["uygun"] is True and onar["icerik_okunmaz"] is True and onar["devralma"] is False
    assert onar["izinli"] == [owner, SID_SYSTEM, SID_ADMINISTRATORS]
    assert "key" not in onar and plan_anahtar_acl_onar(owner, "S-1-5-21-9")["uygun"] is False
    kapali = [{"sid": sid, "allow": True, "rights": "Read", "inherited": False} for sid in onar["izinli"]]
    assert anahtar_acl_uygun(owner, kapali, owner)["uygun"] is True
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "Set-Item -Path Env:MDORM_BACKUP_KEY" not in ortak
    assert "Read-MdrmKeyBytes" in ortak and "anahtar_acl" not in ortak
    assert '"mdorm.backupkey","acl"' in ortak
    assert "Invoke-MdrmKeyProcess" in ortak
    onar_betik = (WIN / "Onar-AnahtarAcl.ps1").read_text(encoding="utf-8")
    assert "ReadAllBytes" not in onar_betik
    assert "Protect-MdrmPrivateFile" in onar_betik and '"mdorm.backupkey","onar"' in onar_betik and '"mdorm.backupkey","acl"' in onar_betik
    assert "manifest_pid" in (WIN / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "7124" not in (ROOT / "mdorm" / "process_tree.py").read_text(encoding="utf-8")
    assert "7124" in (ROOT / "README.md").read_text(encoding="utf-8")
    key = os.urandom(32)
    source = tmp_path / "a.dump"
    secret = tmp_path / "a.dump.aes"
    source.write_bytes(b"merhaba")
    env = os.environ.copy()
    env.pop("MDORM_BACKUP_KEY", None)
    env["MDORM_BACKUP_IN"] = str(source)
    env["MDORM_BACKUP_OUT"] = str(secret)
    done = subprocess.run([sys.executable, "-m", "mdorm.backupcrypto", "encrypt"], input=key, capture_output=True, env=env)
    assert done.returncode == 0
    assert key.hex().encode() not in done.stdout + done.stderr
    plain = tmp_path / "b.dump"
    env["MDORM_BACKUP_IN"] = str(secret)
    env["MDORM_BACKUP_OUT"] = str(plain)
    back = subprocess.run([sys.executable, "-m", "mdorm.backupcrypto", "decrypt"], input=key, capture_output=True, env=env)
    assert back.returncode == 0 and plain.read_bytes() == b"merhaba"
    encrypt_file(source, secret, key)
    decrypt_file(secret, plain, key)


def test_uygula_yedek_yolunu_ortamdan_siler(monkeypatch):
    monkeypatch.setenv("MDORM_BACKUP_IN", r"C:\Operator\MDORM-DEV\backup\db.dump.aes")
    monkeypatch.setenv("MDORM_BACKUP_OUT", r"C:\Operator\MDORM-DEV\backup\yerinde-geri.dump")
    monkeypatch.delenv("MDORM_PG_SUPER_PASSWORD", raising=False)
    monkeypatch.delenv("MDORM_DB_OWNER_PASSWORD", raising=False)
    result = uygula({"dump_aes": r"C:\s\db.dump.aes", "backup_dir": r"C:\s\backup"}, key=b"k" * 32)
    assert result["uygun"] is False
    assert "MDORM_BACKUP_IN" not in os.environ
    assert "MDORM_BACKUP_OUT" not in os.environ
    assert "db.dump.aes" not in result["mesaj"]


def test_8000_ve_bpclm_kayit_disi_durmaz():
    launcher_exe = RUNTIME + r"\.venv\Scripts\python.exe"
    child_exe = r"C:\Program Files\Python312\python.exe"
    processes = [
        {"pid": 51001, "ppid": 4, "name": "python.exe", "exe": launcher_exe, "created": "20261108154600.123456+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 51002, "ppid": 51001, "name": "python.exe", "exe": child_exe, "created": "20261108154601.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 51003, "ppid": 51001, "name": "python.exe", "exe": r"C:\BPCLM\python.exe", "created": "20261108154602.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 51004, "ppid": 51001, "name": "python.exe", "exe": launcher_exe, "created": "20261108154603.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 3884, "ppid": 4, "name": "python.exe", "exe": r"C:\other\python.exe", "created": "20261108150000.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 51005, "ppid": 4, "name": "python.exe", "exe": launcher_exe, "created": "20261108154604.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
    ]
    for row in processes:
        if row["pid"] in {51001, 51002, 51003}:
            row["command"] = f'"{row["exe"]}" -m mdorm.cli serve'
    listeners = [
        {"pid": 51002, "port": 18717, "address": "127.0.0.1"},
        {"pid": 51004, "port": 8000, "address": "127.0.0.1"},
        {"pid": 3884, "port": 8000, "address": "0.0.0.0"},
    ]
    plan = plan_process_stop(
        launcher_pid=51001,
        recorded_start="2026-11-08T15:46:00.123456+00:00",
        processes=processes,
        install_root=RUNTIME,
        listeners=listeners,
        expected_port=18717,
        metadata_root=RUNTIME,
        metadata_port=18717,
    )
    assert plan["uygun"] is True
    assert plan["durdurulacak"] == [51002, 51001]
    assert 51003 not in plan["durdurulacak"]
    assert 51004 not in plan["durdurulacak"]
    assert 51005 not in plan["durdurulacak"]
    assert 3884 not in plan["durdurulacak"]
    kayit = plan_process_stop(
        launcher_pid=51001,
        recorded_start="2026-11-08T15:46:00.123456+00:00",
        processes=processes,
        install_root=RUNTIME,
        listeners=listeners,
        expected_port=18717,
        metadata_root=RUNTIME,
        metadata_port=18717,
        manifest_pid=999,
    )
    assert kayit["kod"] == "KAYIT" and kayit["durdurulacak"] == []
    agac = plan_process_stop(
        launcher_pid=51001,
        recorded_start="2026-11-08T15:46:00.123456+00:00",
        processes=processes,
        install_root=r"C:\BPCLM\MDORM",
        listeners=listeners,
        expected_port=18717,
        metadata_root=r"C:\BPCLM\MDORM",
        metadata_port=18717,
    )
    assert agac["kod"] == "BPCLM" and agac["durdurulacak"] == []
    stop = (WIN / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "C:\\BPCLM" in stop and "8000" in stop and "3884" in stop
