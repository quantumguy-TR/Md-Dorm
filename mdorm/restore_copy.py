"""Kopya veritabanı planı. Canlı kümeye bağlanmaz.

mdorm_owner ve mdorm_app NOCREATEDB kalır. Yeni mdorm_restore_ veritabanını
yalnız doğrulanmış geri döngü proje kümesinde mdorm_bootstrap açar.
Admin sırı yoksa plan kapanır. Kalıcı yetki yükseltilmez.
"""

from __future__ import annotations

import argparse
import re

_COPY = re.compile(r"^mdorm_restore_[a-z0-9_]{1,24}$")
_PROTECTED = frozenset({"mdorm_dev", "mdorm_test", "postgres", "template0", "template1"})
_REFUSED_PORTS = frozenset({80, 443, 8000, 8800})
_EXTENSIONS = ("pg_trgm", "unaccent", "btree_gist", "pgcrypto")


def _fail(kod: str, mesaj: str) -> dict:
    return {
        "uygun": False,
        "kod": kod,
        "mesaj": mesaj,
        "olusturan": None,
        "yukleyen": None,
        "sql": None,
        "uzantilar": [],
        "yetki_yukseltme": False,
    }


def _win(path: str) -> str:
    return str(path or "").replace("/", "\\").rstrip("\\").casefold()


def plan_copy_create(facts: dict) -> dict:
    name = str(facts.get("copy_name") or "")
    if name in _PROTECTED or not _COPY.fullmatch(name):
        return _fail("AD", "Kopya adı yalnız yeni mdorm_restore_ veritabanı olabilir. Canlı ad yazılmaz.")
    host = str(facts.get("host") or "")
    if host != "127.0.0.1":
        return _fail("KUME", "Bağlantı yalnız 127.0.0.1 proje kümesidir. Başka konak yok.")
    try:
        port = int(facts.get("port"))
        project_port = int(facts.get("project_port"))
    except (TypeError, ValueError):
        return _fail("PORT", "Proje PostgreSQL portu yok. Kopya açılmadı.")
    if port in _REFUSED_PORTS or project_port in _REFUSED_PORTS or port != project_port:
        return _fail("PORT", "Port proje kümesinin kaydıyla aynı değil veya başka uygulamaya ait.")
    if str(facts.get("server_addr") or "") not in {"127.0.0.1", "127.0.0.1/32"}:
        return _fail("KUME", "Sunucu adresi geri döngü değil. Başka küme yok.")
    expected = _win(str(facts.get("expected_data_directory") or ""))
    actual = _win(str(facts.get("data_directory") or ""))
    pg = _win(str(facts.get("pg_root") or ""))
    runtime = _win(str(facts.get("runtime_root") or ""))
    if not pg or not runtime:
        return _fail("KOK", "Runtime kökü ve PG kökü birlikte verilmelidir. Varsayılan tek kök yok.")
    combined = pg == runtime
    if not combined and (pg.startswith(runtime + "\\") or runtime.startswith(pg + "\\")):
        return _fail("KOK", "Runtime kökü ile PG kökü aynı veya iç içe. Yazılmadı.")
    if not expected or not actual or actual != expected or expected != pg + "\\pgdata":
        return _fail("KUME", "data_directory proje pgdata yolu değil. Başka küme yok.")
    if not combined and expected.startswith(runtime + "\\"):
        return _fail("KOK", "Sandbox dizini küme kanıtı değildir.")
    if not bool(facts.get("bootstrap_password_present")):
        return _fail("ADMIN_YOK", "Proje bootstrap sırı yok. Kopya açılmadı. Yetki yükseltilmedi.")
    if str(facts.get("bootstrap_user") or "") != "mdorm_bootstrap":
        return _fail("ADMIN_YOK", "Bağlantı mdorm_bootstrap değil. Kopya açılmadı.")
    # PostgreSQL: OWNER başka rol ise süper kullanıcı veya o rolün mevcut üyesi gerekir.
    # CREATEDB tek başına 42501 verir. Üyelik veya süper kullanıcı bu planda eklenmez.
    can_assign_owner = bool(facts.get("bootstrap_super")) or (
        bool(facts.get("bootstrap_createdb")) and bool(facts.get("bootstrap_member_of_owner"))
    )
    if not can_assign_owner:
        return _fail(
            "YETKI",
            "OWNER mdorm_owner ataması için mevcut süper kullanıcı veya o rolün üyesi gerekir. CREATEDB tek başına yetmez. Rol yükseltilmedi.",
        )
    if bool(facts.get("owner_super")) or bool(facts.get("owner_createdb")) or bool(facts.get("owner_createrole")):
        return _fail("YETKI", "mdorm_owner dar yetkili olmalıdır. Kalıcı yetki yükseltilmez.")
    if bool(facts.get("app_super")) or bool(facts.get("app_createdb")) or bool(facts.get("app_createrole")):
        return _fail("YETKI", "mdorm_app dar yetkili olmalıdır. Kalıcı yetki yükseltilmez.")
    if bool(facts.get("database_exists")):
        return _fail("VAR", "Bu kopya adı zaten var. Üzerine yazılmaz.")
    sql = (
        f"CREATE DATABASE {name} OWNER mdorm_owner TEMPLATE template0 "
        "ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'"
    )
    if "mdorm_dev" in sql or "ALTER" in sql or "DROP" in sql:
        return _fail("SQL", "Kopya ifadesi canlı adı veya yetki değişimi taşır.")
    return {
        "uygun": True,
        "kod": "KOPYA",
        "mesaj": "Veritabanını mdorm_bootstrap açar. Yükleme mdorm_owner ile yapılır. Yetki yükseltilmez.",
        "olusturan": "mdorm_bootstrap",
        "yukleyen": "mdorm_owner",
        "sql": sql,
        "uzantilar": list(_EXTENSIONS),
        "yetki_yukseltme": False,
    }


def plan_copy_cleanup(facts: dict) -> dict:
    """Yalnız bu çalışmada açılan yeni kopya düşürülür. Canlı ad ve başka oturum yok."""
    name = str(facts.get("copy_name") or "")
    if not bool(facts.get("created_by_this_run")):
        return _fail("TEMIZLIK", "Bu çalışmada kopya açılmadı. Düşürme yok.")
    if name in _PROTECTED or not _COPY.fullmatch(name):
        return _fail("TEMIZLIK", "Canlı veya yabancı veritabanı düşürülmez.")
    terminate = (
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname = '{name}' AND pid <> pg_backend_pid()"
    )
    drop = f"DROP DATABASE {name}"
    if "mdorm_dev" in terminate or "mdorm_dev" in drop:
        return _fail("TEMIZLIK", "Temizlik ifadesi canlı adı taşıyor.")
    return {
        "uygun": True,
        "kod": "TEMIZLIK",
        "mesaj": "Yalnız bu kopyadaki oturumlar kapanır ve yalnız bu kopya düşürülür.",
        "terminate_sql": terminate,
        "drop_sql": drop,
        "korunan": ["mdorm_dev", "mdorm_test", "postgres"],
        "yetki_yukseltme": False,
        "olusturan": None,
        "yukleyen": None,
        "sql": None,
        "uzantilar": [],
    }


def cleanup_result(drop_exit: int, still_exists: bool) -> dict:
    if int(drop_exit) == 0 and not still_exists:
        return {
            "temizlendi": True,
            "kalan": False,
            "kod": "DUSURULDU",
            "mesaj": "Yeni kopya düşürüldü. Canlı veritabanı değişmedi.",
        }
    return {
        "temizlendi": False,
        "kalan": True,
        "kod": "KALDI",
        "mesaj": "Kopya düşürülemedi ve duruyor. Temizlenmiş sayılmaz. Canlı veritabanı değiştirilmedi.",
    }


_TOC = re.compile(r"^\d+;\s+\d+\s+\d+\s+(\S+)(?:\s+(.*))?$")


def _uzanti_satiri(body: str) -> bool:
    """Yalnız uzantı nesnesi. Adında EXTENSION geçen tablo durur."""
    eslesen = _TOC.match(body.strip())
    if not eslesen:
        return False
    tur = eslesen.group(1).upper()
    geri = eslesen.group(2) or ""
    if tur == "EXTENSION":
        return True
    return tur == "COMMENT" and re.search(r"\bEXTENSION\b", geri, re.IGNORECASE) is not None


def filter_restore_list(listing: str) -> str:
    """Uzantı satırları bootstrap tarafından kurulur. Sahip yüklemesinde tekrar edilmez."""
    kept = []
    for line in listing.splitlines():
        body = line.strip()
        if body.startswith(";"):
            kept.append(line)
            continue
        if _uzanti_satiri(body):
            continue
        kept.append(line)
    return "\n".join(kept) + ("\n" if kept else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mdorm.restore_copy")
    parser.add_argument("command", choices=("plan", "filter-list", "cleanup-plan"))
    args = parser.parse_args(argv)
    from mdorm.machine_io import read_json_stdin, write_json, write_text_utf8

    if args.command == "cleanup-plan":
        report = plan_copy_cleanup(read_json_stdin())
        write_json(report)
        return 0 if report["uygun"] else 2
    if args.command == "filter-list":
        import sys

        write_text_utf8(filter_restore_list(sys.stdin.read()))
        return 0
    report = plan_copy_create(read_json_stdin())
    write_json(report)
    return 0 if report["uygun"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
