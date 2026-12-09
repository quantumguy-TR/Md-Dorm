"""Taşınabilir PostgreSQL kurulumunun devam kararı. Yazma yapmaz."""

from __future__ import annotations

import argparse
import sys

from mdorm.pg_artifact import sha256_matches


def _result(**flags: bool | str) -> dict:
    base = {
        "uygun": True,
        "kod": "TAMAM",
        "mesaj": "Devam edilebilir.",
        "create_incoming": False,
        "reuse_zip": False,
        "download_zip": False,
        "copy_archive": False,
        "fetch_official": False,
        "remove_own_unpack": False,
        "extract": False,
        "initdb": False,
    }
    base.update(flags)
    return base


def _fail(kod: str, mesaj: str) -> dict:
    result = _result(uygun=False, kod=kod, mesaj=mesaj)
    return result


def unpack_is_foreign(entries: list[str] | None) -> bool:
    if not entries:
        return False
    for name in entries:
        text = str(name).replace("/", "\\").lstrip("\\")
        if not text or text.startswith("..") or "\\.." in text or text.startswith("pgsql\\.."):
            return True
        if text != "pgsql" and not text.startswith("pgsql\\"):
            return True
    return False


def plan_pg_bootstrap(
    *,
    incoming_exists: bool,
    incoming_is_directory: bool,
    incoming_reparse: bool,
    zip_exists: bool,
    zip_sha256: str | None,
    official_sha256: str | None,
    pgdata_exists: bool,
    secrets_exists: bool,
    pgsql_exists: bool,
    unpack_exists: bool,
    unpack_entries: list[str] | None,
    allow_download: bool,
    archive_supplied: bool,
) -> dict:
    if incoming_reparse or (incoming_exists and not incoming_is_directory):
        return _fail("INCOMING", "incoming klasörü kullanılamaz. İçindeki dosyaya dokunulmadı.")
    if secrets_exists:
        return _fail("SIR_VAR", "Sırlar var. Üzerine yazılmadı.")
    if pgdata_exists:
        return _fail("PGDATA_VAR", "pgdata var. Üzerine yazılmadı.")
    if pgsql_exists:
        return _fail("PGSQL_VAR", "pgsql var. Üzerine yazılmadı.")
    if unpack_exists and unpack_is_foreign(unpack_entries):
        return _fail("UNPACK_YABANCI", "pgsql-unpack beklenmeyen dosya içeriyor. Silinmedi.")
    if zip_exists and not sha256_matches(zip_sha256 or ""):
        return _fail("ARSIV_OZET", "Var olan arşivin SHA-256 özü sabit özete eşit değil. Dosya değiştirilmedi.")
    if not official_sha256:
        download = (not zip_exists) and allow_download and not archive_supplied
        copy_archive = (not zip_exists) and archive_supplied and not allow_download
        if not zip_exists and allow_download and archive_supplied:
            return _fail("KAYNAK_CELISKISI", "İndirme ve yerel arşiv birlikte verilmez.")
        if not zip_exists and not download and not copy_archive:
            return _fail("ARSIV_YOK", "Doğrulanmış arşiv yok. Otomatik indirme kapalı.")
        return _result(
            kod="RESMI_OZET_GEREKLI",
            mesaj="Yerel durum uygun. Resmi .sha256 okunacak. Tamamlanmış arşiv yeniden indirilmez.",
            create_incoming=not incoming_exists,
            reuse_zip=bool(zip_exists),
            download_zip=download,
            copy_archive=copy_archive,
            fetch_official=True,
        )
    if not sha256_matches(official_sha256):
        return _fail("RESMI_OZET", "Yayımlanan .sha256 sabit özete eşit değil. Arşiv açılmadı.")
    if zip_exists:
        return _result(
            mesaj="Doğrulanmış arşiv yeniden kullanılacak.",
            create_incoming=not incoming_exists,
            reuse_zip=True,
            remove_own_unpack=bool(unpack_exists),
            extract=True,
            initdb=True,
        )
    if allow_download and archive_supplied:
        return _fail("KAYNAK_CELISKISI", "İndirme ve yerel arşiv birlikte verilmez.")
    if not allow_download and not archive_supplied:
        return _fail("ARSIV_YOK", "Doğrulanmış arşiv yok. Otomatik indirme kapalı.")
    return _result(
        create_incoming=not incoming_exists,
        download_zip=allow_download,
        copy_archive=archive_supplied and not allow_download,
        remove_own_unpack=bool(unpack_exists),
        extract=True,
        initdb=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mdorm.pg_bootstrap")
    parser.add_argument("command", choices=("plan",))
    args = parser.parse_args(argv)
    from mdorm.machine_io import read_json_stdin

    facts = read_json_stdin()
    entries = facts.get("unpack_entries") or []
    if isinstance(entries, str):
        entries = [entries]
    report = plan_pg_bootstrap(
        incoming_exists=bool(facts.get("incoming_exists")),
        incoming_is_directory=bool(facts.get("incoming_is_directory")),
        incoming_reparse=bool(facts.get("incoming_reparse")),
        zip_exists=bool(facts.get("zip_exists")),
        zip_sha256=facts.get("zip_sha256") or "",
        official_sha256=facts.get("official_sha256") or "",
        pgdata_exists=bool(facts.get("pgdata_exists")),
        secrets_exists=bool(facts.get("secrets_exists")),
        pgsql_exists=bool(facts.get("pgsql_exists")),
        unpack_exists=bool(facts.get("unpack_exists")),
        unpack_entries=entries,
        allow_download=bool(facts.get("allow_download")),
        archive_supplied=bool(facts.get("archive_supplied")),
    )
    from mdorm.machine_io import write_json

    write_json(report)
    return 0 if report["uygun"] else 2


if __name__ == "__main__":
    sys.exit(main())
