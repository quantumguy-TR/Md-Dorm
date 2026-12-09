"""CLM taraf okuma. Sentetik veri. Yazma ve ham TCKN yoktur."""

import os
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.config import get_settings
from mdorm.errors import ConfigError
from mdorm.main import create_app
from mdorm.party import utcnow
from mdorm.taxonomy import import_taxonomy, load_taxonomy
from mdorm.clm_gate import ClmServiceGate
from mdorm.present import mask
from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_tckn
from tests.test_belge import headers

VKN = "1234567890"
MERSIS = "1234567890123456"


def _party(session: Session, party_id: str, firma: str, sektor: str, title: str, kind: str) -> None:
    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :code, :kind, :title, :title, 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY[:firma], ARRAY[:sektor], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {
            "id": party_id,
            "code": party_id,
            "kind": kind,
            "title": title,
            "firma": firma,
            "sektor": sektor,
            "now": utcnow(),
            "sub": raw["sub"],
            "pos": raw["position_code"],
        },
    )


def _id(session: Session, party_id: str, kind: str, value: str) -> None:
    session.execute(
        text(
            """
            INSERT INTO party_identifier (party_id, id_type, id_value, country, active)
            VALUES (:party, :kind, :value, 'TR', true)
            """
        ),
        {"party": party_id, "kind": kind, "value": value},
    )


def _observe(session: Session, obs_id: str, purpose: str, provider: str, status: str, subject: str) -> None:
    session.execute(
        text(
            """
            INSERT INTO verification_observation (
              id, purpose, provider, status, synthetic, official_proof, evidence_hash, reason_code, observed_at, subject_ref
            ) VALUES (
              :id, :purpose, :provider, :status, true, false, :evidence, 'SENTETIK', :now, :subject
            )
            """
        ),
        {
            "id": obs_id,
            "purpose": purpose,
            "provider": provider,
            "status": status,
            "evidence": "a" * 64,
            "now": utcnow(),
            "subject": subject,
        },
    )


def _seed(clean) -> str:
    tckn = sentetik_tckn()
    other_tckn = sentetik_tckn()
    while other_tckn == tckn:
        other_tckn = sentetik_tckn()
    with Session(clean) as session:
        _party(session, "sirket-702", "702", "04", "Sentetik Alici", "TUZEL")
        _party(session, "sirket-701", "701", "01", "Baska Sirket", "TUZEL")
        _party(session, "kisi-yetkili", "702", "04", "Sentetik Imza", "GERCEK")
        _party(session, "kisi-yalniz", "702", "04", "Kimlik Var Yetki Yok", "GERCEK")
        _id(session, "sirket-702", "VKN", VKN)
        _id(session, "sirket-702", "MERSIS", MERSIS)
        _id(session, "kisi-yetkili", "TCKN", tckn)
        _id(session, "kisi-yalniz", "TCKN", other_tckn)
        _observe(session, "goz-sirket", "SIRKET", "MERSIS", "MATCH", "sirket-702")
        _observe(session, "goz-kisi", "KISI", "MERNIS", "MATCH", "kisi-yetkili")
        _observe(session, "goz-yalniz", "KISI", "MERNIS", "MATCH", "kisi-yalniz")
        moment = utcnow()
        session.execute(
            text(
                """
                INSERT INTO representation_authority (
                  id, company_party_id, valid_from, valid_to, signature_mode, basis_ref, basis_hash,
                  source_version, scope_note, amount_limit, currency, contract_type, scope_firma, scope_sektor,
                  created_by, created_at
                ) VALUES (
                  'yetki-1', 'sirket-702', :start, :end, 'TEK', 'sentetik-dayanak', :digest,
                  's1', 'imza limiti', 1000, 'TRY', 'CT-01', ARRAY['702'], ARRAY['04'],
                  'u-dev-sorumlu', :start
                )
                """
            ),
            {"start": moment - timedelta(days=1), "end": moment + timedelta(days=10), "digest": "b" * 64},
        )
        session.execute(
            text("INSERT INTO representation_member (authority_id, person_party_id) VALUES ('yetki-1', 'kisi-yetkili')")
        )
        session.execute(
            text(
                """
                INSERT INTO material_source_code (
                  id, source_system, tenant, code, kind, source_version, scope_firma, active
                ) VALUES (
                  'mal-1', 'SENTETIK', '702', 'HIZ-01', 'HIZMET', 's1', ARRAY['702'], true
                )
                """
            )
        )
        session.commit()
    return tckn


def test_clm_okuma_kapsam_maske_ve_yetki(client, clean):
    tckn = _seed(clean)
    own = headers(client, "POZ-SVC-CLM-702")
    other = headers(client, "POZ-SVC-CLM-701")
    bare = headers(client, "POZ-SVC-CLM-BOS")
    writer = headers(client, "POZ-MDM-UZMAN-01")
    denied_role = client.get("/api/v1/taraf/sirketler", headers=writer)
    assert denied_role.status_code == 403 and denied_role.json()["kod"] == "YETKI"
    denied_scope = client.get("/api/v1/taraf/sirketler", headers=bare)
    assert denied_scope.status_code == 403 and denied_scope.json()["kod"] == "KAPSAM"
    listed = client.get("/api/v1/taraf/sirketler", params={"q": "Alici", "vkn": VKN, "mersis": MERSIS}, headers=own)
    assert listed.status_code == 200
    body = listed.json()
    assert body["toplam"] == 1
    row = body["kayitlar"][0]
    assert row["mdorm_id"] == "sirket-702"
    assert row["vkn"] == VKN and row["mersis_no"] == MERSIS
    assert row["mersis"]["durum"] == "MATCH" and row["mersis"]["checked_at"]
    assert row["kiraci"]["firma"] == ["702"]
    hidden = client.get("/api/v1/taraf/sirketler", headers=other)
    assert hidden.status_code == 200
    assert {item["mdorm_id"] for item in hidden.json()["kayitlar"]} == {"sirket-701"}
    missing = client.get("/api/v1/taraf/sirketler/sirket-702/yetkililer", headers=other)
    assert missing.status_code == 404
    people = client.get("/api/v1/taraf/sirketler/sirket-702/yetkililer", headers=own)
    assert people.status_code == 200
    raw = people.text
    assert tckn not in raw
    officer = people.json()["kayitlar"][0]
    assert officer["mdorm_id"] == "kisi-yetkili"
    assert officer["tckn"] == mask(tckn)
    assert officer["mernis"]["durum"] == "MATCH"
    assert officer["kimlik_eslesmesi_yetki_degildir"] is True
    assert officer["yetki"]["id"] == "yetki-1" and officer["yetki"]["imza_turu"] == "TEK"
    assert officer["yetki"]["tutar_limiti"] == "1000"
    assert officer["yetki"]["gecerli"] is True and officer["yetki"]["gecersizlik_nedeni"] is None
    assert "kisi-yalniz" not in raw
    page = client.get("/api/v1/taraf/sirketler", params={"sayfa": 1, "boyut": 1}, headers=own)
    assert page.status_code == 200 and len(page.json()["kayitlar"]) == 1 and page.json()["toplam"] >= 1
    goods = client.get("/api/v1/taraf/malzeme", params={"q": "HIZ-01"}, headers=own)
    assert goods.status_code == 200 and goods.json()["kayitlar"][0]["tur"] == "HIZMET"
    foreign_goods = client.get("/api/v1/taraf/malzeme", headers=other)
    assert foreign_goods.status_code == 200 and foreign_goods.json()["kayitlar"] == []
    blocked = client.post("/api/v1/taraf/sirketler", headers=own)
    assert blocked.status_code == 405
    with Session(clean) as session:
        detail = " ".join(session.execute(text("SELECT detail::text FROM audit_log WHERE action LIKE 'CLM_TARAF_%'")).scalars().all())
        actions = session.execute(text("SELECT action FROM audit_log WHERE action LIKE 'CLM_TARAF_%'")).scalars().all()
    assert "CLM_TARAF_OKU" in actions and "CLM_TARAF_RED" in actions
    assert tckn not in detail


def test_tutar_sorgusu_ve_taksonomi_ozeti(client, clean):
    _seed(clean)
    moment = utcnow()
    with Session(clean) as session:
        session.execute(
            text(
                """
                INSERT INTO representation_authority (
                  id, company_party_id, valid_from, valid_to, signature_mode, basis_ref, basis_hash,
                  source_version, scope_note, amount_limit, unlimited, currency, scope_firma, scope_sektor,
                  created_by, created_at
                ) VALUES
                  ('yetki-bilinmiyor', 'sirket-702', :start, :end, 'TEK', 'dayanak', :digest, 's1', '', NULL, false, NULL, ARRAY['702'], ARRAY['04'], 'u', :start),
                  ('yetki-limitsiz', 'sirket-702', :start, :end, 'TEK', 'dayanak', :digest, 's1', '', NULL, true, NULL, ARRAY['702'], ARRAY['04'], 'u', :start)
                """
            ),
            {"start": moment - timedelta(days=1), "end": moment + timedelta(days=10), "digest": "c" * 64},
        )
        session.execute(
            text(
                """
                INSERT INTO representation_member (authority_id, person_party_id) VALUES
                  ('yetki-bilinmiyor', 'kisi-yetkili'),
                  ('yetki-limitsiz', 'kisi-yetkili')
                """
            )
        )
        import_taxonomy(session)
        session.commit()
    own = headers(client, "POZ-SVC-CLM-702")
    bare = headers(client, "POZ-SVC-CLM-BOS")

    def reasons(params):
        body = client.get("/api/v1/taraf/sirketler/sirket-702/yetkililer", params=params, headers=own)
        assert body.status_code == 200
        return {item["yetki"]["id"]: item["yetki"] for item in body.json()["kayitlar"]}

    capped = reasons({"tutar": 100, "para_birimi": "TRY", "sozlesme_turu": "CT-01"})
    assert capped["yetki-1"]["gecerli"] is True and capped["yetki-1"]["limitsiz"] is False
    assert reasons({"tutar": 5000, "para_birimi": "TRY"})["yetki-1"]["gecersizlik_nedeni"] == "LIMIT_ASILDI"
    assert reasons({"tutar": 100, "para_birimi": "USD"})["yetki-1"]["gecersizlik_nedeni"] == "PARA_BIRIMI"
    assert reasons({"sozlesme_turu": "CT-99"})["yetki-1"]["gecersizlik_nedeni"] == "SOZLESME_TURU"
    unknown = reasons({"tutar": 1, "para_birimi": "TRY"})["yetki-bilinmiyor"]
    assert unknown["limitsiz"] is False and unknown["gecerli"] is False and unknown["gecersizlik_nedeni"] == "LIMIT_BILINMIYOR"
    free = reasons({"tutar": 10**9})["yetki-limitsiz"]
    assert free["limitsiz"] is True and free["gecerli"] is True and free["gecersizlik_nedeni"] is None
    catalog = client.get("/api/v1/taraf/taksonomi", headers=own)
    assert catalog.status_code == 200
    loaded = load_taxonomy()
    assert catalog.json()["source_sha256"] == loaded["source_sha256"]
    assert catalog.json()["catalog_version"] == loaded["catalog_version"]
    assert catalog.json()["turler"] and catalog.json()["maddeler"] and catalog.json()["matris"]
    assert client.get("/api/v1/taraf/taksonomi", headers=bare).status_code == 403


def test_gercek_kisi_mernis_maskeli(client, clean):
    tckn = _seed(clean)
    own = headers(client, "POZ-SVC-CLM-702")
    writer = headers(client, "POZ-MDM-UZMAN-01")
    denied = client.get("/api/v1/taraf/kisiler", headers=writer)
    assert denied.status_code == 403
    listed = client.get("/api/v1/taraf/kisiler", params={"tckn": tckn, "q": "Imza"}, headers=own)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["toplam"] == 1
    row = body["kayitlar"][0]
    assert row["mdorm_id"] == "kisi-yetkili"
    assert row["tckn"] == mask(tckn)
    assert tckn not in listed.text
    assert row["mernis"]["durum"] == "MATCH"
    assert row["kimlik_eslesmesi_yetki_degildir"] is True
    companies = client.get("/api/v1/taraf/kisiler", headers=own)
    assert companies.status_code == 200
    ids = {item["mdorm_id"] for item in companies.json()["kayitlar"]}
    assert "kisi-yetkili" in ids and "kisi-yalniz" in ids
    assert "sirket-702" not in ids


def _same_security_headers(response, baseline) -> None:
    for name in ("x-content-type-options", "x-frame-options", "referrer-policy", "cache-control", "content-security-policy"):
        assert response.headers[name] == baseline.headers[name]
    assert response.headers["x-correlation-id"]


def test_openapi_clm_alanlari(client):
    schema = client.app.openapi()
    assert "/api/v1/taraf/taksonomi" in schema["paths"]
    assert "/api/v1/taraf/kisiler" in schema["paths"]
    yetki = schema["components"]["schemas"]["ClmYetki"]["properties"]
    assert {"gecerli", "gecersizlik_nedeni", "limitsiz"} <= set(yetki)
    assert schema["components"]["schemas"]["ClmTaksonomi"]["properties"]["source_sha256"]


def test_clm_izin_listesi_ve_anonim_denetim(client, clean):
    own = headers(client, "POZ-SVC-CLM-702")
    baseline = client.get("/v1/health")
    assert baseline.status_code == 200
    for path in ("/v1/parameters", "/v1/identity/provider", "/v1/health"):
        blocked = client.get(path, headers=own)
        assert blocked.status_code == 403 and blocked.json()["kod"] == "YETKI"
        _same_security_headers(blocked, baseline)
    window = client.post("/v1/controls/payment-window", headers=headers(client, "POZ-BT-01"))
    assert window.status_code == 403 and window.json()["kod"] == "YETKI"
    missing = client.get("/api/v1/taraf/sirketler")
    assert missing.status_code == 401
    _same_security_headers(missing, baseline)
    bad = client.get("/api/v1/taraf/sirketler", headers={"Authorization": "Bearer gizli-belirtec-yazilmaz"})
    assert bad.status_code == 401
    _same_security_headers(bad, baseline)
    with Session(clean) as session:
        rows = session.execute(text("SELECT detail::text FROM audit_log WHERE action = 'CLM_TARAF_ANONIM'")).scalars().all()
    dumped = " ".join(rows)
    assert "OTURUM_YOK" in dumped and "OTURUM_GECERSIZ" in dumped
    assert "gizli-belirtec-yazilmaz" not in dumped
    client.app.state.clm_anon_audit.limit = 1
    client.app.state.clm_anon_audit._hits.clear()
    client.get("/api/v1/taraf/sirketler")
    client.get("/api/v1/taraf/sirketler")
    with Session(clean) as session:
        count = session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'CLM_TARAF_ANONIM'")).scalar()
    assert count == len(rows) + 1


def test_windows_sir_dacl_sahip_okur_herkes_okumaz():
    loose = windows_secret_dacl(Path("clm.token"), "mdorm.operator", private=False)
    tight = windows_secret_dacl(Path("clm.token"), "mdorm.operator", private=True)
    assert loose == [["icacls", "clm.token", "/grant", "*S-1-1-0:(R)"]]
    flat = [part for command in tight for part in command]
    assert flat.index("/remove") < flat.index("/grant:r")
    assert "*S-1-1-0" in flat
    assert "*S-1-1-0:(R)" not in flat
    assert flat[-1] == "mdorm.operator:(R)"


def windows_secret_dacl(path: Path, user: str, *, private: bool) -> list[list[str]]:
    """Ürün ACL kuralı değişmez. Test geçici dosyanın DACL'ini kendisi kurar.

    /inheritance:r yalnız miras ACE'leri siler. Önce eklenen S-1-1-0 açık ACE'dir;
    sahip hakkından önce /remove ile kalkar.
    """
    if private:
        return [
            ["icacls", str(path), "/inheritance:r"],
            ["icacls", str(path), "/remove", "*S-1-1-0"],
            ["icacls", str(path), "/grant:r", f"{user}:(R)"],
        ]
    return [["icacls", str(path), "/grant", "*S-1-1-0:(R)"]]


def _assert_no_everyone_ace(path: Path) -> None:
    if os.name != "nt":
        return
    from mdorm.clm_acl import read_windows_acl

    _owner, aces = read_windows_acl(path)
    assert all(str(ace.get("sid", "")).upper() != "S-1-1-0" for ace in aces)


def _apply_secret_acl(path: Path, *, private: bool) -> None:
    if os.name != "nt":
        path.chmod(0o600 if private else 0o644)
        return
    user = os.environ.get("USERNAME") or ""
    if not user:
        pytest.fail("USERNAME yok. Windows DACL kurulamadı. Yönetici istenmez.")
    for command in windows_secret_dacl(path, user, private=private):
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
        if done.returncode != 0:
            pytest.fail("icacls geçici sır dosyasını ayarlayamadı. Yönetici istenmez.")
    if private:
        _assert_no_everyone_ace(path)


def test_servis_belirteci_varsayilan_kapali_ve_devde_acilir(client, clean, tmp_path: Path):
    _seed(clean)
    secret = "sentetik-clm-belirtec-x"
    closed = client.get("/api/v1/taraf/sirketler", headers={"Authorization": f"Bearer {secret}"})
    assert closed.status_code == 401
    path = tmp_path / "clm.token"
    path.write_text("token=" + secret + "\nfirma=702\nsektor=04\n", encoding="ascii")
    _apply_secret_acl(path, private=False)
    base = get_settings()
    with pytest.raises(ConfigError) as opened:
        create_app(base.model_copy(update={"clm_service_token_enabled": True, "clm_service_token_file": str(path)}))
    assert secret not in str(opened.value)
    _apply_secret_acl(path, private=True)
    _assert_no_everyone_ace(path)
    app = create_app(
        base.model_copy(
            update={
                "clm_service_token_enabled": True,
                "clm_service_token_file": str(path),
                "clm_rate_per_minute": 2,
            }
        )
    )
    assert "enabled=True" in repr(app.state.clm_service) and secret not in repr(app.state.clm_service)
    with TestClient(app) as local:
        header = {"Authorization": f"Bearer {secret}"}
        first = local.get("/api/v1/taraf/sirketler", headers=header)
        second = local.get("/api/v1/taraf/sirketler", headers=header)
        outside_list = local.get("/v1/parameters", headers=header)
        third = local.get("/api/v1/taraf/sirketler", headers=header)
        health = local.get("/v1/health")
        _same_security_headers(outside_list, health)
        _same_security_headers(third, health)
    assert first.status_code == 200 and second.status_code == 200
    assert outside_list.status_code == 403 and secret not in outside_list.text
    assert third.status_code == 429 and third.json()["kod"] == "HIZ"
    with Session(clean) as session:
        dumped = " ".join(session.execute(text("SELECT detail::text || actor FROM audit_log")).scalars().all())
    assert secret not in dumped
    class Dis:
        env = "TEST"
        clm_service_token_enabled = True
        clm_service_token_file = str(path)

    with pytest.raises(ConfigError) as prod:
        ClmServiceGate(Dis())
    assert secret not in str(prod.value)
