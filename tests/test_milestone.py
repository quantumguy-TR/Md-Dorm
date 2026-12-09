"""WP dilimi: süreç ağacı, SKU, birleştirme, DMN, kalite ve tüketici yinelemesi.

MDM-F-005 MDM-F-006 MDM-F-008 MDM-F-009 MDM-F-011 MDM-F-012 MDM-F-014 MDM-F-015 MDM-F-016 MDM-F-028 MDM-F-029 MDM-F-030 MDM-F-033 MDM-I-001 MDM-I-014
"""

import json
from pathlib import Path

from ulid import ULID

from mdorm.engines import decide_duplicate, derive_sku, import_dmn, quality_score, similarity
from mdorm.errors import MdormError
from mdorm.process_tree import plan_process_stop
from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_vkn
import pytest


def bearer(client, position: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def test_surec_agaci_cocugu_durdurur_yabanciyi_ve_3884_dokunmaz():
    root = r"C:\Operator\MDORM-DEV"
    launcher = 41001
    child = 41002
    processes = [
        {"pid": 3884, "ppid": 100, "exe": r"C:\Other\python.exe", "started": "t0"},
        {"pid": launcher, "ppid": 4, "exe": root + r"\.venv\Scripts\python.exe", "started": "t1"},
        {"pid": child, "ppid": launcher, "exe": root + r"\.venv\Scripts\python.exe", "started": "t2"},
        {"pid": 50, "ppid": launcher, "exe": r"C:\Windows\System32\cmd.exe", "started": "t3"},
        {"pid": 77, "ppid": 4, "exe": root + r"\pgsql\bin\postgres.exe", "started": "t4"},
    ]
    listeners = [{"pid": child, "port": 8741}]
    plan = plan_process_stop(
        launcher_pid=launcher,
        recorded_start="t1",
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
    )
    assert plan["durdurulacak"] == [child, launcher]
    missing_start = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
    )
    assert missing_start["kod"] == "SAHIPLIK"
    assert missing_start["durdurulacak"] == []
    assert 3884 not in plan["durdurulacak"]
    assert 77 not in plan["durdurulacak"]
    legacy = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=r"C:\Operator\BASKA\MDORM-DEV",
    )
    assert legacy["kod"] == "SAHIPLIK"
    assert legacy["durdurulacak"] == []
    port_mismatch = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
        metadata_port=8750,
    )
    assert port_mismatch["kod"] == "SAHIPLIK"
    assert port_mismatch["durdurulacak"] == []
    ambiguous = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=None,
        processes=processes,
        install_root=root,
        listeners=[],
        expected_port=8741,
        metadata_root=root,
    )
    assert ambiguous["kod"] == "SAHIPLIK"
    assert ambiguous["durdurulacak"] == []
    reused = plan_process_stop(
        launcher_pid=launcher,
        recorded_start="baska",
        processes=processes,
        install_root=root,
        listeners=listeners,
        expected_port=8741,
        metadata_root=root,
    )
    assert reused["kod"] == "PID_YENIDEN"
    assert reused["durdurulacak"] == []
    protected = plan_process_stop(launcher_pid=3884, recorded_start=None, processes=processes, install_root=root, expected_port=8741, metadata_root=root, listeners=listeners)
    assert protected["kod"] == "KORUNAN_PID"
    escaped = plan_process_stop(
        launcher_pid=launcher,
        recorded_start="t1",
        processes=[{"pid": launcher, "ppid": 4, "exe": root + r"-EXTRA\.venv\Scripts\python.exe", "started": "t1"}],
        install_root=root,
        listeners=[{"pid": launcher, "port": 8741}],
        expected_port=8741,
        metadata_root=root,
    )
    assert escaped["durdurulacak"] == []
    assert "10676" not in Path("mdorm/process_tree.py").read_text(encoding="utf-8")
    assert "2672" not in Path("mdorm/process_tree.py").read_text(encoding="utf-8")


def test_mdm_f005_sku_ayiricisiz():
    assert derive_sku("TUZ01", "C25") == "TUZ01C25"


def test_mdm_f012_kalite_parametresiz_ve_acik_agirlik():
    with pytest.raises(MdormError):
        quality_score({"tamlik": 100, "teklik": 100, "dogruluk": 100, "tutarlilik": 100, "guncellik": 100, "gecerlilik": 100}, None, None)
    weights = {name: 1 for name in ("tamlik", "teklik", "dogruluk", "tutarlilik", "guncellik", "gecerlilik")}
    scored = quality_score(
        {"tamlik": 100, "teklik": 100, "dogruluk": 80, "tutarlilik": 80, "guncellik": 80, "gecerlilik": 80},
        weights,
        {"yesil": 90, "sari": 75},
    )
    assert scored["bant"] in {"YESIL", "SARI", "KIRMIZI"}


def test_mdm_f015_esik_yok():
    assert similarity("AŞ", "AS") < 1
    with pytest.raises(MdormError):
        decide_duplicate(0.9, None, None)


def test_mdm_f011_dmn_function_reddi():
    with pytest.raises(MdormError):
        import_dmn("<definitions><decisionTable><rule><inputEntry>function x</inputEntry></rule></decisionTable></definitions>")
    parsed = import_dmn(
        """<definitions><decisionTable hitPolicy="UNIQUE"><input id="a"/><output id="sonuc"/>
        <rule><inputEntry>== true</inputEntry><outputEntry>KESIN_ENGEL</outputEntry></rule></decisionTable></definitions>"""
    )
    assert parsed["hit_policy"] == "UNIQUE"
    assert parsed["zen_hit_policy"] is None
    assert parsed["degerlendirme"] == "collect_sayim"


def test_mdm_f016_birlestirme_ve_ayirma(client):
    def party(sektor="04"):
        vkn = sentetik_vkn()
        opened = client.post(
            "/v1/change-requests",
            json={
                "entity_type": "party",
                "change_type": 2,
                "channel": "UYGULAMA",
                "source": "KULLANICI",
                "payload": {
                    "party_type": "TUZEL",
                    "title_raw": "Birlestirme Sanayi Limited Sirketi",
                    "country": "TR",
                    "data_class": "IC",
                    "scope_firma": ["702"],
                    "scope_sektor": [sektor],
                    "identifiers": [{"id_type": "VKN", "id_value": vkn, "country": "TR"}],
                    "valid_from": "2026-01-01",
                },
            },
            headers=bearer(client, "POZ-MDM-UZMAN-01"),
        )
        task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01")).json()["gorev"]
        approved = client.post(
            f"/v1/approvals/{task}/decision",
            json={"decision": "ONAY", "reason": "birlestirme hazir"},
            headers=bearer(client, "POZ-MDM-KONTROL-01"),
        )
        return approved.json()["entity_id"]

    survivor = party()
    source = party()
    opened = client.post(
        "/v1/merges",
        json={"survivor_id": survivor, "source_id": source, "reason": "sentetik cift kayit"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 202, opened.text
    task = opened.json()["gorev"]
    denied = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "acan onaylayamaz"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert denied.status_code == 403
    merged = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "kaynak pasif kalsin"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert merged.status_code == 200, merged.text
    assert client.get(f"/v1/parties/{source}", headers=bearer(client, "POZ-MDM-KONTROL-01")).json()["party"]["status"] == "PASIF"
    unmerged = client.post(f"/v1/merges/{merged.json()['id']}/unmerge", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert unmerged.status_code == 403
    assert client.post(f"/v1/merges/{merged.json()['id']}/unmerge", headers=bearer(client, "POZ-MDM-KONTROL-01")).status_code == 403
    separated = client.post(f"/v1/merges/{merged.json()['id']}/unmerge", headers=bearer(client, "POZ-MDM-KONTROL-02"))
    assert separated.status_code == 200, separated.text
    assert client.get(f"/v1/parties/{source}", headers=bearer(client, "POZ-MDM-KONTROL-02")).json()["party"]["status"] == "AKTIF"


def test_mdm_f029_sozlesme_katalogu_yok_ve_dmn_api(client):
    missing = client.post(
        "/v1/contracts",
        json={"code": "S-1", "party_a": "yok", "party_b": "yok", "type_code": "CT-YOK", "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert missing.status_code == 409
    assert missing.json()["kod"] == "KATALOG_YOK"
    added = client.post(
        "/v1/catalog-values",
        json={"list_code": "SOZLESME_TURU", "value_code": "SENTETIK", "label": "Sentetik tür"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert added.status_code == 201
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "TUZ01", "packaging_code": "C25", "title": "Sentetik tuz", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert sku.status_code == 201
    assert sku.json()["sku"] == "TUZ01C25" and sku.json()["status"] == "TASLAK"
    hidden_sku = client.get("/v1/products", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert all(item["sku"] != "TUZ01C25" for item in hidden_sku.json()["items"])
    own_sku = client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert own_sku.status_code == 403 and own_sku.json()["kod"] == "DORT_GOZ"
    approved_sku = client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert approved_sku.status_code == 200 and approved_sku.json()["status"] == "ONAYLI"
    org = client.post(
        "/v1/org-units",
        json={"title": "Merkez", "managerial": {"kademe": "1"}, "legal": {}, "financial": {}, "physical": {}, "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert org.status_code == 201
    assert org.json()["code"].startswith("ORG-") and org.json()["status"] == "TASLAK"
    hidden_org = client.get("/v1/org-units", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert all(item["id"] != org.json()["id"] for item in hidden_org.json()["items"])
    own_org = client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert own_org.status_code == 403 and own_org.json()["kod"] == "DORT_GOZ"
    approved_org = client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert approved_org.status_code == 200 and approved_org.json()["status"] == "ONAYLI"
    dmn = client.post(
        "/v1/rules/dmn",
        json={"xml": "<definitions><businessKnowledgeModel/></definitions>"},
        headers=bearer(client, "POZ-KURAL-YAZAR-01"),
    )
    assert dmn.status_code == 422
    listed = client.get("/v1/products", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert listed.json()["items"][0]["sku"] == "TUZ01C25"
    place = client.post(
        "/v1/locations",
        json={"code": "LOK-SENTETIK", "city": "İstanbul", "district": "Tuzla", "neighborhood": "Tepeören"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert place.status_code == 201, place.text
    assert place.json()["code"] == "LOK-SENTETIK" and place.json()["status"] == "TASLAK"
    own_place = client.post(
        f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla",
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert own_place.status_code == 403 and own_place.json()["kod"] == "DORT_GOZ"
    places = client.get("/v1/locations", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert all(item["code"] != "LOK-SENTETIK" for item in places.json()["items"])
    drafts = client.get("/v1/locations", params={"durum": "TASLAK"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert drafts.json()["items"][0]["city"] == "İstanbul"


def test_tuketici_yineleme(client, tmp_path: Path):
    message = {"id": "01MSG", "type": "party.created", "data": {"ad": "Şırnak"}}
    (tmp_path / "a.json").write_text(json.dumps(message), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps({"type": "adsiz"}), encoding="utf-8")
    client.app.state.settings.sim_broker_dir = str(tmp_path)
    headers = bearer(client, "POZ-MDM-KONTROL-01")
    first = client.post("/v1/outbox/consume-sim", json={"dizin": "."}, headers=headers)
    second = client.post("/v1/outbox/consume-sim", json={"dizin": "."}, headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert first.status_code == 200, first.text
    assert first.json()["kabul"] == 1
    assert first.json()["olü"] == 1
    assert second.json()["yineleme"] == 1
    assert second.json()["olü"] == 1


def test_gunluk_dogrulama_zamanlanmaz(clean):
    from mdorm.cli import main

    assert main(["jobs", "daily"]) == 0


def _party(client, sektor="04", grup=False):
    vkn = sentetik_vkn()
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Kapı Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": [sektor],
                "identifiers": [{"id_type": "VKN", "id_value": vkn, "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01")).json()["gorev"]
    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "kapı tarafı"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200, approved.text
    party_id = approved.json()["entity_id"]
    if grup:
        from tests.test_ilerleme_117 import _yon

        oner = client.post(
            "/api/v1/taraf/grup-sirket",
            json={"vkn": vkn, "gerekce": "sentetik grup sirketi"},
            headers=_yon(client, key="grup-milestone"),
        )
        assert oner.status_code == 200, oner.text
        yayin = client.post(
            f"/api/v1/taraf/grup-sirket/{oner.json()['id']}/onay",
            headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="grup-milestone-onay"),
        )
        assert yayin.status_code == 200, yayin.text
    return party_id


def test_mdm_f029_iki_kapi_ve_metin_dusunce_onay_duser(client):
    client.post(
        "/v1/catalog-values",
        json={"list_code": "SOZLESME_TURU", "value_code": "SENTETIK", "label": "Sentetik tür"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    body = {
        "code": "SZ-SENTETIK-1",
        "party_a": _party(client, grup=True),
        "party_b": _party(client),
        "type_code": "SENTETIK",
        "valid_from": "2026-01-01",
        "excerpt": "Sentetik hüküm metni bir.",
    }
    opened = client.post("/v1/contracts", json=body, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert opened.status_code == 201, opened.text
    contract_id = opened.json()["id"]
    assert opened.json()["status"] == "TASLAK"
    early = client.post(f"/v1/contracts/{contract_id}/gates/KAPI1", headers=bearer(client, "POZ-HUKUK-01"))
    assert early.status_code == 409 and early.json()["kod"] == "DORT_GOZ"
    own_card = client.post(f"/v1/contracts/{contract_id}/onayla", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert own_card.status_code == 403 and own_card.json()["kod"] == "DORT_GOZ"
    released = client.post(f"/v1/contracts/{contract_id}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert released.status_code == 200 and released.json()["status"] == "KAPI1_BEKLIYOR"
    gate1 = client.post(f"/v1/contracts/{contract_id}/gates/KAPI1", headers=bearer(client, "POZ-HUKUK-01"))
    assert gate1.status_code == 200, gate1.text
    assert gate1.json()["status"] == "KAPI2_BEKLIYOR"
    changed = client.post(
        f"/v1/contracts/{contract_id}/clauses",
        json={"excerpt": "Sentetik hüküm metni iki."},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["onay_dustu"] is True
    again = client.post(f"/v1/contracts/{contract_id}/gates/KAPI1", headers=bearer(client, "POZ-HUKUK-01"))
    blocked = client.post(f"/v1/contracts/{contract_id}/gates/KAPI2", headers=bearer(client, "POZ-HUKUK-01"))
    assert blocked.status_code == 403
    live = client.post(f"/v1/contracts/{contract_id}/gates/KAPI2", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    assert again.status_code == 200
    assert live.status_code == 200, live.text
    assert live.json()["status"] == "YURURLUKTE"


def test_mdm_f006_f008_f009_kategori_org_zaman(client):
    denied = client.post(
        "/v1/categories",
        json={"code": "K1", "title": "Grup", "level": 1, "sector_code": "04", "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert denied.status_code == 422
    root = client.post(
        "/v1/categories",
        json={"code": "K1", "title": "Grup", "level": 1, "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert root.status_code == 201, root.text
    leaf = client.post(
        "/v1/categories",
        json={"code": "K4", "title": "İş kolu", "level": 4, "parent_id": root.json()["id"], "sector_code": "04", "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert leaf.status_code == 422
    org = client.post(
        "/v1/org-units",
        json={"title": "Tuzla", "managerial": {"kademe": "2"}, "legal": {"tuzel": "702"}, "financial": {}, "physical": {"tesis": "Tuzla"}, "valid_from": "2026-01-01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert org.status_code == 201, org.text
    assert org.json()["status"] == "TASLAK"
    client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    empty_map = client.post(f"/v1/org-units/{org.json()['id']}/logo-map", json={"firma_no": "702"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert empty_map.status_code == 409
    mapped = client.post(
        f"/v1/org-units/{org.json()['id']}/logo-map",
        json={"firma_no": "702", "workplace": "01", "cost_center": "760.04.0601.0000"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert mapped.status_code == 201, mapped.text
    past = client.get("/v1/org-units", params={"as_of": "2020-01-01T00:00:00Z"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert past.json()["items"] == []
    current = client.get("/v1/org-units", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert current.json()["items"][0]["code"].startswith("ORG-")
