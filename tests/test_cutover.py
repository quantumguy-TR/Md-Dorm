"""API-only yaşam döngüsü ve klon geçişi. Hedefe bağlanmaz."""

from pathlib import Path

from mdorm.cutover import (
    guard_transition_path,
    plan_clone_app_connect,
    plan_initial_app_connect,
    migration_url_allowed,
    parse_owner_url,
    plan_api_start,
    plan_grant_target,
    plan_migration_connection,
    plan_overlay_inventory,
    plan_overlay_rollback,
    plan_path_guard,
    retarget_owner_url,
    rollback_after_writes,
)
from mdorm.process_tree import confirm_stop_target, plan_process_stop

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _windows_venv():
    root = r"C:\Operator\MDORM-DEV"
    launcher = 51001
    child = 51002
    base = r"C:\Program Files\Python312\python.exe"
    venv = root + r"\.venv\Scripts\python.exe"
    processes = [
        {
            "pid": 3884,
            "ppid": 100,
            "exe": r"C:\Other\python.exe",
            "command": r'"C:\Other\python.exe" -m mdorm.cli serve',
            "started": "2026-11-08T08:51:09.000+00:00",
            "filetime": "100",
        },
        {
            "pid": launcher,
            "ppid": 4,
            "exe": venv,
            "command": f'"{venv}" -m mdorm.cli serve',
            "started": "2026-11-08T08:51:09.480+00:00",
            "filetime": "134386014694807205",
        },
        {
            "pid": child,
            "ppid": launcher,
            "exe": base,
            "command": f'"{base}" -m mdorm.cli serve',
            "started": "2026-11-08T08:51:09.674+00:00",
            "filetime": "134386014696744100",
        },
        {
            "pid": 77,
            "ppid": 4,
            "exe": root + r"\pgsql\bin\postgres.exe",
            "command": "postgres.exe -D " + root + r"\pgdata",
            "started": "2026-11-08T08:51:08.930+00:00",
            "filetime": "134386014689300623",
        },
        {
            "pid": 66,
            "ppid": launcher,
            "exe": r"C:\Windows\system32\cmd.exe",
            "command": "cmd.exe",
            "started": "2026-11-08T08:51:08.869+00:00",
            "filetime": "134386014688697339",
        },
        {
            "pid": 88,
            "ppid": 9,
            "exe": base,
            "command": f'"{base}" -m mdorm.cli serve',
            "started": "2026-11-08T08:51:09.900+00:00",
            "filetime": "134386014699000000",
        },
    ]
    listeners = [{"pid": child, "port": 8741, "address": "127.0.0.1"}, {"pid": 3884, "port": 8000, "address": "0.0.0.0"}]
    return root, launcher, child, processes, listeners


def test_venv_taban_yorumlayici_legacy_gecis():
    root, launcher, child, processes, listeners = _windows_venv()
    blocked = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
    )
    assert blocked["durdurulacak"] == []
    plan = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
        legacy_transition=True,
    )
    assert plan["kod"] == "LEGACY_API"
    assert plan["durdurulacak"] == [child, launcher]
    assert plan["postgres"] is False
    assert 3884 not in plan["durdurulacak"]
    assert 77 not in plan["durdurulacak"]
    assert 66 not in plan["durdurulacak"]
    assert 88 not in plan["durdurulacak"]
    text = (ROOT / "mdorm" / "process_tree.py").read_text(encoding="utf-8")
    assert "10676" not in text
    assert "2672" not in text
    assert "7612" not in text


def test_eski_filetime_ve_genis_port_secilmez():
    root, launcher, child, processes, listeners = _windows_venv()
    processes[2]["filetime"] = "1"
    early = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
        legacy_transition=True,
    )
    assert early["durdurulacak"] == []
    listeners[0]["address"] = "0.0.0.0"
    processes[2]["filetime"] = "134386014696744100"
    wide = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
        legacy_transition=True,
    )
    assert wide["durdurulacak"] == []


def test_filetime_ikinci_okuma():
    expected = {"pid": 51002, "filetime": "134386014696744100", "exe": r"C:\Program Files\Python312\python.exe"}
    assert confirm_stop_target(expected, dict(expected))["uygun"] is True
    changed = dict(expected)
    changed["filetime"] = "134386014696744101"
    assert confirm_stop_target(expected, changed)["kod"] == "TOCTOU"
    assert confirm_stop_target({"pid": 3884, "filetime": "1", "exe": "x"}, {"pid": 3884, "filetime": "1", "exe": "x"})["kod"] == "KORUNAN_PID"


def test_calisan_kume_yeniden_baslamaz():
    data = r"C:\Operator\MDORM-DEV\pgdata"
    running = plan_api_start(0, data, data)
    assert running["pg_ctl_start"] is False
    assert running["kod"] == "API"
    stopped = plan_api_start(3, data, data)
    assert stopped["pg_ctl_start"] is True
    other = plan_api_start(0, r"D:\baska\pgdata", data)
    assert other["uygun"] is False
    assert other["pg_ctl_start"] is False


def test_klon_grant_canli_ada_yazmaz():
    assert plan_grant_target("mdorm_dev", "klon")["uygun"] is False
    assert plan_grant_target("mdorm_restore_mdorm_dev", "klon")["uygun"] is False
    assert plan_grant_target("postgres", "klon")["uygun"] is False
    assert plan_grant_target("mdorm_dev", "")["uygun"] is False
    assert plan_grant_target("mdorm_dev", "ilk")["uygun"] is False
    copy = plan_grant_target("mdorm_restore_gecis", "klon")
    assert copy["uygun"] is True
    assert copy["veritabani"] == "mdorm_restore_gecis"
    assert copy["canli_yazilir"] is False
    assert plan_grant_target("mdorm_dev", "ilk", onay_ilk=True)["canli_yazilir"] is True


def test_kaplama_envanteri_eklenen_dosyayi_tutar():
    inventory = plan_overlay_inventory(["mdorm/a.py"], ["mdorm/a.py", "mdorm/yeni.py"])
    assert inventory["degisen"] == ["mdorm/a.py"]
    assert inventory["eklenen"] == ["mdorm/yeni.py"]
    assert plan_overlay_rollback("mdorm/yeni.py", "eklenen")["eylem"] == "sil"
    assert plan_overlay_rollback("secrets/mdorm-dev.env", "eklenen")["uygun"] is False
    assert plan_overlay_rollback("../x", "eklenen")["uygun"] is False
    assert rollback_after_writes()["kayipsiz"] is False


def _migration(**over):
    url = "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis"
    base = {
        "mode": "klon",
        "database": "mdorm_restore_gecis",
        "onay_ilk": False,
        "owner_url": url,
        "live_database": "mdorm_restore_gecis",
        "live_host": "127.0.0.1/32",
        "live_port": 55432,
        "live_data_directory": r"C:\Operator\MDORM-DEV\pgdata",
        "project_port": 55432,
        "expected_data_directory": r"C:\Operator\MDORM-DEV\pgdata",
        "pgdata_reparse": False,
        "install_reparse": False,
        "ancestor_reparse": False,
    }
    base.update(over)
    return base


def test_baslat_portu_kokten_okunur(monkeypatch):
    from mdorm.roots import read_cluster_port, scrub_libpq_env

    monkeypatch.setenv("PGPORT", "55432")
    monkeypatch.setenv("PGHOST", "192.0.2.1")
    seen = read_cluster_port("#port = 55432\nport = 55438 # proje\n")
    assert seen["uygun"] is True and seen["port"] == 55438
    assert read_cluster_port("#port = 5432\n")["uygun"] is False
    assert read_cluster_port("port = 70000\n")["uygun"] is False
    child = scrub_libpq_env({"PGPORT": "55432", "PGHOST": "192.0.2.1", "PGPASSWORD": "gizli", "MDORM_ENV": "DEV"}, 55438)
    assert child["env"]["PGPORT"] == "55438"
    assert child["env"]["PGHOST"] == "127.0.0.1"
    assert "PGPASSWORD" not in child["env"]
    assert child["env"]["MDORM_ENV"] == "DEV"
    start = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "postgresql.conf" in start
    assert "read_cluster_port" in start
    assert start.index("postgresql.conf") < start.index("Start-Process")
    assert start.index('Remove-Item -Path "Env:$name"') < start.index("Start-Process")
    assert 'Push-MdrmCallerEnv -Name "PGPORT" -Value ([string]$pgPlan.port)' in start
    assert "if (-not $env:PGPORT)" not in start
    assert "SetEnvironmentVariable" not in start


def test_klon_connect_yalniz_secilen_kopya():
    ok = plan_clone_app_connect({"database": "mdorm_restore_w117", "live_database": "mdorm_restore_w117"})
    assert ok["uygun"] is True
    assert ok["sql"] == "GRANT CONNECT ON DATABASE mdorm_restore_w117 TO mdorm_app"
    assert "TEMP" not in ok["sql"] and "PUBLIC" not in ok["sql"]
    assert plan_clone_app_connect({"database": "mdorm_dev", "live_database": "mdorm_dev"})["sql"] is None
    assert plan_clone_app_connect({"database": "mdorm_restore_w117", "live_database": "mdorm_dev"})["kod"] == "TOCTOU"
    assert plan_clone_app_connect({"database": "postgres", "live_database": "postgres"})["uygun"] is False
    assert plan_clone_app_connect({"database": "mdorm_restore_mdorm_dev", "live_database": "mdorm_restore_mdorm_dev"})["uygun"] is False
    assert plan_clone_app_connect({"database": "mdorm_restore_x; DROP DATABASE mdorm_dev", "live_database": "mdorm_restore_x; DROP DATABASE mdorm_dev"})["sql"] is None


def test_ilk_connect_yalniz_onayli_mdorm_dev():
    ready = plan_initial_app_connect({"mode": "ilk", "onay_ilk": True, "database": "mdorm_dev", "live_database": "mdorm_dev"})
    assert ready["uygun"] is True
    assert ready["sql"] == "GRANT CONNECT ON DATABASE mdorm_dev TO mdorm_app"
    assert "TEMP" not in ready["sql"] and "PUBLIC" not in ready["sql"]
    blocked = (
        {"mode": "klon", "onay_ilk": True, "database": "mdorm_dev", "live_database": "mdorm_dev"},
        {"mode": "ilk", "onay_ilk": False, "database": "mdorm_dev", "live_database": "mdorm_dev"},
        {"mode": "ilk", "database": "mdorm_dev", "live_database": "mdorm_dev"},
        {"mode": "ilk", "onay_ilk": True, "database": "mdorm_restore_gecis", "live_database": "mdorm_restore_gecis"},
        {"mode": "ilk", "onay_ilk": True, "database": "mdorm_dev2", "live_database": "mdorm_dev2"},
        {"mode": "ilk", "onay_ilk": True, "database": "mdorm_restore_mdorm_dev", "live_database": "mdorm_restore_mdorm_dev"},
        {"mode": "ilk", "onay_ilk": True, "database": "postgres", "live_database": "postgres"},
        {"mode": "ilk", "onay_ilk": "true", "database": "mdorm_dev", "live_database": "mdorm_dev"},
    )
    for facts in blocked:
        assert plan_initial_app_connect(facts)["sql"] is None
    assert plan_initial_app_connect({"mode": "ilk", "onay_ilk": True, "database": "mdorm_dev", "live_database": "mdorm_restore_gecis"})["kod"] == "TOCTOU"
    assert plan_clone_app_connect({"database": "mdorm_dev", "live_database": "mdorm_dev"})["sql"] is None
    sql = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    assert "grant_mode = 'ilk'" in sql
    assert "expected <> 'mdorm_dev'" in sql
    assert "expected !~ '^mdorm_restore_[a-z0-9_]{1,24}$'" in sql
    grant = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "plan_initial_app_connect" in grant
    assert grant.index("plan_clone_app_connect") < grant.index("mdorm_grant_database=")
    assert "mdorm_grant_mode=" in grant
    assert "GRANT CONNECT ON DATABASE mdorm_dev" not in grant


def test_goc_oncesi_oturum_ve_url_ayni_olmali():
    import json

    closed = plan_migration_connection(_migration(mode="", database="mdorm_dev", owner_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev", live_database="mdorm_dev"))
    assert closed["uygun"] is False
    assert closed["canli_yazilir"] is False
    ilk = plan_migration_connection(_migration(mode="ilk", database="mdorm_dev", onay_ilk=False, owner_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev", live_database="mdorm_dev"))
    assert ilk["uygun"] is False
    mismatch = plan_migration_connection(_migration(owner_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev"))
    assert mismatch["kod"] == "TOCTOU"
    assert mismatch["uygun"] is False
    assert "s3cret-not-real" not in json.dumps(mismatch)
    remote = plan_migration_connection(_migration(owner_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@192.0.2.1:55432/mdorm_restore_gecis", live_host="192.0.2.1"))
    assert remote["kod"] == "KUME"
    wrong_port = plan_migration_connection(_migration(project_port=8000))
    assert wrong_port["kod"] == "PORT"
    ready = plan_migration_connection(_migration())
    assert ready["alembic"] is True
    assert ready["veritabani"] == "mdorm_restore_gecis"
    assert "s3cret-not-real" not in json.dumps(ready)
    overridden = plan_migration_connection(
        _migration(owner_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis?dbname=mdorm_keep_u13&port=1")
    )
    assert overridden["uygun"] is False
    assert overridden["kod"] == "OVERRIDE"
    assert "s3cret-not-real" not in json.dumps(overridden)
    for bad in (
        "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis?hostaddr=192.0.2.11",
        "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis?service=diger",
        "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis?options=-csearch_path%3Dpublic",
        "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1,192.0.2.12:55432/mdorm_restore_gecis",
        "host=127.0.0.1 port=55432 dbname=mdorm_restore_gecis",
    ):
        assert plan_migration_connection(_migration(owner_url=bad))["uygun"] is False
    moved = retarget_owner_url("postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev", "mdorm_restore_gecis")
    assert parse_owner_url(moved)["database"] == "mdorm_restore_gecis"
    assert parse_owner_url(moved)["host"] == "127.0.0.1"
    assert parse_owner_url(moved)["port"] == 55432
    assert "s3cret-not-real" in moved
    source = "postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_dev"
    cloned = plan_migration_connection(_migration(source_url=source, owner_url=""))
    assert cloned["uygun"] is True
    assert cloned["kaynak_veritabani"] == "mdorm_dev"
    assert cloned["veritabani"] == "mdorm_restore_gecis"
    assert cloned["canli_yazilir"] is False
    assert "s3cret-not-real" not in json.dumps(cloned)
    live_source = plan_migration_connection(_migration(source_url=source, owner_url="", live_database="mdorm_dev"))
    assert live_source["kod"] == "TOCTOU"
    assert live_source["uygun"] is False
    same = plan_migration_connection(
        _migration(source_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:55432/mdorm_restore_gecis", owner_url="")
    )
    assert same["kod"] == "KAYNAK"
    queried = plan_migration_connection(
        _migration(source_url=source + "?dbname=mdorm_keep_u13&port=1", owner_url="")
    )
    assert queried["kod"] == "OVERRIDE"
    shifted = plan_migration_connection(
        _migration(source_url="postgresql+psycopg://mdorm_owner:s3cret-not-real@127.0.0.1:1/mdorm_dev", owner_url="")
    )
    assert shifted["kod"] == "PORT"
    conflict = plan_migration_connection(_migration(source_url=source, owner_url=moved))
    assert conflict["kod"] == "ORTAM"
    migration_url_allowed(moved, "klon", "mdorm_restore_gecis")
    try:
        migration_url_allowed(moved, "klon", "mdorm_dev")
        raise AssertionError("yanlis hedef gecmemeli")
    except RuntimeError:
        pass


def test_olmayan_yaprak_ust_dizini_taranir():
    root = r"C:\Operator\MDORM-DEV"
    leaf = root + r"\pgdata\henuz-yok"
    blocked = guard_transition_path(
        {
            "path": leaf,
            "root": root,
            "chain": [
                {"path": leaf, "exists": False, "reparse": False},
                {"path": root + r"\pgdata", "exists": True, "reparse": True},
            ],
        }
    )
    assert blocked["kod"] == "REPARSE"
    unscanned = guard_transition_path({"path": leaf, "root": root, "chain": [{"path": leaf, "exists": False, "reparse": False}]})
    assert unscanned["uygun"] is False
    clean = guard_transition_path(
        {
            "path": root + r"\pgdata",
            "root": root,
            "chain": [
                {"path": root + r"\pgdata", "exists": True, "reparse": False},
                {"path": root, "exists": True, "reparse": False},
            ],
        }
    )
    assert clean["uygun"] is True


def test_yol_reparse_kardes_ve_kisa_ad():
    root = r"C:\Operator\MDORM-DEV"
    assert plan_path_guard(root + r"\pgdata", root)["uygun"] is True
    assert plan_path_guard(root + r"\pgdata", root, reparse=True)["kod"] == "REPARSE"
    assert plan_path_guard(root + r"\pgdata", root, ancestor_reparse=True)["kod"] == "REPARSE"
    assert plan_path_guard(r"C:\Operator\MDORM-DEV2\pgdata", root)["kod"] == "KARDEŞ"
    assert plan_path_guard(r"C:\PROGRA~1\MDORM-DEV\pgdata", root)["uygun"] is False
    blocked = plan_api_start(0, root + r"\pgdata", root + r"\pgdata", reparse=True)
    assert blocked["uygun"] is False
    assert blocked["pg_ctl_start"] is False


def test_betikler_api_ve_klon_metnini_tasir():
    start = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    stop = (WIN / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    grant = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
    overlay = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    rollback = (WIN / "GeriAl-Kaplama.ps1").read_text(encoding="utf-8-sig")
    assert grant.index("Resolve-MdrmUpgradeSplit") < grant.index("source_url") < grant.index("plan_migration_connection") < grant.index('"alembic","-c",$alembicIni,"upgrade","head"')
    assert grant.index("plan_clone_app_connect") < grant.index("mdorm_grant_database=") < grant.index("grant_sql")
    sql = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    assert sql.index("\\set ON_ERROR_STOP on") < sql.index("RAISE EXCEPTION") < sql.index("GRANT CONNECT")
    assert sql.count("DO $mdorm_app_grant$") == 1
    assert "GRANT CONNECT ON DATABASE mdorm_dev" not in grant
    assert "Set-Content -LiteralPath $secretFile" not in grant
    assert "RuntimeRoot" in grant and "PgRoot" in grant
    assert 'Join-Path $WorkspaceRoot "MDORM-DEV"' not in grant
    assert grant.index("Remove-Item Env:MDORM_PG_SUPER_PASSWORD") < grant.index("Invoke-MdrmNative -FilePath $venvPython")
    assert grant.index("attest_sql") < grant.index("$bootstrapPw = $null") < grant.index('"alembic","-c",$alembicIni,"upgrade","head"')
    assert "current_setting('data_directory')" not in grant
    assert "pg_read_all_settings" not in grant
    assert grant.index("try {") < grant.index("Import-MdrmSecretEnv -Path $secretFile")
    assert "OnayIlkKurulum" in grant
    assert "Restore-MdrmCallerEnv" in grant
    assert "Invoke-MdrmPathGuard" in start
    assert "Invoke-MdrmPathGuard" in rollback
    assert "$pgStatus -eq 0" in start
    assert "IncludePostgres" in stop
    assert "LegacyTransition" in stop
    assert "ToFileTimeUtc" in stop
    assert "plan_migration_connection" in grant
    assert "eklenen.txt" in overlay
    assert "degisen.txt" in overlay
    assert "eklenen.txt" in rollback
    for text in (start, stop, grant, overlay, rollback):
        assert "10676" not in text
        assert "2672" not in text
        assert "7612" not in text
