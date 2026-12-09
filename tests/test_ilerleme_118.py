"""0.1.118 yaşam kapısı, kapsam ve olay teslimi. Sentetik kimlik düz yazılmaz."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from mdorm.ilerleme import kapi_karari
from mdorm.olay_tasima import BellekTasima, dagit
from mdorm.security import Principal, fixture_by_position
from tests.test_ilerleme_117 import _aday, _gizli, _principal, _sozlesme, _yon
from tests.test_altin_aday_101 import _baslik


def _token(client, *, sub, sektor, firma, roller, key):
    raw = {
        "sub": sub,
        "position_code": "POZ-KAPSAM",
        "position_title": "Kapsam denemesi",
        "roles": list(roller),
        "sektor": list(sektor),
        "firma": list(firma),
    }
    token = client.app.state.tokens.issue(raw, "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def _parti(session, party_id: str, status: str, firma: str = "702") -> None:
    now = datetime.now(timezone.utc)
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
              status, version, data_class, scope_firma, scope_sektor, scope_note, source,
              valid_from, recorded_at, requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :code, 'TUZEL', 'Sentetik Esleme', 'sentetik esleme', 'TR', NULL, 'not',
              :status, 1, 'IC', :firma, ARRAY['04'], '', 'KULLANICI',
              :gun, :now, 'u', 'POZ', :onay, :onay_poz
            )
            """
        ),
        {
            "id": party_id,
            "code": "BP-" + party_id[-6:],
            "status": status,
            "firma": [firma],
            "gun": now.date(),
            "now": now,
            "onay": "onayci" if status == "AKTIF" else None,
            "onay_poz": "POZ" if status == "AKTIF" else None,
        },
    )


def test_esleme_ve_eksik_satir_aktif_sayilmaz(client):
    beklenen = {
        "TASLAK": "aday",
        "ONAY_BEKLIYOR": "dogrulanmamis_aday",
        "BLOKE": "askida",
        "PASIF": "pasif",
        "ARSIV": "pasif",
        "AKTIF": "aday",
    }
    with client.app.state.session_factory() as session:
        for durum, yasam in beklenen.items():
            kimlik = "esleme-" + durum.lower()
            _parti(session, kimlik, durum)
            gelen = session.execute(text("SELECT durum FROM altin_yasam WHERE party_id = :id"), {"id": kimlik}).scalar()
            assert gelen == yasam, durum
        _sozlesme(session, "esleme-aktif", "soz-esleme", _principal())
        assert session.execute(text("SELECT durum FROM altin_yasam WHERE party_id = 'esleme-aktif'")).scalar() == "aday"
        session.commit()
    owner = create_engine(__import__("os").environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        conn.execute(text("DELETE FROM altin_yasam WHERE party_id = 'esleme-taslak'"))
    with client.app.state.session_factory() as session:
        sonuc = kapi_karari(session, "esleme-taslak", "fatura", "perakende", None, None, None, datetime.now(timezone.utc))
        assert sonuc["uygun"] is False and sonuc["kod"] == "YOK_YASAM"
        session.rollback()
    yok = client.post(
        "/api/v1/taraf/olmayan-taraf/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "1", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="yok-kapi"),
    )
    assert yok.status_code == 404 and yok.json()["kod"] == "YOK"


def test_istisna_aktif_olmayan_ve_olmayan_tarafi_acmaz(client):
    party = _aday(client, key="istisna-aday")
    bugun = datetime.now(timezone.utc).date().isoformat()
    govde = {
        "sirket_kodu": "702",
        "islem_turu": "fatura",
        "kanal": "perakende",
        "tutar_esik": "1000",
        "para_birimi": "TRY",
        "gecerli_bas": bugun,
        "gecerli_son": bugun,
    }
    oneri = client.post("/api/v1/taraf/istisna", json=govde, headers=_yon(client, key="istisna-118"))
    kural = oneri.json()["kural_id"]
    assert client.post(
        f"/api/v1/taraf/istisna/{kural}/onay",
        json={"surum": 1},
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="istisna-onay-118"),
    ).status_code == 200
    kapali = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "cari_kart_acma", "kanal": "perakende", "tutar": "10", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="cari-kapali"),
    )
    assert kapali.json()["uygun"] is False and kapali.json()["kod"] == "DURUM"
    yok = client.post(
        "/api/v1/taraf/yok-istisna/islem-kapi",
        json={"islem": "odeme", "kanal": "perakende", "tutar": "10", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="yok-istisna"),
    )
    assert yok.status_code == 404
    dar = client.post(
        "/api/v1/taraf/istisna",
        json={**govde, "tutar_esik": "30"},
        headers=_yon(client, key="dar-kural"),
    )
    assert client.post(
        f"/api/v1/taraf/istisna/{dar.json()['kural_id']}/onay",
        json={"surum": 1},
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="dar-onay"),
    ).status_code == 200
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-oncelik", _principal())
        from mdorm.ilerleme import clm_onay_aktiflestir

        clm_onay_aktiflestir(session, _principal(), party, "soz-oncelik", datetime.now(timezone.utc))
        session.commit()
    secim = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "20", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="oncelik"),
    )
    assert secim.json()["kod"] == "ISTISNA" and secim.json()["esik"] == "30"
    genis = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "40", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="genis"),
    )
    assert genis.json()["esik"] == "1000"


def test_kapsam_bos_ve_baska_sirket_ve_isletim(client):
    party = _aday(client, key="kapsam-aday")
    bos = _token(client, sub="bos-kapsam", sektor=(), firma=(), roller=("VERI_YONETIMI",), key="bos")
    assert client.get(f"/api/v1/taraf/{party}/yasam", headers=bos).status_code == 403
    yabanci = _token(client, sub="firma-701", sektor=("04",), firma=("701",), roller=("VERI_YONETIMI",), key="yabanci")
    assert client.get(f"/api/v1/taraf/{party}/sirket-kodu", headers=yabanci).status_code == 403
    assert client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "teklif"},
        headers=yabanci,
    ).status_code == 403
    siradan = _baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="siradan-dagit")
    assert client.post("/api/v1/taraf/olay/dagit", headers=siradan).status_code == 403
    assert client.post("/api/v1/taraf/izleme/kos", headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="siradan-izleme")).status_code == 403
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO sirket_kodu (id, party_id, sirket_kodu, durum, olusturan, olusturma)
                VALUES ('sk-702', :party, '702', 'aktif', 'u', :now), ('sk-701', :party, '701', 'aktif', 'u', :now)
                """
            ),
            {"party": party, "now": datetime.now(timezone.utc)},
        )
        session.execute(
            text("UPDATE party SET scope_firma = ARRAY['702','701'], scope_sektor = ARRAY['04','04'] WHERE id = :id"),
            {"id": party},
        )
        session.commit()
    liste = client.get(f"/api/v1/taraf/{party}/sirket-kodu", headers=yabanci)
    assert liste.status_code == 200, liste.text
    assert [row["sirket_kodu"] for row in liste.json()["kayitlar"]] == ["701"]
    assert "702" not in liste.text


def test_gecis_hatasi_kendisi_ve_bolme_kapsami(client):
    party = _aday(client, unvan="Sentetik Bolunen", key="bol-aday")
    gecis = client.post(
        f"/api/v1/taraf/{party}/yasam",
        json={"durum": "askida", "neden": "yasak gecis"},
        headers=_yon(client, key="yasak"),
    )
    assert gecis.status_code == 409 and gecis.json()["kod"] == "GECIS"
    kendi = client.post(
        "/api/v1/taraf/steward",
        json={"party_id": party, "diger_party_id": party, "neden": "kendisi"},
        headers=_yon(client, key="kendisi"),
    )
    assert kendi.status_code == 422
    diger = _aday(client, unvan="Sentetik Diger", key="diger-eski")
    with client.app.state.session_factory() as session:
        session.execute(
            text("UPDATE party SET recorded_at = recorded_at - interval '2 day' WHERE id = :id"),
            {"id": diger},
        )
        session.commit()
    acildi = client.post(
        "/api/v1/taraf/steward",
        json={"party_id": party, "diger_party_id": diger, "neden": "eski kalsin"},
        headers=_yon(client, key="eski"),
    )
    kayit = acildi.json()["kayit_id"]
    assert client.post(f"/api/v1/taraf/steward/{kayit}/sahiplen", headers=_yon(client, key="sahip-118")).status_code == 200
    assert client.post(f"/api/v1/taraf/steward/{kayit}/birlestir", headers=_yon(client, key="bir-118")).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/steward/{kayit}/birlestir-onay",
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="onay-118"),
    )
    assert onay.status_code == 200, onay.text
    assert onay.json()["koyuncu_global_id"] == party
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT survivor_id FROM steward_eslesme WHERE id = :id"), {"id": kayit}).scalar() == party
        assert session.execute(text("SELECT durum FROM altin_yasam WHERE party_id = :id"), {"id": diger}).scalar() == "pasif"
    bol = client.post(
        "/api/v1/taraf/steward",
        json={"party_id": diger, "neden": "bol"},
        headers=_yon(client, key="bol-kuyruk"),
    ).json()["kayit_id"]
    assert client.post(f"/api/v1/taraf/steward/{bol}/sahiplen", headers=_yon(client, key="bol-sahip")).status_code == 200
    parca = client.post(f"/api/v1/taraf/steward/{bol}/bol", headers=_yon(client, key="bol-uygula"))
    assert parca.status_code == 200, parca.text
    yeni = parca.json()["yeni_koyuncu_global_id"]
    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT scope_firma FROM party WHERE id = :id"), {"id": yeni}).scalar()
    assert list(firma) == ["702"]


def test_tetik_aktif_ve_istisna_onaysiz_yazilmaz(client):
    party = _aday(client, key="tetik-aday")
    app = create_engine(client.app.state.settings.database_url)
    with app.begin() as conn:
        try:
            conn.execute(text("UPDATE altin_yasam SET durum = 'aktif' WHERE party_id = :id"), {"id": party})
            yazildi = True
        except DBAPIError:
            yazildi = False
    assert yazildi is False
    with app.begin() as conn:
        try:
            conn.execute(
                text(
                    """
                    INSERT INTO istisna_kural (
                      id, surum, sirket_kodu, islem_turu, kanal, tutar_esik, para_birimi,
                      gecerli_bas, gecerli_son, durum, oneren, onaylayan, olusturma
                    ) VALUES (
                      'kural-acik', 1, '702', 'fatura', 'perakende', 1, 'TRY',
                      CURRENT_DATE, CURRENT_DATE, 'YAYINDA', 'biri', NULL, now()
                    )
                    """
                )
            )
            yayin = True
        except DBAPIError:
            yayin = False
    assert yayin is False


def test_askida_ve_pasif_ad_degisince_durur(client):
    from tests.test_e2e import party_body, write
    from mdorm.validators import sentetik_vkn

    def _ad(party: str, baslik: str):
        vkn = sentetik_vkn()
        govde = party_body(vkn)
        govde["entity_id"] = party
        govde["payload"]["title_raw"] = baslik
        opened = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
        assert opened.status_code == 201, opened.text
        task = client.post(
            f"/v1/change-requests/{opened.json()['id']}/submit",
            headers=write(client, "POZ-MDM-UZMAN-01"),
        ).json()["gorev"]
        onay = client.post(
            f"/v1/approvals/{task}/decision",
            json={"decision": "ONAY", "reason": "yalniz unvan"},
            headers=write(client, "POZ-MDM-KONTROL-01"),
        )
        assert onay.status_code == 200, onay.text

    party = _aday(client, key="askida-aday")
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-aski", _principal())
        from mdorm.ilerleme import clm_onay_aktiflestir

        clm_onay_aktiflestir(session, _principal(), party, "soz-aski", datetime.now(timezone.utc))
        session.commit()
    assert client.post(
        f"/api/v1/taraf/{party}/yasam",
        json={"durum": "askida", "neden": "inceleme"},
        headers=_yon(client, key="aski"),
    ).status_code == 200
    _ad(party, "Sentetik Askida Unvan")
    with client.app.state.session_factory() as session:
        onay = session.execute(text("SELECT approved_by, status FROM party WHERE id = :id"), {"id": party}).one()
    assert onay.approved_by == "u-dev-kontrol" and onay.status == "BLOKE"
    yasam = client.get(f"/api/v1/taraf/{party}/yasam", headers=_yon(client, key="aski-oku"))
    assert yasam.json()["durum"] == "askida"
    fatura = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "5", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="aski-fatura"),
    )
    assert fatura.json()["uygun"] is False and fatura.json()["kod"] == "DURUM"

    party2 = _aday(client, key="pasif-aday")
    with client.app.state.session_factory() as session:
        _sozlesme(session, party2, "soz-pasif", _principal())
        from mdorm.ilerleme import clm_onay_aktiflestir

        clm_onay_aktiflestir(session, _principal(), party2, "soz-pasif", datetime.now(timezone.utc))
        session.commit()
    assert client.post(
        f"/api/v1/taraf/{party2}/yasam",
        json={"durum": "pasif", "neden": "kapanis"},
        headers=_yon(client, key="pasif"),
    ).status_code == 200
    _ad(party2, "Sentetik Pasif Unvan")
    assert client.get(f"/api/v1/taraf/{party2}/yasam", headers=_yon(client, key="pasif-oku")).json()["durum"] == "pasif"
    red = client.post(
        f"/api/v1/taraf/{party2}/islem-kapi",
        json={"islem": "fatura", "kanal": "muayene", "tutar": "5", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="pasif-fatura"),
    )
    assert red.json()["uygun"] is False


def test_kvkk_dayanak_dort_goz(client):
    oneri = client.post(
        "/api/v1/taraf/izleme/dayanak",
        json={"metin": "Sentetik yasal dayanak kaydi"},
        headers=_yon(client, pozisyon="POZ-KVKK-01", key="dayanak"),
    )
    assert oneri.status_code == 200, oneri.text
    kayit = oneri.json()["dayanak_id"]
    kendi = client.post(
        f"/api/v1/taraf/izleme/dayanak/{kayit}/onay",
        headers=_yon(client, pozisyon="POZ-KVKK-01", key="dayanak-kendi"),
    )
    assert kendi.status_code == 403
    onay = client.post(
        f"/api/v1/taraf/izleme/dayanak/{kayit}/onay",
        headers=_yon(client, pozisyon="POZ-KVKK-02", key="dayanak-onay"),
    )
    assert onay.status_code == 200, onay.text
    assert onay.json()["durum"] == "YAYINDA"


def test_olay_izin_listesi_bos_ve_kilit(client):
    simdi = datetime.now(timezone.utc)
    olay_taraf = _aday(client, key="olay-izin-taraf")
    sahip = create_engine(__import__("os").environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(text("DELETE FROM olay_kutu"))
    sahip.dispose()
    with client.app.state.session_factory() as session:
        session.execute(
            text("INSERT INTO olay_uc (id, url, aktif, olusturma) VALUES ('uc-izin', 'http://127.0.0.1:9/olay', true, :now)"),
            {"now": simdi},
        )
        from mdorm.ilerleme import olay_koy

        olay_koy(session, "olay-izin", "com.koyuncu.mdorm.taraf.guncellendi", "party:" + olay_taraf, {"party_id": olay_taraf}, simdi)
        bos = dagit(session, simdi, acik=True, secret=b"sentetik-hmac-anahtar", tasima=BellekTasima(), izin=frozenset())
        assert bos["neden"] == "IZIN_YOK" and bos["gonderilen"] == 0
        session.commit()
    owner = create_engine(client.app.state.settings.database_url.replace("mdorm_app", "mdorm_owner") if False else __import__("os").environ["MDORM_DATABASE_URL_OWNER"])
    tut = owner.connect()
    tx = tut.begin()
    tut.execute(text("SELECT id FROM olay_kutu WHERE id = 'olay-izin' FOR UPDATE"))
    with client.app.state.session_factory() as session:
        session.execute(text("SET lock_timeout = '2s'"))
        atlandi = dagit(
            session,
            simdi + timedelta(minutes=1),
            acik=True,
            secret=b"sentetik-hmac-anahtar",
            tasima=BellekTasima(),
            izin=frozenset({"127.0.0.1"}),
        )
        assert atlandi["gonderilen"] == 0
        session.rollback()
    tx.rollback()
    tut.close()
