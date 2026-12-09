"""Uygulama yetkisi. Tek liste deploy/sql/02_grant_app.sql gövdesidir.

Goc bu dosyayı göç başta olsa da yeniden çalıştırır. Ön kontrol eksik yetkiyi
500 üretmeden kapatır. DELETE bu listede yoktur.
"""

from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

_ROOT = Path(__file__).resolve().parents[1]
_GRANT_FILE = _ROOT / "deploy" / "sql" / "02_grant_app.sql"
_STATEMENT = re.compile(r"^GRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s+mdorm_app\s*;$", re.IGNORECASE)
_SCHEMA = re.compile(r"^GRANT\s+(.+?)\s+ON\s+SCHEMA\s+(\S+)\s+TO\s+mdorm_app\s*;$", re.IGNORECASE)


def grant_sql() -> str:
    return _GRANT_FILE.read_text(encoding="utf-8")


def grant_statements(sql: str | None = None) -> tuple[str, ...]:
    source = sql if sql is not None else grant_sql()
    begin_mark = "-- MDORM_GRANT_BODY_BEGIN"
    end_mark = "-- MDORM_GRANT_BODY_END"
    if begin_mark in source and end_mark in source:
        body = source[source.index(begin_mark) : source.index(end_mark)]
    else:
        body = source
    found: list[str] = []
    buf: list[str] = []
    for raw in body.splitlines():
        line = raw.split("--", 1)[0].strip()
        if not line:
            continue
        if not buf:
            if not line.upper().startswith("GRANT "):
                continue
            buf = [line]
        else:
            buf.append(line)
        if line.endswith(";"):
            found.append(" ".join(buf))
            buf = []
    return tuple(found)


def expected_privileges(sql: str | None = None) -> tuple[tuple, ...]:
    """('table', tablo, yetki), ('column', tablo, sütun, 'UPDATE') veya ('schema', şema, yetki)."""
    items: list[tuple] = []
    for statement in grant_statements(sql):
        schema = _SCHEMA.match(statement)
        if schema:
            for priv in schema.group(1).split(","):
                name = priv.strip().upper()
                if name:
                    items.append(("schema", schema.group(2), name))
            continue
        match = _STATEMENT.match(statement)
        if match is None:
            continue
        privilege, target = match.group(1), match.group(2)
        column = re.fullmatch(r"UPDATE\s*\((.+)\)", privilege, re.IGNORECASE)
        if column:
            table = target.strip()
            for name in column.group(1).split(","):
                items.append(("column", table, name.strip(), "UPDATE"))
            continue
        privileges = [part.strip().upper() for part in privilege.split(",") if part.strip()]
        tables = [part.strip() for part in target.split(",") if part.strip()]
        for table in tables:
            for priv in privileges:
                items.append(("table", table, priv))
    return tuple(items)


def _ident(name: str) -> str:
    import re

    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or ""):
        raise ValueError("ad")
    return name


def relation_exists(session: Session, table: str) -> bool:
    """Yoksa False. Var olan her tablo yetki denetimine girer."""
    try:
        _ident(table)
    except ValueError:
        return False
    try:
        with session.begin_nested():
            found = session.execute(text("SELECT to_regclass(:name)"), {"name": f"public.{table}"}).scalar()
    except Exception:
        return False
    return found is not None


def grant_preflight(session: Session, sql: str | None = None) -> dict:
    missing: list[str] = []
    for kind, *rest in expected_privileges(sql):
        if kind == "table":
            table, priv = rest
            if not relation_exists(session, table):
                continue
            label = f"{table}:{priv}"
            query = "SELECT has_table_privilege(current_user, :t, :p)"
            params = {"t": table, "p": priv}
        elif kind == "schema":
            schema, priv = rest
            label = f"schema {schema}:{priv}"
            query = "SELECT has_schema_privilege(current_user, :s, :p)"
            params = {"s": schema, "p": priv}
        else:
            table, column, priv = rest
            if not relation_exists(session, table):
                continue
            label = f"{table}.{column}:{priv}"
            query = "SELECT has_column_privilege(current_user, :t, :c, :p)"
            params = {"t": table, "c": column, "p": priv}
        try:
            with session.begin_nested():
                ok = session.execute(text(query), params).scalar()
        except Exception:
            ok = False
        if not ok:
            missing.append(label)
    if missing:
        shown = ", ".join(missing[:8])
        return {
            "uygun": False,
            "kod": "GRANT_EKSIK",
            "mesaj": f"Uygulama yetkisi eksik: {shown}. 02_grant_app.sql yeniden uygulanmalı.",
            "eksik": missing,
        }
    return {"uygun": True, "kod": "GRANT", "mesaj": "Uygulama yetkileri tam.", "eksik": []}


def grant_url_for_database(url: str, database: str) -> str:
    """Bağlantının yalnız veritabanı adını değiştirir. Parola dönen metne yazılmaz."""
    import re
    from urllib.parse import urlparse

    name = str(database or "")
    if name != "mdorm_dev" and not re.fullmatch(r"mdorm_restore_[a-z0-9_]{1,24}", name) and not re.fullmatch(r"mdorm_swap_[0-9a-f]{6}", name):
        raise ValueError("hedef")
    raw = str(url)
    marker = "://"
    if marker not in raw:
        raise ValueError("hedef")
    prefix, rest = raw.split(marker, 1)
    base, slash, path = rest.partition("/")
    if not slash:
        raise ValueError("hedef")
    current = path.split("?", 1)[0].split("/", 1)[0]
    if not current:
        raise ValueError("hedef")
    rewritten = prefix + marker + base + "/" + name + path[len(current) :]
    parsed = urlparse(rewritten.replace("postgresql+psycopg://", "postgresql://", 1))
    if (parsed.path or "").lstrip("/").split("/", 1)[0] != name:
        raise ValueError("hedef")
    if "?" in rewritten or "#" in rewritten or " " in rewritten:
        raise ValueError("hedef")
    return rewritten


def grant_report_database(url: str, database: str, sql: str | None = None) -> dict:
    from mdorm.db import make_engine, make_session_factory

    engine = make_engine(grant_url_for_database(url, database))
    session = make_session_factory(engine)()
    try:
        return grant_preflight(session, sql)
    except Exception:
        return {
            "uygun": False,
            "kod": "GRANT_EKSIK",
            "mesaj": "Uygulama yetkisi okunamadı. Göç ve 02_grant_app.sql yeniden uygulanmalı.",
            "eksik": [],
        }
    finally:
        session.close()
        engine.dispose()


def apply_grant_file(owner_url: str, database: str, sql_path: str) -> None:
    """Kayıtlı yetki dosyası. Olmayan tablo atlanır. Var olan her tabloya yetki yazılır."""
    from pathlib import Path

    from mdorm.db import make_engine, make_session_factory

    raw = Path(sql_path).read_text(encoding="utf-8")
    url = grant_url_for_database(owner_url, database)
    engine = make_engine(url)
    session = make_session_factory(engine)()
    try:
        session.execute(text("GRANT USAGE ON SCHEMA public TO mdorm_app"))
        session.execute(text("DO $$ BEGIN EXECUTE format('GRANT CONNECT ON DATABASE %I TO mdorm_app', current_database()); END $$"))
        for kind, *rest in expected_privileges(raw):
            if kind == "schema":
                schema, priv = rest
                _ident(schema)
                if priv not in {"USAGE", "CREATE"}:
                    continue
                session.execute(text(f"GRANT {priv} ON SCHEMA {schema} TO mdorm_app"))
                continue
            if kind == "column":
                table, column, priv = rest
                if not relation_exists(session, table):
                    continue
                _ident(table)
                _ident(column)
                session.execute(text(f"GRANT {priv} ({column}) ON TABLE {table} TO mdorm_app"))
                continue
            table, priv = rest
            if not relation_exists(session, table):
                continue
            _ident(table)
            if not all(part.strip().isalpha() for part in priv.split(",")):
                raise ValueError("yetki")
            session.execute(text(f"GRANT {priv} ON TABLE {table} TO mdorm_app"))
        _apply_partition_loop(session, raw)
        session.commit()
    finally:
        session.close()
        engine.dispose()


def _apply_partition_loop(session: Session, sql: str) -> None:
    """Eski dosyadaki decision_trace bölüm döngüsü. Üst tablodan ayrı yetkidir."""
    if "inhparent = 'decision_trace'::regclass" not in sql:
        return
    grant = "GRANT SELECT, INSERT ON %s TO mdorm_app" in sql
    revoke = "REVOKE UPDATE, DELETE, TRUNCATE ON %s FROM mdorm_app" in sql
    if not grant and not revoke:
        return
    if not relation_exists(session, "decision_trace"):
        return
    names = session.execute(
        text(
            "SELECT c.relname FROM pg_inherits i "
            "JOIN pg_class c ON c.oid = i.inhrelid "
            "JOIN pg_class p ON p.oid = i.inhparent "
            "JOIN pg_namespace n ON n.oid = p.relnamespace "
            "WHERE n.nspname = 'public' AND p.relname = 'decision_trace'"
        )
    ).scalars()
    for name in names:
        _ident(str(name))
        if grant:
            session.execute(text(f"GRANT SELECT, INSERT ON TABLE {name} TO mdorm_app"))
        if revoke:
            session.execute(text(f"REVOKE UPDATE, DELETE, TRUNCATE ON TABLE {name} FROM mdorm_app"))


def _privilege_statements(sql: str) -> list[tuple[int, int, str]]:
    lines = sql.splitlines()
    found: list[tuple[int, int, str]] = []
    start: int | None = None
    for index, raw in enumerate(lines):
        code = raw.split("--", 1)[0].strip()
        if not code:
            continue
        if start is None:
            if code.upper().startswith(("GRANT ", "REVOKE ")):
                start = index
                if code.endswith(";"):
                    found.append((start, index, code))
                    start = None
        elif code.endswith(";"):
            statement = " ".join(lines[i].split("--", 1)[0].strip() for i in range(start, index + 1))
            found.append((start, index, statement))
            start = None
    return found


def _statement_tables(statement: str) -> list[str] | None:
    """None: şema, ALL TABLES veya çözülemeyen ifade. Dokunulmaz."""
    if re.search(r"\bON\s+SCHEMA\b", statement, re.IGNORECASE) or re.search(r"\bON\s+ALL\s+TABLES\b", statement, re.IGNORECASE):
        return None
    match = re.search(r"\bON\s+(?:TABLE\s+)?(.+?)\s+(TO|FROM)\b", statement, re.IGNORECASE | re.DOTALL)
    if match is None:
        return None
    names: list[str] = []
    for part in match.group(1).split(","):
        token = part.strip().strip('"')
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
            return None
        names.append(token)
    return names


def narrow_grant_sql(sql: str, present: set[str]) -> tuple[str, int]:
    """Olmayan tablonun adını listeden çıkarır. Kalan tabloların satırı durur.

    İfadedeki her tablo varsa satırlar olduğu gibi kalır. Hepsi yoksa ifade yoruma alınır.
    """
    known = {str(name).casefold() for name in present}
    lines = sql.splitlines()
    edits: list[tuple[int, int, list[str]]] = []
    for begin, end, statement in _privilege_statements(sql):
        names = _statement_tables(statement)
        if not names or all(name.casefold() in known for name in names):
            continue
        kept = [name for name in names if name.casefold() in known]
        if not kept:
            edited = []
            for index in range(begin, end + 1):
                if lines[index].lstrip().startswith("--"):
                    edited.append(lines[index])
                else:
                    edited.append("-- MDORM_YOK " + lines[index])
            edits.append((begin, end, edited))
            continue
        parsed = re.match(
            r"^(GRANT|REVOKE)\s+(.+?)\s+ON\s+(?:TABLE\s+)?(.+?)\s+(TO|FROM)\s+(\S+)\s*;$",
            statement,
            re.IGNORECASE | re.DOTALL,
        )
        if parsed is None:
            continue
        verb, privilege, _tables, direction, role = parsed.groups()
        indent = re.match(r"\s*", lines[begin]).group(0)
        rebuilt = f"{indent}{verb} {privilege} ON {', '.join(kept)} {direction} {role};"
        edits.append((begin, end, [rebuilt]))
    for begin, end, replacement in reversed(edits):
        lines[begin : end + 1] = replacement
    suffix = "\n" if sql.endswith("\n") else ""
    return "\n".join(lines) + suffix, len(edits)


def _present_tables(raw: str, owner_url: str, database: str) -> set[str]:
    from mdorm.db import make_engine, make_session_factory

    engine = make_engine(grant_url_for_database(owner_url, database))
    session = make_session_factory(engine)()
    try:
        present: set[str] = set()
        for _begin, _end, statement in _privilege_statements(raw):
            names = _statement_tables(statement)
            if not names:
                continue
            for name in names:
                if relation_exists(session, name):
                    present.add(name)
        return present
    finally:
        session.close()
        engine.dispose()


def narrow_grant_file(path: str, owner_url: str, database: str) -> int:
    """Kurulum kopyasındaki yetki dosyasını şemaya indirir. Paket yolu verilmez.

    Yerinde yükseltme bunu çağırmaz. Paket dosyası narrow_grant_yaz ile ayrı dosyaya iner.
    """
    from pathlib import Path

    file = Path(path)
    raw = file.read_text(encoding="utf-8")
    present = _present_tables(raw, owner_url, database)
    updated, count = narrow_grant_sql(raw, present)
    if count:
        file.write_text(updated, encoding="utf-8")
    return count


def narrow_grant_yaz(source: str, dest: str, owner_url: str, database: str) -> int:
    """Daraltılmış yetkiyi çalışma dosyasına yazar. Kaynak paket dosyası değişmez."""
    from pathlib import Path

    src = Path(source).resolve()
    out = Path(dest).resolve()
    if src == out:
        raise ValueError("kaynak")
    before = src.read_bytes()
    raw = before.decode("utf-8")
    present = _present_tables(raw, owner_url, database)
    updated, count = narrow_grant_sql(raw, present)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(updated, encoding="utf-8")
    if src.read_bytes() != before:
        raise ValueError("kaynak")
    return count


def grant_report_database_legacy(url: str, database: str) -> dict:
    return grant_report(grant_url_for_database(url, database))


DEV_BILET = "dev-karar-bileti-degildir"


def bilet_uret() -> str:
    import secrets

    return secrets.token_hex(32)


def bilet_dosyaya(path, bilet: str) -> None:
    """Sır dosyası. İçerik yazdırılmaz. Windows ACL diğer sırlarla aynıdır."""
    from pathlib import Path

    from mdorm.dosya_acl import access_is_private, replace_private

    if len(bilet) < 32 or bilet == DEV_BILET:
        raise ValueError("bilet")
    hedef = Path(path)
    replace_private(hedef, (bilet + "\n").encode("ascii"))
    if not access_is_private(hedef):
        raise ValueError("acl")


def _windows() -> bool:
    import os

    return os.name == "nt"


def bilet_oku(path) -> str:
    import stat
    from pathlib import Path

    from mdorm.dosya_acl import access_is_private, reddet_reparse_zinciri

    hedef = Path(path)
    reddet_reparse_zinciri(hedef)
    if not access_is_private(hedef):
        raise ValueError("acl")
    if not _windows():
        ust = hedef.parent
        while True:
            kip = ust.stat().st_mode
            if (kip & 0o022) and not (kip & stat.S_ISVTX):
                raise ValueError("acl")
            if ust.parent == ust:
                break
            ust = ust.parent
    metin = hedef.read_text(encoding="ascii").strip()
    if len(metin) < 32 or metin == DEV_BILET:
        raise ValueError("bilet")
    return metin


def bilet_kur_sahip(owner_url: str, bilet: str) -> None:
    """Yalnız göç ve kurulum çağırır. Uygulama süreci sahip bağlantısı açmaz."""
    from mdorm.db import make_engine

    if len(bilet) < 32 or bilet == DEV_BILET:
        raise ValueError("bilet")
    engine = make_engine(owner_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("SELECT mdorm_bilet_kur(:bilet)"), {"bilet": bilet})
    finally:
        engine.dispose()


_TABLO_YETKI = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
_0034_ONCESI = (
    ("alan_karti", "SELECT"),
    ("kural_ailesi", "SELECT"),
    ("olay_katalogu", "SELECT"),
    ("kci_kimlik", "SELECT"),
    ("katalog_bosluk", "SELECT"),
    ("oznitelik_tanimi", "SELECT"),
    ("oznitelik_tanimi", "INSERT"),
    ("oznitelik_tanimi", "UPDATE"),
    ("oznitelik_deger", "SELECT"),
    ("oznitelik_deger", "INSERT"),
    ("oznitelik_karar_kaydi", "SELECT"),
    ("oznitelik_karar_kaydi", "INSERT"),
)


def _fonksiyon_ifadeleri(sql: str) -> set[tuple[str, str]]:
    bulunan: set[tuple[str, str]] = set()
    desen = re.compile(
        r"GRANT\s+EXECUTE\s+ON\s+FUNCTION\s+([A-Za-z_][A-Za-z0-9_.]*)\s*\(([^)]*)\)\s+TO\s+mdorm_app\s*;",
        re.IGNORECASE,
    )
    for eslesen in desen.finditer(sql):
        args = ",".join(part.strip().lower() for part in eslesen.group(2).split(",") if part.strip())
        bulunan.add((eslesen.group(1).split(".")[-1].lower(), args))
    return bulunan


def yetki_tam_uygula(owner_url: str, database: str, sql_path: str) -> bool:
    """Eski sürümün yetki kümesini tam uygular. Fazla ve eksik yetki kalmaz."""
    from pathlib import Path

    from mdorm.db import make_engine

    raw = Path(sql_path).read_text(encoding="utf-8")
    engine = make_engine(grant_url_for_database(owner_url, database))
    try:
        with engine.begin() as conn:
            surum = str(conn.execute(text("SELECT version_num FROM alembic_version")).scalar() or "")
            def var(tablo: str) -> bool:
                try:
                    _ident(tablo)
                except ValueError:
                    return False
                return conn.execute(text("SELECT to_regclass(:ad)"), {"ad": f"public.{tablo}"}).scalar() is not None

            beklenen: set[tuple[str, str]] = set()
            for kind, *rest in expected_privileges(raw):
                if kind != "table":
                    continue
                tablo, priv = rest
                if var(tablo):
                    beklenen.add((tablo, priv.upper()))
            if surum < "0034":
                for tablo, priv in _0034_ONCESI:
                    if var(tablo):
                        beklenen.add((tablo, priv))
            fonksiyon = _fonksiyon_ifadeleri(raw)
            tablolar = {ad for ad, _priv in beklenen}
            for tablo in tablolar:
                _ident(tablo)
                for priv in _TABLO_YETKI:
                    var = (tablo, priv) in beklenen
                    conn.execute(text(f"{'GRANT' if var else 'REVOKE'} {priv} ON TABLE {tablo} {'TO' if var else 'FROM'} mdorm_app"))
            for ad, args in list(fonksiyon):
                imza = f"public.{ad}({args})"
                if conn.execute(text("SELECT to_regprocedure(:s)"), {"s": imza}).scalar() is None:
                    fonksiyon.discard((ad, args))
                    continue
                conn.execute(text(f"GRANT EXECUTE ON FUNCTION {ad}({args}) TO mdorm_app"))
            fazlalar = conn.execute(
                text(
                    """
                    SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid)
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname IN ('public', 'mdorm_guard')
                      AND has_function_privilege('mdorm_app', p.oid, 'EXECUTE')
                    """
                )
            ).all()
            for sema, ad, args in fazlalar:
                if (ad, args) in fonksiyon or (ad, args.replace(" ", "")) in fonksiyon:
                    continue
                conn.execute(text(f"REVOKE ALL ON FUNCTION {sema}.{ad}({args}) FROM mdorm_app, PUBLIC"))
            for tablo, priv in beklenen:
                ok = conn.execute(
                    text("SELECT has_table_privilege('mdorm_app', :t, :p)"),
                    {"t": tablo, "p": priv},
                ).scalar()
                if not ok:
                    return False
            for tablo in tablolar:
                for priv in _TABLO_YETKI:
                    ok = conn.execute(
                        text("SELECT has_table_privilege('mdorm_app', :t, :p)"),
                        {"t": tablo, "p": priv},
                    ).scalar()
                    if bool(ok) != ((tablo, priv) in beklenen):
                        return False
            attest = conn.execute(
                text(
                    """
                    SELECT count(*) FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE p.proname = 'mdorm_attest_cluster'
                      AND has_function_privilege('mdorm_app', p.oid, 'EXECUTE')
                      AND NOT EXISTS (
                        SELECT 1 FROM unnest(CAST(:izin AS text[])) AS i WHERE i = p.proname
                      )
                    """
                ),
                {"izin": [ad for ad, _args in fonksiyon]},
            ).scalar()
            return not attest
    finally:
        engine.dispose()


def app_select_uygun(owner_url: str, database: str) -> bool:
    """Var olan kritik tablolar uygulama rolüyle okunabiliyor mu. Adres yazılmaz."""
    from mdorm.db import make_engine

    engine = make_engine(grant_url_for_database(owner_url, database))
    tablolar = ("party", "audit_log", "alan_karti", "oznitelik_tanimi", "kural_ailesi", "olay_katalogu", "kci_kimlik")
    try:
        with engine.connect() as conn:
            for tablo in tablolar:
                var = conn.execute(text("SELECT to_regclass(:ad)"), {"ad": f"public.{tablo}"}).scalar()
                if not var:
                    continue
                ok = conn.execute(
                    text("SELECT has_table_privilege('mdorm_app', :tablo, 'SELECT')"),
                    {"tablo": tablo},
                ).scalar()
                if not ok:
                    return False
        return True
    finally:
        engine.dispose()


def grant_report(url: str) -> dict:
    from mdorm.db import make_engine, make_session_factory

    engine = make_engine(url)
    session = make_session_factory(engine)()
    try:
        return grant_preflight(session)
    except Exception:
        return {
            "uygun": False,
            "kod": "GRANT_EKSIK",
            "mesaj": "Uygulama yetkisi okunamadı. Göç ve 02_grant_app.sql uygulanmalı.",
            "eksik": [],
        }
    finally:
        session.close()
        engine.dispose()
