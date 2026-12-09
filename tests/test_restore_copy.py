"""Kopya oluşturma planı. Canlı kümeye bağlanmaz. Rol yükseltilmez."""

from pathlib import Path

from mdorm.restore_copy import cleanup_result, filter_restore_list, plan_copy_cleanup, plan_copy_create

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "windows"


def _facts(**over):
    base = {
        "copy_name": "mdorm_restore_prova",
        "host": "127.0.0.1",
        "port": 55432,
        "project_port": 55432,
        "server_addr": "127.0.0.1",
        "data_directory": r"C:\Operator\MDORM-DEV\pgdata",
        "expected_data_directory": r"C:\Operator\MDORM-DEV\pgdata",
        "pg_root": r"C:\Operator\MDORM-DEV",
        "runtime_root": r"C:\Operator\MDORM-STAGE\MDORM-DEV",
        "bootstrap_password_present": True,
        "bootstrap_user": "mdorm_bootstrap",
        "bootstrap_super": True,
        "bootstrap_createdb": True,
        "owner_super": False,
        "owner_createdb": False,
        "owner_createrole": False,
        "app_super": False,
        "app_createdb": False,
        "app_createrole": False,
        "database_exists": False,
    }
    base.update(over)
    return base


def test_dar_bootstrap_kopyayi_acar_sahip_yukler():
    plan = plan_copy_create(_facts())
    assert plan["uygun"] is True
    assert plan["olusturan"] == "mdorm_bootstrap"
    assert plan["yukleyen"] == "mdorm_owner"
    assert plan["yetki_yukseltme"] is False
    assert plan["sql"].startswith("CREATE DATABASE mdorm_restore_prova OWNER mdorm_owner ")
    assert "ALTER" not in plan["sql"]
    assert "mdorm_dev" not in plan["sql"]
    assert "CREATEDB" not in plan["sql"]


def test_sahip_createdb_yokken_sahip_ile_acilmaz():
    plan = plan_copy_create(_facts(owner_createdb=False, owner_super=False))
    assert plan["uygun"] is True
    assert plan["olusturan"] != "mdorm_owner"


def test_admin_siri_yoksa_kapali():
    plan = plan_copy_create(_facts(bootstrap_password_present=False))
    assert plan["uygun"] is False
    assert plan["kod"] == "ADMIN_YOK"
    assert plan["sql"] is None


def test_bootstrap_createdb_degilse_kapali():
    plan = plan_copy_create(_facts(bootstrap_super=False, bootstrap_createdb=False))
    assert plan["kod"] == "YETKI"


def test_yalniz_createdb_owner_atayamaz():
    plan = plan_copy_create(
        _facts(bootstrap_super=False, bootstrap_createdb=True, bootstrap_member_of_owner=False)
    )
    assert plan["uygun"] is False
    assert plan["kod"] == "YETKI"
    assert plan["sql"] is None
    assert plan["yetki_yukseltme"] is False


def test_uyelik_createdb_ile_owner_atamasi_planlanir():
    plan = plan_copy_create(
        _facts(bootstrap_super=False, bootstrap_createdb=True, bootstrap_member_of_owner=True)
    )
    assert plan["uygun"] is True
    assert "ALTER" not in plan["sql"]
    assert "GRANT" not in plan["sql"]


def test_super_katalog_createdb_olmadan_yeter():
    plan = plan_copy_create(_facts(bootstrap_super=True, bootstrap_createdb=False, bootstrap_member_of_owner=False))
    assert plan["uygun"] is True
    assert plan["olusturan"] == "mdorm_bootstrap"


def test_sahip_yetkisi_yukseltilmez():
    plan = plan_copy_create(_facts(owner_createdb=True))
    assert plan["uygun"] is False
    assert plan["kod"] == "YETKI"
    assert plan["yetki_yukseltme"] is False


def test_uygulama_rolu_yukseltilmez():
    assert plan_copy_create(_facts(app_super=True))["kod"] == "YETKI"
    assert plan_copy_create(_facts(app_createdb=True))["kod"] == "YETKI"


def test_canli_ad_ve_var_olan_kopya_yazilmaz():
    for name in ("mdorm_dev", "mdorm_test", "postgres", "mdorm_restore_", "MDORM_RESTORE_X", "mdorm_dev_restore"):
        assert plan_copy_create(_facts(copy_name=name))["uygun"] is False
    assert plan_copy_create(_facts(database_exists=True))["kod"] == "VAR"


def test_birlesik_kok_kopyasi_kabul_edilir():
    plan = plan_copy_create(
        _facts(
            runtime_root=r"C:\Operator\MDORM-DEV",
            pg_root=r"C:\Operator\MDORM-DEV",
            data_directory=r"C:\Operator\MDORM-DEV\pgdata",
            expected_data_directory=r"C:\Operator\MDORM-DEV\pgdata",
        )
    )
    assert plan["uygun"] is True
    assert plan["olusturan"] == "mdorm_bootstrap"
    nested = plan_copy_create(
        _facts(
            runtime_root=r"C:\Operator\MDORM-DEV\alt",
            pg_root=r"C:\Operator\MDORM-DEV",
            data_directory=r"C:\Operator\MDORM-DEV\pgdata",
            expected_data_directory=r"C:\Operator\MDORM-DEV\pgdata",
        )
    )
    assert nested["kod"] == "KOK"


def test_baska_kume_port_ve_kok_reddi():
    assert plan_copy_create(_facts(host="192.0.2.1"))["kod"] == "KUME"
    assert plan_copy_create(_facts(server_addr="192.0.2.10"))["kod"] == "KUME"
    assert plan_copy_create(_facts(port=8000))["kod"] == "PORT"
    assert plan_copy_create(_facts(port=5432, project_port=55432))["kod"] == "PORT"
    assert plan_copy_create(_facts(project_port=8800))["kod"] == "PORT"
    sibling = plan_copy_create(
        _facts(
            data_directory=r"C:\Operator\MDORM-DEV2\pgdata",
            expected_data_directory=r"C:\Operator\MDORM-DEV2\pgdata",
            install_root=r"C:\Operator\MDORM-DEV",
        )
    )
    assert sibling["kod"] == "KUME"
    other = plan_copy_create(_facts(data_directory=r"D:\baska\pgdata"))
    assert other["kod"] == "KUME"


def test_uzanti_satiri_sahip_listesinden_cikar():
    listing = "\n".join(
        [
            ";",
            "; Archive created at 2026",
            "2; 3079 16384 EXTENSION - pg_trgm ",
            "3; 0 0 COMMENT - EXTENSION pg_trgm ",
            "4; 1259 16390 TABLE public party mdorm_owner",
            '5; 1259 16391 TABLE public "EXTENSION - dblink" mdorm_owner',
        ]
    )
    filtered = filter_restore_list(listing)
    assert "EXTENSION - pg_trgm" not in filtered
    assert "COMMENT - EXTENSION" not in filtered
    assert "TABLE public party" in filtered
    assert 'TABLE public "EXTENSION - dblink"' in filtered
    assert "; Archive created" in filtered


def test_temizlik_yalniz_yeni_kopya_ve_basarisiz_drop_kalir():
    plan = plan_copy_cleanup({"copy_name": "mdorm_restore_prova", "created_by_this_run": True})
    assert plan["uygun"] is True
    assert "datname = 'mdorm_restore_prova'" in plan["terminate_sql"]
    assert "pg_backend_pid()" in plan["terminate_sql"]
    assert plan["drop_sql"] == "DROP DATABASE mdorm_restore_prova"
    assert "mdorm_dev" not in plan["terminate_sql"]
    assert "mdorm_dev" in plan["korunan"]
    assert plan_copy_cleanup({"copy_name": "mdorm_dev", "created_by_this_run": True})["uygun"] is False
    assert plan_copy_cleanup({"copy_name": "mdorm_restore_prova", "created_by_this_run": False})["uygun"] is False
    assert cleanup_result(0, False)["temizlendi"] is True
    kalan = cleanup_result(3, True)
    assert kalan["temizlendi"] is False
    assert kalan["kalan"] is True
    assert kalan["kod"] == "KALDI"


def test_sir_yuklendikten_sonra_her_throw_finally_icinde():
    text = (ROOT / "GeriYukle-Kopya.ps1").read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    load_at = next(i for i, line in enumerate(lines) if "Import-MdrmSecretEnv -Path $secretFile" in line)
    try_at = max(i for i, line in enumerate(lines[: load_at + 1]) if line.strip() == "try {")
    finally_at = next(i for i, line in enumerate(lines) if i > try_at and line.strip() == "} finally {")
    body = "\n".join(lines[try_at:finally_at])
    assert "Restore-MdrmCallerEnv" in "\n".join(lines[finally_at:])
    assert "function Clear-MdrmRestoreSecrets" not in text
    assert "Import-MdrmSecretEnv" in text
    ortak = (ROOT / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert 'Skip = @("MDORM_BACKUP_KEY")' in ortak
    for index, line in enumerate(lines):
        if "throw " in line and index > load_at:
            assert try_at < index < finally_at, line
    assert "Out-Null" not in text
    assert "dropCode" in body or "dropCode" in text
    assert "Kopya düşürülemedi ve duruyor" in text
    assert "createdb.exe" not in text.lower()


def test_betik_sahip_ile_createdb_calistirmaz():
    script = ROOT / "GeriYukle-Kopya.ps1"
    assert script.is_file()
    text = script.read_text(encoding="utf-8-sig")
    assert "createdb" not in text.lower() or "createdb.exe" not in text.lower()
    assert "mdorm_bootstrap" in text
    assert "MDORM_PG_SUPER_PASSWORD" in text
    assert "ALTER ROLE mdorm" not in text
    assert "WITH CREATEDB" not in text
    assert "createdb.exe" not in text.lower()
    assert "-U mdorm_owner $CopyName" not in text
    assert '"-d",$CopyName' in text
