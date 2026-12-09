"""Dalga 3 üretim, insan kaynakları, ortak hizmet ve raporlama."""

from sqlalchemy import text
from ulid import ULID

from mdorm.party import utcnow
from mdorm.security import fixture_by_position


def headers(client, position: str, key: str | None = None) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(ULID())}


def _party(session, party_id: str, kind: str) -> None:
    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :id, :kind, 'Sentetik Kişi', 'sentetik kisi', 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "kind": kind, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )


def test_l4_malzeme_karti(client):
    goods = client.get("/v1/anaveri/malzeme", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert goods.status_code == 200
    assert "kayitlar" in goods.json()


def test_uretim_ik_ve_hiyerarsi(client):
    with client.app.state.session_factory() as session:
        _party(session, "kisi-1", "GERCEK")
        _party(session, "tuzel-1", "TUZEL")
        session.commit()
    writer = headers(client, "POZ-MDM-UZMAN-01")
    tree = client.post(
        "/v1/anaveri/urun-agaci",
        json={"product_code": "URUN-A", "version_no": 1, "title": "Sentetik ağaç", "valid_from": "2026-01-01"},
        headers=writer,
    )
    assert tree.status_code == 201, tree.text
    loop = client.post(
        "/v1/anaveri/urun-agaci-satirlari",
        json={"header_id": tree.json()["id"], "component_code": "URUN-A", "quantity": "1", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert loop.status_code == 422
    line = client.post(
        "/v1/anaveri/urun-agaci-satirlari",
        json={"header_id": tree.json()["id"], "component_code": "URUN-B", "quantity": "2", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert line.status_code == 201
    route = client.post(
        "/v1/anaveri/rota",
        json={"code": "ROTA-1", "version_no": 1, "title": "Sentetik rota", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert route.status_code == 201
    step = client.post(
        "/v1/anaveri/rota-adimlari",
        json={"header_id": route.json()["id"], "seq": 1, "name": "Sentetik işlem", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert step.status_code == 201
    life = client.post(
        "/v1/anaveri/yasam-dongusu",
        json={"product_code": "URUN-A", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert life.status_code == 201
    blocked = client.post(
        f"/v1/anaveri/yasam-dongusu/{life.json()['id']}/gecis",
        json={"life_state": "ARSIV"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert blocked.status_code == 422
    asked = client.post(
        f"/v1/anaveri/yasam-dongusu/{life.json()['id']}/gecis",
        json={"life_state": "AKTIF"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert asked.status_code == 200, asked.text
    assert asked.json()["life_state"] == "TASLAK" and asked.json()["istenen"] == "AKTIF"
    own_life = client.post(
        f"/v1/anaveri/yasam-dongusu/{life.json()['id']}/gecis/onayla",
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert own_life.status_code == 403 and own_life.json()["kod"] == "DORT_GOZ"
    moved = client.post(
        f"/v1/anaveri/yasam-dongusu/{life.json()['id']}/gecis/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert moved.status_code == 200 and moved.json()["life_state"] == "AKTIF"
    asset = client.post(
        "/v1/anaveri/duran-varliklar",
        json={"code": "DV-SENTETIK", "title": "Sentetik varlık", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert asset.status_code == 201
    company = client.post(
        "/v1/anaveri/ik",
        json={"party_id": "tuzel-1", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert company.status_code == 422
    position = client.post(
        "/v1/anaveri/ik-pozisyon",
        json={"code": "POZ-SENTETIK", "title": "Sentetik pozisyon", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert position.status_code == 201
    other = client.post(
        "/v1/anaveri/ik-pozisyon",
        json={"code": "POZ-SENTETIK-2", "title": "İkinci pozisyon", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert other.status_code == 201
    client.post(f"/v1/anaveri/ik-pozisyon/{position.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    client.post(f"/v1/anaveri/ik-pozisyon/{other.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    employee = client.post(
        "/v1/anaveri/ik",
        json={"party_id": "kisi-1", "position_id": position.json()["id"], "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert employee.status_code == 201, employee.text
    course = client.post(
        "/v1/anaveri/egitim-katalogu",
        json={"code": "EGT-1", "title": "Sentetik eğitim", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert course.status_code == 201
    client.post(f"/v1/anaveri/ik/{employee.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    client.post(f"/v1/anaveri/egitim-katalogu/{course.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    trained = client.post(
        "/v1/anaveri/egitim-kayitlari",
        json={"employee_id": employee.json()["id"], "catalog_id": course.json()["id"], "completed_on": "2026-02-01", "valid_from": "2026-02-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert trained.status_code == 201
    rotated = client.post(
        "/v1/anaveri/rotasyon",
        json={
            "employee_id": employee.json()["id"],
            "from_position_id": position.json()["id"],
            "to_position_id": other.json()["id"],
            "rotated_on": "2026-03-01",
            "valid_from": "2026-03-01",
        },
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert rotated.status_code == 201
    salary = client.post(
        "/v1/anaveri/bordro-referans",
        json={"employee_id": employee.json()["id"], "period_code": "2026-03", "reference_code": "BRD-SENTETIK", "amount": "1", "valid_from": "2026-03-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert salary.status_code == 422
    payroll = client.post(
        "/v1/anaveri/bordro-referans",
        json={"employee_id": employee.json()["id"], "period_code": "2026-03", "reference_code": "BRD-SENTETIK", "valid_from": "2026-03-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert payroll.status_code == 201, payroll.text
    service = client.post(
        "/v1/anaveri/ortak-hizmetler",
        json={"kind": "ISG", "title": "Sentetik İSG", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert service.status_code == 201
    clean = client.post(
        "/v1/anaveri/ortak-hizmetler",
        json={"kind": "TEMIZLIK", "title": "Sentetik temizlik", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert clean.status_code == 201
    top = client.post(
        "/v1/anaveri/raporlama-hiyerarsi",
        json={"title": "Sentetik grup", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert top.status_code == 201
    child = client.post(
        "/v1/anaveri/raporlama-hiyerarsi",
        json={"parent_id": top.json()["id"], "title": "Sentetik alt", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert child.status_code == 201
    with client.app.state.session_factory() as session:
        session.execute(text("UPDATE reporting_node SET parent_id = :child WHERE id = :top"), {"child": child.json()["id"], "top": top.json()["id"]})
        session.commit()
    cycle = client.post(
        "/v1/anaveri/raporlama-hiyerarsi",
        json={"parent_id": top.json()["id"], "title": "Döngü", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert cycle.status_code == 422
    goods = client.get("/v1/anaveri/malzeme", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert goods.status_code == 200
