"""Bağlantı ve çalışma zamanı rol kontrolü. MDM-N-010 göç Alembic ile geri alınır."""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from mdorm.config import Settings
from mdorm.errors import ConfigError


def make_engine(url: str):
    kwargs = {"pool_pre_ping": True, "future": True, "hide_parameters": True}
    if os.environ.get("MDORM_DB_NULL_POOL") == "1":
        kwargs["poolclass"] = NullPool
    return create_engine(url, **kwargs)


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def assert_runtime_db(session: Session, settings: Settings) -> None:
    try:
        row = session.execute(
            text(
                """
                SELECT current_user AS u,
                       r.rolsuper AS super,
                       d.datlocprovider AS provider,
                       d.daticulocale AS locale,
                       has_table_privilege(current_user, 'audit_log', 'INSERT') AS ains,
                       has_table_privilege(current_user, 'audit_log', 'UPDATE') AS aupd,
                       has_table_privilege(current_user, 'audit_log', 'DELETE') AS adel,
                       has_table_privilege(current_user, 'party', 'DELETE') AS pdel
                FROM pg_roles r
                JOIN pg_database d ON d.datname = current_database()
                WHERE r.rolname = current_user
                """
            )
        ).one()
    except Exception as exc:
        raise ConfigError("Veritabanı göçü doğrulanamadı. Önce Alembic upgrade head çalıştırılmalıdır.") from exc
    locale = row.locale or ""
    if row.provider != "i" or not locale.startswith("tr-TR"):
        raise ConfigError("Veritabanı ICU tr-TR değil. Kurulum bu locale ile açılmalıdır.")
    if row.u != settings.db_app_role or row.super or row.aupd or row.adel or row.pdel or not row.ains:
        raise ConfigError(
            "Uygulama bağlantısı kısıtlı mdorm_app rolü olmalıdır. Sahip veya süper kullanıcı ile servis açılmaz."
        )
