"""Test kurulumu sahip rolüyle yazar. Uygulama rolünün kart kilidini delmez."""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text


def sahip_yaz(sql: str, params: dict | None = None) -> None:
    engine = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})
    engine.dispose()


def kart_yaz(session, sql: str, params: dict | None = None) -> None:
    kullanici = session.execute(text("SELECT current_user")).scalar()
    if kullanici == "mdorm_owner":
        session.execute(text(sql), params or {})
        return
    sahip_yaz(sql, params)
