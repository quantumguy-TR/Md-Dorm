"""Yerinde yükseltme planı. Sır taşımaz. Eski ret, manifesto yokken durur."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from mdorm.backupcrypto import plan_restore
from mdorm.backupkey import plan_backup_key
from mdorm.cutover import migration_url_allowed, plan_grant_target
from mdorm.process_tree import plan_start_port
from mdorm.roots import app_runtime_env
from mdorm.ag import plan_ag_ac
from mdorm.yerinde import HEAD, ONAY_METNI, plan_yerinde_goc, plan_yerinde_restore, plan_yerinde_upgrade, uygulama_portu

ROOT = r"C:\Operator\MDORM-STAGE\MDORM-DEV"
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc)
SHA = "a" * 64
PASSWORD = "s3cret-not-real"


def _prova(when=None):
    return {
        "yedek_sha256": SHA,
        "yedek_adi": "db-20261113110000.dump.aes",
        "yedek_zamani": (when or NOW - timedelta(hours=1)).isoformat(),
        "paket_sha256": "c" * 64,
        "veritabani": "mdorm_restore_canli52",
        "alembic": HEAD,
        "goc": True,
        "bos_kapsam": {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []},
    }


def _facts(**overrides):
    body = {
        "onay_metni": ONAY_METNI,
        "runtime_root": ROOT,
        "env_database": "mdorm_dev",
        "yedek_yol": ROOT + r"\backup\db-20261113110000.dump.aes",
        "yedek_sha256": SHA,
        "paket_sha256": "c" * 64,
        "now": NOW.isoformat(),
        "manifest": {"urun": "mdorm", "ortam": "DEV", "kok": ROOT, "port": 8741},
        "prova": _prova(),
        "canli": True,
    }
    body.update(overrides)
    return body


def _manifest():
    return {
        "yerinde_yukseltme": True,
        "yerinde_onay": ONAY_METNI,
        "port": 8741,
        "veritabani": "mdorm_dev",
        "kok": ROOT,
        "yerinde_prova_sha": SHA,
    }


def test_yerinde_plan_prova_olmadan_yazmaz():
    assert plan_yerinde_upgrade(_facts(onay_metni="yanlis"))["kod"] == "ONAY"
    assert plan_yerinde_upgrade(_facts(yedek_sha256="b" * 64))["kod"] == "OZET"
    eski = _facts()
    eski["prova"] = _prova(NOW - timedelta(hours=25))
    assert plan_yerinde_upgrade(eski)["kod"] == "ZAMAN"
    yanlis_kopya = _facts()
    yanlis_kopya["prova"] = {**_prova(), "veritabani": "mdorm_dev"}
    assert plan_yerinde_upgrade(yanlis_kopya)["kod"] == "KOPYA"
    eski_head = _facts()
    eski_head["prova"] = {**_prova(), "alembic": "0021_lokasyon"}
    assert plan_yerinde_upgrade(eski_head)["kod"] == "GOC"
    good = plan_yerinde_upgrade(_facts())
    assert good["uygun"] is True and good["veritabani"] == "mdorm_dev" and good["port"] == 8741
    assert good["adimlar"][:2] == ["durdur", "port_kontrol"]
    dolu = plan_yerinde_upgrade(_facts(manifest={"urun": "mdorm", "ortam": "DEV", "kok": ROOT, "port": 55432}))
    assert dolu["uygun"] is False and dolu["kod"] == "PORT" and dolu.get("port") != 8741
    assert good["bos_kapsam"]["lokasyon_sayisi"] == 0 and good["bos_kapsam"]["org_kodlari"] == []
    assert "sifre" not in good and good["sir_yok"] is True
    eksik = _facts()
    del eksik["prova"]["bos_kapsam"]
    assert plan_yerinde_upgrade(eksik)["kod"] == "ENVANTER"
    modsuz = _facts()
    del modsuz["canli"]
    assert plan_yerinde_upgrade(modsuz)["kod"] == "MOD"


def test_yerinde_goc_ve_geri_alma_kapisi():
    assert plan_yerinde_goc({"onay_metni": ONAY_METNI, "onay_yerinde": False, "database": "mdorm_dev"})["uygun"] is False
    opened = plan_yerinde_goc(
        {
            "onay_metni": ONAY_METNI,
            "onay_yerinde": True,
            "database": "mdorm_dev",
            "yedek_sha256": SHA,
            "now": NOW.isoformat(),
            "prova": _prova(),
        }
    )
    assert opened["uygun"] is True
    assert plan_grant_target("mdorm_dev", "yerinde", False, False)["uygun"] is False
    assert plan_grant_target("mdorm_restore_canli52", "yerinde", False, True)["uygun"] is False
    live = plan_grant_target("mdorm_dev", "yerinde", False, True)
    assert live["uygun"] is True and live["canli_yazilir"] is True
    migration_url_allowed(
        "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev",
        "yerinde",
        "mdorm_dev",
    )
    assert plan_yerinde_restore("mdorm_dev", ONAY_METNI)["uygun"] is True
    assert plan_yerinde_restore("mdorm_dev", "hayir")["uygun"] is False
    assert plan_restore("mdorm_dev")["uygun"] is False


def test_app_env_mdorm_dev_yalniz_manifesto_ile():
    source = {
        "MDORM_DATABASE_URL": f"postgresql+psycopg://mdorm_app:{PASSWORD}@127.0.0.1:55432/mdorm_dev",
        "MDORM_ENV": "DEV",
    }
    assert app_runtime_env(source, "mdorm_dev", 8741, 55432)["kod"] == "HEDEF"
    assert app_runtime_env(source, "mdorm_restore_sandbox", 8741, 55432)["kod"] == "PORT"
    opened = app_runtime_env(source, "mdorm_dev", 8741, 55432, _manifest(), ROOT)
    assert opened["uygun"] is True
    assert opened["env"]["MDORM_DATABASE_URL"].endswith("/mdorm_dev")
    assert opened["env"]["MDORM_PORT"] == "8741"
    bad = dict(_manifest())
    bad["yerinde_onay"] = "baska"
    assert app_runtime_env(source, "mdorm_dev", 8741, 55432, bad, ROOT)["uygun"] is False
    start = plan_start_port(manifest_port=8741, requested_port=8741, manifest_root=ROOT, runtime_root=ROOT)
    assert start["uygun"] is False
    live = plan_start_port(
        manifest_port=8741,
        requested_port=8741,
        manifest_root=ROOT,
        runtime_root=ROOT,
        yerinde_manifest=_manifest(),
    )
    assert live["uygun"] is True and live["port"] == 8741


def test_port_zinciri_canli_8741_izole_18872():
    """Manifest, app-env ve başlangıç aynı portu taşır. İzole 8741 reddi durur."""
    source = {
        "MDORM_DATABASE_URL": f"postgresql+psycopg://mdorm_app:{PASSWORD}@127.0.0.1:55432/mdorm_dev",
        "MDORM_ENV": "DEV",
    }
    live_manifest = _manifest()
    live_env = app_runtime_env(source, "mdorm_dev", 8741, 55432, live_manifest, ROOT)
    assert live_env["uygun"] is True and live_env["env"]["MDORM_PORT"] == "8741"
    live_start = plan_start_port(
        manifest_port=8741,
        requested_port=8741,
        manifest_root=ROOT,
        runtime_root=ROOT,
        yerinde_manifest=live_manifest,
    )
    assert live_start["uygun"] is True and live_start["port"] == 8741
    assert uygulama_portu({"port": 8741}, canli=True)["port"] == 8741
    iso = dict(live_manifest)
    iso["port"] = 18872
    iso_env = app_runtime_env(source, "mdorm_dev", 18872, 55432, iso, ROOT)
    assert iso_env["uygun"] is True and iso_env["env"]["MDORM_PORT"] == "18872"
    assert app_runtime_env(source, "mdorm_dev", 8741, 55432, iso, ROOT)["uygun"] is False
    assert app_runtime_env(source, "mdorm_dev", 18872, 55432, live_manifest, ROOT)["uygun"] is False
    assert uygulama_portu({"port": 18872}, canli=False)["port"] == 18872
    assert uygulama_portu({"port": 8741}, canli=False)["uygun"] is False
    iso_start = plan_start_port(
        manifest_port=18872,
        requested_port=18872,
        manifest_root=ROOT,
        runtime_root=ROOT,
        yerinde_manifest=iso,
    )
    assert iso_start["uygun"] is True and iso_start["port"] == 18872
    farkli = plan_start_port(
        manifest_port=18872,
        requested_port=18741,
        manifest_root=ROOT,
        runtime_root=ROOT,
        yerinde_manifest=iso,
    )
    assert farkli["uygun"] is False and farkli["kod"] == "PORT"
    canli_kayit = plan_start_port(
        manifest_port=8741,
        requested_port=18872,
        manifest_root=ROOT,
        runtime_root=ROOT,
        yerinde_manifest=live_manifest,
    )
    assert canli_kayit["uygun"] is False and canli_kayit["kod"] == "PORT"
    ag = plan_ag_ac(iso, "192.0.2.3", "192.0.2.4/16", kimlik=True, https=True, program=r"C:\mdorm\python.exe")
    assert ag["uygun"] is True and ag["port"] == 18872
    win = Path(__file__).resolve().parents[1] / "deploy" / "windows"
    baslat = (win / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    yerinde = baslat.split("if ($yerinde)", 1)[1].split("$envJson", 1)[0]
    assert "port = $Port" in yerinde and "port = 8741" not in yerinde
    ortak = (win / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    kayit = ortak.split("function Save-MdrmLaunchPort", 1)[1].split("function ", 1)[0]
    assert "port = $Port" in kayit and "port = 8741" not in kayit
    aga = (win / "AgaAc-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "port = [int]$manifest.port" in aga


def test_yedek_anahtari_profilde_ve_betikte_yazdirilmaz():
    plan = plan_backup_key(r"C:\Operator")
    assert plan["uygun"] is True and plan["loglanmaz"] is True
    assert "MDORM-STAGE" in plan["yol"] and plan["yol"].replace("/", "\\").endswith(r"secrets\backup.key")
    assert "key" not in plan["mesaj"].lower() or "değer" in plan["mesaj"].lower()
    assert plan_backup_key("")["uygun"] is False
    root = Path(__file__).resolve().parents[1] / "deploy" / "windows"
    yukselt = (root / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    yedek = (root / "Yedek-Veritabani.ps1").read_text(encoding="utf-8")
    geri = (root / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8")
    assert "-YerindeYukselt" in yukselt and "OnayMetni" in yukselt
    assert "Write-Output $env:MDORM_BACKUP_KEY" not in yedek
    assert "Write-Output $env:MDORM_BACKUP_KEY" not in geri
    assert "Write-Output $env:MDORM_BACKUP_KEY" not in yukselt
    assert "C:\\TEMP" not in yukselt and "C:\\TEMP" not in geri
    assert "plan_yerinde_restore" in geri
    assert "GeriAl-Kaplama.ps1" in geri
    goc = (root / "Goc-MDORM.ps1").read_text(encoding="utf-8")
    assert "Bos kapsam lokasyon" in yukselt and "Bos kapsam org" in yukselt
    assert "cardinality(scope_sektor) = 0" in goc and "Bos kapsam lokasyon" in goc
