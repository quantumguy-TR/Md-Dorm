"""0.1.123 kart, rol ve olay. Kart yalnız API ile açılır. Sentetik taraf."""

from __future__ import annotations

import threading

from fastapi.testclient import TestClient
from sqlalchemy import text
from ulid import ULID

from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _gonder, _govde
from tests.test_ilerleme_117 import _aday, _yon


def _bearer(client, position: str, key: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def _taraf(client, ad: str, grup_ici: bool = False) -> tuple[str, str]:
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
                "title_raw": ad,
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "grup_ici": False,
                "identifiers": [{"id_type": "VKN", "id_value": vkn, "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "talep-" + ad),
    )
    assert opened.status_code == 201, opened.text
    task = client.post(
        f"/v1/change-requests/{opened.json()['id']}/submit",
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "gonder-" + ad),
    ).json()["gorev"]
    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "sentetik taraf"},
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "onay-" + ad),
    )
    assert approved.status_code == 200, approved.text
    party_id = approved.json()["entity_id"]
    if grup_ici:
        oner = client.post(
            "/api/v1/taraf/grup-sirket",
            json={"vkn": vkn, "gerekce": "sentetik grup sirketi"},
            headers=_yon(client, key="grup-oner-" + ad),
        )
        assert oner.status_code == 200, oner.text
        yayin = client.post(
            f"/api/v1/taraf/grup-sirket/{oner.json()['id']}/onay",
            headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="grup-onay-" + ad),
        )
        assert yayin.status_code == 200, yayin.text
    return party_id, vkn


def _katalog(client) -> None:
    yanit = client.post(
        "/v1/catalog-values",
        json={"list_code": "SOZLESME_TURU", "value_code": "SENTETIK", "label": "Sentetik tür"},
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "katalog-" + str(ULID())),
    )
    assert yanit.status_code in {200, 201, 409}, yanit.text


def _kart(client, party_a: str, party_b: str, kod: str) -> str:
    _katalog(client)
    opened = client.post(
        "/v1/contracts",
        json={"code": kod, "party_a": party_a, "party_b": party_b, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-" + kod),
    )
    assert opened.status_code == 201, opened.text
    contract_id = opened.json()["id"]
    approved = client.post(
        f"/v1/contracts/{contract_id}/onayla",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kart-onay-" + kod),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] != "TASLAK"
    return contract_id


def _fatura(client, party: str, key: str) -> dict:
    yanit = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "10", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key=key),
    )
    assert yanit.status_code == 200, yanit.text
    return yanit.json()


def _yasam(client, party: str) -> str:
    yanit = client.get(f"/api/v1/taraf/{party}/yasam", headers=_yon(client, key="yasam-" + party[-6:]))
    assert yanit.status_code == 200, yanit.text
    return yanit.json()["durum"]


def test_api_kart_bagla_fatura_acar(client):
    koyuncu, _vkn = _taraf(client, "Sentetik Koyuncu Sirketi", grup_ici=True)
    musteri, musteri_vkn = _taraf(client, "Sentetik Musteri Sirketi")
    assert _yasam(client, koyuncu) == "aday"
    assert _yasam(client, musteri) == "aday"
    bag_kart = _kart(client, koyuncu, musteri, "SOZ-BAG-123")
    assert _fatura(client, koyuncu, "kapi-once-k")["uygun"] is False
    assert _fatura(client, musteri, "kapi-once-m")["uygun"] is False
    assert _yasam(client, koyuncu) == "aday"
    assert _yasam(client, musteri) == "aday"
    bag = _gonder(client, _govde(musteri_vkn, bag_kart))
    assert bag.status_code == 202, bag.text
    bag_aday = bag.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{bag_aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": musteri},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-bag-123"),
    ).status_code == 200
    bag_onay = client.post(
        f"/api/v1/taraf/altin-aday/{bag_aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-bag-123"),
    )
    assert bag_onay.status_code == 200, bag_onay.text
    assert bag_onay.json()["mdorm_id"] == musteri
    assert _yasam(client, musteri) == "aktif"
    assert _fatura(client, musteri, "kapi-bag")["uygun"] is True


def test_api_yeni_adaydan_aktife(client):
    koyuncu, _ = _taraf(client, "Sentetik Yeni Koyuncu", grup_ici=True)
    _katalog(client)
    kart_id = "soz-yeni-125"
    gonder = _gonder(client, _govde(sentetik_vkn(), kart_id))
    assert gonder.status_code == 202, gonder.text
    aday = gonder.json()["aday_id"]
    opened = client.post(
        "/v1/contracts",
        json={
            "id": kart_id,
            "code": kart_id,
            "party_a": koyuncu,
            "party_b": aday,
            "type_code": "SENTETIK",
            "valid_from": "2026-01-01",
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-yeni-125"),
    )
    assert opened.status_code == 201, opened.text
    assert client.post(
        f"/v1/contracts/{kart_id}/onayla",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kart-yeni-onay"),
    ).status_code == 200
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-yeni-125"),
    ).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-yeni-125"),
    )
    assert onay.status_code == 200, onay.text
    party = onay.json()["mdorm_id"]
    assert _yasam(client, party) == "aktif"
    assert _fatura(client, party, "kapi-yeni-125")["uygun"] is True
    assert _yasam(client, koyuncu) == "aday"
    diger = _gonder(client, _govde(sentetik_vkn(), kart_id, org="org-baska"))
    assert diger.status_code == 202, diger.text
    diger_aday = diger.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{diger_aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-baska-125"),
    ).status_code == 200
    red = client.post(
        f"/api/v1/taraf/altin-aday/{diger_aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-baska-125"),
    )
    assert red.status_code == 403 and red.json()["kod"] == "AKTIVASYON"


def test_api_baska_taraf_karti_ve_aday_kart(client):
    koyuncu, _ = _taraf(client, "Sentetik Karsi Sirket", grup_ici=True)
    sahip, _ = _taraf(client, "Sentetik Kart Sahibi")
    diger, diger_vkn = _taraf(client, "Sentetik Diger Taraf")
    kart = _kart(client, koyuncu, sahip, "SOZ-BASKA-123")
    aday_taraf = client.post(
        "/api/v1/taraf/aday",
        json={"unvan": "Sentetik Aday Karti", "tur": "TUZEL", "sektor": "04", "firma": "702"},
        headers=_yon(client, key="aday-kart-123"),
    )
    assert aday_taraf.status_code == 200, aday_taraf.text
    acik = client.post(
        "/v1/contracts",
        json={
            "code": "SOZ-ADAY-123",
            "party_a": koyuncu,
            "party_b": aday_taraf.json()["koyuncu_global_id"],
            "type_code": "SENTETIK",
            "valid_from": "2026-01-01",
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-aday-123"),
    )
    assert acik.status_code == 201, acik.text
    assert _fatura(client, aday_taraf.json()["koyuncu_global_id"], "aday-kapi")["uygun"] is False
    gonder = _gonder(client, _govde(diger_vkn, kart))
    assert gonder.status_code == 202, gonder.text
    aday = gonder.json()["aday_id"]
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": diger},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-baska-123"),
    )
    assert oneri.status_code == 200, oneri.text
    red = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-baska-123"),
    )
    assert red.status_code == 403 and red.json()["kod"] == "AKTIVASYON", red.text
    assert _yasam(client, diger) == "aday"


def test_joker_ve_ters_kart_api(client):
    _katalog(client)
    koyuncu, koyuncu_vkn = _taraf(client, "Sentetik Joker Koyuncu", grup_ici=True)
    ayni = client.post(
        "/v1/contracts",
        json={"code": "SOZ-AYNI-123", "party_a": koyuncu, "party_b": koyuncu, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-ayni-123"),
    )
    assert ayni.status_code == 422, ayni.text
    assert _yasam(client, koyuncu) == "aday"
    dis, _ = _taraf(client, "Sentetik Joker Dis")
    ayni_dis = client.post(
        "/v1/contracts",
        json={"code": "SOZ-XX-123", "party_a": dis, "party_b": dis, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-xx-123"),
    )
    assert ayni_dis.status_code == 422, ayni_dis.text
    musteri, musteri_vkn = _taraf(client, "Sentetik Ters Musteri")
    kart = _kart(client, musteri, koyuncu, "SOZ-TERS-123")
    with client.app.state.session_factory() as session:
        satir = session.execute(
            text("SELECT karsi_taraf_id, aktivasyon_party_id FROM contract_card WHERE id = :id"),
            {"id": kart},
        ).one()
    assert satir.karsi_taraf_id == koyuncu and satir.aktivasyon_party_id == musteri
    gonder = _gonder(client, _govde(koyuncu_vkn, kart))
    assert gonder.status_code == 202, gonder.text
    aday = gonder.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": koyuncu},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-ters-k"),
    ).status_code == 200
    red = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-ters-k"),
    )
    assert red.status_code == 403 and red.json()["kod"] == "AKTIVASYON"
    assert _yasam(client, koyuncu) == "aday"
    gonder = _gonder(client, _govde(musteri_vkn, kart, org="org-ters"))
    aday = gonder.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": musteri},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-ters-m"),
    ).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-ters-m"),
    )
    assert onay.status_code == 200, onay.text
    assert _yasam(client, musteri) == "aktif"
    assert _yasam(client, koyuncu) == "aday"


def test_onaysiz_kart_baglandi_donmez(client):
    koyuncu, _ = _taraf(client, "Sentetik Onaysiz Koyuncu", grup_ici=True)
    musteri, vkn = _taraf(client, "Sentetik Onaysiz Musteri")
    _katalog(client)
    opened = client.post(
        "/v1/contracts",
        json={"code": "SOZ-TASLAK-123", "party_a": koyuncu, "party_b": musteri, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-taslak-123"),
    )
    assert opened.status_code == 201, opened.text
    kart = opened.json()["id"]
    gonder = _gonder(client, _govde(vkn, kart))
    aday = gonder.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": musteri},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-taslak"),
    ).status_code == 200
    red = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-taslak"),
    )
    assert red.status_code == 409 and red.json()["kod"] == "KART"
    assert "BAGLANDI" not in red.text
    assert _yasam(client, musteri) == "aday"
    assert client.post(
        f"/v1/contracts/{kart}/onayla",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kart-taslak-onay"),
    ).status_code == 200
    tamam = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-taslak-2"),
    )
    assert tamam.status_code == 200, tamam.text
    assert _yasam(client, musteri) == "aktif"


def test_api_kart_es_zamanli_tek_taraf(client):
    koyuncu, _ = _taraf(client, "Sentetik Es Koyuncu", grup_ici=True)
    bir, vkn_bir = _taraf(client, "Sentetik Es Bir")
    iki, vkn_iki = _taraf(client, "Sentetik Es Iki")
    kart = _kart(client, koyuncu, bir, "SOZ-ES-123")
    adaylar = {}
    for ad, vkn, party in (("bir", vkn_bir, bir), ("iki", vkn_iki, iki)):
        gonder = _gonder(client, _govde(vkn, kart, org="org-" + ad))
        assert gonder.status_code == 202, gonder.text
        aday = gonder.json()["aday_id"]
        oneri = client.post(
            f"/api/v1/taraf/altin-aday/{aday}/oneri",
            json={"yontem": "BAGLA", "mdorm_id": party},
            headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-es-" + ad),
        )
        assert oneri.status_code == 200, oneri.text
        adaylar[party] = aday
    bariyer = threading.Barrier(2)
    sonuc = []
    kilit = threading.Lock()

    def calis(party: str, aday: str) -> None:
        bariyer.wait(timeout=10)
        yerel = TestClient(client.app)
        kod = 500
        for _ in range(2):
            try:
                yanit = yerel.post(
                    f"/api/v1/taraf/altin-aday/{aday}/onay",
                    json={"karar": "ONAY"},
                    headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-es-" + party[-4:]),
                )
                kod = yanit.status_code
            except Exception:
                kod = 500
            if kod < 500:
                break
        with kilit:
            sonuc.append(kod)

    isler = [threading.Thread(target=calis, args=(party, aday)) for party, aday in adaylar.items()]
    for isci in isler:
        isci.start()
    for isci in isler:
        isci.join(timeout=30)
    assert sorted(sonuc) == [200, 403]
    assert _yasam(client, bir) != _yasam(client, iki)
    with client.app.state.session_factory() as session:
        sahip = session.execute(text("SELECT aktivasyon_party_id FROM contract_card WHERE id = :id"), {"id": kart}).scalar()
    assert sahip in {bir, iki}


def test_ui_ayricalikli_rol_zarfsiz_olmaz(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.ui.123", "parola-bt-ui-123", "bt", must_change=False)
        yazar = create_user(session, "yazar.ui.123", "parola-yazar-123", "yazar", must_change=False)
        session.commit()
    giris = client.post("/v1/giris", json={"username": "bt.ui.123", "password": "parola-bt-ui-123"})
    assert giris.status_code == 200, giris.text
    cerez = giris.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
    client.cookies.set("mdorm_oturum", cerez)
    sayfa = client.get("/kullanicilar")
    assert sayfa.status_code == 200, sayfa.text
    csrf = sayfa.text.split('name="csrf" value="', 1)[1].split('"', 1)[0]
    for rol in ("veri_yonetimi", "onaylayici", "kvkk"):
        yanit = client.post("/kullanicilar/rol", data={"csrf": csrf, "user_id": yazar, "rol": rol})
        assert yanit.status_code == 422 and yanit.json()["kod"] == "GOREV", yanit.text
    with client.app.state.session_factory() as session:
        roller = session.execute(text("SELECT roles FROM app_user WHERE id = :id"), {"id": yazar}).scalar()
    assert list(roller) == ["VERI_SORUMLUSU"]


def test_aktiflesti_bozuk_uc_digerini_geri_almaz(client):
    from mdorm.olay_tasima import BellekTasima, dagit

    class Secici(BellekTasima):
        def __init__(self):
            super().__init__()
            self.denenen: list[str] = []

        def gonder(self, govde, hedef, imza):
            self.denenen.append(hedef)
            if hedef.endswith("/bozuk"):
                raise OSError("uc bozuk")
            super().gonder(govde, hedef, imza)

    simdi = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO olay_uc (id, url, aktif, olusturma) VALUES
                  ('uc-saglam', 'http://127.0.0.1:9/saglam', true, :now),
                  ('uc-bozuk', 'http://127.0.0.1:9/bozuk', true, :now)
                """
            ),
            {"now": simdi},
        )
        owner = session_engine(client)
        with owner.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
                    VALUES (
                      'olay-uc-124', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:a',
                      '{"party_id":"a"}'::jsonb, 'BEKLIYOR', 0, :now, :now
                    )
                    """
                ),
                {"now": simdi},
            )
        owner.dispose()
        tasima = Secici()
        rapor = dagit(session, simdi, acik=True, secret=b"sentetik-hmac-anahtar", tasima=tasima, izin=frozenset({"127.0.0.1"}))
        assert rapor["calisti"] is True
        session.commit()
    with client.app.state.session_factory() as session:
        durum = session.execute(text("SELECT durum FROM olay_kutu WHERE id = 'olay-uc-124'")).scalar()
        saglam = session.execute(text("SELECT durum FROM olay_teslim WHERE olay_id = 'olay-uc-124' AND uc_id = 'uc-saglam'")).scalar()
        assert durum == "BEKLIYOR" and saglam == "GONDERILDI"
        ikinci = Secici()
        dagit(session, simdi, acik=True, secret=b"sentetik-hmac-anahtar", tasima=ikinci, izin=frozenset({"127.0.0.1"}))
        assert ikinci.denenen == []
        an = simdi
        for _ in range(4):
            an = an + __import__("datetime").timedelta(hours=1)
            dagit(session, an, acik=True, secret=b"sentetik-hmac-anahtar", tasima=Secici(), izin=frozenset({"127.0.0.1"}))
        session.commit()
        durum = session.execute(text("SELECT durum FROM olay_kutu WHERE id = 'olay-uc-124'")).scalar()
        gerekce = session.execute(text("SELECT gerekce FROM olay_durum_iz WHERE olay_id = 'olay-uc-124' AND yeni = 'OLU'")).scalar()
        assert durum == "OLU" and gerekce == "teslim denemesi doldu"
    assert len(tasima.giden) == 1


def test_public_execute_yok(client):
    with client.app.state.session_factory() as session:
        acik = session.execute(
            text(
                """
                SELECT p.proname
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public'
                  AND p.prokind = 'f'
                  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
                  AND (
                    p.proacl IS NULL
                    OR EXISTS (
                      SELECT 1 FROM aclexplode(p.proacl) AS a
                      WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
                    )
                  )
                ORDER BY p.proname
                """
            )
        ).scalars().all()
    assert acik == []


def test_olay_durum_aktor_ve_gecis(client):
    from mdorm.altin_aday import _istek
    from mdorm.security import Principal

    owner = session_engine(client)
    with owner.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
                VALUES
                  ('olay-aktif-123', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:a', '{}'::jsonb, 'BEKLIYOR', 0, now(), now()),
                  ('olay-olu-123', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:a', '{}'::jsonb, 'BEKLIYOR', 0, now(), now()),
                  ('olay-guncel-123', 'com.koyuncu.mdorm.taraf.guncellendi', 'party:a', '{}'::jsonb, 'BEKLIYOR', 0, now(), now())
                """
            )
        )
    aday_id = _aday(client, key="olay-govde-124")
    with client.app.state.session_factory() as session:
        session.execute(text("SET lock_timeout = '8s'"))
        session.execute(text("SET statement_timeout = '20s'"))
        try:
            session.execute(text("SELECT mdorm_olay_durum('olay-aktif-123', 'OLU', 1, NULL, 'OLU')"))
            raise AssertionError("aktörsüz durum yazıldı")
        except Exception as exc:
            assert "istek yok" in str(getattr(exc, "orig", exc))
        session.rollback()
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
        session.execute(text("SELECT mdorm_olay_durum('olay-aktif-123', NULL, 1, now() + interval '2 minutes', 'YENIDEN')"))
        bekler = session.execute(text("SELECT durum FROM olay_kutu WHERE id = 'olay-aktif-123'")).scalar()
        assert bekler == "BEKLIYOR"
        session.rollback()
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
        session.execute(text("SELECT mdorm_olay_durum('olay-aktif-123', 'GONDERILDI', 1, NULL, NULL)"))
        iz = session.execute(text("SELECT onceki, yeni, aktor FROM olay_durum_iz WHERE olay_id = 'olay-aktif-123'")).one()
        assert iz.onceki == "BEKLIYOR" and iz.yeni == "GONDERILDI" and iz.aktor == "sistem"
        try:
            session.execute(text("SELECT mdorm_olay_koy('govde-yok', 'com.koyuncu.mdorm.taraf.guncellendi', 'party:a', '{}'::jsonb, now())"))
            raise AssertionError("guncellendi govdesi bos gecti")
        except Exception as exc:
            assert "olay govde" in str(getattr(exc, "orig", exc))
        session.rollback()
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
        session.execute(
            text("SELECT mdorm_olay_koy('govde-var', 'com.koyuncu.mdorm.taraf.guncellendi', 'party:' || :id, jsonb_build_object('party_id', :id), now())"),
            {"id": aday_id},
        )
        try:
            session.execute(text("SELECT mdorm_olay_durum('olay-guncel-123', 'OLU', 1, NULL, '')"))
            raise AssertionError("gerekcesiz olu")
        except Exception as exc:
            assert "olay gerekce" in str(getattr(exc, "orig", exc))
        session.rollback()
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
        session.execute(text("SELECT mdorm_olay_durum('olay-guncel-123', 'OLU', 1, NULL, 'uc ulasilamadi')"))
        gerekce = session.execute(text("SELECT gerekce FROM olay_durum_iz WHERE olay_id = 'olay-guncel-123' AND yeni = 'OLU'")).scalar()
        assert gerekce == "uc ulasilamadi"
        session.execute(text("SELECT mdorm_olay_durum('olay-olu-123', 'OLU', 5, NULL, 'teslim denemesi doldu')"))
        olu = session.execute(text("SELECT gerekce FROM olay_durum_iz WHERE olay_id = 'olay-olu-123' AND yeni = 'OLU'")).scalar()
        assert olu == "teslim denemesi doldu"
        session.commit()
    owner.dispose()


def test_isaretsiz_kart_ve_grup_listesi(client):
    bir, _ = _taraf(client, "Sentetik Isaretsiz Bir")
    vkn = sentetik_vkn()
    iki, _ = _taraf(client, "Sentetik Isaretsiz Iki")
    _katalog(client)
    belirsiz = client.post(
        "/v1/contracts",
        json={"code": "SOZ-BELIRSIZ-125", "party_a": bir, "party_b": iki, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-belirsiz-125"),
    )
    assert belirsiz.status_code == 422, belirsiz.text
    assert "belirsiz" in belirsiz.json()["mesaj"]
    with client.app.state.session_factory() as session:
        try:
            session.execute(text("UPDATE party SET grup_ici = true WHERE id = :id"), {"id": bir})
            raise AssertionError("uygulama grup_ici yazdı")
        except Exception as exc:
            assert "grup yazilamaz" in str(getattr(exc, "orig", exc))
        session.rollback()
    owner = session_engine(client)
    with owner.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, recorded_at, requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'goc-p-125', 'BP-GOC-125', 'TUZEL', 'Sentetik Goc', 'sentetik goc', 'TR', false, 'goc',
                  'AKTIF', 1, 'IC', '{702}', '{04}', 'goc', 'KULLANICI', DATE '2026-01-01', now(),
                  'goc', 'POZ', 'goc', 'POZ'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO party_identifier (party_id, id_type, id_value, country, active)
                VALUES ('goc-p-125', 'VKN', :vkn, 'TR', true)
                """
            ),
            {"vkn": vkn},
        )
    owner.dispose()
    oner = client.post(
        "/api/v1/taraf/grup-sirket",
        json={"vkn": vkn, "gerekce": "goc isaret"},
        headers=_yon(client, key="grup-goc-oner"),
    )
    assert oner.status_code == 200, oner.text
    yayin = client.post(
        f"/api/v1/taraf/grup-sirket/{oner.json()['id']}/onay",
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="grup-goc-onay"),
    )
    assert yayin.status_code == 200, yayin.text
    with client.app.state.session_factory() as session:
        bayrak = session.execute(text("SELECT grup_ici FROM party WHERE id = 'goc-p-125'")).scalar()
        snap = session.execute(
            text("SELECT snapshot::text FROM entity_version WHERE entity_type = 'party' AND entity_id = 'goc-p-125' ORDER BY version DESC LIMIT 1")
        ).scalar()
    assert bayrak is True
    assert vkn not in snap
    assert "vkn_ozet" in snap
    kaldir = client.post(
        "/api/v1/taraf/grup-sirket",
        json={"vkn": vkn, "gerekce": "goc kaldir", "kaldir": True},
        headers=_yon(client, key="grup-goc-kaldir"),
    )
    assert kaldir.status_code == 200, kaldir.text
    indirme = client.post(
        f"/api/v1/taraf/grup-sirket/{kaldir.json()['id']}/onay",
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="grup-goc-kaldir-onay"),
    )
    assert indirme.status_code == 200, indirme.text
    with client.app.state.session_factory() as session:
        sonra = session.execute(text("SELECT grup_ici FROM party WHERE id = 'goc-p-125'")).scalar()
        adet = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'party' AND entity_id = 'goc-p-125'")
        ).scalar()
    assert sonra is False
    assert adet >= 2


def test_ayni_taraf_iki_onay_tek_bag(client):
    koyuncu, _ = _taraf(client, "Sentetik Tek Bag Koyuncu", grup_ici=True)
    musteri, vkn = _taraf(client, "Sentetik Tek Bag Musteri")
    kart = _kart(client, koyuncu, musteri, "SOZ-TEK-125")
    adaylar = []
    for org in ("org-tek-a", "org-tek-b"):
        gonder = _gonder(client, _govde(vkn, kart, org=org))
        assert gonder.status_code == 202, gonder.text
        aday = gonder.json()["aday_id"]
        assert client.post(
            f"/api/v1/taraf/altin-aday/{aday}/oneri",
            json={"yontem": "BAGLA", "mdorm_id": musteri},
            headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-tek-" + org),
        ).status_code == 200
        adaylar.append(aday)
    kodlar = []
    for aday in adaylar:
        yanit = client.post(
            f"/api/v1/taraf/altin-aday/{aday}/onay",
            json={"karar": "ONAY"},
            headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-tek-" + aday[-6:]),
        )
        kodlar.append(yanit.status_code)
    assert kodlar == [200, 200]
    with client.app.state.session_factory() as session:
        bag = session.execute(
            text("SELECT count(*) FROM altin_sozlesme WHERE mdorm_id = :id AND contract_id = :kart"),
            {"id": musteri, "kart": kart},
        ).scalar()
    assert bag == 1
    assert _yasam(client, musteri) == "aktif"


def test_olay_var_olmayan_party_red(client):
    from mdorm.altin_aday import _istek
    from mdorm.security import Principal

    with client.app.state.session_factory() as session:
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
        try:
            session.execute(
                text(
                    "SELECT mdorm_olay_koy('govde-yok-party', 'com.koyuncu.mdorm.taraf.guncellendi', 'party:yok', '{\"party_id\":\"yok-party-125\"}'::jsonb, now())"
                )
            )
            raise AssertionError("olmayan taraf kabul edildi")
        except Exception as exc:
            assert "olay govde" in str(getattr(exc, "orig", exc))
        session.rollback()


def session_engine(client):
    from sqlalchemy import create_engine
    import os

    return create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
