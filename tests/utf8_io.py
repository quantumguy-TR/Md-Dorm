"""Alt süreç metni UTF-8. Windows charmap `ı` kodlamaz."""

from __future__ import annotations

import os


def prepare_text_kwargs(args, kwargs: dict) -> dict:
    prepared = dict(kwargs)
    if prepared.get("text") or prepared.get("universal_newlines"):
        prepared.setdefault("encoding", "utf-8")
    env = prepared.get("env")
    env = os.environ.copy() if env is None else dict(env)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    command = args[0] if isinstance(args, (list, tuple)) and args else args
    if command is not None and "psql" in str(command).lower():
        env.setdefault("PGCLIENTENCODING", "UTF8")
    prepared["env"] = env
    return prepared
