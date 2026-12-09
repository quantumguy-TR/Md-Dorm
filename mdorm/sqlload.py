from pathlib import Path


def migration_sql(name: str) -> str:
    root = Path(__file__).resolve().parents[1] / "alembic" / "sql" / name
    return root.read_text(encoding="utf-8")
