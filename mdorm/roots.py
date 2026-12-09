"""Ayrı runtime kökü ve mevcut PostgreSQL kökü.

Runtime kod, sanal ortam ve süreç metadata'sıdır. PG kökü yalnız araç,
gerçek pgdata ve sır dosyası içindir. İkisi aynı, iç içe veya belirsizse
yazılmaz. Junction ve sahte metadata kabul edilmez.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

from mdorm.install_policy import PolicyError, normalize_windows_path
from mdorm.tool_pin import verify_tool_package

_COPY = re.compile(r"^mdorm_restore_[a-z0-9_]{1,24}$")
_REFUSED_APP_PORTS = frozenset({80, 443, 8000, 8800})
_ADMIN_ENV = frozenset(
    {
        "PGPASSWORD",
        "MDORM_PG_SUPER_PASSWORD",
        "MDORM_DATABASE_URL_OWNER",
        "MDORM_DB_OWNER_PASSWORD",
        "MDORM_DB_APP_PASSWORD",
        "MDORM_BACKUP_KEY",
        "MDORM_BACKUP_IN",
        "MDORM_BACKUP_OUT",
        "MDORM_MIGRATION_MODE",
        "MDORM_MIGRATION_DATABASE",
        "MDORM_MIGRATION_PORT",
        "MDORM_MIGRATION_DATA_DIRECTORY",
        "MDORM_RETARGET_DATABASE",
    }
)
_APP_KEYS = (
    "MDORM_ENV",
    "MDORM_ALLOW_SYNTHETIC_OIDC",
    "MDORM_HOST",
    "MDORM_BIND_NON_LOOPBACK",
    "MDORM_LOGO_WRITE_ENABLED",
    "MDORM_EXTERNAL_LIVE_CALLS",
)


def _fail(kod: str, mesaj: str) -> dict:
    return {"uygun": False, "kod": kod, "mesaj": mesaj, "runtime_root": None, "pg_root": None}


def normalize_root(raw: str) -> str:
    text = str(raw or "").strip()
    if re.match(r"^[A-Za-z]:[\\/]", text) or text.startswith("\\\\") or text.startswith("//"):
        return normalize_windows_path(text)
    if not text.startswith("/"):
        raise PolicyError("YOL_MUTLAK", "Kök mutlak olmalıdır. Varsayılan kök yok.")
    if "\x00" in text or "\\" in text:
        raise PolicyError("YOL_YASAK", "Kök boş bayt veya karışık ayırıcı içeriyor.")
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise PolicyError("YOL_TRAVERSAL", "Kök sürücü veya dosya sisteminin dışına çıkar.")
            parts.pop()
            continue
        if re.search(r"~\d", part):
            raise PolicyError("KISA_AD", "Kısa ad veya tilde takma adı kabul edilmez.")
        parts.append(part)
    if not parts:
        raise PolicyError("YOL_KISA", "Kök dosya sistemi kökü olamaz.")
    return "/" + "/".join(parts)


def _key(path: str) -> str:
    return normalize_root(path).casefold()


def _sep(path: str) -> str:
    return "\\" if re.match(r"^[A-Za-z]:\\", path) else "/"


def _child(parent: str, name: str) -> str:
    return parent.rstrip("\\/") + _sep(parent) + name


def _nested(parent: str, child: str) -> bool:
    return _key(child).startswith(_key(parent).rstrip("\\/") + _sep(parent))


def _as_chain(value) -> list:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return value
    return []


def _chain_reparse(chain) -> bool:
    return any(bool(item.get("reparse")) for item in _as_chain(chain) if isinstance(item, dict))


def _cluster_flag(root: str, name: str, supplied) -> bool:
    root_path = Path(root)
    child = Path(_child(root, name))
    if root_path.exists():
        local = child.is_dir() and not child.is_symlink()
        if supplied is not None and bool(supplied) != local:
            raise PolicyError("KOK", "Bildirilen küme izi diskle çelişiyor. Varsayılan kabul edilmedi.")
        return local
    if supplied is None:
        raise PolicyError("KOK", "Küme izi doğrulanmadı. Eksik bayrak yazılmaz.")
    return bool(supplied)


def plan_split_roots(facts: dict) -> dict:
    """Runtime ve PG kökünü birlikte ister. Yazma yapmaz. Dış araç burada kabul edilmez."""
    return _layout(facts, external_tool=False)


def _layout_paths(runtime: str, pg: str, *, kod: str, mesaj: str) -> dict:
    return {
        "uygun": True,
        "kod": kod,
        "mesaj": mesaj,
        "modul": "",
        "runtime_root": runtime,
        "pg_root": pg,
        "pgdata": _child(pg, "pgdata"),
        "secret_file": _child(_child(pg, "secrets"), "mdorm-dev.env"),
        "python": _child(_child(_child(runtime, ".venv"), "Scripts"), "python.exe"),
        "psql": _child(_child(_child(pg, "pgsql"), "bin"), "psql.exe"),
        "pg_dump": _child(_child(_child(pg, "pgsql"), "bin"), "pg_dump.exe"),
        "pg_restore": _child(_child(_child(pg, "pgsql"), "bin"), "pg_restore.exe"),
        "pg_ctl": _child(_child(_child(pg, "pgsql"), "bin"), "pg_ctl.exe"),
        "attest_sql": _child(_child(_child(runtime, "deploy"), "sql"), "03_cluster_attest.sql"),
        "grant_sql": _child(_child(_child(runtime, "deploy"), "sql"), "02_grant_app.sql"),
        "run_dir": _child(runtime, "run"),
        "backup_dir": _child(runtime, "backup"),
        "manifest": _child(runtime, "install-manifest.json"),
        "pg_yazilir": False,
    }


def plan_upgrade_roots(facts: dict) -> dict:
    """Yerinde yükseltme. Betik paket kökünden de çalışır. Canlı tek klasör kabul edilir."""
    try:
        runtime = normalize_root(str(facts.get("runtime_root") or ""))
        pg = normalize_root(str(facts.get("pg_root") or ""))
        script = normalize_root(str(facts.get("script_root") or runtime))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    runtime_chain = _as_chain(facts.get("runtime_chain"))
    pg_chain = _as_chain(facts.get("pg_chain"))
    if not runtime_chain or not pg_chain:
        return _fail("YOL", "Kök ata zinciri yok. İşlem yok.")
    if _chain_reparse(runtime_chain) or _chain_reparse(pg_chain):
        return _fail("REPARSE", "Kök veya üst dizini yeniden ayrıştırma noktası. Junction kabul edilmez.")
    try:
        pg_data = _cluster_flag(pg, "pgdata", facts.get("pg_has_pgdata"))
        pg_bin = _cluster_flag(pg, "pgsql", facts.get("pg_has_pgsql"))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    if not pg_data or not pg_bin:
        return _fail("KUME", "PG kökünde doğrulanmış pgdata ve pgsql yok. Yeni küme kurulmaz.")
    pgdata = _child(pg, "pgdata")
    pgsql = _child(pg, "pgsql")
    if _key(script) != _key(runtime):
        if _key(script) == _key(pgdata) or _nested(pgdata, script) or _key(script) == _key(pgsql) or _nested(pgsql, script):
            return _fail("KOD", "Betik pgdata veya pgsql içinden çalışamaz.")
        if _key(runtime) != _key(pg) and (_key(script) == _key(pg) or _nested(pg, script) or _nested(script, pg)):
            return _fail("KOD", "Betik PG köküyle iç içe. Paket kökü ayrı durmalıdır.")
    if _key(runtime) == _key(pg):
        return _layout_paths(runtime, pg, kod="YERINDE", mesaj="Canlı kurulum tek klasör. Paket kökünden yükseltme bu klasöre yazılır. pgdata ve pgsql dosyası kaplanmaz.")
    delegated = dict(facts)
    delegated["script_root"] = runtime
    layout = plan_split_roots(delegated)
    if not layout["uygun"]:
        return layout
    if _key(script) != _key(runtime):
        layout = dict(layout)
        layout["paket_kok"] = script
        layout["kod"] = "YERINDE"
        layout["mesaj"] = "Paket kökünden yerinde yükseltme. Runtime kodu kaplamadan sonra yüklenir."
    return layout


def plan_upgrade_write(facts: dict) -> dict:
    """Yerinde yedek ve kaplama. pgdata ve pgsql dizinine yazılmaz."""
    layout = plan_upgrade_roots(facts)
    if not layout["uygun"]:
        return layout
    try:
        target = normalize_root(str(facts.get("path") or ""))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    runtime = layout["runtime_root"]
    pgdata = layout["pgdata"]
    pgsql = _child(layout["pg_root"], "pgsql")
    if _key(target) == _key(pgdata) or _nested(pgdata, target) or _key(target) == _key(pgsql) or _nested(pgsql, target):
        return _fail("YAZMA", "pgdata ve pgsql dizinine dosya yazılmaz.")
    if _key(target) != _key(runtime) and not _nested(runtime, target):
        return _fail("YAZMA", "Yazma kurulum kökünün dışında.")
    return {"uygun": True, "kod": "YAZMA", "mesaj": target, "path": target}


def plan_stop_recovery(facts: dict) -> dict:
    """Yalnız dış stage durdurması. Başlatma ve göç bu yolu kullanamaz."""
    if str(facts.get("amac") or "") != "durdur":
        return _fail("KOD", "Dış araç yalnız durdurma planında kullanılır. Runtime koduna düşülmedi.")
    return _layout(facts, external_tool=True)


def _layout(facts: dict, *, external_tool: bool) -> dict:
    try:
        runtime = normalize_root(str(facts.get("runtime_root") or ""))
        pg = normalize_root(str(facts.get("pg_root") or ""))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    env_runtime = str(facts.get("env_runtime_root") or "")
    env_pg = str(facts.get("env_pg_root") or "")
    try:
        if env_runtime and _key(env_runtime) != _key(runtime):
            return _fail("ORTAM", "MDORM_RUNTIME_ROOT parametreyle çelişiyor. Yazılmadı.")
        if env_pg and _key(env_pg) != _key(pg):
            return _fail("ORTAM", "MDORM_PG_ROOT parametreyle çelişiyor. Yazılmadı.")
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    if _key(runtime) == _key(pg):
        return _fail("KOK", "Runtime kökü ile PG kökü aynı. Canlı dosyaya yazılmaz.")
    if _nested(runtime, pg) or _nested(pg, runtime):
        return _fail("KOK", "Runtime kökü ile PG kökü iç içe. Yazılmadı.")
    runtime_chain = _as_chain(facts.get("runtime_chain"))
    pg_chain = _as_chain(facts.get("pg_chain"))
    if not runtime_chain or not pg_chain:
        return _fail("YOL", "Kök ata zinciri yok. İşlem yok.")
    if _chain_reparse(runtime_chain) or _chain_reparse(pg_chain):
        return _fail("REPARSE", "Kök veya üst dizini yeniden ayrıştırma noktası. Junction kabul edilmez.")
    if Path(runtime).is_symlink() or Path(pg).is_symlink():
        return _fail("REPARSE", "Kök sembolik bağ veya junction. Hedef çözülerek kullanılmaz.")
    script_root = str(facts.get("script_root") or "")
    if not external_tool:
        if script_root:
            try:
                if _key(script_root) != _key(runtime):
                    return _fail("KOD", "Betik runtime kökünden çalışmıyor. Canlı kod yüklenmez.")
            except PolicyError as exc:
                return _fail(exc.kod, exc.mesaj)
    else:
        try:
            if not script_root:
                return _fail("KOD", "Araç kökü yok. Runtime koduna düşülmedi.")
            tool = normalize_root(script_root)
            if _key(tool) == _key(runtime):
                return _fail("KOD", "Araç kökü runtime ile aynı. Dış durdurma açılmaz.")
            if _key(tool) == _key(pg) or _nested(tool, runtime) or _nested(runtime, tool) or _nested(tool, pg) or _nested(pg, tool):
                return _fail("KOD", "Araç kökü runtime veya PG köküyle iç içe. Durdurulmadı.")
        except PolicyError as exc:
            return _fail(exc.kod, exc.mesaj)
        tool_chain = _as_chain(facts.get("tool_chain"))
        if not tool_chain:
            return _fail("YOL", "Araç kökünün ata zinciri yok. Durdurulmadı.")
        if _chain_reparse(tool_chain) or Path(tool).is_symlink():
            return _fail("REPARSE", "Araç kökü veya üst dizini yeniden ayrıştırma noktası. Durdurulmadı.")
        try:
            if _cluster_flag(tool, "pgdata", facts.get("tool_has_pgdata")) or _cluster_flag(tool, "pgsql", facts.get("tool_has_pgsql")):
                return _fail("KOK", "Araç kökünde pgdata veya pgsql var. Sahte küme kabul edilmez.")
        except PolicyError as exc:
            return _fail(exc.kod, exc.mesaj)
        manifest_root = str(facts.get("manifest_root") or "")
        try:
            if not manifest_root or _key(manifest_root) != _key(runtime):
                return _fail("MANIFEST", "Manifest kökü runtime kökü değil. Durdurulmadı.")
        except PolicyError as exc:
            return _fail(exc.kod, exc.mesaj)
        try:
            manifest_port = int(facts.get("manifest_port"))
        except (TypeError, ValueError):
            return _fail("PORT", "Manifest portu yok. Durdurulmadı.")
        if manifest_port in {80, 443, 8000, 8800} or manifest_port < 1 or manifest_port > 65535:
            return _fail("PORT", "Manifest portu durdurma hedefi değil.")
        expected_python = _child(_child(_child(runtime, ".venv"), "Scripts"), "python.exe")
        given_python = str(facts.get("runtime_python") or "")
        try:
            if not given_python or _key(given_python) != _key(expected_python):
                return _fail("VENV", "Runtime Python yalnız kurulum .venv python.exe olabilir. Yabancı ortam kabul edilmez.")
        except PolicyError as exc:
            return _fail(exc.kod, exc.mesaj)
        if Path(given_python).is_symlink():
            return _fail("REPARSE", "Runtime Python yeniden ayrıştırma noktası. Durdurulmadı.")
        mismatch = verify_tool_package(Path(tool))
        if mismatch:
            return _fail("OZET", mismatch)
    try:
        runtime_pg = _cluster_flag(runtime, "pgdata", facts.get("runtime_has_pgdata"))
        runtime_bin = _cluster_flag(runtime, "pgsql", facts.get("runtime_has_pgsql"))
        pg_data = _cluster_flag(pg, "pgdata", facts.get("pg_has_pgdata"))
        pg_bin = _cluster_flag(pg, "pgsql", facts.get("pg_has_pgsql"))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    if runtime_pg or runtime_bin:
        return _fail("KOK", "Runtime kökü PostgreSQL proje kökü. Metadata oraya yazılmaz.")
    if not pg_data or not pg_bin:
        return _fail("KUME", "PG kökünde doğrulanmış pgdata ve pgsql yok. Yeni küme kurulmaz.")
    pgdata = _child(pg, "pgdata")
    claimed = str(facts.get("expected_data_directory") or "")
    if claimed:
        try:
            if _key(claimed) != _key(pgdata):
                return _fail("KUME", "Beklenen data_directory PG kökünün pgdata yolu değil.")
        except PolicyError as exc:
            return _fail(exc.kod, exc.mesaj)
    return {
        "uygun": True,
        "kod": "DURDURMA" if external_tool else "AYRIK",
        "mesaj": "Dış araç yalnız durdurmayı yükler." if external_tool else "Runtime ve PG kökü ayrıldı. Metadata yalnız runtime köküne yazılır.",
        "modul": str(Path(__file__).resolve()) if external_tool else "",
        "runtime_root": runtime,
        "pg_root": pg,
        "pgdata": pgdata,
        "secret_file": _child(_child(pg, "secrets"), "mdorm-dev.env"),
        "python": _child(_child(_child(runtime, ".venv"), "Scripts"), "python.exe"),
        "psql": _child(_child(_child(pg, "pgsql"), "bin"), "psql.exe"),
        "pg_dump": _child(_child(_child(pg, "pgsql"), "bin"), "pg_dump.exe"),
        "pg_restore": _child(_child(_child(pg, "pgsql"), "bin"), "pg_restore.exe"),
        "pg_ctl": _child(_child(_child(pg, "pgsql"), "bin"), "pg_ctl.exe"),
        "attest_sql": _child(_child(_child(runtime, "deploy"), "sql"), "03_cluster_attest.sql"),
        "grant_sql": _child(_child(_child(runtime, "deploy"), "sql"), "02_grant_app.sql"),
        "run_dir": _child(runtime, "run"),
        "backup_dir": _child(runtime, "backup"),
        "manifest": _child(runtime, "install-manifest.json"),
        "pg_yazilir": False,
    }


def plan_stop_path(facts: dict) -> dict:
    """Dış durdurmanın PG veri yolu kontrolü. Başlatma kapısını gevşetmez."""
    if str(facts.get("amac") or "") != "durdur":
        return _fail("KOD", "Yol kapısı dış durdurma dışında açılmaz.")
    chain = _as_chain(facts.get("chain"))
    if not chain:
        return _fail("YOL", "Ata zinciri yok. İşlem yok.")
    if not any(bool(item.get("exists")) for item in chain if isinstance(item, dict)):
        return _fail("YOL", "Varolan üst dizin taranmadı. İşlem yok.")
    if _chain_reparse(chain):
        return _fail("REPARSE", "Yol veya üst dizini yeniden ayrıştırma noktası. İşlem yok.")
    try:
        path = normalize_root(str(facts.get("path") or ""))
        root = normalize_root(str(facts.get("root") or ""))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    if _key(path) != _key(root) and not _nested(root, path):
        return _fail("KARDEŞ", "Yol kurulum kökünün kardeşi. İşlem yok.")
    return {"uygun": True, "kod": "YOL", "mesaj": path, "pg_yazilir": False}


def plan_runtime_write(facts: dict) -> dict:
    layout = plan_split_roots(facts)
    if not layout["uygun"]:
        return layout
    try:
        target = normalize_root(str(facts.get("path") or ""))
    except PolicyError as exc:
        return _fail(exc.kod, exc.mesaj)
    runtime = layout["runtime_root"]
    pg = layout["pg_root"]
    if _key(target) == _key(pg) or _nested(pg, target):
        return _fail("YAZMA", "PG köküne runtime dosyası yazılmaz.")
    if not _nested(runtime, target):
        return _fail("YAZMA", "Yazma runtime kökünün dışında.")
    return {"uygun": True, "kod": "YAZMA", "mesaj": target, "path": target}


_CONF_PORT = re.compile(r"^\s*port\s*=\s*(\d+)\b", re.IGNORECASE)
_LIBPQ_KEYS = frozenset(
    {
        "PGHOST",
        "PGHOSTADDR",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
        "PGPASSFILE",
        "PGSERVICE",
        "PGSERVICEFILE",
        "PGOPTIONS",
        "PGAPPNAME",
        "PGSSLMODE",
        "PGSYSCONFDIR",
    }
)


def read_cluster_port(conf_text: str) -> dict:
    """postgresql.conf içindeki son açık port. Kalıtsal PGPORT okunmaz."""
    found = None
    for raw in str(conf_text or "").splitlines():
        line = raw.split("#", 1)[0]
        match = _CONF_PORT.match(line)
        if not match:
            continue
        value = int(match.group(1))
        if value < 1 or value > 65535:
            return _fail("PORT", "PG kökünün portu geçersiz. Kalıtsal PGPORT kullanılmadı.")
        found = value
    if found is None:
        return _fail("PORT", "PG kökünün postgresql.conf portu yok. Kalıtsal PGPORT kullanılmadı.")
    return {"uygun": True, "kod": "PORT", "mesaj": "Port PG kökünden okundu.", "port": found}


def scrub_libpq_env(inherited: dict, pg_port: int) -> dict:
    """Alt süreç ortamı. Kullanıcı veya makine ortamına yazılmaz."""
    port = int(pg_port)
    if port < 1 or port > 65535:
        return _fail("PORT", "Alt süreç portu geçersiz.")
    clean = {str(key): str(value) for key, value in inherited.items() if str(key) not in _LIBPQ_KEYS}
    clean["PGHOST"] = "127.0.0.1"
    clean["PGPORT"] = str(port)
    return {"uygun": True, "kod": "ORTAM", "mesaj": "Libpq kalıtımı yalnız bu süreçte ezildi.", "env": clean}


def app_runtime_env(
    source: dict,
    database: str,
    port: int,
    pg_port: int,
    manifest: dict | None = None,
    runtime_root: str = "",
) -> dict:
    """Uygulama sürecine yalnız dar bağlantı gider. Admin sırı taşınmaz.

    8741 ve mdorm_dev yalnız yerinde yükseltme manifestosu doğrulanırsa açılır.
    Manifesto yoksa eski ret aynen durur.
    """
    from mdorm.yerinde import LIVE_DATABASE, LIVE_PORT, ONAY_METNI, uygulama_portu, yerinde_manifest_allows

    live = yerinde_manifest_allows(manifest, runtime_root)
    isolated = uygulama_portu(manifest if isinstance(manifest, dict) else None, canli=False, pg_port=int(pg_port))
    isolated_ok = (
        isolated.get("uygun") is True
        and isolated.get("port") == int(port)
        and str(database or "") == LIVE_DATABASE
        and isinstance(manifest, dict)
        and manifest.get("yerinde_yukseltme") is True
        and manifest.get("yerinde_onay") == ONAY_METNI
        and manifest.get("veritabani") == LIVE_DATABASE
    )
    if int(port) in _REFUSED_APP_PORTS or int(port) == int(pg_port) or int(port) < 1 or int(port) > 65535:
        return _fail("PORT", "API portu PostgreSQL veya ayrılmış port olamaz.")
    if int(port) == LIVE_PORT or str(database or "") == LIVE_DATABASE:
        if not ((live and int(port) == LIVE_PORT and str(database or "") == LIVE_DATABASE) or isolated_ok):
            if not _COPY.fullmatch(str(database or "")):
                return _fail("HEDEF", "Yeni runtime yalnız seçilen mdorm_restore_ veritabanına bağlanır.")
            return _fail("PORT", "Bu port kullanılamaz.")
    elif not _COPY.fullmatch(str(database or "")):
        return _fail("HEDEF", "Yeni runtime yalnız seçilen mdorm_restore_ veritabanına bağlanır.")
    url = str(source.get("MDORM_DATABASE_URL") or "")
    from mdorm.cutover import parse_owner_url, retarget_owner_url

    try:
        parsed = parse_owner_url(url)
        retargeted = retarget_owner_url(url, database)
        parse_owner_url(retargeted)
    except Exception:
        return _fail("BAGLANTI", "Uygulama bağlantısı hedefe çevrilemedi. Admin sırı taşınmadı.")
    user = urlparse(url.replace("postgresql+psycopg://", "postgresql://", 1)).username or ""
    if user in {"mdorm_bootstrap", "mdorm_owner", "postgres"}:
        return _fail("YETKI", "Uygulama runtime'ı admin veya sahip bağlantısı almaz.")
    if parsed["port"] != int(pg_port):
        return _fail("PORT", "Uygulama bağlantısının portu PG kökünün portu değil.")
    clean = {
        "MDORM_DATABASE_URL": retargeted,
        "MDORM_PORT": str(port),
        "MDORM_HOST": "127.0.0.1",
    }
    for key in _APP_KEYS:
        if key in source and key not in _ADMIN_ENV:
            clean[key] = str(source[key])
    for key in _ADMIN_ENV:
        if key in clean:
            return _fail("SIR", "Uygulama ortamına admin sırı konmaz.")
    ag = manifest.get("ag") if isinstance(manifest, dict) else None
    if isinstance(ag, dict) and ag.get("acik") is True:
        from mdorm.ag import plan_ag_ac

        plan = plan_ag_ac(
            manifest,
            str(ag.get("dinleme") or ""),
            ag.get("izinli_ag") or [],
            kimlik=ag.get("kimlik") == "mdm",
            https=ag.get("https") is True,
            program=str(ag.get("program") or ""),
            sifir_ag=ag.get("sifir_ag") is True,
        )
        if not plan["uygun"] or not ag.get("sertifika") or not ag.get("anahtar"):
            return _fail("KAPALI", "Ağ açıklığı kimlik doğrulama ve HTTPS olmadan açılmaz.")
        clean["MDORM_HOST"] = plan["dinleme"]
        clean["MDORM_BIND_NON_LOOPBACK"] = "1"
        clean["MDORM_AUTH_LOCAL"] = "1"
        clean["MDORM_HTTPS_ENABLED"] = "1"
        clean["MDORM_NETWORK_OPEN"] = "1"
        clean["MDORM_ALLOW_SYNTHETIC_OIDC"] = "0"
        clean["MDORM_TLS_CERT"] = str(ag["sertifika"])
        clean["MDORM_TLS_KEY"] = str(ag["anahtar"])
    return {"uygun": True, "kod": "UYGULAMA", "mesaj": "Uygulama ortamı dar bağlantıyla sınırlandı.", "env": clean, "veritabani": database}


def main(argv: list[str] | None = None) -> int:
    import sys

    from mdorm.machine_io import read_json_stdin, write_json

    command = (argv or sys.argv[1:])[:1]
    name = command[0] if command else "plan"
    facts = read_json_stdin()
    if name == "plan":
        report = plan_split_roots(facts)
    elif name == "durdur":
        report = plan_stop_recovery(facts)
    elif name == "yol":
        report = plan_stop_path(facts)
    elif name == "write":
        report = plan_runtime_write(facts)
    elif name == "upgrade":
        report = plan_upgrade_roots(facts)
    elif name == "upgrade-write":
        report = plan_upgrade_write(facts)
    elif name == "app-env":
        report = app_runtime_env(
            facts.get("source") or {},
            str(facts.get("database") or ""),
            int(facts.get("port") or 0),
            int(facts.get("pg_port") or 0),
            facts.get("manifest") if isinstance(facts.get("manifest"), dict) else None,
            str(facts.get("runtime_root") or ""),
        )
    elif name == "pg-port":
        report = read_cluster_port(str(facts.get("conf") or ""))
    else:
        report = _fail("KOMUT", "Kök komutu yok.")
    write_json(report)
    return 0 if report.get("uygun") else 2


if __name__ == "__main__":
    import sys

    sys.exit(main())
