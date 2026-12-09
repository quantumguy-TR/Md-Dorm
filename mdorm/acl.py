"""Canlı yetki anlık görüntüsü. Geri alma GRANT/REVOKE ve sahiplik ile birebir uygular.

Açık yetki GRANT/REVOKE ile yazılır. NULL temsil, 'a' bağı yoksa katalogda NULL'a döner.
Ham ACL, sahiplik, yetkiyi veren ve pg_shdepend uzantı üyeleriyle birlikte eşlenir.
"""

from __future__ import annotations

import re

from sqlalchemy import text

_SEMA = ("public", "mdorm_guard")
_AD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_AD_GENIS = re.compile(r"^[A-Za-z0-9_ \-]{1,63}$")
_ARG = re.compile(r"^[A-Za-z0-9_ ,\[\]]*$")
_YETKI = {
    "tablo": frozenset({"SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"}),
    "dizi": frozenset({"USAGE", "SELECT", "UPDATE"}),
    "fonksiyon": frozenset({"EXECUTE"}),
    "sema": frozenset({"USAGE", "CREATE"}),
    "sutun": frozenset({"SELECT", "INSERT", "UPDATE", "REFERENCES"}),
}
_SINIF = {"r": "tablo", "p": "tablo", "v": "tablo", "m": "tablo", "S": "dizi"}
_IZINLI_UZANTI = frozenset({"plpgsql", "pg_trgm", "unaccent", "btree_gist", "pgcrypto"})
_PAKET_UZANTI = ("btree_gist", "pg_trgm", "unaccent")


def _baglan(url: str, database: str):
    from mdorm.db import make_engine
    from mdorm.grants import grant_url_for_database

    return make_engine(grant_url_for_database(url, database))


def _ad(name: str) -> str:
    if not (_AD.fullmatch(name or "") or _AD_GENIS.fullmatch(name or "")):
        raise ValueError("ad")
    return '"' + name + '"'


def _rol(name: str) -> str:
    if name == "PUBLIC":
        return "PUBLIC"
    return _ad(name)


def _uzanti_disi(sinif: str) -> str:
    return (
        "NOT EXISTS (SELECT 1 FROM pg_depend d "
        "WHERE d.classid = " + sinif + "::regclass AND d.objid = {oid} AND d.deptype = 'e')"
    )


def acl_anlik(url: str, database: str) -> dict:
    engine = _baglan(url, database)
    try:
        with engine.connect() as conn:
            uzanti = [
                ad
                for (ad,) in conn.execute(text("SELECT extname FROM pg_extension ORDER BY 1"))
            ]
            yetki = _yetkiler(conn)
            bag = _baglar(conn)
            sahiplik = _sahiplik(conn)
            ham = _ham(conn)
        ozet = __import__("hashlib").sha256("\n".join(uzanti).encode("ascii")).hexdigest()
        return {"uzanti": uzanti, "uzanti_sha256": ozet, "yetki": yetki, "bag": bag, "sahiplik": sahiplik, "ham": ham}
    finally:
        engine.dispose()


def _ekle(satirlar: list[dict], tur: str, sema: str, ad: str, args: str, sutun: str, yetki, devir, rol, veren, sahip: str) -> None:
    if not yetki or not rol or rol == sahip:
        return
    satirlar.append(
        {
            "tur": tur,
            "sema": sema,
            "ad": ad,
            "args": args,
            "sutun": sutun,
            "rol": rol,
            "yetki": yetki,
            "devredilebilir": bool(devir),
            "veren": veren or sahip,
        }
    )


def _yetkiler(conn) -> list[dict]:
    satirlar: list[dict] = []
    sinif_sql = f"""
        SELECT n.nspname, c.relname, c.relkind, c.relacl IS NULL, x.privilege_type, x.is_grantable,
               CASE WHEN x.grantee IS NULL THEN '' WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
               CASE WHEN x.grantor IS NULL THEN '' ELSE pg_get_userbyid(x.grantor) END,
               pg_get_userbyid(c.relowner)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        LEFT JOIN LATERAL aclexplode(c.relacl) x ON true
        WHERE n.nspname = ANY(:sema) AND c.relkind IN ('r','p','S','v','m')
          AND {_uzanti_disi("'pg_class'").format(oid="c.oid")}
        ORDER BY 1, 2, 3, 7, 5
    """
    for sema, ad, tur, _bos, yetki, devir, rol, veren, sahip in conn.execute(text(sinif_sql), {"sema": list(_SEMA)}):
        _ekle(satirlar, _SINIF[tur], sema, ad, "", "", yetki, devir, rol, veren, sahip)
    sutun_sql = f"""
        SELECT n.nspname, c.relname, a.attname, x.privilege_type, x.is_grantable,
               CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
               pg_get_userbyid(x.grantor), pg_get_userbyid(c.relowner)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN LATERAL aclexplode(a.attacl) x ON true
        WHERE n.nspname = ANY(:sema) AND a.attnum > 0 AND NOT a.attisdropped
          AND c.relkind IN ('r','p') AND a.attacl IS NOT NULL
          AND {_uzanti_disi("'pg_class'").format(oid="c.oid")}
        ORDER BY 1, 2, 3, 6, 4
    """
    for sema, ad, sutun, yetki, devir, rol, veren, sahip in conn.execute(text(sutun_sql), {"sema": list(_SEMA)}):
        _ekle(satirlar, "sutun", sema, ad, "", sutun, yetki, devir, rol, veren, sahip)
    fonk_sql = f"""
        SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), p.proacl IS NULL,
               x.privilege_type, x.is_grantable,
               CASE WHEN x.grantee IS NULL THEN '' WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
               CASE WHEN x.grantor IS NULL THEN '' ELSE pg_get_userbyid(x.grantor) END,
               pg_get_userbyid(p.proowner)
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        LEFT JOIN LATERAL aclexplode(p.proacl) x ON true
        WHERE n.nspname = ANY(:sema)
          AND {_uzanti_disi("'pg_proc'").format(oid="p.oid")}
        ORDER BY 1, 2, 3, 7, 5
    """
    for sema, ad, args, bos, yetki, devir, rol, veren, sahip in conn.execute(text(fonk_sql), {"sema": list(_SEMA)}):
        if bos:
            _ekle(satirlar, "fonksiyon", sema, ad, args or "", "", "EXECUTE", False, "PUBLIC", sahip, "")
        else:
            _ekle(satirlar, "fonksiyon", sema, ad, args or "", "", yetki, devir, rol, veren, sahip)
    sema_sql = """
        SELECT n.nspname, n.nspacl IS NULL, x.privilege_type, x.is_grantable,
               CASE WHEN x.grantee IS NULL THEN '' WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
               CASE WHEN x.grantor IS NULL THEN '' ELSE pg_get_userbyid(x.grantor) END,
               pg_get_userbyid(n.nspowner)
        FROM pg_namespace n
        LEFT JOIN LATERAL aclexplode(n.nspacl) x ON true
        WHERE n.nspname = ANY(:sema)
          AND NOT EXISTS (
            SELECT 1 FROM pg_depend d
            WHERE d.classid = 'pg_namespace'::regclass AND d.objid = n.oid AND d.deptype = 'e'
          )
        ORDER BY 1, 5, 3
    """
    for ad, _bos, yetki, devir, rol, veren, sahip in conn.execute(text(sema_sql), {"sema": list(_SEMA)}):
        _ekle(satirlar, "sema", ad, ad, "", "", yetki, devir, rol, veren, sahip)
    return satirlar


def _baglar(conn) -> list[dict]:
    sql = """
        SELECT r.rolname, d.deptype, d.classid::regclass::text, d.objsubid,
               CASE d.classid
                 WHEN 'pg_class'::regclass THEN (
                   SELECT nn.nspname || '.' || c.relname
                   FROM pg_class c JOIN pg_namespace nn ON nn.oid = c.relnamespace
                   WHERE c.oid = d.objid)
                 WHEN 'pg_proc'::regclass THEN (
                   SELECT nn.nspname || '.' || p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')'
                   FROM pg_proc p JOIN pg_namespace nn ON nn.oid = p.pronamespace
                   WHERE p.oid = d.objid)
                 WHEN 'pg_namespace'::regclass THEN (SELECT nspname FROM pg_namespace WHERE oid = d.objid)
                 WHEN 'pg_type'::regclass THEN (
                   SELECT nn.nspname || '.' || t.typname
                   FROM pg_type t JOIN pg_namespace nn ON nn.oid = t.typnamespace
                   WHERE t.oid = d.objid)
                 WHEN 'pg_collation'::regclass THEN (
                   SELECT nn.nspname || '.' || c.collname
                   FROM pg_collation c JOIN pg_namespace nn ON nn.oid = c.collnamespace
                   WHERE c.oid = d.objid)
                 ELSE NULL
               END
        FROM pg_shdepend d
        JOIN pg_roles r ON r.oid = d.refobjid
        WHERE d.dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
          AND d.refclassid = 'pg_authid'::regclass
        ORDER BY 1, 2, 3, 5, 4
    """
    return [
        {"rol": rol, "deptype": deptype, "sinif": sinif, "alt": int(alt), "nesne": nesne or ""}
        for rol, deptype, sinif, alt, nesne in conn.execute(text(sql))
        if nesne
    ]


def _anahtar(satir: dict) -> tuple:
    return (
        satir["tur"],
        satir["sema"],
        satir["ad"],
        satir.get("args") or "",
        satir.get("sutun") or "",
        satir["rol"],
        satir["yetki"],
        bool(satir.get("devredilebilir")),
    )


def _ifade(satir: dict, komut: str) -> str:
    tur = satir["tur"]
    yetki = satir["yetki"]
    if yetki not in _YETKI[tur]:
        raise ValueError("yetki")
    if satir.get("args") and not _ARG.fullmatch(satir["args"]):
        raise ValueError("args")
    rol = _rol(satir["rol"])
    if tur == "sema":
        hedef = f"SCHEMA {_ad(satir['ad'])}"
    elif tur == "fonksiyon":
        hedef = f"FUNCTION {_ad(satir['sema'])}.{_ad(satir['ad'])}({satir.get('args') or ''})"
    elif tur == "sutun":
        hedef = f"{yetki} ({_ad(satir['sutun'])}) ON TABLE {_ad(satir['sema'])}.{_ad(satir['ad'])}"
        yetki = ""
    else:
        nesne = "SEQUENCE" if tur == "dizi" else "TABLE"
        hedef = f"{nesne} {_ad(satir['sema'])}.{_ad(satir['ad'])}"
    if tur == "sutun":
        govde = f"{komut} {hedef}"
    else:
        govde = f"{komut} {yetki} ON {hedef}"
    if komut == "GRANT" and satir.get("devredilebilir"):
        return govde + f" TO {rol} WITH GRANT OPTION"
    yon = "TO" if komut == "GRANT" else "FROM"
    return govde + f" {yon} {rol}"


def _ayni_nesne(sol: dict, sag: dict) -> bool:
    return (
        sol["tur"] == sag["tur"]
        and sol["sema"] == sag["sema"]
        and sol["ad"] == sag["ad"]
        and (sol.get("args") or "") == (sag.get("args") or "")
        and (sol.get("sutun") or "") == (sag.get("sutun") or "")
        and sol["yetki"] == sag["yetki"]
    )


def _yaprak_sirasi(satirlar: list[dict]) -> list[dict]:
    """Yetkiyi devralan önce kalkar. CASCADE yoktur."""
    kalan = list(satirlar)
    sira: list[dict] = []
    while kalan:
        secilen = None
        for aday in kalan:
            if any(diger is not aday and diger.get("veren") == aday["rol"] and _ayni_nesne(aday, diger) for diger in kalan):
                continue
            secilen = aday
            break
        if secilen is None:
            raise RuntimeError("GRANT OPTION zinciri dongusel. CASCADE uygulanmaz.")
        sira.append(secilen)
        kalan.remove(secilen)
    return sira


def dongu_metni(anlik: dict) -> str:
    """Canlı yetki kümesinde döngü varsa yükseltme başlamadan bildirilir."""
    try:
        _yaprak_sirasi(list(anlik.get("yetki") or []))
    except RuntimeError as exc:
        return str(exc) + " Yukseltme baslamadi."
    return ""


def _uygula(conn, istenen: list[dict], simdi: list[dict]) -> None:
    sol = {_anahtar(s): s for s in istenen}
    sag = {_anahtar(s): s for s in simdi}
    iptal = [sag[anahtar] for anahtar in sag.keys() - sol.keys()]
    for satir in _yaprak_sirasi(iptal):
        veren = satir.get("veren") or ""
        if veren:
            conn.execute(text("SET ROLE " + _ad(veren)))
        try:
            conn.execute(text(_ifade(satir, "REVOKE")))
        finally:
            if veren:
                conn.execute(text("RESET ROLE"))
    for anahtar in sorted(set(sol) - set(sag)):
        veren = sol[anahtar].get("veren") or ""
        if veren:
            conn.execute(text("SET ROLE " + _ad(veren)))
        try:
            conn.execute(text(_ifade(sol[anahtar], "GRANT")))
        finally:
            if veren:
                conn.execute(text("RESET ROLE"))


def _sahipler(conn) -> dict[tuple, str]:
    sahipler: dict[tuple, str] = {}
    for sema, ad, tur, sahip in conn.execute(
        text(
            """
            SELECT n.nspname, c.relname, c.relkind, pg_get_userbyid(c.relowner)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(:sema) AND c.relkind IN ('r','p','S','v','m')
            """
        ),
        {"sema": list(_SEMA)},
    ):
        sahipler[(_SINIF[tur], sema, ad, "")] = sahip
    for sema, ad, args, sahip in conn.execute(
        text(
            """
            SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), pg_get_userbyid(p.proowner)
            FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = ANY(:sema)
            """
        ),
        {"sema": list(_SEMA)},
    ):
        sahipler[("fonksiyon", sema, ad, args or "")] = sahip
    for ad, sahip in conn.execute(
        text("SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname = ANY(:sema)"),
        {"sema": list(_SEMA)},
    ):
        sahipler[("sema", ad, ad, "")] = sahip
    return sahipler


def _yetki_süz(satirlar: list[dict], sahipler: dict[tuple, str]) -> list[dict]:
    kalan = []
    for satir in satirlar:
        sahip = sahipler.get((satir["tur"], satir["sema"], satir["ad"], satir.get("args") or ""))
        if sahip and satir["rol"] == sahip:
            continue
        kalan.append(satir)
    return kalan


def uzanti_dogrula(adlar: list[str], ozet: str) -> list[str]:
    """İzin listesi ve hash. Arşiv metninden uzantı okunmaz."""
    import hashlib

    temiz: list[str] = []
    for ad in adlar:
        if not _AD.fullmatch(ad or "") or ad not in _IZINLI_UZANTI:
            raise ValueError("uzanti")
        if ad not in temiz:
            temiz.append(ad)
    temiz.sort()
    if hashlib.sha256("\n".join(temiz).encode("ascii")).hexdigest() != (ozet or ""):
        raise ValueError("ozet")
    return temiz


def uzanti_kurulacak(yol: str | None) -> list[str]:
    """Dosya yoksa arşiv okunmaz. Yalnız paketin bilinen uzantıları kurulur."""
    if not yol:
        return list(_PAKET_UZANTI)
    import json
    from pathlib import Path

    veri = json.loads(Path(yol).read_text(encoding="utf-8"))
    return uzanti_dogrula(list(veri.get("uzanti") or []), str(veri.get("uzanti_sha256") or ""))


def _sahiplik(conn) -> list[dict]:
    satirlar: list[dict] = []
    for sema, ad, tur, sahip in conn.execute(
        text(
            """
            SELECT n.nspname, c.relname, c.relkind, pg_get_userbyid(c.relowner)
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(:sema) AND c.relkind IN ('r','p','S','v','m')
            ORDER BY 1, 2
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": _SINIF[tur], "sema": sema, "ad": ad, "args": "", "sahip": sahip})
    for sema, ad, args, sahip in conn.execute(
        text(
            """
            SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), pg_get_userbyid(p.proowner)
            FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = ANY(:sema)
            ORDER BY 1, 2, 3
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "fonksiyon", "sema": sema, "ad": ad, "args": args or "", "sahip": sahip})
    for ad, sahip in conn.execute(
        text("SELECT nspname, pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname = ANY(:sema) ORDER BY 1"),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "sema", "sema": ad, "ad": ad, "args": "", "sahip": sahip})
    for sema, ad, sahip in conn.execute(
        text(
            """
            SELECT n.nspname, t.typname, pg_get_userbyid(t.typowner)
            FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
            WHERE n.nspname = ANY(:sema) AND (t.typtype IN ('e','d') OR (t.typtype = 'c' AND t.typrelid = 0))
            ORDER BY 1, 2
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "tip", "sema": sema, "ad": ad, "args": "", "sahip": sahip})
    return satirlar


def _sahiplik_anahtar(satir: dict) -> tuple:
    return (satir["tur"], satir["sema"], satir["ad"], satir.get("args") or "", satir["sahip"])


def _sahiplik_uygula(conn, satirlar: list[dict]) -> None:
    for satir in satirlar:
        tur = satir["tur"]
        sahip = _ad(satir["sahip"])
        if tur == "sema":
            sql = f"ALTER SCHEMA {_ad(satir['ad'])} OWNER TO {sahip}"
        elif tur == "fonksiyon":
            if satir.get("args") and not _ARG.fullmatch(satir["args"]):
                raise ValueError("args")
            sql = f"ALTER FUNCTION {_ad(satir['sema'])}.{_ad(satir['ad'])}({satir.get('args') or ''}) OWNER TO {sahip}"
        elif tur == "tip":
            sql = f"ALTER TYPE {_ad(satir['sema'])}.{_ad(satir['ad'])} OWNER TO {sahip}"
        elif tur == "dizi":
            sql = f"ALTER SEQUENCE {_ad(satir['sema'])}.{_ad(satir['ad'])} OWNER TO {sahip}"
        else:
            sql = f"ALTER TABLE {_ad(satir['sema'])}.{_ad(satir['ad'])} OWNER TO {sahip}"
        nested = conn.begin_nested()
        try:
            conn.execute(text(sql))
            nested.commit()
        except Exception as exc:
            nested.rollback()
            if "extension" not in str(exc).lower():
                raise


def _ham(conn) -> list[dict]:
    satirlar: list[dict] = []
    for sema, ad, tur, acl in conn.execute(
        text(
            """
            SELECT n.nspname, c.relname, c.relkind, c.relacl::text
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(:sema) AND c.relkind IN ('r','p','S','v','m')
            ORDER BY 1, 2, 3
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "sinif", "sema": sema, "ad": ad, "args": tur, "sutun": "", "acl": acl or ""})
    for sema, ad, sutun, acl in conn.execute(
        text(
            """
            SELECT n.nspname, c.relname, a.attname, a.attacl::text
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(:sema) AND a.attnum > 0 AND NOT a.attisdropped AND c.relkind IN ('r','p')
            ORDER BY 1, 2, a.attnum
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "sutun", "sema": sema, "ad": ad, "args": "", "sutun": sutun, "acl": acl or ""})
    for sema, ad, args, acl in conn.execute(
        text(
            """
            SELECT n.nspname, p.proname, pg_get_function_identity_arguments(p.oid), p.proacl::text
            FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = ANY(:sema)
            ORDER BY 1, 2, 3
            """
        ),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "fonksiyon", "sema": sema, "ad": ad, "args": args or "", "sutun": "", "acl": acl or ""})
    for ad, acl in conn.execute(
        text("SELECT nspname, nspacl::text FROM pg_namespace WHERE nspname = ANY(:sema) ORDER BY 1"),
        {"sema": list(_SEMA)},
    ):
        satirlar.append({"tur": "sema", "sema": ad, "ad": ad, "args": "", "sutun": "", "acl": acl or ""})
    return satirlar


def _ham_anahtar(satir: dict) -> tuple:
    return (satir["tur"], satir["sema"], satir["ad"], satir.get("args") or "", satir.get("sutun") or "", satir.get("acl") or "")


_HARF = {
    "r": "SELECT",
    "w": "UPDATE",
    "a": "INSERT",
    "d": "DELETE",
    "D": "TRUNCATE",
    "x": "REFERENCES",
    "t": "TRIGGER",
    "X": "EXECUTE",
    "U": "USAGE",
    "C": "CREATE",
}


def _acl_parcala(metin: str) -> list[tuple[str, str, str]]:
    """ACL metnini kayıt sırasıyla böler. Boş alan PUBLIC'tir."""
    govde = (metin or "").strip()
    if len(govde) < 2 or not govde.startswith("{") or not govde.endswith("}"):
        return []
    parcalar: list[str] = []
    tampon = []
    tirnak = False
    for karakter in govde[1:-1]:
        if karakter == '"':
            tirnak = not tirnak
            tampon.append(karakter)
        elif karakter == "," and not tirnak:
            parcalar.append("".join(tampon))
            tampon = []
        else:
            tampon.append(karakter)
    if tampon:
        parcalar.append("".join(tampon))
    sonuc: list[tuple[str, str, str]] = []
    for parca in parcalar:
        sol, _, veren = parca.rpartition("/")
        alan, _, harfler = sol.partition("=")
        if alan.startswith('"') and alan.endswith('"'):
            alan = alan[1:-1].replace('""', '"')
        if veren.startswith('"') and veren.endswith('"'):
            veren = veren[1:-1].replace('""', '"')
        sonuc.append((alan, harfler, veren))
    return sonuc


def _harf_yetki(harfler: str) -> list[tuple[str, bool]]:
    cikan: list[tuple[str, bool]] = []
    indeks = 0
    while indeks < len(harfler):
        harf = harfler[indeks]
        devir = indeks + 1 < len(harfler) and harfler[indeks + 1] == "*"
        if harf not in _HARF:
            raise ValueError("yetki")
        cikan.append((_HARF[harf], devir))
        indeks += 2 if devir else 1
    return cikan


def _ham_hedef(satir: dict, yetki: str) -> str:
    tur = satir["tur"]
    if tur == "sema":
        return f"SCHEMA {_ad(satir['ad'])}"
    if tur == "fonksiyon":
        if satir.get("args") and not _ARG.fullmatch(satir["args"]):
            raise ValueError("args")
        return f"FUNCTION {_ad(satir['sema'])}.{_ad(satir['ad'])}({satir.get('args') or ''})"
    if tur == "sutun":
        return f"{yetki} ({_ad(satir['sutun'])}) ON TABLE {_ad(satir['sema'])}.{_ad(satir['ad'])}"
    if satir.get("args") == "S":
        return f"SEQUENCE {_ad(satir['sema'])}.{_ad(satir['ad'])}"
    return f"TABLE {_ad(satir['sema'])}.{_ad(satir['ad'])}"


def _ham_sirala(conn, ham: list[dict]) -> None:
    """Ham ACL metnindeki yetki sırasını GRANT sırasıyla geri yazar."""
    for satir in ham:
        if not satir.get("acl"):
            continue
        ogeler = _acl_parcala(satir["acl"])
        yeniden = list(ogeler)
        if not yeniden:
            continue
        kalan = list(yeniden)
        iptal: list[tuple[str, str, str]] = []
        while kalan:
            secilen = None
            for aday in kalan:
                if any(diger is not aday and diger[2] == aday[0] for diger in kalan):
                    continue
                secilen = aday
                break
            if secilen is None:
                raise RuntimeError("GRANT OPTION zinciri dongusel. CASCADE uygulanmaz.")
            iptal.append(secilen)
            kalan.remove(secilen)
        for alan, harfler, veren in iptal:
            if veren:
                conn.execute(text("SET ROLE " + _ad(veren)))
            try:
                for yetki, _devir in _harf_yetki(harfler):
                    hedef = _ham_hedef(satir, yetki)
                    rol = "PUBLIC" if alan == "" else _ad(alan)
                    if satir["tur"] == "sutun":
                        conn.execute(text(f"REVOKE {hedef} FROM {rol}"))
                    else:
                        conn.execute(text(f"REVOKE {yetki} ON {hedef} FROM {rol}"))
            finally:
                if veren:
                    conn.execute(text("RESET ROLE"))
        for alan, harfler, veren in yeniden:
            grup: dict[bool, list[str]] = {False: [], True: []}
            for yetki, devir in _harf_yetki(harfler):
                grup[devir].append(yetki)
            rol = "PUBLIC" if alan == "" else _ad(alan)
            if veren:
                conn.execute(text("SET ROLE " + _ad(veren)))
            try:
                for devir, yetkiler in grup.items():
                    if not yetkiler:
                        continue
                    if satir["tur"] == "sutun":
                        govde = ", ".join(_ham_hedef(satir, yetki) for yetki in yetkiler)
                        sql = f"GRANT {govde} TO {rol}"
                    else:
                        sql = f"GRANT {', '.join(yetkiler)} ON {_ham_hedef(satir, yetkiler[0])} TO {rol}"
                    if devir:
                        sql += " WITH GRANT OPTION"
                    conn.execute(text(sql))
            finally:
                if veren:
                    conn.execute(text("RESET ROLE"))


def _ham_null_geri(conn, ham: list[dict]) -> None:
    """NULL ACL, GRANT/REVOKE sonrası açık varsayılana döner. 'a' bağı varsa yazılmaz."""
    db = "(SELECT oid FROM pg_database WHERE datname = current_database())"
    for satir in ham:
        if satir.get("acl"):
            continue
        tur = satir["tur"]
        if tur == "sinif":
            conn.execute(
                text(
                    f"""
                    UPDATE pg_class c SET relacl = NULL
                    FROM pg_namespace n
                    WHERE n.oid = c.relnamespace AND n.nspname = :sema AND c.relname = :ad AND c.relkind = :kind
                      AND c.relacl IS NOT NULL
                      AND NOT EXISTS (
                        SELECT 1 FROM pg_shdepend d
                        WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.objsubid = 0
                          AND d.deptype = 'a' AND d.dbid = {db}
                      )
                    """
                ),
                {"sema": satir["sema"], "ad": satir["ad"], "kind": satir["args"]},
            )
        elif tur == "sutun":
            conn.execute(
                text(
                    f"""
                    UPDATE pg_attribute a SET attacl = NULL
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE a.attrelid = c.oid AND n.nspname = :sema AND c.relname = :ad AND a.attname = :sutun
                      AND a.attacl IS NOT NULL
                      AND NOT EXISTS (
                        SELECT 1 FROM pg_shdepend d
                        WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.objsubid = a.attnum
                          AND d.deptype = 'a' AND d.dbid = {db}
                      )
                    """
                ),
                {"sema": satir["sema"], "ad": satir["ad"], "sutun": satir["sutun"]},
            )
        elif tur == "fonksiyon":
            conn.execute(
                text(
                    f"""
                    UPDATE pg_proc p SET proacl = NULL
                    FROM pg_namespace n
                    WHERE n.oid = p.pronamespace AND n.nspname = :sema AND p.proname = :ad
                      AND pg_get_function_identity_arguments(p.oid) = :args
                      AND p.proacl IS NOT NULL
                      AND NOT EXISTS (
                        SELECT 1 FROM pg_shdepend d
                        WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid
                          AND d.deptype = 'a' AND d.dbid = {db}
                      )
                    """
                ),
                {"sema": satir["sema"], "ad": satir["ad"], "args": satir.get("args") or ""},
            )
        elif tur == "sema":
            conn.execute(
                text(
                    f"""
                    UPDATE pg_namespace n SET nspacl = NULL
                    WHERE n.nspname = :ad AND n.nspacl IS NOT NULL
                      AND NOT EXISTS (
                        SELECT 1 FROM pg_shdepend d
                        WHERE d.classid = 'pg_namespace'::regclass AND d.objid = n.oid
                          AND d.deptype = 'a' AND d.dbid = {db}
                      )
                    """
                ),
                {"ad": satir["ad"]},
            )


def acl_geri(url: str, database: str, anlik: dict) -> dict:
    """Anlık görüntüdeki GRANT kümesini uygular. Katalog UPDATE yoktur."""
    engine = _baglan(url, database)
    try:
        with engine.begin() as conn:
            _sahiplik_uygula(conn, list(anlik.get("sahiplik") or []))
            _uygula(conn, list(anlik.get("yetki") or []), _yetkiler(conn))
            _ham_sirala(conn, list(anlik.get("ham") or []))
            _ham_null_geri(conn, list(anlik.get("ham") or []))
            sahipler = _sahipler(conn)
        simdi = acl_anlik(url, database)
        istenen = _yetki_süz(list(anlik.get("yetki") or []), sahipler)
        gelen = _yetki_süz(list(simdi.get("yetki") or []), sahipler)
        acl, ornek = _kume_fark(istenen, gelen, _anahtar)
        bag, bag_ornek = _kume_fark(list(anlik.get("bag") or []), list(simdi.get("bag") or []), _bag_anahtar)
        uzanti = sorted(anlik.get("uzanti") or []) != sorted(simdi.get("uzanti") or [])
        sahip_fark, sahip_ornek = _kume_fark(list(anlik.get("sahiplik") or []), list(simdi.get("sahiplik") or []), _sahiplik_anahtar)
        ham_fark, ham_ornek = _kume_fark(list(anlik.get("ham") or []), list(simdi.get("ham") or []), _ham_anahtar)
        fark = acl + bag + sahip_fark + ham_fark + (1 if uzanti else 0)
        return {
            "fark": fark,
            "acl": acl,
            "bag": bag,
            "sahiplik": sahip_fark,
            "ham": ham_fark,
            "uzanti": 1 if uzanti else 0,
            "ornek": (
                [{"acl": satir} for satir in ornek]
                + [{"bag": satir} for satir in bag_ornek]
                + [{"sahiplik": satir} for satir in sahip_ornek]
                + [{"ham": satir} for satir in ham_ornek]
            )[:8],
        }
    finally:
        engine.dispose()


def _bag_anahtar(satir: dict) -> tuple:
    return (satir["rol"], satir["deptype"], satir["sinif"], satir["nesne"], int(satir["alt"]))


def main_uzanti(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    yol = args[0] if args and args[0] else None
    try:
        adlar = uzanti_kurulacak(yol)
    except (OSError, ValueError):
        return 1
    sys.stdout.write("\n".join(adlar))
    if adlar:
        sys.stdout.write("\n")
    return 0


def _kume_fark(eski: list, yeni: list, anahtar) -> tuple[int, list]:
    sol = {anahtar(s) for s in eski}
    sag = {anahtar(s) for s in yeni}
    ornek = [{"satir": satir} for satir in sorted(sol.symmetric_difference(sag), key=lambda item: tuple(str(p) for p in item))[:4]]
    return len(sol.symmetric_difference(sag)), ornek


if __name__ == "__main__":
    raise SystemExit(main_uzanti())
