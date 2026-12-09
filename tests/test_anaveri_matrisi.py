"""Kapsam matrisi. Her hücrede gerçek tablo, OpenAPI yolu, yönlendirici ve o yolu çağıran test."""

import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path

import yaml
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "traceability" / "anaveri-matrisi.json"
OPENAPI = ROOT / "openapi" / "openapi.yaml"


def _module(path: Path):
    if path.resolve() == Path(__file__).resolve():
        return sys.modules[__name__]
    name = "matris_" + path.stem
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _exercises(source: str, api: str) -> bool:
    return re.search(re.escape(api) + r"(?![A-Za-z0-9_/-])", source) is not None


def test_a1_anaveri_katalogu(client):
    listed = client.get("/v1/anaveri", headers=_writer(client))
    assert listed.status_code == 200, listed.text
    paths = {row["yol"] for row in listed.json()["kayitlar"]}
    assert "/v1/anaveri/lokasyonlar" in paths
    assert "/v1/anaveri/malzeme" in paths
    assert listed.json()["surum_kaydi"] >= 0


def _writer(client) -> dict:
    from ulid import ULID

    from mdorm.security import fixture_by_position

    token = client.app.state.tokens.issue(fixture_by_position("POZ-MDM-UZMAN-01"), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def _route_paths(app) -> set[str]:
    found: set[str] = set()

    def walk(route) -> None:
        if type(route).__name__ == "_IncludedRouter":
            for child in route.original_router.routes:
                walk(child)
            return
        path = getattr(route, "path", None)
        if path:
            found.add(path)

    for route in app.routes:
        walk(route)
    return found


def test_matris_her_hucre_tablo_api_ve_test(client):
    data = json.loads(MATRIX.read_text(encoding="utf-8"))
    rows = data["satirlar"]
    assert data["kabul_iddiasi"] is False
    assert len(rows) == len({row["hucre"] for row in rows}) == 85
    schema = client.app.openapi()
    packaged = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    app_paths = _route_paths(client.app)
    with client.app.state.session_factory() as session:
        tables = {
            name
            for (name,) in session.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
            )
        }
    missing = []
    for row in rows:
        api = row["api"]
        if row["tablo"] not in tables:
            missing.append(f"{row['hucre']} tablo {row['tablo']}")
        if api not in schema["paths"] or api not in packaged["paths"]:
            missing.append(f"{row['hucre']} openapi {api}")
        if api not in app_paths:
            missing.append(f"{row['hucre']} yonlendirici {api}")
        test_id = row.get("test_id") or ""
        path = ROOT / row["test"]
        if not test_id or not path.is_file():
            missing.append(f"{row['hucre']} test {row.get('test')} {test_id}")
            continue
        fn = getattr(_module(path), test_id, None)
        source = inspect.getsource(fn) if callable(fn) else ""
        if not callable(fn) or not _exercises(source, api) or ("client.get" not in source and "client.post" not in source):
            missing.append(f"{row['hucre']} test calistirmiyor {test_id} {api}")
    assert not missing, missing
