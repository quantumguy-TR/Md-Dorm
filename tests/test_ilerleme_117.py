"""0.1.117 ilerleyen altın kayıt. Sentetik kimlik. Düz numara çıktıda yoktur."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, text

from mdorm.ilerleme import clm_onay_aktiflestir, dogrulama_kuyruk, olay_koy
from mdorm.olay_tasima import BellekTasima, cloudevent, dagit, imzala
from mdorm.security import Principal, fixture_by_position
from mdorm.validators import sentetik_iban_tr, sentetik_vkn
from tests.db_sahip import sahip_yaz
from tests.test_altin_aday_101 import _baslik, _govde, _gonder


def _gizli(metin: str, *degerler: str) -> None:
    for deger in degerler:
        if deger and deger in metin:
            raise AssertionError("kimlik veya IBAN ciktiya sizdi")


def _yon(client, pozisyon="POZ-VERI-YON-01", key="yon"):
    return _baslik(client, pozisyon=pozisyon, key=key)


def _principal(pozisyon="POZ-VERI-YON-01") -> Principal:
    raw = fixture_by_position(pozisyon)
    return Principal(
        raw["sub"],
        raw["position_code"],
        raw["position_title"],
        tuple(raw["roles"]),
        tuple(raw["sektor"]),
        tuple(raw["firma"]),
    )


def _aday(client, unvan="Sentetik Aday Sirketi", key="aday-1"):
    yanit = client.post(
        "/api/v1/taraf/aday",
        json={"unvan": unvan, "tur": "TUZEL", "sektor": "04", "firma": "702"},
        headers=_yon(client, key=key),
    )
    assert yanit.status_code == 200, yanit.text
    return yanit.json()["koyuncu_global_id"]


def _sozlesme(session, party: str, sozlesme: str, principal: Principal) -> None:
    from mdorm.altin_aday import _istek

    now = datetime.now(timezone.utc)
    kapsam = session.execute(
        text("SELECT scope_sektor, scope_firma, party_type FROM party WHERE id = :id"),
        {"id": party},
    ).one()
    session.execute(text("UPDATE party SET status = 'AKTIF' WHERE id = :id"), {"id": party})
    if kapsam.party_type == "GERCEK":
        oneren = _principal("POZ-KVKK-01")
        onayci = _principal("POZ-KVKK-02")
    else:
        oneren = _principal("POZ-MDM-UZMAN-01")
        onayci = _principal("POZ-MDM-KONTROL-01")
    sahip_yaz(
        """
        INSERT INTO contract_card (
          id, code, party_a, party_b, karsi_taraf_id, aktivasyon_party_id, type_code, status, gate1, gate2, valid_from, version,
          approved_by, approved_by_position
        ) VALUES (
          :id, :code, :karsi, :party, :karsi, :party, 'SENTETIK', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', :gun, 1,
          :onay, :poz
        )
        """,
        {"id": sozlesme, "code": sozlesme, "party": party, "karsi": "karsi-" + sozlesme, "gun": now.date(), "onay": onayci.sub, "poz": onayci.position_code},
    )
    aday = "aday-" + sozlesme
    session.execute(
        text(
            """
            INSERT INTO altin_aday (
              id, kaynak, contract_id, organization_id, tur, unvan_aday,
              vkn_aday, mersis_aday, tckn_aday, kaynak_turu, teyit_gerekli,
              cari_eslesme_var, eksik_kimlik, durum, sonuc, scope_sektor, scope_firma,
              talep_eden, esik, olusturma, guncelleme, idem_anahtar, govde_ozet
            ) VALUES (
              :id, 'BP-CLM', :sozlesme, 'org-1', :tur, 'Sentetik Kalem',
              '{}', '{}', '{}', 'OCR', true,
              false, false, 'BEKLIYOR', 'BEKLIYOR', :sektor, :firma,
              :talep, NULL, :now, :now, :anahtar, 'ozet'
            )
            """
        ),
        {
            "id": aday,
            "sozlesme": sozlesme,
            "tur": kapsam.party_type,
            "sektor": list(kapsam.scope_sektor),
            "firma": list(kapsam.scope_firma),
            "talep": oneren.sub,
            "now": now,
            "anahtar": sozlesme + "|" + party,
        },
    )
    _istek(session, oneren)
    session.execute(
        text("SELECT mdorm_altin_oneri(:aday, 'BAGLA', :mdorm, :now)"),
        {"aday": aday, "mdorm": party, "now": now},
    )
    _istek(session, onayci)
    session.execute(
        text("SELECT mdorm_altin_onay(:aday, :now, 'BAGLANDI', :mdorm, 'Sentetik Kalem', 'BAGLA', '', 'ONAY')"),
        {"aday": aday, "now": now, "mdorm": party},
    )
    _istek(session, onayci)
    session.execute(
        text("SELECT mdorm_sozlesme_bagla(:id, :sozlesme, 'org-1', :aday, :now)"),
        {"id": party, "sozlesme": sozlesme, "aday": aday, "now": now},
    )


def test_teklif_serbest_erp_kapali_aktiflik_clmden(client):
    party = _aday(client)
    teklif = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "teklif"},
        headers=_yon(client, key="teklif"),
    )
    assert teklif.status_code == 200 and teklif.json()["uygun"] is True and teklif.json()["kod"] == "TEKLIF"
    fatura = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "10", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="fatura"),
    )
    assert fatura.json()["uygun"] is False and fatura.json()["kod"] == "DURUM"
    aktiv = client.post(
        f"/api/v1/taraf/{party}/yasam",
        json={"durum": "aktif", "neden": "elle"},
        headers=_yon(client, key="aktif-yok"),
    )
    assert aktiv.status_code == 403 and aktiv.json()["kod"] == "AKTIVASYON"
    with client.app.state.session_factory() as session:
        yetkisiz = clm_onay_aktiflestir
        try:
            yetkisiz(session, _principal(), party, "soz-yok", datetime.now(timezone.utc))
            bag_yok = False
        except Exception as exc:
            bag_yok = getattr(exc, "kod", "") == "AKTIVASYON"
        assert bag_yok
        session.rollback()
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-var", _principal())
        clm_onay_aktiflestir(session, _principal(), party, "soz-var", datetime.now(timezone.utc))
        session.commit()
    yasam = client.get(f"/api/v1/taraf/{party}/yasam", headers=_yon(client, key="oku"))
    assert yasam.json()["durum"] == "aktif"
    kapali = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "odeme", "kanal": "servis", "tutar": "10", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="odeme"),
    )
    assert kapali.json()["uygun"] is True and kapali.json()["kod"] == "SOZLESME"


def test_istisna_dort_goz_ve_esik_veridir(client):
    party = _aday(client, key="aday-istisna")
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-istisna", _principal())
        clm_onay_aktiflestir(session, _principal(), party, "soz-istisna", datetime.now(timezone.utc))
        session.commit()
    bugun = datetime.now(timezone.utc).date().isoformat()
    govde = {
        "sirket_kodu": "702",
        "islem_turu": "fatura",
        "kanal": "perakende",
        "tutar_esik": "250.00",
        "para_birimi": "TRY",
        "gecerli_bas": bugun,
        "gecerli_son": bugun,
    }
    oneri = client.post("/api/v1/taraf/istisna", json=govde, headers=_yon(client, key="istisna"))
    assert oneri.status_code == 200, oneri.text
    kural = oneri.json()["kural_id"]
    surum = oneri.json()["surum"]
    assert surum == 1
    kendi = client.post(
        f"/api/v1/taraf/istisna/{kural}/onay",
        json={"surum": surum},
        headers=_yon(client, key="kendi-onay"),
    )
    assert kendi.status_code == 403 and kendi.json()["kod"] == "DORT_GOZ"
    onay = client.post(
        f"/api/v1/taraf/istisna/{kural}/onay",
        json={"surum": surum},
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="ikinci"),
    )
    assert onay.status_code == 200 and onay.json()["durum"] == "YAYINDA"
    icinde = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "100", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="icinde"),
    )
    assert icinde.json()["kod"] == "ISTISNA" and icinde.json()["uygun"] is True
    disinda = client.post(
        f"/api/v1/taraf/{party}/islem-kapi",
        json={"islem": "fatura", "kanal": "perakende", "tutar": "900", "para_birimi": "TRY", "sirket_kodu": "702"},
        headers=_yon(client, key="disinda"),
    )
    assert disinda.json()["uygun"] is True and disinda.json()["kod"] == "SOZLESME"
    ikinci = client.post("/api/v1/taraf/istisna", json={**govde, "kural_id": kural, "tutar_esik": "20"}, headers=_yon(client, key="surum2"))
    assert ikinci.json()["surum"] == 2


def test_global_kimlik_sirket_ve_maske(client, caplog):
    vkn = sentetik_vkn()
    iban = sentetik_iban_tr()
    with client.app.state.session_factory() as session:
        for kimlik, unvan in (("k-global", "Sentetik Koyuncu"), ("m-global", "Sentetik Musteri")):
            session.execute(
                text(
                    """
                    INSERT INTO party (
                      id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                      data_class, scope_firma, scope_sektor, source, valid_from, recorded_at,
                      requested_by, requested_by_position
                    ) VALUES (
                      :id, :id, 'TUZEL', :unvan, :unvan, 'TR', :grup, 'sentetik', 'AKTIF', 1,
                      'IC', ARRAY['702'], ARRAY['04'], 'KULLANICI', CURRENT_DATE, now(),
                      'u-dev-sorumlu', 'POZ-MDM-UZMAN-01'
                    )
                    """
                ),
                {"id": kimlik, "unvan": unvan, "grup": False},
            )
        session.execute(
            text(
                """
                INSERT INTO party_identifier (party_id, id_type, id_value, country, active)
                VALUES ('m-global', 'VKN', :vkn, 'TR', true)
                """
            ),
            {"vkn": vkn},
        )
        sahip_yaz(
            """
            INSERT INTO contract_card (
              id, code, party_a, party_b, company_party_id, karsi_taraf_id, aktivasyon_party_id,
              type_code, status, gate1, gate2, valid_from, version,
              approved_by, approved_by_position
            ) VALUES (
              'soz-global', 'soz-global', 'k-global', 'm-global', 'k-global', 'k-global', 'm-global',
              'SENTETIK', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', CURRENT_DATE, 1,
              'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        )
        session.commit()
    alindi = _gonder(client, _govde(vkn, "soz-global"))
    assert alindi.status_code == 202, alindi.text
    aday = alindi.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": "m-global"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-global"),
    ).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-global"),
    )
    assert onay.status_code == 200, onay.text
    party = onay.json()["mdorm_id"]
    assert party == "m-global"
    yasam = client.get(f"/api/v1/taraf/{party}/yasam", headers=_yon(client, key="yasam-global"))
    assert yasam.json()["durum"] == "aktif"
    caplog.set_level(logging.INFO, logger="mdorm.ilerleme")
    bag = client.post(
        "/api/v1/taraf/kimlik-bagla",
        json={"tur": "VKN", "deger": vkn},
        headers=_yon(client, key="bagla"),
    )
    assert bag.status_code == 200, bag.text
    assert bag.json()["koyuncu_global_id"] == party and bag.json()["bulundu"] is True
    _gizli(bag.text, vkn)
    _gizli(caplog.text, vkn)
    yaz = client.post(
        f"/api/v1/taraf/{party}/sirket-kodu",
        json={"sirket_kodu": "701", "vade_gun": 30, "kredi_limit": "15", "para_birimi": "TRY", "iban": iban, "erp_hesap": "ERP-1"},
        headers=_yon(client, key="sirket"),
    )
    assert yaz.status_code == 200, yaz.text
    _gizli(yaz.text, iban, vkn)
    assert yaz.json()["iban"] != iban and yaz.json()["iban"]
    ikinci = client.post(
        f"/api/v1/taraf/{party}/sirket-kodu",
        json={"sirket_kodu": "702", "iban": iban},
        headers=_yon(client, key="sirket-2"),
    )
    assert ikinci.json()["koyuncu_global_id"] == party
    _gizli(ikinci.text, iban)


def test_steward_birlestirme_dort_goz(client):
    sol = _aday(client, unvan="Sentetik Sol Sirket", key="sol")
    sag = _aday(client, unvan="Sentetik Sag Sirket", key="sag")
    acildi = client.post(
        "/api/v1/taraf/steward",
        json={"party_id": sol, "diger_party_id": sag, "neden": "belirsiz eslesme"},
        headers=_yon(client, key="steward"),
    )
    assert acildi.status_code == 200, acildi.text
    kayit = acildi.json()["kayit_id"]
    assert client.post(f"/api/v1/taraf/steward/{kayit}/sahiplen", headers=_yon(client, key="sahip")).status_code == 200
    assert client.post(f"/api/v1/taraf/steward/{kayit}/birlestir", headers=_yon(client, key="oner")).status_code == 200
    kendi = client.post(f"/api/v1/taraf/steward/{kayit}/birlestir-onay", headers=_yon(client, key="kendi-bir"))
    assert kendi.status_code == 403 and kendi.json()["kod"] == "DORT_GOZ"
    onay = client.post(
        f"/api/v1/taraf/steward/{kayit}/birlestir-onay",
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="onay-bir"),
    )
    assert onay.status_code == 200 and onay.json()["koyuncu_global_id"] == sol
    assert client.get(f"/api/v1/taraf/{sag}/yasam", headers=_yon(client, key="pasif")).json()["durum"] == "pasif"


def test_dogrulama_kapali_kalir_sentetik_adaydir(client):
    party = _aday(client, key="dog-aday")
    vkn = sentetik_vkn()
    kapali = client.post(
        f"/api/v1/taraf/{party}/dogrulama-kuyruk",
        json={"tur": "VKN", "deger": vkn},
        headers=_yon(client, key="kapali"),
    )
    assert kapali.status_code == 200, kapali.text
    assert kapali.json()["durum"] == "dogrulanmamis_aday" and kapali.json()["istek"] == "ULASILAMADI"
    _gizli(kapali.text, vkn)
    with client.app.state.session_factory() as session:
        from mdorm.ilerleme import SentetikSaglayici

        sonuc = dogrulama_kuyruk(session, _principal(), party, "VKN", vkn, "gecerli", SentetikSaglayici(), datetime.now(timezone.utc))
        session.commit()
    assert sonuc["durum"] == "aday" and sonuc["istek"] == "DOGRULANDI"
    assert sonuc["durum"] != "aktif"


def test_olay_imza_yeniden_ve_olu(client):
    taraf = _aday(client, key="olay-taraf")
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(text("DELETE FROM olay_kutu"))
    sahip.dispose()
    kapali = client.post("/api/v1/taraf/olay/dagit", headers=_yon(client, pozisyon="POZ-BT-01", key="dagit-kapali"))
    assert kapali.json()["neden"] == "KAPALI" and kapali.json()["calisti"] is False
    secret = b"sentetik-hmac-anahtar"
    with client.app.state.session_factory() as session:
        session.execute(
            text("INSERT INTO olay_uc (id, url, aktif, olusturma) VALUES ('uc-1', 'http://127.0.0.1:9/olay', true, :now)"),
            {"now": datetime.now(timezone.utc)},
        )
        sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
        with sahip.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
                    VALUES (
                      'olay-1', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:sentetik',
                      '{"party_id":"sentetik","durum":"aktif"}'::jsonb, 'BEKLIYOR', 0, :now, :now
                    )
                    """
                ),
                {"now": datetime.now(timezone.utc)},
            )
        sahip.dispose()
        sayi = session.execute(text("SELECT count(*) FROM olay_kutu WHERE id = 'olay-1'")).scalar()
        assert sayi == 1
        bellek = BellekTasima()
        simdi = datetime.now(timezone.utc)
        olusma = session.execute(text("SELECT olusturma FROM olay_kutu WHERE id = 'olay-1'")).scalar()
        rapor = dagit(session, simdi, acik=True, secret=secret, tasima=bellek, izin=frozenset({"127.0.0.1"}))
        assert rapor["gonderilen"] == 1
        govde = bellek.giden[0]["govde"]
        assert bellek.giden[0]["imza"] == imzala(secret, govde)
        olay = json.loads(govde)
        assert olay["specversion"] == "1.0" and olay["type"] == "com.koyuncu.mdorm.taraf.aktiflesti"
        assert cloudevent(olay["id"], olay["type"], olay["subject"], olay["data"], olusma) == govde
        ikinci = dagit(session, simdi + timedelta(hours=2), acik=True, secret=secret, tasima=BellekTasima(), izin=frozenset({"127.0.0.1"}))
        assert ikinci["gonderilen"] == 0
        hata = BellekTasima(hata=OSError("yok"))
        olay_koy(session, "olay-2", "com.koyuncu.mdorm.taraf.guncellendi", "party:" + taraf, {"party_id": taraf}, simdi)
        an = simdi
        for _ in range(5):
            dagit(session, an, acik=True, secret=secret, tasima=hata, izin=frozenset({"127.0.0.1"}))
            an = an + timedelta(hours=1)
        durum = session.execute(text("SELECT durum, deneme FROM olay_kutu WHERE id = 'olay-2'")).one()
        assert durum.durum == "OLU" and durum.deneme == 5
        session.rollback()


def test_izleme_kapali_tuzel_uyarir_kisi_haric(client):
    kapali = client.post("/api/v1/taraf/izleme/kos", headers=_yon(client, pozisyon="POZ-BT-01", key="izleme"))
    assert kapali.json()["calisti"] is False and kapali.json()["neden"] == "KAPALI"
    party = _aday(client, key="izleme-aday")
    kisi = client.post(
        "/api/v1/taraf/aday",
        json={"unvan": "Sentetik Kisi Aday", "tur": "GERCEK", "sektor": "04", "firma": "702"},
        headers=_yon(client, key="kisi"),
    ).json()["koyuncu_global_id"]
    vkn = sentetik_vkn()
    now = datetime.now(timezone.utc)
    with client.app.state.session_factory() as session:
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES (:id, 'VKN', :vkn, 'TR', true)"),
            {"id": party, "vkn": vkn},
        )
        _sozlesme(session, party, "soz-izleme", _principal())
        session.execute(
            text(
                """
                INSERT INTO izleme_kaynak (party_id, yetkili_ozet, adres_ozet, faaliyet, konkordato)
                VALUES (:id, 'kisi-a', 'adres-a', 'acik', 'yok')
                """
            ),
            {"id": party},
        )
        from mdorm.ilerleme import izleme_kos

        ilk = izleme_kos(session, now, acik=True, tckn=False)
        assert ilk["uyari"] == 0 and ilk["kvkk_dayanak"] == "HARIC"
        session.execute(text("UPDATE izleme_kaynak SET faaliyet = 'konkordato' WHERE party_id = :id"), {"id": party})
        ikinci = izleme_kos(session, now, acik=True, tckn=False)
        assert ikinci["uyari"] == 1
        tip = session.execute(text("SELECT tip FROM olay_kutu WHERE tip LIKE '%izleme_uyarisi%'")).scalar()
        assert tip == "com.koyuncu.mdorm.taraf.izleme_uyarisi"
        _sozlesme(session, kisi, "soz-kisi", _principal())
        session.execute(
            text(
                """
                INSERT INTO izleme_kaynak (party_id, yetkili_ozet, adres_ozet, faaliyet, konkordato)
                VALUES (:id, 'kisi', 'adres', 'acik', 'yok')
                """
            ),
            {"id": kisi},
        )
        once = session.execute(text("SELECT count(*) FROM izleme_uyari")).scalar()
        izleme_kos(session, now, acik=True, tckn=False)
        assert session.execute(text("SELECT count(*) FROM izleme_uyari")).scalar() == once
        kisi_ile = izleme_kos(session, now, acik=True, tckn=True)
        assert kisi_ile["neden"] == "DAYANAK_YOK" and kisi_ile["calisti"] is False
        session.rollback()


def test_karar_motoru_erp_engel(client):
    party = _aday(client, key="karar-aday")
    yanit = client.post(
        "/v1/decide",
        json={
            "decision_key": "ALTIN_KAPI",
            "transaction": {"system": "sentetik", "type": "fatura", "ref": "SENTETIK-KAPI", "at": "2026-11-30T10:00:00+00:00"},
            "context": {},
            "facts": {"altin_party_id": party, "altin_islem": "cari_kart_acma"},
        },
        headers=_baslik(client, pozisyon="POZ-KURAL-YAZAR-01", key="karar-kapi"),
    )
    assert yanit.status_code == 200, yanit.text
    assert yanit.json()["outcome"] == "KESIN_ENGEL"
    assert any(item["rule_id"] == "ALTIN_YASAM" for item in yanit.json()["fired"])


def test_esik_sabiti_yok():
    from pathlib import Path

    metin = (Path(__file__).resolve().parents[1] / "mdorm" / "ilerleme.py").read_text(encoding="utf-8")
    assert "tutar_esik =" not in metin
    assert "DEFAULT " not in metin.split("def _istisna_sec", 1)[-1].split("def aday_ac", 1)[0]
