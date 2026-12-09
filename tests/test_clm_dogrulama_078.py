"""CLM doğrulama sözleşmesi. Apivom'a canlı çağrı yok."""

from __future__ import annotations

import json
import re
import threading
import time
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.apivom import ApivomSettings
from mdorm.clm_dogrulama import dogrula
from mdorm.config import get_settings
from mdorm.errors import ConfigError, MdormError
from mdorm.main import create_app
from mdorm.party import utcnow
from mdorm.security import fixture_by_position
from mdorm.validators import vkn_kontrol_hanesi
from tests.test_clm_taraf import _apply_secret_acl

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs" / "clm-dogrulama-sozlesmesi.json").read_text(encoding="utf-8"))
VKN = "100000001" + vkn_kontrol_hanesi("100000001")
MERSIS = "0123456789012345"
TCKN = "10000000146"
SECRET = "sentetik-clm-belirtec-x"
DOGRULAYICI = "sentetik-clm-dogrula-x"
_FORBIDDEN = ("Ortaklar", "AktifTemsilciler", "TCKimlik", "Soyadi", "gibToken", "x-api-key")


class Tasima:
    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def request(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "body": body})
        if "sentetik-anahtar" in url:
            raise AssertionError("anahtar url'de")
        step = self.steps.pop(0)
        if step == "zaman":
            raise TimeoutError()
        return step


def _envelope(data, **extra):
    body = {"data": data, "upstreamStatus": 200, "charged": True, "chargeMinor": "40", "cached": False}
    body.update(extra)
    return {"status": 200, "body": body}


def _bakiye():
    return {"status": 200, "body": {"balanceMinor": "100000", "currency": "USD"}}


def _merkez(**over):
    row = {"MersisNo": MERSIS, "Unvani": "ORNEK ANONIM SIRKET", "Durumu": "Aktif", "FirmaNevi": "ANONIM SIRKET"}
    row.update(over)
    return row


def _party(session, party_id, kind, title):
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
              'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "code": party_id, "kind": kind, "title": title, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )


def _app(tmp_path, settings, transport):
    path = tmp_path / "clm.token"
    dog = tmp_path / "clm-dogrula.token"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("token=" + SECRET + "\nfirma=702\nsektor=04\n", encoding="ascii")
    dog.write_text("token=" + DOGRULAYICI + "\nfirma=702\nsektor=04\n", encoding="ascii")
    _apply_secret_acl(path, private=True)
    _apply_secret_acl(dog, private=True)
    app = create_app(
        get_settings().model_copy(
            update={
                "clm_service_token_enabled": True,
                "clm_service_token_file": str(path),
                "clm_dogrulayici_token_enabled": True,
                "clm_dogrulayici_token_file": str(dog),
                "clm_rate_per_minute": 100,
                "clm_dogrulayici_rate_per_minute": 100,
                "clm_dogrulayici_daily_cap": 100,
            }
        )
    )
    app.state.apivom_settings = settings
    app.state.apivom_transport = transport
    return app


def _sozlesme(body: dict) -> None:
    assert set(body) == set(SCHEMA["required"])
    assert body["kaynak"] == "APIVOM_ATLAS/MERSIS"
    assert body["resmi_belge"] is False
    assert body["dogrulama"] in SCHEMA["properties"]["dogrulama"]["enum"]
    assert body["kart"] in SCHEMA["properties"]["kart"]["enum"]
    assert re.fullmatch(r"[0-9a-f]{64}", body["kanit_hash"])
    assert body["sorgu_zamani"].endswith("Z")
    dumped = json.dumps(body, ensure_ascii=False)
    for banned in _FORBIDDEN:
        assert banned not in dumped
    assert TCKN not in dumped


def _post(client, party, kart="SirketKarti01", gerekce="ONBOARDING", force=False):
    return client.post(
        f"/api/v1/taraf/{party}/dogrulama",
        headers={"Authorization": f"Bearer {DOGRULAYICI}"},
        json={"kart": kart, "gerekce": gerekce, "force": force, "force_neden": "yenileme taze kayit" if force else ""},
    )


def test_her_dogrulama_degeri(clean, tmp_path):
    with Session(clean) as session:
        _party(session, "tuzel-ornek", "TUZEL", "ORNEK ANONIM SIRKET")
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('tuzel-ornek', 'VKN', :vkn, 'TR', true), ('tuzel-ornek', 'MERSIS', :mersis, 'TR', true)"),
            {"vkn": VKN, "mersis": MERSIS},
        )
        _party(session, "kisi-ornek", "GERCEK", "ORNEK KISI")
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('kisi-ornek', 'TCKN', :tckn, 'TR', true)"),
            {"tckn": TCKN},
        )
        session.commit()
    acik = ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=None)
    kapali = ApivomSettings(enabled=False, api_key=None)
    senaryolar = {
        "DOGRULANDI": Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})]),
        "INCELEME": Tasima([_bakiye(), _envelope({"Merkez": [_merkez(Durumu="Tasfiye")], "IflasKonkordato": [{"Kayit": "kurgusal"}], "AktifTemsilciler": [{"TCKimlikNoMersisNo": TCKN}]})]),
        "BULUNAMADI": Tasima([_bakiye(), _envelope({"Merkez": []}, charged=False, chargeMinor=None)]),
        "HATA": Tasima(["zaman"]),
    }
    seen = {}
    for ad, tasima in senaryolar.items():
        app = _app(tmp_path / ad, acik, tasima)
        with TestClient(app) as client:
            response = _post(client, "tuzel-ornek", kart="SirketKarti04" if ad == "INCELEME" else "SirketKarti01")
            assert response.status_code == 200, response.text
            body = response.json()
            _sozlesme(body)
            assert body["dogrulama"] == ad
            assert body["party_id"] == "tuzel-ornek"
            son = client.get("/api/v1/taraf/tuzel-ornek/dogrulama/son", headers={"Authorization": f"Bearer {SECRET}"})
            assert son.status_code == 200 and son.json() == body
            seen[ad] = body
    assert seen["INCELEME"]["iflas_konkordato"] is True
    assert "DURUM_AKTIF_DEGIL" in seen["INCELEME"]["inceleme_nedenleri"]
    assert "IFLAS_KONKORDATO" in seen["INCELEME"]["inceleme_nedenleri"]
    assert seen["INCELEME"]["manuel_kyc_gerekli"] is False
    assert seen["DOGRULANDI"]["durum"] == "Aktif" and seen["DOGRULANDI"]["onbellekten"] is False
    assert "force=true" not in senaryolar["DOGRULANDI"].calls[-1]["url"]
    app = _app(tmp_path / "kapali", kapali, Tasima([]))
    with TestClient(app) as client:
        response = _post(client, "tuzel-ornek")
        assert response.status_code == 200
        body = response.json()
        _sozlesme(body)
        assert body["dogrulama"] == "SAGLAYICI_KAPALI" and body["manuel_kyc_gerekli"] is False
    app = _app(tmp_path / "kisi", acik, Tasima([]))
    with TestClient(app) as client:
        response = _post(client, "kisi-ornek")
        assert response.status_code == 200
        body = response.json()
        _sozlesme(body)
        assert body["dogrulama"] == "KAPSAM_DISI" and body["manuel_kyc_gerekli"] is True
        assert body["vkn_maskeli"] == ""
        assert app.state.apivom_transport.calls == []
    coklu = Tasima([_bakiye(), _envelope({"Merkez": [_merkez(), _merkez(MersisNo="9999999999999999")]})])
    app = _app(tmp_path / "coklu", acik, coklu)
    with TestClient(app) as client:
        response = _post(client, "tuzel-ornek")
        body = response.json()
        _sozlesme(body)
        assert body["dogrulama"] == "INCELEME" and "COKLU_MERKEZ" in body["inceleme_nedenleri"]
        assert body["mersis_no"] is None
    with Session(clean) as session:
        status = session.execute(text("SELECT status FROM party WHERE id = 'tuzel-ornek'")).scalar()
        hukuku = session.execute(text("SELECT count(*) FROM approval_task WHERE required_role = 'HUKUK'")).scalar()
        detail = " ".join(session.execute(text("SELECT coalesce(detail::text, '') FROM audit_log")).scalars().all())
        iflas_gorev = session.execute(text("SELECT count(*) FROM approval_task WHERE reason ILIKE '%konkordato%' OR reason ILIKE '%flas%'")).scalar()
    assert status == "AKTIF" and hukuku >= 1 and TCKN not in detail
    assert iflas_gorev == 1
    assert set(SCHEMA["properties"]["dogrulama"]["enum"]) == {"DOGRULANDI", "INCELEME", "BULUNAMADI", "KAPSAM_DISI", "SAGLAYICI_KAPALI", "HATA"}


def test_okuyucu_yazamaz_dogrulayici_yalniz_dogrulama(clean, tmp_path):
    with Session(clean) as session:
        _party(session, "tuzel-ornek", "TUZEL", "ORNEK ANONIM SIRKET")
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('tuzel-ornek', 'VKN', :vkn, 'TR', true)"),
            {"vkn": VKN},
        )
        session.commit()
    tasima = Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})])
    app = _app(tmp_path, ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil"), tasima)
    with TestClient(app) as client:
        reader = {"Authorization": f"Bearer {SECRET}"}
        writer = {"Authorization": f"Bearer {DOGRULAYICI}"}
        denied = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=reader, json={"kart": "SirketKarti01", "gerekce": "ONBOARDING", "force": False})
        assert denied.status_code == 403 and denied.json()["kod"] == "YETKI"
        assert tasima.calls == []
        other = client.post("/api/v1/taraf/sirketler", headers=writer, json={})
        assert other.status_code == 403 and other.json()["kod"] == "YETKI"
        listing = client.get("/api/v1/taraf/sirketler", headers=writer)
        assert listing.status_code == 403
        bare = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=writer, json={"kart": "SirketKarti01", "gerekce": "ONBOARDING", "force": True})
        assert bare.status_code == 422 and bare.json()["kod"] == "BICIM"
        ok = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers=writer,
            json={"kart": "SirketKarti01", "gerekce": "YENILEME", "force": True, "force_neden": "yenileme taze kayit"},
        )
        assert ok.status_code == 200 and ok.json()["dogrulama"] == "DOGRULANDI"
        assert "force=true" in tasima.calls[-1]["url"]
        son = client.get("/api/v1/taraf/tuzel-ornek/dogrulama/son", headers=reader)
        assert son.status_code == 200 and son.json()["kanit_id"] == ok.json()["kanit_id"]
    with Session(clean) as session:
        detail = " ".join(session.execute(text("SELECT coalesce(detail::text,'') || actor FROM audit_log WHERE action = 'CLM_DOGRULAMA'")).scalars().all())
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar()
    assert "CLM_DOGRULAYICI" in detail and DOGRULAYICI not in detail and SECRET not in detail
    assert spent is not None and float(spent) > 0


def test_dogrulayici_gunluk_tavan(clean, tmp_path):
    with Session(clean) as session:
        _party(session, "tuzel-ornek", "TUZEL", "ORNEK ANONIM SIRKET")
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('tuzel-ornek', 'VKN', :vkn, 'TR', true)"),
            {"vkn": VKN},
        )
        session.commit()
    path = tmp_path / "clm.token"
    dog = tmp_path / "clm-dogrula.token"
    path.write_text("token=" + SECRET + "\nfirma=702\nsektor=04\n", encoding="ascii")
    dog.write_text("token=" + DOGRULAYICI + "\nfirma=702\nsektor=04\n", encoding="ascii")
    _apply_secret_acl(path, private=True)
    _apply_secret_acl(dog, private=True)
    app = create_app(
        get_settings().model_copy(
            update={
                "clm_service_token_enabled": True,
                "clm_service_token_file": str(path),
                "clm_dogrulayici_token_enabled": True,
                "clm_dogrulayici_token_file": str(dog),
                "clm_dogrulayici_rate_per_minute": 100,
                "clm_dogrulayici_daily_cap": 1,
            }
        )
    )
    app.state.apivom_settings = ApivomSettings(enabled=False)
    app.state.apivom_transport = Tasima([])
    with TestClient(app) as client:
        headers = {"Authorization": f"Bearer {DOGRULAYICI}"}
        body = {"kart": "SirketKarti01", "gerekce": "ONBOARDING", "force": False}
        first = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
        second = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
    assert first.status_code == 200 and first.json()["dogrulama"] == "SAGLAYICI_KAPALI"
    assert second.status_code == 429 and second.json()["kod"] == "KOTA"


def _seed_tuzel(session):
    _party(session, "tuzel-ornek", "TUZEL", "ORNEK ANONIM SIRKET")
    session.execute(
        text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('tuzel-ornek', 'VKN', :vkn, 'TR', true)"),
        {"vkn": VKN},
    )
    session.commit()


def test_ucretli_cagri_butceye_yazilir_onbellek_ve_bulunamadi_yazilmaz(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    tasima = Tasima(
        [
            _bakiye(),
            _envelope({"Merkez": [_merkez()]}, cached=True, charged=True, chargeMinor="0"),
            _bakiye(),
            _envelope({"Merkez": []}, charged=True, chargeMinor="40"),
            _bakiye(),
            _envelope({"Merkez": [_merkez()]}),
            _bakiye(),
            _envelope({"Merkez": [_merkez()]}),
        ]
    )
    app = _app(tmp_path, ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("0.50")), tasima)
    with TestClient(app) as client:
        headers = {"Authorization": f"Bearer {DOGRULAYICI}"}
        body = {"kart": "SirketKarti01", "gerekce": "ONBOARDING", "force": False}
        cache = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
        missing = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
        paid = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
        blocked = client.post("/api/v1/taraf/tuzel-ornek/dogrulama", headers=headers, json=body)
    assert cache.status_code == 200 and cache.json()["onbellekten"] is True
    assert missing.status_code == 200 and missing.json()["dogrulama"] == "BULUNAMADI"
    assert paid.status_code == 200 and paid.json()["dogrulama"] == "DOGRULANDI"
    assert blocked.status_code == 200 and blocked.json()["onbellekten"] is True
    assert len([call for call in tasima.calls if call["method"] == "POST"]) == 3
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar()
    assert spent is not None and Decimal(str(spent)) == Decimal("0.40")


def test_tasimasiz_anahtar_hata_ve_denetim(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(tmp_path, ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil"), None)
    app.state.apivom_transport = None
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["dogrulama"] == "HATA"
    with Session(clean) as session:
        row = session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'CLM_DOGRULAMA'")).scalar()
    assert row == 1


def test_eksik_kart_bicim_denetlenir_okuyucu_403(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(tmp_path, ApivomSettings(enabled=False), Tasima([]))
    with TestClient(app) as client:
        missing = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"gerekce": "ONBOARDING"},
        )
        reader = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {SECRET}"},
            json={"kart": 5},
        )
    assert missing.status_code == 422 and missing.json()["kod"] == "BICIM"
    assert reader.status_code == 403 and reader.json()["kod"] == "YETKI"
    with Session(clean) as session:
        detail = " ".join(session.execute(text("SELECT coalesce(detail::text,'') FROM audit_log WHERE action = 'CLM_TARAF_RED'")).scalars().all())
    assert "BICIM" in detail and "YETKI" in detail


def test_ortak_adi_maskelenir(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(
        tmp_path,
        ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil"),
        Tasima(
            [
                _bakiye(),
                _envelope(
                    {
                        "Merkez": [{**_merkez(), "YetkiliAdSoyad": "Yetkilizzz", "MudurAdi": "Muduradizz"}],
                        "Ortaklar": [
                            {"Adi": "Ahmetzz", "Soyadi": "Yilmazzz", "AdSoyad": "Ahmetzz Yilmazzz", "AdiSoyadi": "Aliyezz", "BabaAdi": "Babaadizz"},
                            {"Kisi": {"Adi": "Icicezz"}},
                        ],
                        "AktifTemsilciler": [{"Adi": "Mehmetzz", "Soyadi": "Kayazz", "TemsilciAdSoyad": "Temsilcizz"}],
                        "AktifUyeler": ["Uyelistezz", {"Adi": "Aysezzzz", "Soyadi": "Demirzzz", "UyeAdSoyad": "Uyeadsoyzz", "GercekKisiTemsilcisi": "Gercekzz"}],
                        "Denetciler": [{"SorumluDenetci": "Fatmazz Celikzz", "SorumluDenetciAdSoyad": "Denetciadzz", "DenetciAdi": "Denetciadizz"}],
                        "Yoneticiler": [{"Adi": "Yonetadzz", "Soyadi": "Yonetsyzz"}],
                        "Subeler": [{"SubeMuduru": "Subemudurzz", "Yetkili": "Subeyetkizz"}, "Subelistezz"],
                        "SermayeDetay": [{"OrtakAdi": "Ortakadizz"}],
                        "Kurullar": ["Kurullarzz"],
                        "IflasKonkordato": [{"KayyumAdSoyad": "Kayyumadzz"}],
                        "SonGazete": {"IlanMetni": "Ilanmetnizz sirket ilani"},
                        "BilinmeyenGrup": [{"KisiAdi": "Bilinmezzz"}],
                    }
                ),
            ]
        ),
    )
    app.state.apivom_transport.steps[1]["body"]["YetkiliAdSoyad"] = "Kokyetkilizz"
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert response.status_code == 200, response.text
    with Session(clean) as session:
        raw = session.execute(text("SELECT masked_body::text FROM apivom_evidence")).scalar()
    names = (
        "Ahmetzz", "Yilmazzz", "Aliyezz", "Babaadizz", "Icicezz", "Yetkilizzz", "Muduradizz",
        "Mehmetzz", "Kayazz", "Temsilcizz", "Aysezzzz", "Demirzzz", "Uyeadsoyzz",
        "Gercekzz", "Fatmazz", "Celikzz", "Denetciadzz", "Denetciadizz",
        "Yonetadzz", "Yonetsyzz", "Kayyumadzz", "Ilanmetnizz", "Bilinmezzz",
        "Subemudurzz", "Subeyetkizz", "Ortakadizz", "Kokyetkilizz", "Uyelistezz", "Kurullarzz", "Subelistezz",
    )
    assert len(names) == 30
    for raw_name in names:
        assert raw_name not in raw
    assert "ORNEK ANONIM SIRKET" in raw


def test_izinli_anahtar_her_derinlikte_maskelenir(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    keys = ("Kod", "Durumu", "Il", "Id", "Status", "Gerekce", "Amac", "Rota", "Kart", "Saglayici")
    derin = {}
    orta = {"Daha": derin}
    kok = {"Alt": orta}
    names = []
    for key in keys:
        kok[key] = key + "birzz"
        orta[key] = key + "ikizz"
        derin[key] = key + "ucuzz"
        names.extend((key + "birzz", key + "ikizz", key + "ucuzz"))
    assert len(names) == 30
    app = _app(
        tmp_path,
        ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil"),
        Tasima([_bakiye(), _envelope({"Merkez": [_merkez()], "IzinliAnahtarlar": [kok]})]),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert response.status_code == 200, response.text
    with Session(clean) as session:
        raw = session.execute(text("SELECT masked_body::text FROM apivom_evidence")).scalar()
    for raw_name in names:
        assert raw_name not in raw
    assert "ORNEK ANONIM SIRKET" in raw
    assert "Aktif" in raw


def _butce_gun() -> str:
    """Kod günlük bütçeyi UTC günüyle tutar. CURRENT_DATE oturum saat dilimine kayar."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).date().isoformat()


def _budget_full(session):
    session.execute(
        text("INSERT INTO apivom_budget_day (day, spent_usd) VALUES (:gun, 5) ON CONFLICT (day) DO UPDATE SET spent_usd = 5"),
        {"gun": _butce_gun()},
    )
    session.commit()


def test_dolu_butcede_cagrisiz_ve_onbellek_200(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
        _party(session, "kisi-ornek", "GERCEK", "ORNEK KISI")
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES ('kisi-ornek', 'TCKN', :tckn, 'TR', true)"),
            {"tckn": TCKN},
        )
        _budget_full(session)
    ayar = ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00"))
    kapali = _app(tmp_path / "kapali", ApivomSettings(enabled=False), Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})]))
    with TestClient(kapali) as client:
        closed = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert closed.status_code == 200 and closed.json()["dogrulama"] == "SAGLAYICI_KAPALI"
    assert kapali.state.apivom_transport.calls == []
    kisi = _app(tmp_path / "kisi", ayar, Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})]))
    with TestClient(kisi) as client:
        scope = client.post(
            "/api/v1/taraf/kisi-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert scope.status_code == 200 and scope.json()["dogrulama"] == "KAPSAM_DISI"
    assert kisi.state.apivom_transport.calls == []
    onbellek = _app(
        tmp_path / "onbellek",
        ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00")),
        Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]}, cached=True, charged=False)]),
    )
    with Session(clean) as session:
        session.execute(text("UPDATE apivom_budget_day SET spent_usd = 0 WHERE day = :gun"), {"gun": _butce_gun()})
        session.commit()
    with TestClient(onbellek) as client:
        warmed = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
        assert warmed.status_code == 200 and warmed.json()["onbellekten"] is True
        calls_before = len(onbellek.state.apivom_transport.calls)
        with Session(clean) as session:
            _budget_full(session)
        cached = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert cached.status_code == 200 and cached.json()["onbellekten"] is True and cached.json()["dogrulama"] == "DOGRULANDI"
    assert len(onbellek.state.apivom_transport.calls) == calls_before
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar()
    assert Decimal(str(spent)) == Decimal("5")


def test_sekiz_istek_rezervasyonu_cagri_sirasinda_tutmaz(clean):
    with Session(clean) as session:
        _seed_tuzel(session)
    factory = sessionmaker(bind=clean, expire_on_commit=False, future=True)
    raw = fixture_by_position("POZ-SVC-CLM-702")
    from mdorm.security import Principal

    principal = Principal(sub=raw["sub"], position_code=raw["position_code"], position_title="CLM", roles=("CLM_DOGRULAYICI",), sektor=("04",), firma=("702",))
    settings = ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("0.80"))

    class Yavas:
        def __init__(self):
            self.spans = []
            self._lock = threading.Lock()

        def request(self, method, url, headers, body, timeout):
            start = time.perf_counter()
            if method == "POST":
                time.sleep(0.3)
            end = time.perf_counter()
            with self._lock:
                self.spans.append((method, start, end))
            if method == "GET":
                return _bakiye()
            return _envelope({"Merkez": [_merkez()]})

    transport = Yavas()
    barrier = threading.Barrier(8)
    results = []
    gate = threading.Lock()

    def worker():
        db = factory()
        barrier.wait()
        try:
            dogrula(db, principal, "tuzel-ornek", "SirketKarti01", "ONBOARDING", False, settings=settings, transport=transport)
            db.commit()
            with gate:
                results.append("OK")
        except MdormError as exc:
            db.rollback()
            with gate:
                results.append(exc.kod)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["BUTCE"] * 6 + ["OK", "OK"]
    posts = [span for span in transport.spans if span[0] == "POST"]
    assert len(posts) == 2
    overlap = False
    for left in posts:
        for right in posts:
            if left is right:
                continue
            if left[1] < right[2] and right[1] < left[2]:
                overlap = True
    assert overlap
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar()
    assert Decimal(str(spent)) == Decimal("0.80")
    with Session(clean) as session:
        kanit = session.execute(text("SELECT count(*) FROM apivom_evidence WHERE charged IS TRUE")).scalar()
    assert kanit == 2


def test_bes_siralı_istek_iki_cagri(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    tasima = Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})] * 5)
    app = _app(tmp_path, ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00")), tasima)
    codes = []
    with TestClient(app) as client:
        for _ in range(5):
            response = client.post(
                "/api/v1/taraf/tuzel-ornek/dogrulama",
                headers={"Authorization": f"Bearer {DOGRULAYICI}"},
                json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
            )
            codes.append(response.status_code)
    posts = [call for call in tasima.calls if call["method"] == "POST"]
    assert codes == [200, 200, 429, 429, 429]
    assert len(posts) == 2
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day")).scalar()
        kanit = session.execute(text("SELECT count(*) FROM apivom_evidence WHERE charged IS TRUE")).scalar()
    assert Decimal(str(spent)) == Decimal("0.80")
    assert kanit == 2


def test_bayat_ayirma_taze_satiri_dusurmez(clean):
    with Session(clean) as session:
        _seed_tuzel(session)
    factory = sessionmaker(bind=clean, expire_on_commit=False, future=True)
    raw = fixture_by_position("POZ-SVC-CLM-702")
    from mdorm.security import Principal

    principal = Principal(sub=raw["sub"], position_code=raw["position_code"], position_title="CLM", roles=("CLM_DOGRULAYICI",), sektor=("04",), firma=("702",))
    settings = ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("0.80"))

    class Yavas:
        def __init__(self):
            self.posts = 0
            self.entered = threading.Event()

        def request(self, method, url, headers, body, timeout):
            if method == "POST":
                self.posts += 1
                self.entered.set()
                time.sleep(0.35)
                return _envelope({"Merkez": [_merkez()]})
            return _bakiye()

    transport = Yavas()
    results = []
    gate = threading.Lock()

    def worker():
        db = factory()
        try:
            dogrula(db, principal, "tuzel-ornek", "SirketKarti01", "ONBOARDING", False, settings=settings, transport=transport)
            db.commit()
            with gate:
                results.append("OK")
        except MdormError as exc:
            db.rollback()
            with gate:
                results.append(exc.kod)
        finally:
            db.close()

    first = threading.Thread(target=worker)
    first.start()
    assert transport.entered.wait(5)
    with Session(clean) as session:
        session.execute(
            text(
                """
                INSERT INTO apivom_budget_hold (id, day, amount_usd, reserved_at, state) VALUES
                  ('bayat-ayirma', :gun, 0.40, now() - interval '11 minutes', 'ACIK'),
                  ('taze-ayirma', :gun, 0, now(), 'ACIK')
                """
            ),
            {"gun": _butce_gun()},
        )
        session.commit()
    others = [threading.Thread(target=worker) for _ in range(2)]
    for thread in others:
        thread.start()
    first.join()
    for thread in others:
        thread.join()
    assert sorted(results) == ["BUTCE", "OK", "OK"]
    assert transport.posts == 2
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :gun"), {"gun": _butce_gun()}).scalar()
        fresh = session.execute(text("SELECT state FROM apivom_budget_hold WHERE id = 'taze-ayirma'")).scalar()
        stale = session.execute(text("SELECT state FROM apivom_budget_hold WHERE id = 'bayat-ayirma'")).scalar()
    assert Decimal(str(spent)) == Decimal("0.80")
    assert fresh == "ACIK"
    assert stale == "DUSEN"


def test_kanit_yazilamazsa_ucret_kalir(clean, tmp_path, monkeypatch):
    with Session(clean) as session:
        _seed_tuzel(session)

    def boom(*_args, **_kwargs):
        raise RuntimeError("kanit yazilamadi")

    monkeypatch.setattr("mdorm.clm_dogrulama.store_evidence", boom)
    tasima = Tasima([_bakiye(), _envelope({"Merkez": [_merkez()]})] * 5)
    app = _app(tmp_path, ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("0.80")), tasima)
    codes = []
    bodies = []
    with TestClient(app) as client:
        for _ in range(5):
            response = client.post(
                "/api/v1/taraf/tuzel-ornek/dogrulama",
                headers={"Authorization": f"Bearer {DOGRULAYICI}"},
                json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
            )
            codes.append(response.status_code)
            bodies.append(response.json())
    posts = [call for call in tasima.calls if call["method"] == "POST"]
    assert codes == [200, 200, 429, 429, 429]
    assert len(posts) == 2
    assert all(body["dogrulama"] == "HATA" and body["kanit_id"] is None and "KANIT_YAZILAMADI" in body["inceleme_nedenleri"] for body in bodies[:2])
    with TestClient(app) as client:
        son = client.get("/api/v1/taraf/tuzel-ornek/dogrulama/son", headers={"Authorization": f"Bearer {SECRET}"})
    assert son.status_code == 404 and son.json()["kod"] == "YOK"
    with Session(clean) as session:
        spent = session.execute(text("SELECT spent_usd FROM apivom_budget_day WHERE day = :gun"), {"gun": _butce_gun()}).scalar()
        audit = session.execute(text("SELECT detail::text FROM audit_log WHERE action = 'CLM_DOGRULAMA'")).scalars().all()
    assert Decimal(str(spent)) == Decimal("0.80")
    assert len(audit) == 2
    assert all("YAZILAMADI" in row and "KALDI" in row for row in audit)


def test_eski_onbellek_dolu_butcede_429(clean, tmp_path):
    from datetime import timedelta

    with Session(clean) as session:
        _seed_tuzel(session)
        _budget_full(session)
        public = {
            "party_id": "tuzel-ornek",
            "vkn_maskeli": "10*****46",
            "mersis_no": MERSIS,
            "unvan": "ORNEK ANONIM SIRKET",
            "firma_nevi": "ANONIM SIRKET",
            "durum": "Aktif",
            "iflas_konkordato": None,
            "kart": "SirketKarti01",
            "kaynak": "APIVOM_ATLAS/MERSIS",
            "sorgu_zamani": "2026-01-01T00:00:00Z",
            "kanit_hash": "a" * 64,
            "kanit_id": "eski-kanit",
            "onbellekten": True,
            "resmi_belge": False,
            "dogrulama": "DOGRULANDI",
            "inceleme_nedenleri": [],
            "manuel_kyc_gerekli": False,
        }
        session.execute(
            text(
                """
                INSERT INTO apivom_evidence (
                  id, party_id, card, provider, route, purpose, observed_at, response_sha256,
                  cached, charged, cost_usd, synthetic, official_proof, masked_body, clm_public
                ) VALUES (
                  'eski-kanit', 'tuzel-ornek', 'KART01', 'APIVOM_ATLAS_MERSIS', '/', 'ONBOARDING', :old, :digest,
                  true, false, 0, true, false, '{}'::jsonb, CAST(:public AS jsonb)
                )
                """
            ),
            {"old": utcnow() - timedelta(days=31), "digest": "b" * 64, "public": json.dumps(public)},
        )
        session.commit()
    tasima = Tasima([])
    app = _app(tmp_path / "eski", ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00")), tasima)
    with TestClient(app) as client:
        stale = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert stale.status_code == 429 and stale.json()["kod"] == "BUTCE"
    assert tasima.calls == []
    with Session(clean) as session:
        session.execute(
            text(
                """
                INSERT INTO apivom_evidence (
                  id, party_id, card, provider, route, purpose, observed_at, response_sha256,
                  cached, charged, cost_usd, synthetic, official_proof, masked_body, clm_public
                ) VALUES (
                  'genc-kanit', 'tuzel-ornek', 'KART01', 'APIVOM_ATLAS_MERSIS', '/', 'ONBOARDING', :young, :digest,
                  true, false, 0, true, false, '{}'::jsonb, CAST(:public AS jsonb)
                )
                """
            ),
            {"young": utcnow() - timedelta(days=2), "digest": "c" * 64, "public": json.dumps({**public, "kanit_id": "genc-kanit"})},
        )
        session.commit()
    fresh = _app(tmp_path / "taze", ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00"), cache_max_age=timedelta(days=1)), Tasima([]))
    with TestClient(fresh) as client:
        still = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert still.status_code == 429 and still.json()["kod"] == "BUTCE"
    young = _app(tmp_path / "genc", ApivomSettings(enabled=True, api_key="sentetik-anahtar-degil", daily_budget_usd=Decimal("1.00")), Tasima([]))
    with TestClient(young) as client:
        hit = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING"},
        )
    assert hit.status_code == 200 and hit.json()["onbellekten"] is True and hit.json()["dogrulama"] == "DOGRULANDI"


def test_uzun_cagri_baslangicta_red(monkeypatch, tmp_path):
    monkeypatch.setenv("MDORM_APIVOM_TIMEOUT_SEC", "400")
    monkeypatch.setenv("MDORM_APIVOM_MAX_RETRIES", "2")
    with pytest.raises(ConfigError):
        _app(tmp_path, ApivomSettings(enabled=False), Tasima([]))


def test_fazla_alan_red_ve_openapi_govdesi(clean, tmp_path):
    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(tmp_path, ApivomSettings(enabled=False), Tasima([]))
    with TestClient(app) as client:
        extra = client.post(
            "/api/v1/taraf/tuzel-ornek/dogrulama",
            headers={"Authorization": f"Bearer {DOGRULAYICI}"},
            json={"kart": "SirketKarti01", "gerekce": "ONBOARDING", "fazla": 1},
        )
    assert extra.status_code == 422 and extra.json()["kod"] == "BICIM"
    schema = app.openapi()
    post = schema["paths"]["/api/v1/taraf/{party_id}/dogrulama"]["post"]
    body = post["requestBody"]["content"]["application/json"]["schema"]
    assert body.get("additionalProperties") is False
    assert "kart" in body["properties"] and "gerekce" in body["required"]
    response = post["responses"]["200"]["content"]["application/json"]["schema"]
    if "$ref" in response:
        response = schema["components"]["schemas"][response["$ref"].rsplit("/", 1)[-1]]
    assert response["properties"]["dogrulama"]["enum"] == [
        "DOGRULANDI", "INCELEME", "BULUNAMADI", "KAPSAM_DISI", "SAGLAYICI_KAPALI", "HATA",
    ]
    assert response["properties"]["kart"]["enum"] == body["properties"]["kart"]["enum"]
    kaynak = response["properties"]["kaynak"]
    assert kaynak.get("const") == "APIVOM_ATLAS/MERSIS" or kaynak.get("enum") == ["APIVOM_ATLAS/MERSIS"]
    belge = response["properties"]["resmi_belge"]
    assert belge.get("const") is False or belge.get("enum") == [False]
    kanit = response["properties"]["kanit_id"]
    parcalar = kanit.get("anyOf") or [kanit]
    assert any(parca.get("minLength") == 1 and parca.get("type") == "string" for parca in parcalar)


def test_uvicorn_tek_surec_kilitlenmez(clean, tmp_path):
    import socket
    import urllib.error
    import urllib.request

    import uvicorn

    with Session(clean) as session:
        _seed_tuzel(session)
    app = _app(tmp_path, ApivomSettings(enabled=False), Tasima([]))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.perf_counter() + 10
        while time.perf_counter() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.05)
        else:
            raise AssertionError("uvicorn ayaga kalkmadi")

        def call(path, bearer, payload):
            data = None if payload is None else json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}",
                data=data,
                headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json"} if bearer else {},
                method="POST" if data else "GET",
            )
            started = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    code = resp.status
            except urllib.error.HTTPError as exc:
                code = exc.code
            return code, time.perf_counter() - started

        jobs = [
            ("/api/v1/taraf/tuzel-ornek/dogrulama", DOGRULAYICI, {"kart": "SirketKarti01", "gerekce": "ONBOARDING"}),
            ("/api/v1/taraf/tuzel-ornek/dogrulama", DOGRULAYICI, {"kart": "SirketKarti01", "gerekce": "ONBOARDING"}),
            ("/api/v1/taraf/tuzel-ornek/dogrulama/son", SECRET, None),
            ("/api/v1/taraf/tuzel-ornek/dogrulama", SECRET, {"kart": 5}),
            ("/v1/health", "", None),
        ]
        results = [None] * len(jobs)

        def _calistir(sira, item):
            results[sira] = call(*item)

        workers = [threading.Thread(target=_calistir, args=(sira, item)) for sira, item in enumerate(jobs)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=6)
        assert all(item is not None for item in results)
        assert all(elapsed < 5 for _code, elapsed in results)
        assert any(code == 200 for code, _elapsed in results)
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_ayni_belirtec_acilisi_reddeder(tmp_path):
    path = tmp_path / "clm.token"
    dog = tmp_path / "clm-dogrula.token"
    body = "token=" + SECRET + "\nfirma=702\nsektor=04\n"
    path.write_text(body, encoding="ascii")
    dog.write_text(body, encoding="ascii")
    _apply_secret_acl(path, private=True)
    _apply_secret_acl(dog, private=True)
    with pytest.raises(ConfigError):
        create_app(
            get_settings().model_copy(
                update={
                    "clm_service_token_enabled": True,
                    "clm_service_token_file": str(path),
                    "clm_dogrulayici_token_enabled": True,
                    "clm_dogrulayici_token_file": str(dog),
                }
            )
        )
