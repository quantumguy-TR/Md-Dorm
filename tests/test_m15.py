"""0.1.5 yaşam döngüsü. Örnek kart ve eşik test verisidir, ek değildir.

MDM-F-006 MDM-F-007 MDM-F-009 MDM-F-014 MDM-F-016 MDM-F-022
"""

import re
from threading import Barrier, Thread

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from ulid import ULID

from mdorm.domain import un_number_gecerli
from mdorm.errors import MdormError
from mdorm.party import utcnow
from mdorm.process_tree import plan_process_stop
from mdorm.security import Principal, fixture_by_position
from mdorm.validators import sentetik_vkn
from tests.test_milestone import _party, bearer


WEIGHTS = {name: 1 for name in ("tamlik", "teklik", "dogruluk", "tutarlilik", "guncellik", "gecerlilik")}
THRESHOLDS = {"yesil": 90, "sari": 75}


def _category_leaf(client) -> str:
    parent = None
    last = None
    for level, code in ((1, "L1"), (2, "L2"), (3, "L3"), (4, "L4")):
        body = {"code": code, "title": f"Seviye {level}", "level": level, "valid_from": "2026-01-01"}
        if parent:
            body["parent_id"] = parent
        if level == 4:
            body["sector_code"] = "04"
        opened = client.post("/v1/categories", json=body, headers=bearer(client, "POZ-MDM-UZMAN-01"))
        assert opened.status_code == 201, opened.text
        parent = opened.json()["id"]
        last = parent
    return last


def test_kategori_urun_musteri_ambalaj_tehlike_ve_ardil(client):
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "URN1", "packaging_code": "AMB1", "title": "Örnek ürün", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert sku.status_code == 201, sku.text
    assert sku.json()["status"] == "TASLAK"
    client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    leaf = _category_leaf(client)
    assigned = client.post(
        f"/v1/products/{sku.json()['product_id']}/categories",
        json={"category_id": leaf, "valid_from": "2026-02-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["version"] == 1
    party = _party(client)
    pack = client.post(
        "/v1/customer-packs",
        json={"party_id": party, "sku_id": sku.json()["sku_id"], "label": "Örnek marka ambalajı"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert pack.status_code == 201, pack.text
    assert pack.json()["status"] == "TASLAK"
    client.post(f"/v1/customer-packs/{pack.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    hidden = client.get("/v1/products", headers=bearer(client, "POZ-MDM-UZMAN-02"))
    assert hidden.json()["items"] == []
    visible = client.get("/v1/products", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert visible.json()["items"][0]["sku"] == "URN1AMB1"
    missing = client.post(
        f"/v1/products/{sku.json()['product_id']}/hazards",
        json={"un_number": "UN1203", "hazard_class": "SINIF-YOK"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert missing.status_code == 409
    assert missing.json()["kod"] == "KATALOG_YOK"
    client.post(
        "/v1/catalog-values",
        json={"list_code": "HAZARD_CLASS", "value_code": "ORNEK", "label": "Örnek sınıf"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    hazard = client.post(
        f"/v1/products/{sku.json()['product_id']}/hazards",
        json={"un_number": "UN1203", "hazard_class": "ORNEK"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert hazard.status_code == 201, hazard.text
    first = client.post(
        "/v1/org-units",
        json={"title": "Eski", "valid_from": "2020-01-01", "managerial": {}, "legal": {}, "financial": {}, "physical": {}},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    second = client.post(
        "/v1/org-units",
        json={"title": "Yeni", "valid_from": "2026-01-01", "managerial": {}, "legal": {}, "financial": {}, "physical": {}},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    client.post(f"/v1/org-units/{first.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    client.post(f"/v1/org-units/{second.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    link = client.post(
        "/v1/org-units/succession",
        json={"predecessor_id": first.json()["id"], "successor_id": second.json()["id"], "valid_from": "2026-06-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert link.status_code == 201, link.text
    cycle = client.post(
        "/v1/org-units/succession",
        json={"predecessor_id": second.json()["id"], "successor_id": first.json()["id"], "valid_from": "2026-07-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert cycle.status_code == 422
    seen = client.get(
        f"/v1/org-units/{first.json()['id']}/succession",
        params={"as_of": "2099-01-01T00:00:00Z"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert seen.json()["ardil"] == second.json()["id"]
    assert seen.json()["tarihsel"] is True


def test_tip1_zincir_ve_tip3_kart(client):
    refused = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 3,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Tip Üç Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
                "changed_fields": ["title_raw"],
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    submitted = client.post(f"/v1/change-requests/{refused.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert submitted.status_code == 409
    assert submitted.json()["kod"] == "TIP3_ALAN_KARTI_YOK"
    card = client.post(
        "/v1/field-cards",
        json={"entity_type": "party", "field_name": "title_raw", "routine": True, "critical": False, "example": True, "note": "ÖRNEK kart"},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert card.status_code == 201, card.text
    again = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 3,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Tip Üç Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
                "changed_fields": ["title_raw"],
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    done = client.post(f"/v1/change-requests/{again.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "AKTIF"
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 1,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Tip Bir Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert task.status_code == 200, task.text
    current = task.json()["gorev"]
    for position in ("POZ-KONSEY-01", "POZ-KOMITE-01", "POZ-ICRA-01"):
        denied = client.post(
            f"/v1/approvals/{current}/decision",
            json={"decision": "ONAY", "reason": "acan olmaz"},
            headers=bearer(client, "POZ-MDM-UZMAN-01"),
        )
        assert denied.status_code == 403
        step = client.post(
            f"/v1/approvals/{current}/decision",
            json={"decision": "ONAY", "reason": "halka onay"},
            headers=bearer(client, position),
        )
        assert step.status_code == 200, step.text
        current = step.json().get("gorev", current)
    assert step.json()["durum"] == "AKTIF"


def test_kvkk_sure_yok_bekletme_ve_maskeli_iz(client):
    party = _party(client)
    blocked = client.post(f"/v1/parties/{party}/destroy", headers=bearer(client, "POZ-KVKK-01"))
    assert blocked.status_code == 409
    assert blocked.json()["kod"] == "SAKLAMA_SURESI_YOK"
    written = client.post(
        "/v1/retention-rules",
        json={"data_class": "IC", "period_days": 30, "note": "Testin verdiği süre"},
        headers=bearer(client, "POZ-KVKK-01"),
    )
    assert written.status_code == 201
    assert written.json()["durum"] == "TASLAK"
    assert written.json()["period_days"] is None
    same = client.post("/v1/retention-rules/IC/approve", headers=bearer(client, "POZ-KVKK-01"))
    assert same.status_code == 403
    approved = client.post("/v1/retention-rules/IC/approve", headers=bearer(client, "POZ-HUKUK-01"))
    assert approved.status_code == 200
    assert approved.json()["period_days"] == 30
    early = client.post(f"/v1/parties/{party}/destroy", headers=bearer(client, "POZ-KVKK-02"))
    assert early.json()["kod"] == "SURE_DOLMADI"
    hold = client.post(
        "/v1/legal-holds",
        json={"entity_type": "party", "entity_id": party, "reason": "örnek bekletme"},
        headers=bearer(client, "POZ-KVKK-01"),
    )
    assert hold.status_code == 201
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE party SET recorded_at = '2000-01-01T00:00:00Z' WHERE id = :id"), {"id": party})
    held = client.post("/v1/legal-holds", json={"entity_type": "PARTY", "entity_id": party, "reason": "büyük harf"}, headers=bearer(client, "POZ-HUKUK-01"))
    assert held.status_code == 201
    blocked_hold = client.post(f"/v1/parties/{party}/destroy", headers=bearer(client, "POZ-KVKK-02"))
    assert blocked_hold.json()["kod"] == "HUKUKI_BEKLETME"
    page = client.get("/giris")
    assert page.status_code == 200
    identity = client.get("/v1/identity/provider", headers=bearer(client, "POZ-BT-01"))
    assert identity.json()["yapilandirma"] == "EKSIK"
    assert "issuer" in identity.json()["eksik_alanlar"]
    assert "Standart OIDC" in identity.json()["uygulama"]


def test_kalite_sorun_dis_dogrulama_ve_zincir(client):
    bare = client.post("/v1/quality/scores", json={"dimensions": {}}, headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert bare.status_code == 409
    scored = client.post(
        "/v1/quality/scores",
        json={
            "entity_type": "party",
            "entity_id": "ornek",
            "dimensions": {name: 100 for name in WEIGHTS},
            "weights": WEIGHTS,
            "thresholds": THRESHOLDS,
            "open_issue": True,
            "root_cause": "veri",
            "summary": "örnek skor",
        },
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert scored.status_code == 201, scored.text
    assert scored.json()["sla"] == "SLA_YAPILANDIRILMADI"
    issue = scored.json()["sorun"]
    assigned = client.post(f"/v1/quality/issues/{issue}/status", json={"status": "ATANDI"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert assigned.status_code == 200
    fixed = client.post(f"/v1/quality/issues/{issue}/status", json={"status": "DUZELTILDI"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert fixed.status_code == 200
    denied = client.post(f"/v1/quality/issues/{issue}/status", json={"status": "DOGRULANDI"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert denied.status_code == 403
    verified = client.post(f"/v1/quality/issues/{issue}/status", json={"status": "DOGRULANDI"}, headers=bearer(client, "POZ-MDM-KONTROL-02"))
    assert verified.status_code == 200, verified.text
    unknown = client.post("/v1/external/verify", json={"source": "MERSIS", "id_type": "VKN", "id_value": "0000000000"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert unknown.json()["sonuc"] == "DOGRULANAMADI"
    assert unknown.json()["canli"] is False
    sample = sentetik_vkn()
    saved = client.post(
        "/v1/external/fixtures",
        json={"source": "GIB", "id_type": "VKN", "id_value": sample, "example": True, "payload": {"ornek": True}},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert saved.status_code == 201
    matched = client.post("/v1/external/verify", json={"source": "GIB", "id_type": "VKN", "id_value": sample}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert matched.json()["sonuc"] == "ORNEK_ESLESTI"
    real = client.post(
        "/v1/external/fixtures",
        json={"source": "KPS", "id_type": "TCKN", "id_value": "10000000000", "example": False, "payload": {}},
        headers=bearer(client, "POZ-PLATFORM-01"),
    )
    assert real.status_code == 422
    table = client.post(
        "/v1/approval-chains",
        json={
            "code": "ORNEK-ZINCIR",
            "example": True,
            "rows": [{"sektor": "04", "amount_gt": 10, "titles": ["ORNEK_UNVAN"]}],
        },
        headers=bearer(client, "POZ-KURAL-YAZAR-01"),
    )
    assert table.status_code == 201, table.text
    own = client.post(f"/v1/approval-chains/{table.json()['id']}/publish", headers=bearer(client, "POZ-KURAL-YAZAR-01"))
    assert own.status_code == 403
    published = client.post(f"/v1/approval-chains/{table.json()['id']}/publish", headers=bearer(client, "POZ-KURAL-ONAY-01"))
    assert published.status_code == 200, published.text
    decision = client.post("/v1/approval-chains/ORNEK-ZINCIR/evaluate", json={"sektor": "04", "tutar_tl": 11}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert decision.json()["zincir"] == ["ORNEK_UNVAN"]
    assert decision.json()["ornek"] is True
    unset = client.post(
        "/v1/approval-chains",
        json={
            "code": "PARAMETRELI",
            "example": True,
            "rows": [{"sektor": "04", "parameter_code": "PRM-MDM-02", "titles": ["OLMAMALI"]}],
        },
        headers=bearer(client, "POZ-KURAL-YAZAR-01"),
    )
    client.post(f"/v1/approval-chains/{unset.json()['id']}/publish", headers=bearer(client, "POZ-KURAL-ONAY-01"))
    failed = client.post("/v1/approval-chains/PARAMETRELI/evaluate", json={"sektor": "04", "tutar_tl": 1}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert failed.status_code == 409
    assert failed.json()["kod"] == "PARAMETRE_YAPILANDIRILMADI"


def test_imha_tutanagi_degistirilemez(client):
    party = _party(client)
    client.post(
        "/v1/retention-rules",
        json={"data_class": "IC", "period_days": 1, "note": "Kısa örnek süre"},
        headers=bearer(client, "POZ-KVKK-01"),
    )
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE party SET recorded_at = '2000-01-01T00:00:00Z' WHERE id = :id"), {"id": party})
    with client.app.state.engine.connect() as conn:
        vkn = conn.execute(text("SELECT id_value FROM party_identifier WHERE party_id = :id"), {"id": party}).scalar()
    client.post("/v1/retention-rules/IC/approve", headers=bearer(client, "POZ-HUKUK-01"))
    destroyed = client.post(f"/v1/parties/{party}/destroy", headers=bearer(client, "POZ-KVKK-02"))
    assert destroyed.status_code == 409
    assert destroyed.json()["kod"] == "A09_ACIK"
    view = client.get(f"/v1/parties/{party}", headers=bearer(client, "POZ-KVKK-01"))
    assert view.json()["party"]["status"] == "AKTIF"
    assert view.json()["party"]["title_raw"] != "IMHA EDILDI"
    with client.app.state.engine.connect() as conn:
        certs = conn.execute(text("SELECT count(*) FROM destruction_certificate")).scalar()
        values = conn.execute(text("SELECT id_value FROM party_identifier WHERE party_id = :id"), {"id": party}).scalars().all()
    assert certs == 0
    assert vkn in values


def test_birlestirme_yarisi(client, clean):
    left = _party(client)
    right = _party(client)
    factory = sessionmaker(bind=clean, expire_on_commit=False, future=True)
    principal = Principal(**{key: fixture_by_position("POZ-MDM-UZMAN-01")[key] for key in ("sub", "position_code", "position_title")}, roles=tuple(fixture_by_position("POZ-MDM-UZMAN-01")["roles"]), sektor=tuple(fixture_by_position("POZ-MDM-UZMAN-01")["sektor"]), firma=tuple(fixture_by_position("POZ-MDM-UZMAN-01")["firma"]))
    barrier = Barrier(2)
    codes = []

    def work():
        session = factory()
        barrier.wait()
        try:
            from mdorm.masterdata import request_merge

            request_merge(session, principal, left, right, "yarış", utcnow())
            session.commit()
            codes.append("TAMAM")
        except MdormError as exc:
            session.rollback()
            codes.append(exc.kod)
        finally:
            session.close()

    threads = [Thread(target=work), Thread(target=work)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == ["BIRLESTIRME", "TAMAM"]


def test_denetim_es_zamanli(clean):
    from mdorm.auditlog import append_audit, verify_audit

    factory = sessionmaker(bind=clean, expire_on_commit=False, future=True)
    barrier = Barrier(4)

    def work(index: int):
        session = factory()
        barrier.wait()
        append_audit(session, at=utcnow(), actor=f"u-{index}", position="POZ", action="YUK", object_ref=str(index), detail={"n": index})
        session.commit()
        session.close()

    threads = [Thread(target=work, args=(index,)) for index in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    session = factory()
    report = verify_audit(session)
    session.close()
    assert report["tamam"] is True


def test_gorm_partiyi_korur(client):
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    party = _party(client)
    client.app.state.engine.dispose()
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    command.downgrade(config, "0004_alanlar")
    try:
        with client.app.state.engine.connect() as conn:
            found = conn.execute(text("SELECT status FROM party WHERE id = :id"), {"id": party}).scalar()
            missing = conn.execute(text("SELECT to_regclass('public.field_card')")).scalar()
        assert found == "AKTIF"
        assert missing is None
    finally:
        command.upgrade(config, "head")


@given(st.integers(min_value=0, max_value=9999))
@settings(max_examples=20)
def test_un_roundtrip(number: int):
    assert un_number_gecerli(f"UN{number:04d}")


@given(st.text(alphabet="abcXYZ-", min_size=1, max_size=12))
@settings(max_examples=20)
def test_un_gecersiz(raw: str):
    if re.fullmatch(r"UN\d{4}", raw.upper()):
        return
    assert un_number_gecerli(raw) is False


def test_bosluk_matrisi_siniflari():
    import json
    from pathlib import Path

    data = json.loads(Path("traceability/bosluk-matrisi.json").read_text(encoding="utf-8"))
    assert data["kabul_iddiasi"] is False
    assert any(row["sinif"] == "uygulanmadi" for row in data["satirlar"])
    assert any(row["sinif"] == "katalog_yok" for row in data["satirlar"])
    for row in data["satirlar"]:
        assert row["sinif"] in data["siniflar"]
        if row["sinif"] == "fonksiyon_testli":
            assert row["test"].startswith("tests/")


def test_yol_icinde_nokta_nokta_reddi():
    root = r"C:\Operator\MDORM-DEV"
    launcher = 51001
    plan = plan_process_stop(
        launcher_pid=launcher,
        recorded_start="t1",
        processes=[{"pid": launcher, "ppid": 4, "exe": root + r"\.venv\..\Other\python.exe", "started": "t1"}],
        install_root=root,
        listeners=[{"pid": launcher, "port": 8741}],
        expected_port=8741,
        metadata_root=root,
    )
    assert plan["durdurulacak"] == []
    reparse = plan_process_stop(
        launcher_pid=launcher,
        recorded_start="t1",
        processes=[{"pid": launcher, "ppid": 4, "exe": root + r"\.venv\Scripts\python.exe", "started": "t1", "reparse": True}],
        install_root=root,
        listeners=[{"pid": launcher, "port": 8741}],
        expected_port=8741,
        metadata_root=root,
        reparse=True,
    )
    assert reparse["kod"] == "REPARSE"
