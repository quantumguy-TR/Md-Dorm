"""0.1.92: force_gerekce takma adı ve CLM liste kapsamı. Apivom'a canlı çağrı yok."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.apivom import ApivomSettings
from mdorm.config import get_settings
from mdorm.main import create_app
from mdorm.party import utcnow
from tests.test_anaveri_hukuk import _contract, _party, headers
from tests.test_clm_dogrulama_078 import DOGRULAYICI, Tasima, _app, _seed_tuzel
from tests.test_clm_taraf import _apply_secret_acl


def test_force_gerekce_takma_ad_ve_celiski(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(tmp_path, ApivomSettings(enabled=False), Tasima([]))
    with TestClient(app) as client:
        writer = {"Authorization": f"Bearer {DOGRULAYICI}"}
        canonical = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": "yenileme taze kayit"},
        )
        alias = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_gerekce": "yenileme taze kayit"},
        )
        same = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": "ayni", "force_gerekce": "ayni"},
        )
        clash = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": "bir", "force_gerekce": "iki"},
        )
        unknown = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": False, "fazla_alan": "x"},
        )
        bos = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": None, "force_gerekce": "yenileme taze kayit"},
        )
        uzun = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": "a" * 501},
        )
        empty = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_gerekce": "  "},
        )
    assert canonical.status_code == 200 and canonical.json()["dogrulama"] == "SAGLAYICI_KAPALI"
    assert alias.status_code == 200 and alias.json()["dogrulama"] == "SAGLAYICI_KAPALI"
    assert same.status_code == 200
    assert clash.status_code == 422 and clash.json()["kod"] == "CELISKI"
    assert unknown.status_code == 422 and unknown.json()["kod"] == "BICIM"
    assert bos.status_code == 200 and bos.json()["dogrulama"] == "SAGLAYICI_KAPALI"
    assert uzun.status_code == 422 and uzun.json()["kod"] == "BICIM"
    assert empty.status_code == 422 and empty.json()["kod"] == "BICIM"
    schema = app.openapi()["paths"]["/api/v1/taraf/{party_id}/dogrulama"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert schema.get("additionalProperties") is False
    assert "force_gerekce" in schema["properties"]["force_neden"]["description"]
    with Session(clean) as session:
        detail = " ".join(session.execute(text("SELECT coalesce(detail::text,'') FROM audit_log WHERE action = 'CLM_DOGRULAMA'")).scalars().all())
    assert "force_neden" in detail and "force_gerekce" not in detail


def test_clm_liste_kapsam_ve_hiz(client, tmp_path):
    with client.app.state.session_factory() as session:
        _party(session, "taraf-702")
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                  data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
                  requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'taraf-701', 'taraf-701', 'TUZEL', 'Kapsam 701', 'kapsam 701', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['701'], ARRAY['01'], '', 'KULLANICI', '2026-01-01', :now,
                  'u-dev-uzman', 'POZ-MDM-UZMAN-01', 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": utcnow()},
        )
        _contract(session, "soz-702", "taraf-702", "taraf-702")
        session.commit()
    duty = client.post(
        "/v1/anaveri/yukumlulukler",
        json={"contract_id": "soz-702", "kind": "SLA", "title": "Sentetik hizmet süresi", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    dated = client.post(
        "/v1/anaveri/kritik-tarihler",
        json={"contract_id": "soz-702", "kind": "YENILEME", "anchor_on": "2026-12-31", "notice_days": 30, "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    template = client.post(
        "/v1/anaveri/sablonlar",
        json={"code": "SBL-092", "title": "Sentetik hizmet şablonu", "version_no": 1, "body_text": "Sentetik madde.", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert duty.status_code == 201 and dated.status_code == 201 and template.status_code == 201, (duty.text, dated.text, template.text)
    own = headers(client, "POZ-SVC-CLM-702")
    foreign = headers(client, "POZ-SVC-CLM-701")
    assert client.get("/api/v1/taraf/sozlesmeler/soz-702/yukumlulukler", headers=own).status_code == 200
    assert client.get("/api/v1/taraf/sozlesmeler/soz-702/kritik-tarihler", headers=own).status_code == 200
    listed = client.get("/api/v1/taraf/sablonlar", headers=own)
    assert listed.status_code == 200 and listed.json()["kayitlar"]
    denied_y = client.get("/api/v1/taraf/sozlesmeler/soz-702/yukumlulukler", headers=foreign)
    denied_t = client.get("/api/v1/taraf/sozlesmeler/soz-702/kritik-tarihler", headers=foreign)
    assert denied_y.status_code == 404 and denied_y.json()["kod"] == "YOK"
    assert denied_t.status_code == 404 and denied_t.json()["kod"] == "YOK"
    assert "Sentetik hizmet süresi" not in denied_y.text
    path = tmp_path / "hiz.token"
    path.write_text("token=sentetik-clm-hiz-x\nfirma=702\nsektor=04\n", encoding="ascii")
    _apply_secret_acl(path, private=True)
    app = create_app(
        get_settings().model_copy(update={"clm_service_token_enabled": True, "clm_service_token_file": str(path), "clm_rate_per_minute": 1})
    )
    with TestClient(app) as limited:
        hiz = {"Authorization": "Bearer sentetik-clm-hiz-x"}
        first = limited.get("/api/v1/taraf/sablonlar", headers=hiz)
        second = limited.get("/api/v1/taraf/sablonlar", headers=hiz)
        yuk = limited.get("/api/v1/taraf/sozlesmeler/soz-702/yukumlulukler", headers=hiz)
        tarih = limited.get("/api/v1/taraf/sozlesmeler/soz-702/kritik-tarihler", headers=hiz)
    assert first.status_code == 200
    assert second.status_code == 429 and second.json()["kod"] == "HIZ"
    assert yuk.status_code == 429 and yuk.json()["kod"] == "HIZ"
    assert tarih.status_code == 429 and tarih.json()["kod"] == "HIZ"
