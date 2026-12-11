"""Bağımsız inceleme bulgularının regresyonu. F-01…F-18."""

from mdorm.backupcrypto import decrypt_file, encrypt_file, plan_restore
from mdorm.errors import MdormError
from mdorm.install_policy import PolicyError, normalize_windows_path
from mdorm.jdmsec import build_decision_table, evaluate_graph
from mdorm.logo_read import read_sql
from mdorm.netguard import require_loopback
from mdorm.security import fixture_by_position
import pytest
from ulid import ULID


def headers(client, position: str, key: str | None = None) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(ULID())}


def test_f01_imha_tutanagi_yazilmaz_ve_kayit_durur(client):
    from tests.test_milestone import _party

    party = _party(client)
    client.post("/v1/retention-rules", json={"data_class": "IC", "period_days": 1, "note": "inceleme"}, headers=headers(client, "POZ-KVKK-01"))
    client.post("/v1/retention-rules/IC/approve", headers=headers(client, "POZ-HUKUK-01"))
    from sqlalchemy import text

    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE party SET recorded_at = '2000-01-01T00:00:00Z' WHERE id = :id"), {"id": party})
    denied = client.post(f"/v1/parties/{party}/destroy", headers=headers(client, "POZ-KVKK-02"))
    assert denied.status_code == 409
    assert denied.json()["kod"] == "A09_ACIK"
    key = denied.request.headers["idempotency-key"]
    replay = client.post(f"/v1/parties/{party}/destroy", headers=headers(client, "POZ-KVKK-02", key))
    assert replay.status_code == 409
    assert replay.headers["idempotent-replay"] == "true"
    assert replay.json()["kod"] == "A09_ACIK"
    view = client.get(f"/v1/parties/{party}", headers=headers(client, "POZ-KVKK-01"))
    assert view.json()["party"]["status"] == "AKTIF"
    assert "IMHA" not in view.json()["party"]["title_raw"]


def test_f02_buyuk_harf_bekletme(client):
    from tests.test_milestone import _party

    party = _party(client)
    opened = client.post("/v1/legal-holds", json={"entity_type": "PARTY", "entity_id": party, "reason": "buyuk harf"}, headers=headers(client, "POZ-HUKUK-01"))
    assert opened.status_code == 201
    assert opened.json()["entity_type"] == "party"
    blocked = client.post(f"/v1/parties/{party}/destroy", headers=headers(client, "POZ-KVKK-02"))
    assert blocked.json()["kod"] == "HUKUKI_BEKLETME"


def test_f03_ui_kapsam_ve_cerceve(client):
    from tests.test_milestone import _party

    party = _party(client)
    page = client.get("/giris")
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors" in page.headers["content-security-policy"]
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-02"})
    hidden = client.get(f"/partiler/{party}")
    assert hidden.status_code == 404
    assert "Limited" not in hidden.text
    client.post("/giris", data={"position_code": "POZ-BT-01"})
    bt = client.get(f"/partiler/{party}")
    assert bt.status_code == 404


def test_f04_bos_sektor_ve_yanlis_firma(client):
    from tests.test_milestone import _party

    party = _party(client)
    token = client.app.state.tokens.issue(
        {"sub": "u-bos", "position_code": "POZ-BOS", "position_title": "Bos", "roles": ["VERI_SORUMLUSU"], "sektor": [], "firma": ["701"]},
        "csrf",
    )
    response = client.get(f"/v1/parties/{party}", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404


def test_f05_dsar_bt_yapamaz(client):
    opened = client.post("/v1/dsar", json={"party_id": None}, headers=headers(client, "POZ-KVKK-01"))
    assert opened.status_code == 201
    proof = client.post(f"/v1/dsar/{opened.json()['id']}/proof", json={"identity_proof_ref": "REF-BT"}, headers=headers(client, "POZ-BT-01"))
    assert proof.status_code == 403


def test_f07_ortusen_satir_first_degil():
    graph = build_decision_table("tutar", [{"when": "> 0", "sonuc": "KESIN_ENGEL", "gerekce": "bir"}, {"when": "> 0", "sonuc": "UYARI", "gerekce": "iki"}])
    with pytest.raises(MdormError) as caught:
        evaluate_graph(graph, {"tutar": 5})
    assert caught.value.kod == "HIT_POLICY_UNIQUE"
    explicit = build_decision_table(
        "tutar",
        [{"when": "> 0", "sonuc": "KESIN_ENGEL", "gerekce": "bir"}, {"when": "> 0", "sonuc": "UYARI", "gerekce": "iki"}],
        "FIRST",
        "alt satir golgelenir",
    )
    assert evaluate_graph(explicit, {"tutar": 5})["sonuc"] == "KESIN_ENGEL"


def test_f12_select_into_red():
    with pytest.raises(MdormError):
        read_sql(None, "CLCARD", "select 1 into #out", "yok")


def test_f13_deactivate_idempotent(client):
    from tests.test_milestone import _party

    party = _party(client)
    key = "deact-1"
    first = client.post(f"/v1/parties/{party}/deactivate", headers=headers(client, "POZ-MDM-KONTROL-01", key))
    second = client.post(f"/v1/parties/{party}/deactivate", headers=headers(client, "POZ-MDM-KONTROL-01", key))
    assert first.status_code == 409
    assert second.status_code == 409
    assert second.headers["idempotent-replay"] == "true"
    assert first.json()["kod"] == second.json()["kod"]


def test_f14_cli_adres_geri_dongu():
    with pytest.raises(MdormError):
        require_loopback("http://192.0.2.1:8741/v1/decide")
    with pytest.raises(MdormError):
        require_loopback("http://127.0.0.1:8000/v1/decide")


def test_f15_iban_maskelenir():
    from mdorm.present import present_party
    from mdorm.security import Principal

    principal = Principal("u", "POZ", "P", ("KURAL_SAHIBI",), ("04",), ("702",))
    view = present_party(
        {"party": {"data_class": "IC", "title_raw": "A"}, "identifiers": [{"id_type": "IBAN", "id_value": "TR330006100519786457841326"}], "roles": [], "company_links": []},
        principal,
    )
    assert view["identifiers"][0]["id_value"] != "TR330006100519786457841326"
    assert "*" in view["identifiers"][0]["id_value"]


def test_f17_kesme_bakim_adi_ister(clean):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError):
        with clean.begin() as conn:
            conn.execute(text("SELECT set_config('mdorm.allow_truncate', 'on', true)"))
            conn.execute(text("TRUNCATE audit_log"))


def test_f03_onay_kuyrugu_baska_sektoru_gostermez(client):
    from mdorm.validators import sentetik_vkn

    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Gizli Sektor Unvani Limited",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text
    submitted = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert submitted.status_code == 200, submitted.text
    hidden = client.post(
        f"/v1/approvals/{submitted.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "yanlis sektor"},
        headers=headers(client, "POZ-MDM-UZMAN-02"),
    )
    assert hidden.status_code == 404
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-02"})
    assert "0 görev" in client.get("/").text
    queue = client.get("/onay")
    assert "Gizli Sektor Unvani" not in queue.text
    client.post("/giris", data={"position_code": "POZ-BT-01"})
    assert "0 görev" in client.get("/").text
    assert "Gizli Sektor Unvani" not in client.get("/onay").text
    client.post("/giris", data={"position_code": "POZ-MDM-KONTROL-01"})
    assert "1 görev" in client.get("/").text
    assert "Gizli Sektor Unvani" in client.get("/onay").text


def test_f07_kisa_not_first_uygulanmaz():
    graph = build_decision_table(
        "tutar",
        [{"when": "> 0", "sonuc": "KESIN_ENGEL", "gerekce": "bir"}, {"when": "> 0", "sonuc": "UYARI", "gerekce": "iki"}],
        "FIRST",
        "alt satir golgelenir",
    )
    graph["nodes"][1]["content"]["shadowNote"] = "x"
    with pytest.raises(MdormError) as caught:
        evaluate_graph(graph, {"tutar": 5})
    assert caught.value.kod == "HIT_POLICY"
    assert "KESIN_ENGEL" not in str(caught.value)


def test_f08b_milisaniye_ayrilir():
    from mdorm.process_tree import plan_process_stop

    root = r"C:\Operator\MDORM-DEV"
    launcher = 41001
    started = "2026-11-08T12:00:00.100000+00:00"
    processes = [{"pid": launcher, "ppid": 4, "exe": root + r"\.venv\Scripts\python.exe", "started": "2026-11-08T12:00:00.900000+00:00"}]
    drifted = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=started,
        processes=processes,
        install_root=root,
        listeners=[{"pid": launcher, "port": 8741}],
        expected_port=8741,
        metadata_root=root,
    )
    assert drifted["kod"] == "PID_YENIDEN"
    assert drifted["durdurulacak"] == []
    processes[0]["started"] = started
    same = plan_process_stop(
        launcher_pid=launcher,
        recorded_start=started,
        processes=processes,
        install_root=root,
        listeners=[{"pid": launcher, "port": 8741}],
        expected_port=8741,
        metadata_root=root,
    )
    assert same["kod"] == "TAMAM"
    assert same["durdurulacak"] == [launcher]


def test_f09_kardes_onek_gecmez():
    from pathlib import Path

    from mdorm.install_policy import windows_under

    root = r"C:\Operator\MDORM-DEV"
    assert windows_under(root + r"\pgsql\bin\pg_ctl.exe", root) is True
    assert windows_under(r"C:\Operator\MDORM-DEV2\pgsql\bin\pg_ctl.exe", root) is False
    script_root = Path(__file__).resolve().parents[1] / "deploy" / "windows"
    stop_path = script_root / "Durdur-MDORM.ps1"
    backup_path = script_root / "Yedek-Veritabani.ps1"
    assert stop_path.is_file()
    assert backup_path.is_file()
    stop = stop_path.read_text(encoding="utf-8-sig")
    backup = backup_path.read_text(encoding="utf-8-sig")
    assert "TrimEnd('\\') + '\\'" in stop
    assert "Test-MdrmAltYol -Child $dumpBin -Parent" in backup


def test_f13_odeme_idempotent(client):
    from sqlalchemy import text

    key = "odeme-1"
    first = client.post("/v1/controls/payment-window", headers=headers(client, "POZ-MDM-UZMAN-01", key))
    second = client.post("/v1/controls/payment-window", headers=headers(client, "POZ-MDM-UZMAN-01", key))
    assert first.status_code == 409
    assert second.headers["idempotent-replay"] == "true"
    with client.app.state.engine.begin() as conn:
        count = conn.execute(text("SELECT count(*) FROM idempotency_record WHERE idem_key = 'odeme-1'")).scalar()
    assert count == 1


def test_f15_serbest_metin_maskelenir():
    from mdorm.present import present_party
    from mdorm.security import Principal
    from mdorm.validators import sentetik_tckn

    tckn = sentetik_tckn()
    iban = "TR330006100519786457841326"
    principal = Principal("u", "POZ", "P", ("KURAL_SAHIBI",), ("04",), ("702",))
    view = present_party(
        {
            "party": {"data_class": "IC", "title_raw": f"Unvan {iban} kisi {tckn} a@b.co"},
            "identifiers": [],
            "roles": [],
            "company_links": [],
        },
        principal,
    )
    title = view["party"]["title_raw"]
    assert iban not in title
    assert tckn not in title
    assert "a@b.co" not in title


def test_f16_kisa_ad():
    with pytest.raises(PolicyError):
        normalize_windows_path(r"C:\PROGRA~1\MDORM-DEV")
    with pytest.raises(PolicyError):
        normalize_windows_path(r"C:\PROGRAM~1\MDORM-DEV")
    assert normalize_windows_path(r"C:\Operator\MDORM-DEV").endswith("MDORM-DEV")


def test_f19_firma_sorgusu_500_degil(client):
    from tests.test_milestone import _party

    party = _party(client)
    listed = client.get("/v1/parties?firma=701", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert listed.status_code == 200, listed.text
    assert party not in listed.text
    own = client.get("/v1/parties?firma=702", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert own.status_code == 200
    assert party in own.text


def test_f18_ornek_parametre_cakisir(client):
    body = {"kod": "PRM-SENTETIK-DENEME", "deger": 3, "not": "ornek"}
    first = client.post("/v1/example-parameters", json=body, headers=headers(client, "POZ-KURAL-YAZAR-01"))
    second = client.post("/v1/example-parameters", json=body, headers=headers(client, "POZ-KURAL-YAZAR-01"))
    assert first.status_code == 201
    assert second.status_code == 409
    own = client.post("/v1/example-parameters/PRM-SENTETIK-DENEME/approve", headers=headers(client, "POZ-KURAL-YAZAR-01"))
    assert own.status_code == 403


def test_ornek_parametre_ikinci_kisi_onayi_yazilir(client):
    # Grok devir notu: onay UPDATE ister, yetki betiği vermiyordu (42501).
    body = {"kod": "PRM-SENTETIK-ONAY", "deger": 3, "not": "ornek"}
    assert client.post("/v1/example-parameters", json=body, headers=headers(client, "POZ-KURAL-YAZAR-01")).status_code == 201
    onay = client.post("/v1/example-parameters/PRM-SENTETIK-ONAY/approve", headers=headers(client, "POZ-KURAL-ONAY-01"))
    assert onay.status_code == 200, onay.text
    assert onay.json()["durum"] == "ONAYLI"


def test_f06_erisim_zinciri_sira_kilit_ve_dis_bas(client, tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from threading import Thread

    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from mdorm.auditlog import verify_access
    from mdorm.domain import record_access
    from mdorm.security import Principal

    factory = client.app.state.session_factory
    principal = Principal("u-erisim", "POZ-KVKK-01", "KVKK", ("KVKK_SORUMLUSU",), ("04",), ("702",))
    snapshot = {"identifiers": [{"id_type": "VKN", "id_value": "1234567890"}]}

    def write(when):
        session = factory()
        try:
            record_access(session, principal, "party:ornek", True, snapshot, when)
            session.commit()
        finally:
            session.close()

    first = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    earlier = datetime(1999, 1, 1, tzinfo=timezone.utc)
    write(first)
    write(earlier)
    errors: list[Exception] = []

    def concurrent():
        try:
            write(datetime.now(timezone.utc))
        except Exception as exc:
            errors.append(exc)

    left = Thread(target=concurrent)
    right = Thread(target=concurrent)
    left.start()
    right.start()
    left.join()
    right.join()
    assert errors == []
    session = factory()
    try:
        report = verify_access(session)
        assert report["tamam"] is True
        assert report["satir"] == 4
        times = session.execute(text("SELECT created_at FROM access_audit ORDER BY seq")).scalars().all()
        assert times[1] < times[0]
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO access_audit (
                      seq, id, actor, position_code, object_ref, masked, detail, prev_hash, row_hash, created_at
                    ) VALUES (
                      9, 'kopuk', 'u', 'POZ', 'party:x', true, '{}'::jsonb, NULL, repeat('a', 64), now()
                    )
                    """
                )
            )
            session.commit()
        session.rollback()
    finally:
        session.close()
    monkeypatch.setenv("MDORM_CHAIN_HEAD_DIR", str(tmp_path))
    from mdorm.config import get_settings

    get_settings.cache_clear()
    from mdorm.cli import main

    assert main(["access", "verify"]) == 0
    assert (tmp_path / "access.head").read_text(encoding="ascii").strip()
    get_settings.cache_clear()


def test_f11_yonlendirme_teslim_degil(client):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    from mdorm.netguard import require_configured_port
    from mdorm.siem import deliver

    with pytest.raises(MdormError):
        require_configured_port("http://127.0.0.1:8000/siem", 8000)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            # Gövde okunmadan kapatılan soket Windows'ta 302'den önce sıfırlanır.
            # httpx HTTPError döner; sonuçta http anahtarı olmaz. Ürün yönlendirme izlemez.
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length:
                self.rfile.read(length)
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/yok")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        from datetime import datetime, timezone

        port = server.server_address[1]
        session = client.app.state.session_factory()
        try:
            result = deliver(session, {"olaylar": []}, f"http://127.0.0.1:{port}/siem", datetime.now(timezone.utc), port)
            session.rollback()
        finally:
            session.close()
    finally:
        server.shutdown()
    assert result["durum"] == "YENIDEN"
    assert result["http"] == 302


def test_yedek_sifre_ve_kopya(tmp_path):
    source = tmp_path / "plain.dump"
    secret = tmp_path / "cipher.aes"
    restored = tmp_path / "back.dump"
    source.write_bytes(b"sentetik-yedek")
    key = b"k" * 32
    encrypt_file(source, secret, key)
    assert secret.read_bytes() != source.read_bytes()
    decrypt_file(secret, restored, key)
    assert restored.read_bytes() == b"sentetik-yedek"
    assert plan_restore("mdorm_dev")["uygun"] is False
    assert plan_restore("mdorm_restore_copy")["uygun"] is True
