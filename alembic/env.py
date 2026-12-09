from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def _url() -> str:
    import os

    url = os.environ.get("MDORM_DATABASE_URL_OWNER")
    if not url:
        raise RuntimeError("MDORM_DATABASE_URL_OWNER yok. Göç uygulama rolüyle çalıştırılmaz.")
    mode = os.environ.get("MDORM_MIGRATION_MODE")
    expected = os.environ.get("MDORM_MIGRATION_DATABASE")
    if mode or expected:
        from mdorm.cutover import migration_url_allowed

        migration_url_allowed(url, mode or "", expected or "")
    return url


def run_migrations_offline() -> None:
    context.configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    import os

    from sqlalchemy import text

    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        if os.environ.get("MDORM_MIGRATION_MODE"):
            from mdorm.cutover import assert_migration_session

            assert_migration_session(
                connection,
                os.environ.get("MDORM_MIGRATION_DATABASE") or "",
                int(os.environ.get("MDORM_MIGRATION_PORT") or "0"),
                os.environ.get("MDORM_MIGRATION_DATA_DIRECTORY") or "",
            )
            connection.commit()
        if os.environ.get("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE") == "on":
            connection.execute(text("SELECT set_config('mdorm.allow_destructive_downgrade', 'on', false)"))
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
