"""Klon önce geçiş planı. Canlı veritabanına bağlanmaz.

Yeni iş yazımı kabul edildikten sonra otomatik geri dönüş kayıpsız değildir.
"""

from __future__ import annotations

import re
from pathlib import Path

_COPY = re.compile(r"^mdorm_restore_[a-z0-9_]{1,24}$")
_PROTECTED = frozenset({"mdorm_dev", "mdorm_test", "postgres", "template0", "template1"})
_DENY = {".venv", "secrets", "incoming", "pgdata", "pgsql", "pgsql-unpack", "backup"}


def plan_clone_app_connect(facts: dict) -> dict:
    """Seçilen kopyaya yalnız mdorm_app CONNECT. Başka veritabanına yazılmaz."""
    name = str(facts.get("database") or "")
    live = str(facts.get("live_database") or "")
    if not live or name != live:
        return {
            "uygun": False,
            "kod": "TOCTOU",
            "mesaj": "CONNECT oturumu seçilen kopyada değil. Yazılmadı.",
            "sql": None,
            "veritabani": None,
        }
    if name in _PROTECTED or "mdorm_dev" in name or not _COPY.fullmatch(name):
        return {
            "uygun": False,
            "kod": "HEDEF",
            "mesaj": "Uygulama CONNECT yalnız seçilen mdorm_restore_ kopyasına yazılır. Kaynak değişmedi.",
            "sql": None,
            "veritabani": None,
        }
    sql = f"GRANT CONNECT ON DATABASE {name} TO mdorm_app"
    return {
        "uygun": True,
        "kod": "CONNECT",
        "mesaj": "Yalnız seçilen kopyada CONNECT. TEMP, PUBLIC ve rol değişmez.",
        "sql": sql,
        "veritabani": name,
    }


def plan_initial_app_connect(facts: dict) -> dict:
    """İlk kurulum CONNECT'i yalnız onaylı mdorm_dev. Klon kuralı burada gevşemez."""
    name = str(facts.get("database") or "")
    live = str(facts.get("live_database") or "")
    if not live or name != live:
        return {
            "uygun": False,
            "kod": "TOCTOU",
            "mesaj": "CONNECT oturumu seçilen ilk kurulum veritabanında değil. Yazılmadı.",
            "sql": None,
            "veritabani": None,
        }
    if str(facts.get("mode") or "") != "ilk" or facts.get("onay_ilk") is not True or name != "mdorm_dev":
        return {
            "uygun": False,
            "kod": "HEDEF",
            "mesaj": "İlk kurulum CONNECT yalnız onaylı mdorm_dev içindir. Başka ad yazılmaz.",
            "sql": None,
            "veritabani": None,
        }
    return {
        "uygun": True,
        "kod": "ILK_CONNECT",
        "mesaj": "Açık onaylı ilk kurulum. Yalnız mdorm_dev. TEMP, PUBLIC ve rol değişmez.",
        "sql": "GRANT CONNECT ON DATABASE mdorm_dev TO mdorm_app",
        "veritabani": "mdorm_dev",
    }


def _fail(kod: str, mesaj: str) -> dict:
    return {"uygun": False, "kod": kod, "mesaj": mesaj, "veritabani": None, "canli_yazilir": False}


def plan_grant_target(database: str, mode: str, onay_ilk: bool = False, onay_yerinde: bool = False) -> dict:
    name = str(database or "")
    if mode == "klon":
        if name in _PROTECTED or "mdorm_dev" in name or not _COPY.fullmatch(name):
            return _fail("HEDEF", "Klon göçü yalnız yeni mdorm_restore_ kopyasına yazılır. mdorm_dev değişmez.")
        return {
            "uygun": True,
            "kod": "KLON",
            "mesaj": "Yetki yalnız seçilen kopyada verilir. Canlı veritabanına bağlanılmaz.",
            "veritabani": name,
            "canli_yazilir": False,
            "alembic": False,
        }
    if mode == "ilk":
        if not onay_ilk or name != "mdorm_dev":
            return _fail("KAPALI", "İlk kurulum açık -OnayIlkKurulum ister. Parametresiz göç canlıya yazmaz.")
        return {
            "uygun": True,
            "kod": "ILK",
            "mesaj": "Açık onaylı ilk kurulum. Bu klon geçişi değildir.",
            "veritabani": "mdorm_dev",
            "canli_yazilir": True,
            "alembic": False,
        }
    if mode == "yerinde":
        if not onay_yerinde or name != "mdorm_dev":
            return _fail("KAPALI", "Yerinde yükseltme prova kanıtı olmadan canlıya yazmaz.")
        return {
            "uygun": True,
            "kod": "YERINDE",
            "mesaj": "Yerinde yükseltme yalnız mdorm_dev. Bu klon geçişi değildir.",
            "veritabani": "mdorm_dev",
            "canli_yazilir": True,
            "alembic": True,
        }
    return _fail("KAPALI", "Göç kipi yok. Varsayılan canlı yazım kapalıdır.")


class TargetUrlError(RuntimeError):
    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj


def parse_owner_url(url: str) -> dict:
    """Parolayı döndürmez. Sorgu ile hedef değiştiren URI reddedilir.

    libpq ve psycopg, dbname, host, hostaddr ve port sorgu alanlarını yolun
    önüne koyar. Bu göç URI'sinde sorgu, hizmet, options ve çoklu konak yoktur.
    """
    from urllib.parse import unquote, urlparse

    raw = str(url or "").strip()
    if "://" not in raw:
        raise TargetUrlError("BAGLANTI", "Yalnız postgresql URI kabul edilir. Anahtar sözcük biçimi yoktur.")
    scheme, _, rest = raw.partition("://")
    if scheme not in {"postgresql", "postgresql+psycopg"}:
        raise TargetUrlError("BAGLANTI", "Sürücü postgresql+psycopg olmalıdır.")
    if "?" in rest or "#" in rest or " " in rest:
        raise TargetUrlError("OVERRIDE", "Sorgu, parça veya boşluk hedefi değiştirebilir. Göç URI'sinde yoktur.")
    parsed = urlparse(raw.replace("postgresql+psycopg://", "postgresql://", 1))
    netloc = parsed.netloc
    if "@" not in netloc or netloc.count("@") != 1 or "," in netloc:
        raise TargetUrlError("OVERRIDE", "Çoklu konak, hostaddr veya eksik kullanıcı kabul edilmez.")
    host = parsed.hostname or ""
    if host != "127.0.0.1":
        raise TargetUrlError("KUME", "Göç URI konağı yalnız 127.0.0.1 olabilir.")
    if parsed.port is None:
        raise TargetUrlError("PORT", "Göç URI portu açık yazılmalıdır.")
    database = unquote((parsed.path or "").split("?", 1)[0].lstrip("/"))
    if not database or "/" in database or database.startswith("."):
        raise TargetUrlError("HEDEF", "Göç URI veritabanı yolu tek addır.")
    return {"host": host, "port": parsed.port, "database": database}


def _url_identity(url: str) -> tuple[str, str]:
    from urllib.parse import urlparse

    parsed = urlparse(str(url).replace("postgresql+psycopg://", "postgresql://", 1))
    return (parsed.username or "", parsed.password or "")


def retarget_owner_url(url: str, database: str) -> str:
    """Yalnız veritabanı adını değiştirir. Konak, port, kullanıcı ve parola aynı kalır.

    Sorgu, hostaddr ve çoklu konak kaynakta da sonuçta da yoktur. Parola çıktıya yazılmaz.
    """
    parsed = parse_owner_url(url)
    if database != "mdorm_dev" and not _COPY.fullmatch(database):
        raise RuntimeError("Göç hedefi tanınmıyor.")
    if "://" not in url or not parsed["database"]:
        raise RuntimeError("Sahip bağlantısı çözülemedi.")
    prefix, rest = url.split("://", 1)
    base, slash, path = rest.partition("/")
    if not slash or not path.startswith(parsed["database"]):
        raise RuntimeError("Sahip bağlantısının veritabanı yolu yok.")
    rewritten = prefix + "://" + base + "/" + database + path[len(parsed["database"]) :]
    if "?" in rewritten or "#" in rewritten or " " in rewritten:
        raise RuntimeError("Retarget sorgu veya boşluk üretti. Göç yok.")
    again = parse_owner_url(rewritten)
    if again["host"] != parsed["host"] or again["port"] != parsed["port"] or again["database"] != database:
        raise RuntimeError("Retarget yalnız veritabanı adını değiştirmelidir. Göç yok.")
    if _url_identity(url) != _url_identity(rewritten):
        raise RuntimeError("Retarget kullanıcı veya parolayı değiştirdi. Göç yok.")
    return rewritten


def plan_migration_connection(facts: dict) -> dict:
    """Alembic çalışmadan önce etkin URI ve canlı oturum aynı olmalıdır.

    source_url değişmeyen PgRoot yapılandırmasıdır. Klon kipinde yalnız veritabanı
    adı seçilen kopyaya çevrilir; eşitlik bu etkin adrese bakar. Kaynak dosya yazılmaz.
    owner_url doğrudan göç adresidir ve kaynak adıyla karışmaz.
    """
    mode = str(facts.get("mode") or "")
    if mode == "yerinde":
        from mdorm.yerinde import plan_yerinde_goc

        gate = plan_yerinde_goc(facts)
        if not gate["uygun"]:
            return gate
    grant = plan_grant_target(
        str(facts.get("database") or ""),
        mode,
        bool(facts.get("onay_ilk")),
        mode == "yerinde",
    )
    if not grant["uygun"]:
        return grant
    if facts.get("pgdata_reparse") or facts.get("install_reparse") or facts.get("ancestor_reparse"):
        return _fail("REPARSE", "Kurulum veya pgdata yeniden ayrıştırma noktası. Göç yok.")
    name = grant["veritabani"]
    source_url = str(facts.get("source_url") or "")
    direct_url = str(facts.get("owner_url") or "")
    if source_url and direct_url and source_url != direct_url:
        return _fail("ORTAM", "Kaynak URI ile göç URI'si çelişiyor. Dosya değiştirilmedi.")
    source_database = None
    try:
        if source_url:
            source = parse_owner_url(source_url)
            source_database = source["database"]
            if mode == "klon" and source_database == name:
                return _fail("KAYNAK", "Kaynak URI seçilen kopyayla aynı. Kaynak ile hedef ayrılmadı. Dosya değiştirilmedi.")
            url = parse_owner_url(retarget_owner_url(source_url, name))
        else:
            url = parse_owner_url(direct_url)
    except TargetUrlError as exc:
        return _fail(exc.kod, exc.mesaj)
    except RuntimeError as exc:
        return _fail("HEDEF", str(exc))
    live_database = str(facts.get("live_database") or "")
    live_host = str(facts.get("live_host") or "")
    try:
        live_port = int(facts.get("live_port"))
        project_port = int(facts.get("project_port"))
        url_port = int(url["port"])
    except (TypeError, ValueError):
        return _fail("PORT", "Port eksik. Göç yok.")
    if url["host"] != "127.0.0.1" or live_host not in {"127.0.0.1", "127.0.0.1/32"}:
        return _fail("KUME", "Göç yalnız 127.0.0.1 proje kümesindedir.")
    if url_port != live_port or url_port != project_port or url_port in {80, 443, 8000, 8800}:
        return _fail("PORT", "URL, canlı oturum ve proje portu aynı değil.")
    if url["database"] != name or live_database != name:
        return _fail("TOCTOU", "Alembic adresi ile current_database() aynı değil. Göç yok.")
    expected = str(facts.get("expected_data_directory") or "").replace("/", "\\").rstrip("\\").casefold()
    if not expected:
        return _fail("KUME", "Beklenen pgdata yok. Göç yok.")
    reported = facts.get("live_data_directory")
    if reported:
        actual = str(reported).replace("/", "\\").rstrip("\\").casefold()
        if actual != expected:
            return _fail("KUME", "Bildirilen dizin proje pgdata değil. Göç yok.")
    plan = {
        "uygun": True,
        "kod": grant["kod"],
        "mesaj": "Etkin adres ve canlı oturum aynı. Dizin tanığı Alembic oturumunda okunur.",
        "veritabani": name,
        "canli_yazilir": grant["canli_yazilir"],
        "alembic": True,
    }
    if source_database is not None:
        plan["kaynak_veritabani"] = source_database
    return plan


def _attest_source() -> tuple[str, str]:
    path = Path(__file__).resolve().parents[1] / "deploy" / "sql" / "03_cluster_attest.sql"
    sql = path.read_text(encoding="utf-8")
    mark = "$mdorm$"
    start = sql.index(mark) + len(mark)
    body = sql[start:sql.index(mark, start)]
    if "current_setting('data_directory')" not in body or "SELECT true" in body.replace(" ", ""):
        raise RuntimeError("Küme tanığı gövdesi bozuk.")
    return sql, body


ATTEST_SQL, ATTEST_BODY = _attest_source()

_ATTEST_QUERY = """
SELECT CASE
         WHEN p.proowner = boot.oid
          AND n.nspowner = boot.oid
          AND n.nspname = 'mdorm_guard'
          AND p.prosecdef
          AND p.prolang = lang.oid
          AND p.prosrc = :body
          AND p.proconfig = ARRAY['search_path=pg_catalog']::text[]
         THEN mdorm_guard.mdorm_attest_cluster(CAST(:dir AS text))
         ELSE NULL
       END
FROM pg_catalog.pg_proc AS p
JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
JOIN pg_catalog.pg_roles AS boot ON boot.rolname = 'mdorm_bootstrap'
JOIN pg_catalog.pg_language AS lang ON lang.lanname = 'sql'
WHERE p.oid = pg_catalog.to_regprocedure('mdorm_guard.mdorm_attest_cluster(text)')
"""


def assert_migration_session(connection, expected_database: str, expected_port: int, expected_data_directory: str) -> None:
    """Aynı dar oturumda hedefi ve tanık kimliğini okur.

    data_directory sahibi tarafından okunmaz. public şemasındaki ada güvenilmez.
    İşlev sahibi, şema sahibi, gövde ve search_path aynı ifadede doğrulanır.
    Kimlik değiştiyse sonuç true olamaz. Yol döndürülmez.
    """
    from sqlalchemy import text

    row = connection.execute(
        text(
            """
            SELECT current_database(),
                   pg_catalog.inet_server_port(),
                   coalesce(pg_catalog.inet_server_addr()::text, '')
            """
        )
    ).one()
    database, port, host = row
    if str(database) != expected_database:
        raise RuntimeError("Alembic oturumu iddia edilen veritabanında değil. DDL yok.")
    if int(port) != int(expected_port) or int(expected_port) in {80, 443, 8000, 8800}:
        raise RuntimeError("Alembic oturumunun portu proje portu değil. DDL yok.")
    if str(host) not in {"127.0.0.1", "127.0.0.1/32"}:
        raise RuntimeError("Alembic oturumu geri döngüde değil. DDL yok.")
    try:
        attested = connection.execute(
            text(_ATTEST_QUERY),
            {"dir": expected_data_directory, "body": ATTEST_BODY},
        ).scalar()
    except Exception:
        raise RuntimeError("Küme tanığının kimliği okunamadı. DDL yok. Rol yükseltilmedi.")
    if attested is not True:
        raise RuntimeError("Küme tanığı doğrulanmadı. DDL yok. Rol yükseltilmedi.")


def migration_url_allowed(url: str, mode: str, expected_database: str) -> None:
    parsed = parse_owner_url(url)
    if parsed["host"] != "127.0.0.1":
        raise RuntimeError("Alembic yalnız 127.0.0.1 adresine bağlanır.")
    if parsed["port"] in {None, 80, 443, 8000, 8800}:
        raise RuntimeError("Alembic portu proje kümesi değil.")
    if parsed["database"] != expected_database:
        raise RuntimeError("Alembic hedefi iddia edilen veritabanı değil.")
    if mode == "klon" and (expected_database in _PROTECTED or not _COPY.fullmatch(expected_database)):
        raise RuntimeError("Klon göçü canlı ada yazamaz.")
    if mode == "ilk" and expected_database != "mdorm_dev":
        raise RuntimeError("İlk kurulum yalnız mdorm_dev olur.")
    if mode == "yerinde" and expected_database != "mdorm_dev":
        raise RuntimeError("Yerinde yükseltme yalnız mdorm_dev olur.")
    if mode not in {"ilk", "klon", "yerinde"}:
        raise RuntimeError("Göç kipi yok. Alembic hedefi kapalı.")


def guard_transition_path(facts: dict) -> dict:
    """Yaprak yoksa da üst dizinler taranmış olmalıdır. Kısa ad ve kardeş yol burada kapanır."""
    chain = facts.get("chain") or []
    if not chain:
        return {"uygun": False, "kod": "YOL", "mesaj": "Ata zinciri yok. İşlem yok."}
    if not any(bool(item.get("exists")) for item in chain):
        return {"uygun": False, "kod": "YOL", "mesaj": "Varolan üst dizin taranmadı. İşlem yok."}
    if any(bool(item.get("reparse")) for item in chain):
        return {"uygun": False, "kod": "REPARSE", "mesaj": "Yol veya üst dizini yeniden ayrıştırma noktası. İşlem yok."}
    return plan_path_guard(str(facts.get("path") or ""), str(facts.get("root") or ""))


def plan_path_guard(path: str, root: str, reparse: bool = False, ancestor_reparse: bool = False) -> dict:
    """Başlatma, göç ve geri alma aynı yol kapısını kullanır."""
    if reparse or ancestor_reparse:
        return {"uygun": False, "kod": "REPARSE", "mesaj": "Yeniden ayrıştırma noktası. İşlem yok."}
    from mdorm.install_policy import PolicyError, normalize_windows_path

    try:
        normal = normalize_windows_path(path)
        root_normal = normalize_windows_path(root)
    except PolicyError as exc:
        return {"uygun": False, "kod": exc.kod, "mesaj": exc.mesaj}
    prefix = root_normal.rstrip("\\") + "\\"
    if normal != root_normal and not normal.startswith(prefix):
        return {"uygun": False, "kod": "KARDEŞ", "mesaj": "Yol kurulum kökünün kardeşi. İşlem yok."}
    return {"uygun": True, "kod": "YOL", "mesaj": normal}


def plan_api_start(pg_status: int, data_directory: str, expected_data_directory: str, reparse: bool = False) -> dict:
    """Çalışan proje kümesi yeniden başlatılmaz. API ayrı açılır."""

    def _win(path: str) -> str:
        return str(path or "").replace("/", "\\").rstrip("\\").casefold()

    if reparse:
        return {"uygun": False, "kod": "REPARSE", "mesaj": "pgdata yeniden ayrıştırma noktası. API açılmadı.", "pg_ctl_start": False}
    expected = _win(expected_data_directory)
    actual = _win(data_directory)
    if not expected or not actual or actual != expected:
        return {"uygun": False, "kod": "KUME", "mesaj": "data_directory proje pgdata değil. API açılmadı.", "pg_ctl_start": False}
    if int(pg_status) == 0:
        return {
            "uygun": True,
            "kod": "API",
            "mesaj": "PostgreSQL zaten bu pgdata üzerinde çalışıyor. Yalnız API açılır.",
            "pg_ctl_start": False,
        }
    if int(pg_status) == 3:
        return {
            "uygun": True,
            "kod": "ILK",
            "mesaj": "Proje kümesi kapalı. Yalnız bu pgdata başlatılır, sonra API açılır.",
            "pg_ctl_start": True,
        }
    return {"uygun": False, "kod": "PG", "mesaj": "Küme durumu belirsiz. Başlatılmadı ve durdurulmadı.", "pg_ctl_start": False}


def plan_overlay_inventory(before: list[str], copied: list[str]) -> dict:
    previous = {item.replace("\\", "/") for item in before}
    added = []
    changed = []
    for raw in copied:
        rel = raw.replace("\\", "/")
        if rel in previous:
            changed.append(rel)
        else:
            added.append(rel)
    return {"eklenen": added, "degisen": changed}


def plan_overlay_rollback(relative: str, kind: str) -> dict:
    text = str(relative or "").replace("\\", "/").strip()
    if not text or text.startswith("/") or ".." in text.split("/"):
        return {"uygun": False, "kod": "YOL", "mesaj": "Geri alma yolu güvenli değil."}
    first = text.split("/", 1)[0]
    if first in _DENY:
        return {"uygun": False, "kod": "DURUM", "mesaj": "Sır, veri veya sanal ortam geri alma listesine girmez."}
    if kind == "eklenen":
        return {"uygun": True, "kod": "SIL", "mesaj": text, "eylem": "sil"}
    if kind == "degisen":
        return {"uygun": True, "kod": "GERI", "mesaj": text, "eylem": "kopyala"}
    return {"uygun": False, "kod": "TUR", "mesaj": "Geri alma türü eklenen veya değişen olmalıdır."}


def rollback_after_writes() -> dict:
    return {
        "kayipsiz": False,
        "kod": "YAZIM_SONRASI",
        "mesaj": "Yeni sürümde iş yazımı kabul edildiyse otomatik geri dönüş kayıpsız değildir. Eski veritabanı ve yedek tutulur.",
    }
