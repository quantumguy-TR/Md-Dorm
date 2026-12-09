"""Yerinde geri alma. Yedek boş bir veritabanına açılır, eşitlik tutarsa ad değişir.

Şifresiz döküm iş bitince üzerine yazılıp silinir. Eşit değilse canlı ad değişmez.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
from pathlib import Path

_TARGET = re.compile(r"^(mdorm_dev|mdorm_geri_[a-z0-9]{4,24})$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_OLD = re.compile(r"^mdorm_old_[0-9a-f]{6}$")
_SWAP = re.compile(r"^mdorm_swap_[0-9a-f]{6}$")
PLAIN_DUMP = "yerinde-geri.dump"
_BACKUP_PATH_ENV = ("MDORM_BACKUP_IN", "MDORM_BACKUP_OUT", "MDORM_BACKUP_KEY")
_SURE_PSQL = 60
_SURE_RESTORE = 600


class ZamanAsimi(RuntimeError):
    """Alt süreç zaman aşımı. Stdin beklemesi de bu yoldan kapanır."""
_COPY = re.compile(r"^COPY\s+(?:(?:public)\.)?(?:\"([^\"]+)\"|([A-Za-z_][A-Za-z0-9_]*))\s+\(", re.IGNORECASE)


def _fail(kod: str, mesaj: str) -> dict:
    return {"uygun": False, "kod": kod, "sonuc": "KALDI", "mesaj": mesaj, "sir_yok": True}


def _quote(name: str) -> str:
    if not (_IDENT.fullmatch(name) or re.fullmatch(r"[A-Za-z0-9_ \-]{1,63}", name or "")):
        raise ValueError("tablo")
    return '"' + name + '"'


def envanter_metni(satirlar: list[tuple[str, int]]) -> dict:
    tablolar = {name: int(count) for name, count in sorted(satirlar)}
    return {
        "tablolar": tablolar,
        "tablo_sayisi": len(tablolar),
        "satir_sayisi": sum(tablolar.values()),
    }


def karsilastir(beklenen: dict, gelen: dict) -> dict:
    esit = (
        beklenen.get("tablolar") == gelen.get("tablolar")
        and beklenen.get("tablo_sayisi") == gelen.get("tablo_sayisi")
        and beklenen.get("satir_sayisi") == gelen.get("satir_sayisi")
    )
    if esit:
        return {
            "uygun": True,
            "kod": "ESIT",
            "sonuc": "ESIT",
            "mesaj": "Tablo sayısı, satır sayısı ve tablo özetleri yedekle aynı.",
            "tablo_sayisi": gelen["tablo_sayisi"],
            "satir_sayisi": gelen["satir_sayisi"],
            "sir_yok": True,
        }
    return {
        "uygun": False,
        "kod": "KALDI",
        "sonuc": "KALDI",
        "mesaj": "Geri alınan veritabanı yedekle aynı değil. Canlı ad değiştirilmedi.",
        "tablo_sayisi": gelen.get("tablo_sayisi"),
        "satir_sayisi": gelen.get("satir_sayisi"),
        "beklenen_tablo": beklenen.get("tablo_sayisi"),
        "beklenen_satir": beklenen.get("satir_sayisi"),
        "sir_yok": True,
    }


def _calistir(cmd: list[str], *, timeout: float, env: dict | None = None, text: bool = True) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=text,
            env=env,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise ZamanAsimi("KALDI. Zaman aşımı. Alt süreç kapatıldı. Stdin beklenmedi.") from exc


def envanter_sql(text: str) -> dict:
    """COPY satırlarını sayar. Kişi alanı okunmaz, yalnız sayı tutulur."""
    counts: dict[str, int] = {}
    current: str | None = None
    for line in text.splitlines():
        if current is None:
            match = _COPY.match(line)
            if match:
                current = match.group(1) or match.group(2)
                counts.setdefault(current, 0)
            continue
        if line == "\\.":
            current = None
            continue
        counts[current] = counts.get(current, 0) + 1
    return envanter_metni(list(counts.items()))


def dokum_envanteri(pg_restore: str, dump_path: Path, zaman_asimi: int = _SURE_PSQL) -> dict:
    """Özel biçimli yedekten COPY satırlarını sayar. Kişi alanı okunmaz, yalnız sayı tutulur."""
    pg_restore = _paket_araci(pg_restore, "pg_restore")
    completed = _calistir([pg_restore, "-f", "-", str(dump_path)], timeout=zaman_asimi, text=False)
    if completed.returncode != 0:
        raise RuntimeError("pg_restore listeyi açamadı")
    text = completed.stdout.decode("utf-8", errors="replace")
    return envanter_sql(text)


def _paket_araci(path: str, ad: str) -> str:
    """pg_* ve psql paket içi tam yoldur. Göreli ad ve çıplak ad kabul edilmez."""
    text = str(path or "").strip()
    parts = text.replace("\\", "/").split("/")
    absolute = text.startswith("\\\\") or text.startswith("/") or (len(text) >= 3 and text[1] == ":" and text[2] in "\\/")
    if (not absolute) or any(part in {".", ".."} for part in parts):
        raise RuntimeError(f"{ad} paket içi tam yol ister. Göreli ad aranmaz. Çalışma dizini aday sayılmadı.")
    return text


def _run(cmd: list[str], env: dict, check: bool = True, timeout: float = _SURE_PSQL) -> subprocess.CompletedProcess[str]:
    completed = _calistir(cmd, timeout=timeout, env=env, text=True)
    if check and completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        tail = detail[-1].strip() if detail else ""
        if not tail or tail == "psql: error:":
            ad = Path(cmd[0]).name if cmd else "komut"
            ek = f"{ad} cikis {completed.returncode}"
            tail = f"{tail} {ek}".strip() if tail else ek
        raise RuntimeError(tail[:240])
    return completed


def _psql(prefix: list[str], psql: str, user: str, database: str, sql: str, env: dict, host: str | None, port: int | None) -> subprocess.CompletedProcess[str]:
    psql = _paket_araci(psql, "psql")
    cmd = list(prefix) + [psql, "-w", "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-At", "-c", sql]
    if host:
        cmd[len(prefix) + 1 : len(prefix) + 1] = ["-h", host, "-p", str(port)]
    return _run(cmd, env)


def oku_envanter(prefix: list[str], psql: str, user: str, database: str, env: dict, host: str | None, port: int | None) -> dict:
    listed = _psql(
        prefix,
        psql,
        user,
        database,
        "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY 1",
        env,
        host,
        port,
    )
    names = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    rows: list[tuple[str, int]] = []
    for name in names:
        counted = _psql(prefix, psql, user, database, f"SELECT count(*) FROM public.{_quote(name)}", env, host, port)
        rows.append((name, int(counted.stdout.strip() or "0")))
    return envanter_metni(rows)


def _shred(path: Path) -> None:
    if not path.is_file():
        return
    size = path.stat().st_size
    with path.open("r+b") as handle:
        left = size
        while left:
            chunk = min(left, 1024 * 1024)
            handle.write(b"\0" * chunk)
            left -= chunk
        handle.flush()
        os.fsync(handle.fileno())
    path.unlink()


def _izinli_uzanti(adlar: list[str] | None) -> list[str]:
    """Arşiv metni okunmaz. Yalnız çağıranın verdiği, izinli adlar kurulur."""
    from mdorm.acl import _IZINLI_UZANTI

    sonuc: list[str] = []
    for ad in adlar or []:
        if ad not in _IZINLI_UZANTI or not _IDENT.fullmatch(ad):
            raise RuntimeError("uzanti")
        if ad not in sonuc:
            sonuc.append(ad)
    return sonuc


def _zaman_asimi(value: object, default: int = _SURE_RESTORE) -> int:
    try:
        parsed = int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default
    if parsed < 1 or parsed > 7200:
        return default
    return parsed


def yerinde_geri(
    *,
    psql: str,
    pg_restore: str,
    dump_path: Path,
    database: str,
    host: str,
    port: int,
    super_user: str,
    owner_user: str,
    super_env: dict,
    owner_env: dict,
    super_prefix: list[str] | None = None,
    owner_prefix: list[str] | None = None,
    zaman_asimi: int = _SURE_RESTORE,
    uzantilar: list[str] | None = None,
) -> dict:
    """Temiz veritabanına yükler. pg_restore 0 değilse veya özet eşit değilse ad değişmez."""
    psql = _paket_araci(psql, "psql")
    pg_restore = _paket_araci(pg_restore, "pg_restore")
    if not _TARGET.fullmatch(database):
        return _fail("HEDEF", "Geri alma yalnız mdorm_dev içindir.")
    if not dump_path.is_file():
        return _fail("YEDEK", "Yedek dosyası yok. Canlı ad değiştirilmedi.")
    prefix_super = list(super_prefix or [])
    prefix_owner = list(owner_prefix or [])
    side = "mdorm_swap_" + secrets.token_hex(3)
    old = "mdorm_old_" + secrets.token_hex(3)
    list_path = dump_path.with_suffix(".list")
    created = False
    renamed = False
    try:
        _psql(
            prefix_super,
            psql,
            super_user,
            "postgres",
            (
                f"CREATE DATABASE {side} OWNER {owner_user} TEMPLATE template0 "
                "ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'"
            ),
            super_env,
            None if prefix_super else host,
            None if prefix_super else port,
        )
        created = True
        listed = _calistir([_paket_araci(pg_restore, "pg_restore"), "-w", "-l", str(dump_path)], timeout=zaman_asimi, text=True)
        if listed.returncode != 0:
            return _fail("RESTORE", "Yedek listesi okunamadı. Canlı ad değiştirilmedi.")
        if uzantilar is None:
            from mdorm.acl import _PAKET_UZANTI

            uzantilar = list(_PAKET_UZANTI)
        for extension in _izinli_uzanti(uzantilar):
            _psql(
                prefix_super,
                psql,
                super_user,
                side,
                f"CREATE EXTENSION IF NOT EXISTS {extension}",
                super_env,
                None if prefix_super else host,
                None if prefix_super else port,
            )
        from mdorm.restore_copy import filter_restore_list

        list_path.write_text(filter_restore_list(listed.stdout), encoding="utf-8")
        restored = _calistir(
            [
                pg_restore,
                "-w",
                "-h",
                host,
                "-p",
                str(port),
                "-U",
                owner_user,
                "-d",
                side,
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
                "-L",
                str(list_path),
                str(dump_path),
            ],
            timeout=zaman_asimi,
            env=owner_env,
            text=True,
        )
        log_path = dump_path.with_suffix(".restore.log")
        log_path.write_text((restored.stderr or "") + (restored.stdout or ""), encoding="utf-8")
        if restored.returncode != 0:
            return _fail("RESTORE", "pg_restore hata verdi. Günlük yerinde-geri.restore.log. Canlı ad değiştirilmedi ve uygulama başlatılmadı.")
        expected = dokum_envanteri(pg_restore, dump_path, zaman_asimi=zaman_asimi)
        actual = oku_envanter(prefix_owner, psql, owner_user, side, owner_env, host, port)
        compared = karsilastir(expected, actual)
        if compared["sonuc"] != "ESIT":
            return compared
        socket_host = None if prefix_super else host
        socket_port = None if prefix_super else port
        _psql(
            prefix_super,
            psql,
            super_user,
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
            f"'{database}' AND pid <> pg_backend_pid()",
            super_env,
            socket_host,
            socket_port,
        )
        _psql(prefix_super, psql, super_user, "postgres", f"ALTER DATABASE {database} RENAME TO {old}", super_env, socket_host, socket_port)
        renamed = True
        _psql(prefix_super, psql, super_user, "postgres", f"ALTER DATABASE {side} RENAME TO {database}", super_env, socket_host, socket_port)
        created = False
        _psql(
            prefix_super,
            psql,
            super_user,
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
            f"'{old}' AND pid <> pg_backend_pid()",
            super_env,
            socket_host,
            socket_port,
        )
        _psql(prefix_super, psql, super_user, "postgres", f"DROP DATABASE {old}", super_env, socket_host, socket_port)
        renamed = False
        return compared
    except RuntimeError as exc:
        if isinstance(exc, ZamanAsimi):
            return _fail("ZAMAN", "KALDI. Zaman aşımı. Alt süreç kapatıldı. Stdin beklenmedi.")
        if renamed:
            try:
                _psql(prefix_super, psql, super_user, "postgres", f"ALTER DATABASE {old} RENAME TO {database}", super_env, None if prefix_super else host, None if prefix_super else port)
            except RuntimeError:
                pass
        return _fail("RESTORE", f"Geri alma yarım kaldı. Canlı ad korunmaya çalışıldı. {exc}")
    finally:
        if created:
            try:
                _psql(
                    prefix_super,
                    psql,
                    super_user,
                    "postgres",
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
                    f"'{side}' AND pid <> pg_backend_pid()",
                    super_env,
                    None if prefix_super else host,
                    None if prefix_super else port,
                )
                _psql(prefix_super, psql, super_user, "postgres", f"DROP DATABASE IF EXISTS {side}", super_env, None if prefix_super else host, None if prefix_super else port)
            except RuntimeError:
                pass
        if list_path.is_file():
            _shred(list_path)


def esitle_yuklenmis(
    *,
    psql: str,
    sql_path: Path,
    side: str,
    database: str,
    host: str,
    port: int,
    super_user: str,
    owner_user: str,
    super_env: dict,
    owner_env: dict,
) -> dict:
    """Yüklenmiş takas veritabanını SQL dökümüyle karşılaştırır. Eşitse yalnız ürün adını değiştirir."""
    psql = _paket_araci(psql, "psql")
    if not _TARGET.fullmatch(database) or not _SWAP.fullmatch(side):
        return _fail("HEDEF", "Eşitleme yalnız mdorm_dev ve bu çalışmanın takas adıdır.")
    if host != "127.0.0.1" or port < 1 or port > 65535:
        return _fail("PORT", "Eşitleme yalnız 127.0.0.1 proje portuna bağlanır.")
    if not sql_path.is_file():
        return _fail("YEDEK", "Geri alma SQL dosyası yok. Canlı ad değiştirilmedi.")
    expected = envanter_sql(sql_path.read_text(encoding="utf-8", errors="replace"))
    actual = oku_envanter([], psql, owner_user, side, owner_env, host, port)
    compared = karsilastir(expected, actual)
    if compared["sonuc"] != "ESIT":
        return compared
    old = "mdorm_old_" + secrets.token_hex(3)
    renamed = False
    try:
        _psql(
            [],
            psql,
            super_user,
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
            f"'{database}' AND pid <> pg_backend_pid()",
            super_env,
            host,
            port,
        )
        _psql([], psql, super_user, "postgres", f"ALTER DATABASE {database} RENAME TO {old}", super_env, host, port)
        renamed = True
        _psql([], psql, super_user, "postgres", f"ALTER DATABASE {side} RENAME TO {database}", super_env, host, port)
        _psql(
            [],
            psql,
            super_user,
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
            f"'{old}' AND pid <> pg_backend_pid()",
            super_env,
            host,
            port,
        )
        _psql([], psql, super_user, "postgres", f"DROP DATABASE {old}", super_env, host, port)
        return compared
    except RuntimeError as exc:
        if renamed:
            try:
                _psql([], psql, super_user, "postgres", f"ALTER DATABASE {old} RENAME TO {database}", super_env, host, port)
            except RuntimeError:
                pass
        return _fail("RESTORE", f"Geri alma yarım kaldı. Canlı ad korunmaya çalışıldı. {exc}")


def kurtar_hedef(names: list[str]) -> dict:
    """İki ALTER arasında kalan adı canlı ada döndürür. Eski ad, takas adından önce gelir."""
    live = [name for name in names if name == "mdorm_dev"]
    olds = [name for name in names if _OLD.fullmatch(name)]
    swaps = [name for name in names if _SWAP.fullmatch(name)]
    if live:
        return {"uygun": True, "kod": "DURUR", "mesaj": "Canlı ad yerinde. Ad değiştirilmedi.", "kaynak": "", "sir_yok": True}
    kaynak = olds[0] if len(olds) == 1 else ""
    if not kaynak and not olds and len(swaps) == 1:
        kaynak = swaps[0]
    if not kaynak:
        return _fail("KURTAR", "Tek bir mdorm_old veya mdorm_swap yok. Canlı ad yazılmadı.")
    return {
        "uygun": True,
        "kod": "KURTAR",
        "mesaj": "Yarım ad değişimi canlı ada döner. Yabancı veritabanı silinmez.",
        "kaynak": kaynak,
        "sir_yok": True,
    }


def _decrypt_temp(source: Path, key: bytes, directory: Path) -> Path:
    from mdorm.backupcrypto import decrypt_file

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / PLAIN_DUMP
    path.write_bytes(b"")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    decrypt_file(source, path, key)
    return path


def _rol_ortami(password: str) -> dict:
    """Alt süreç ortamı. Yedek yolu ve anahtar taşınmaz."""
    return {name: value for name, value in os.environ.items() if name not in _BACKUP_PATH_ENV} | {"PGPASSWORD": password}


def uygula(facts: dict, key: bytes | None = None) -> dict:
    """Şifreli yedeği belleğe yakın geçici dosyada açar, eşitler, dosyayı siler."""
    if any("sifre" in str(key_name).lower() or "password" in str(key_name).lower() or str(key_name).lower().endswith("key") for key_name in facts):
        return _fail("SIR", "Geri alma gövdesi sır taşıyamaz.")
    for name in _BACKUP_PATH_ENV:
        os.environ.pop(name, None)
    super_password = os.environ.get("MDORM_PG_SUPER_PASSWORD") or ""
    owner_password = os.environ.get("MDORM_DB_OWNER_PASSWORD") or ""
    if key is None or len(key) != 32 or not super_password or not owner_password:
        return _fail("SIR", "Yedek anahtarı veya rol sırı yok. Anahtar yazdırılmadı.")
    dump_aes = Path(str(facts.get("dump_aes") or ""))
    backup_dir = Path(str(facts.get("backup_dir") or ""))
    plain: Path | None = None
    try:
        plain = _decrypt_temp(dump_aes, key, backup_dir)
        owner_env = _rol_ortami(owner_password)
        super_env = _rol_ortami(super_password)
        return yerinde_geri(
            psql=_paket_araci(str(facts.get("psql") or ""), "psql"),
            pg_restore=_paket_araci(str(facts.get("pg_restore") or ""), "pg_restore"),
            dump_path=plain,
            database=str(facts.get("database") or ""),
            host=str(facts.get("host") or "127.0.0.1"),
            port=int(facts.get("port") or 0),
            super_user=str(facts.get("super_user") or "mdorm_bootstrap"),
            owner_user=str(facts.get("owner_user") or "mdorm_owner"),
            super_env=super_env,
            owner_env=owner_env,
            zaman_asimi=_zaman_asimi(facts.get("zaman_asimi")),
        )
    except Exception as exc:
        return _fail("RESTORE", f"Geri alma açılmadı. {type(exc).__name__}")
    finally:
        if plain is not None and plain.is_file():
            try:
                _shred(plain)
            except OSError:
                pass


def kurtar(prefix: list[str], psql: str, user: str, env: dict, host: str | None, port: int | None) -> dict:
    listed = _psql(prefix, psql, user, "postgres", "SELECT datname FROM pg_database", env, host, port)
    names = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    decision = kurtar_hedef(names)
    if not decision["uygun"] or not decision.get("kaynak"):
        return decision
    kaynak = str(decision["kaynak"])
    socket_host = None if prefix else host
    socket_port = None if prefix else port
    _psql(
        prefix,
        psql,
        user,
        "postgres",
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = "
        f"'{kaynak}' AND pid <> pg_backend_pid()",
        env,
        socket_host,
        socket_port,
    )
    _psql(prefix, psql, user, "postgres", f"ALTER DATABASE {kaynak} RENAME TO mdorm_dev", env, socket_host, socket_port)
    return decision


def main(argv: list[str] | None = None) -> int:
    import json
    import sys

    from mdorm.machine_io import read_json_stdin, write_json

    command = (argv or sys.argv[1:])[:1]
    name = command[0] if command else ""
    if name == "kurtar":
        facts = read_json_stdin()
        env = os.environ.copy()
        env["PGPASSWORD"] = os.environ.get("MDORM_PG_SUPER_PASSWORD") or ""
        if not env["PGPASSWORD"]:
            write_json(_fail("SIR", "Bootstrap sırı yok. Anahtar yazdırılmadı."))
            return 1
        try:
            report = kurtar(
                [],
                _paket_araci(str(facts.get("psql") or ""), "psql"),
                str(facts.get("super_user") or "mdorm_bootstrap"),
                env,
                str(facts.get("host") or "127.0.0.1"),
                int(facts.get("port") or 0),
            )
        except RuntimeError as exc:
            report = _fail("KURTAR", str(exc)[:240])
        write_json(report)
        return 0 if report.get("uygun") else 1
    if name == "esitle":
        facts = read_json_stdin()
        if any("sifre" in str(key_name).lower() or "password" in str(key_name).lower() or str(key_name).lower().endswith("key") for key_name in facts):
            write_json(_fail("SIR", "Geri alma gövdesi sır taşıyamaz."))
            return 1
        super_password = os.environ.get("MDORM_PG_SUPER_PASSWORD") or ""
        owner_password = os.environ.get("MDORM_DB_OWNER_PASSWORD") or ""
        if not super_password or not owner_password:
            write_json(_fail("SIR", "Rol sırı yok. Anahtar yazdırılmadı."))
            return 1
        try:
            report = esitle_yuklenmis(
                psql=_paket_araci(str(facts.get("psql") or ""), "psql"),
                sql_path=Path(str(facts.get("sql_path") or "")),
                side=str(facts.get("side") or ""),
                database=str(facts.get("database") or ""),
                host=str(facts.get("host") or ""),
                port=int(facts.get("port") or 0),
                super_user=str(facts.get("super_user") or "mdorm_bootstrap"),
                owner_user=str(facts.get("owner_user") or "mdorm_owner"),
                super_env=_rol_ortami(super_password),
                owner_env=_rol_ortami(owner_password),
            )
        except Exception as exc:
            report = _fail("RESTORE", f"Geri alma eşitlenmedi. {type(exc).__name__}")
        write_json(report)
        return 0 if report.get("sonuc") == "ESIT" else 1
    if name != "uygula":
        write_json(_fail("KOMUT", "Geri alma komutu yok."))
        return 2
    blob = sys.stdin.buffer.read()
    if len(blob) < 33 or blob[32:33] != b"{":
        write_json(_fail("SIR", "Yedek anahtarı stdin ile gelmedi. Anahtar yazdırılmadı."))
        return 1
    try:
        facts = json.loads(blob[32:].decode("utf-8"))
    except json.JSONDecodeError:
        write_json(_fail("GIRDI", "Geri alma gövdesi okunamadı."))
        return 1
    os.environ.pop("MDORM_BACKUP_KEY", None)
    report = uygula(facts, key=blob[:32])
    write_json(report)
    if report.get("sonuc") != "ESIT":
        return 1
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
