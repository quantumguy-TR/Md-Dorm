"""0.1.126. ACL inişi, aktivasyon kilidi, OIDC kapısı ve dış kapı."""

from __future__ import annotations

import os
import socket
import subprocess
from decimal import Decimal
from urllib.parse import quote

from sqlalchemy import create_engine, text

from mdorm.dis_kapi import kapat
from mdorm.errors import ConfigError, MdormError
from mdorm.olcum import arama_olc, kapasite_kabulu
from mdorm.party import _kredi_esik, _segment
from mdorm.security import TokenService, fixture_by_position
from tests.test_altin_aday_101 import _baslik
from tests.test_oidc_neg import _keys, _settings, _token


def _bearer(client, position: str, key: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def test_segment_ve_kredi_esigi_uydurulmaz():
    # MDM-F-004
    assert _segment({}) is None
    assert _kredi_esik({}) is None
    assert _segment({"segment": "A"}) == "A"
    assert _kredi_esik({"kredi_esik": "15"}) == "15"
    try:
        _kredi_esik({"kredi_esik": ""})
        raise AssertionError("bos esik gecti")
    except MdormError as exc:
        assert exc.status == 422


def test_dis_kapi_karar_bekler():
    for kod in ("rabbitmq", "logo", "aktarim", "mernis", "mersis", "kps", "apivom", "katalog_alan", "crm"):
        try:
            kapat(kod)
            raise AssertionError(kod)
        except MdormError as exc:
            assert exc.status == 403 and exc.kod == "KAPALI" and exc.mesaj
    try:
        kapasite_kabulu()
        raise AssertionError("kapasite")
    except MdormError as exc:
        assert exc.kod == "KAPALI"


def test_oidc_hazirligi_kapali_ve_https():
    from mdorm.config import Settings

    with __import__("pytest").raises(ConfigError):
        Settings(
            env="DEV",
            host="127.0.0.1",
            port=8741,
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
            allow_synthetic_oidc=False,
        )
    hazir = Settings(
        env="DEV",
        host="127.0.0.1",
        port=8741,
        database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
        allow_synthetic_oidc=False,
        oidc_issuer="https://ornek.invalid/issuer",
        oidc_audience="mdorm",
        oidc_jwks_uri="https://ornek.invalid/jwks",
        oidc_client_id="mdorm-ornek",
    )
    assert hazir.allow_synthetic_oidc is False
    ayar = _settings()
    ayar.allow_synthetic_oidc = False
    private, jwks = _keys()
    servis = TokenService(ayar)
    principal = servis.verify(_token(private), jwks_fetcher=lambda _url: jwks)
    assert principal.sub == "u-ornek"
    try:
        servis.verify(_token(private, azp="baska-istemci"), jwks_fetcher=lambda _url: jwks)
        raise AssertionError("azp gecti")
    except MdormError as exc:
        assert exc.status == 401
    try:
        from mdorm.security import _fetch_jwks

        _fetch_jwks("http://ornek.invalid/jwks")
        raise AssertionError("http jwks gecti")
    except MdormError as exc:
        assert exc.status == 401
    suresiz = _token(private)
    govde = suresiz.split(".")
    import base64
    import json

    ham = json.loads(base64.urlsafe_b64decode(govde[1] + "=" * (-len(govde[1]) % 4)))
    ham.pop("exp", None)
    from authlib.jose import jwt as ajwt

    yeniden = ajwt.encode({"alg": "RS256", "kid": "ornek-1"}, ham, private)
    yeniden = yeniden.decode() if isinstance(yeniden, bytes) else yeniden
    try:
        servis.verify(yeniden, jwks_fetcher=lambda _url: jwks)
        raise AssertionError("suresiz belirtec gecti")
    except MdormError as exc:
        assert exc.status == 401


def test_aktivasyon_sutunu_ve_kart_cakismasi(client):
    # MDM-N-007
    from tests.test_ilerleme_123 import _katalog, _taraf

    koyuncu, _ = _taraf(client, "Sentetik Kilit Koyuncu", grup_ici=True)
    musteri, _ = _taraf(client, "Sentetik Kilit Musteri")
    _katalog(client)
    govde = {
        "id": "soz-kilit-126",
        "code": "soz-kilit-126",
        "party_a": koyuncu,
        "party_b": musteri,
        "type_code": "SENTETIK",
        "valid_from": "2026-01-01",
    }
    ilk = client.post("/v1/contracts", json=govde, headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-kilit-126"))
    assert ilk.status_code == 201, ilk.text
    ikinci = client.post("/v1/contracts", json=govde, headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-kilit-126-b"))
    assert ikinci.status_code == 409 and ikinci.json()["kod"] == "CELISKI", ikinci.text
    with client.app.state.session_factory() as session:
        try:
            session.execute(text("UPDATE contract_card SET aktivasyon_party_id = :id WHERE id = 'soz-kilit-126'"), {"id": koyuncu})
            raise AssertionError("aktivasyon yazildi")
        except Exception as exc:
            assert "kart yazilamaz" in str(getattr(exc, "orig", exc))
        session.rollback()
    olcum = None
    with client.app.state.session_factory() as session:
        olcum = arama_olc(session, "sentetik")
        session.commit()
    assert olcum["sentetik"] is True and olcum["ms"] >= 0


def test_acl_yukari_asagi_yukari(tmp_path):
    from alembic import command
    from alembic.config import Config

    from tests.pg_lab import initdb_path, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
    from tests.test_geri_085 import LAB_PASSWORD, _psql

    initdb = initdb_path()
    assert initdb is not None
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    data = tmp_path / "pg"
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
    )
    assert init.returncode == 0, (init.stderr or "")[-300:]
    clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    quoted = quote(LAB_PASSWORD, safe="")
    cfg = Config(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "alembic.ini"))
    eski = os.environ.get("MDORM_DATABASE_URL_OWNER")
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0
        env = {**os.environ, "PGPASSWORD": LAB_PASSWORD}
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_acl OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pgcrypto", "pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_acl", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        url = f"postgresql+psycopg://mdorm_owner:{quoted}@127.0.0.1:{port}/mdorm_acl"
        os.environ["MDORM_DATABASE_URL_OWNER"] = url

        def acl() -> list[str]:
            with create_engine(url).connect() as conn:
                fonksiyon = conn.execute(
                    text(
                        """
                        SELECT n.nspname || ' ' || p.proname || ' ' || pg_get_function_identity_arguments(p.oid)
                               || ' ' || coalesce(p.proacl::text, '')
                        FROM pg_proc p
                        JOIN pg_namespace n ON n.oid = p.pronamespace
                        WHERE n.nspname = 'public'
                          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
                        ORDER BY 1
                        """
                    )
                ).scalars().all()
                iliski = conn.execute(
                    text(
                        """
                        SELECT c.relname || ' ' || coalesce(c.relacl::text, '')
                        FROM pg_class c
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'S')
                        ORDER BY 1
                        """
                    )
                ).scalars().all()
            return list(fonksiyon) + list(iliski)

        command.upgrade(cfg, "head")
        once = acl()
        command.downgrade(cfg, "0050_kart_ad")
        with create_engine(url).connect() as conn:
            govde = conn.execute(text("SELECT pg_get_functiondef('mdorm_sozlesme_bagla(text,text,text,text,timestamptz)'::regprocedure)")).scalar()
            indeks = conn.execute(text("SELECT to_regclass('public.altin_sozlesme_tek_bag')")).scalar()
        assert "mdorm_id, contract_id, organization_id" in govde
        assert indeks is None
        command.upgrade(cfg, "head")
        sonra = acl()
        assert sonra == once
        with create_engine(url).connect() as conn:
            acik = conn.execute(
                text(
                    """
                    SELECT count(*)
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public'
                      AND p.prokind = 'f'
                      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
                      AND (
                        p.proacl IS NULL
                        OR EXISTS (
                          SELECT 1 FROM aclexplode(p.proacl) a
                          WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
                        )
                      )
                    """
                )
            ).scalar()
        assert acik == 0
    finally:
        if eski is None:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
        else:
            os.environ["MDORM_DATABASE_URL_OWNER"] = eski
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
