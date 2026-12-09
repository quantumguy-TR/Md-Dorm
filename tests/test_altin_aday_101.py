"""0.1.101 altın aday kuyruğu. Sentetik kimlik. Otomatik altın kayıt yoktur."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_tckn, sentetik_vkn

ROOT = Path(__file__).resolve().parents[1]


def _baslik(client, *, pozisyon: str | None = None, roller=("CLM_ADAY_GONDEREN",), sektor=("04",), firma=("702",), key: str, sub="svc-aday"):
    if pozisyon:
        raw = fixture_by_position(pozisyon)
        token = client.app.state.tokens.issue(raw, "csrf")
        return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}
    raw = {
        "sub": sub,
        "position_code": "POZ-CLM-ADAY",
        "position_title": "CLM aday",
        "roles": list(roller),
        "sektor": list(sektor),
        "firma": list(firma),
    }
    token = client.app.state.tokens.issue(raw, "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def _govde(vkn: str, contract: str, org: str = "org-1", **extra) -> dict:
    body = {
        "kaynak": "BP-CLM",
        "contract_id": contract,
        "organization_id": org,
        "tur": "TUZEL",
        "unvan_aday": "Sentetik Kalem Anonim Sirketi",
        "vkn_aday": [vkn],
        "mersis_aday": [],
        "tckn_aday": [],
        "kaynak_turu": "OCR",
        "teyit_gerekli": True,
        "cari_eslesme_var": False,
    }
    body.update(extra)
    return body


def _gonder(client, body: dict, sektor: str = "04", firma: str = "702"):
    anahtar = f"{sektor}|{firma}::{body['contract_id']}|{body['organization_id']}"
    return client.post("/api/v1/taraf/altin-aday", json=body, headers=_baslik(client, key=anahtar, sektor=(sektor,), firma=(firma,)))


def _say(client, sql: str) -> int:
    with client.app.state.session_factory() as session:
        return int(session.execute(text(sql)).scalar())


def test_kapsam_bos_ve_dogrulayici_yazamaz(client):
    vkn = sentetik_vkn()
    once = _say(client, "SELECT count(*) FROM party")
    bos = client.post(
        "/api/v1/taraf/altin-aday",
        json=_govde(vkn, "soz-bos"),
        headers=_baslik(client, key="soz-bos|org-1", sektor=(), firma=(), sub="svc-bos"),
    )
    assert bos.status_code == 403 and bos.json()["kod"] == "KAPSAM"
    dogrulayici = client.post(
        "/api/v1/taraf/altin-aday",
        json=_govde(vkn, "soz-dog"),
        headers=_baslik(client, key="soz-dog|org-1", roller=("CLM_DOGRULAYICI",), sub="svc-dog"),
    )
    assert dogrulayici.status_code == 403
    yazma = client.post("/v1/change-requests", json={}, headers=_baslik(client, key="yok"))
    assert yazma.status_code == 403 and yazma.json()["kod"] == "YETKI"
    alindi = _gonder(client, _govde(vkn, "soz-kapsam"))
    assert alindi.status_code == 202, alindi.text
    assert _say(client, "SELECT count(*) FROM party") == once
    assert vkn not in alindi.text


def test_dort_goz_kendi_onayi_ve_sahte_satir(client):
    vkn = sentetik_vkn()
    alindi = _gonder(client, _govde(vkn, "soz-goz"))
    assert alindi.status_code == 202, alindi.text
    aday = alindi.json()["aday_id"]
    app_engine = create_engine(os.environ["MDORM_DATABASE_URL"])
    with app_engine.begin() as conn:
        try:
            conn.execute(
                text(
                    """
                    INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, karar_veren, karar_zamani)
                    VALUES ('sahte-onay', :id, 'ONAY', 'YENI', 'baskasi', CURRENT_TIMESTAMP)
                    """
                ),
                {"id": aday},
            )
            raised = False
        except DBAPIError:
            raised = True
    assert raised
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-1"),
    )
    assert oneri.status_code == 200, oneri.text
    kendi = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="kendi"),
    )
    assert kendi.status_code == 403 and kendi.json()["kod"] == "DORT_GOZ"
    with app_engine.begin() as conn:
        try:
            conn.execute(text("UPDATE altin_aday_karar SET karar_veren = 'sahte' WHERE aday_id = :id"), {"id": aday})
            updated = False
        except DBAPIError:
            updated = True
    assert updated
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-1"),
    )
    assert onay.status_code == 200, onay.text
    assert onay.json()["sonuc"] == "YENI"
    assert vkn not in onay.text
    ikinci = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-2"),
    )
    assert ikinci.status_code == 409


def test_idempotency_maske_ve_esik(client):
    vkn = sentetik_vkn()
    body = _govde(vkn, "soz-idem", unvan_aday="Sentetik Kalem Anonim Sirketi")
    ilk = _gonder(client, body)
    assert ilk.status_code == 202, ilk.text
    tekrar = _gonder(client, body)
    assert tekrar.status_code == 200 and tekrar.headers.get("idempotent-replay") == "true"
    assert tekrar.json()["aday_id"] == ilk.json()["aday_id"]
    farkli = _gonder(client, _govde(vkn, "soz-idem", unvan_aday="Baska Unvan"))
    assert farkli.status_code == 409 and farkli.json()["kod"] == "IDEMPOTENCY_CATISMA"
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, valid_to, recorded_at, requested_by, requested_by_position
                ) VALUES (
                  'parti-skor', 'BP-SKOR-1', 'TUZEL', 'Sentetik Kalem', 'SENTETİK KALEM', 'TR', NULL,
                  'not', 'AKTIF', 1, 'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI',
                  DATE '2026-01-01', NULL, CURRENT_TIMESTAMP, 'test', 'POZ'
                )
                """
            )
        )
        session.commit()
    detay = client.get(f"/api/v1/taraf/altin-aday/{ilk.json()['aday_id']}", headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oku"))
    assert detay.status_code == 200, detay.text
    assert vkn not in detay.text
    assert detay.json()["esik"] is None
    assert all(item["esik"] is None for item in detay.json()["unvan_skor"])
    esik = client.post(
        f"/api/v1/taraf/altin-aday/{ilk.json()['aday_id']}/oneri",
        json={"yontem": "YENI", "esik": 0.8},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="esik"),
    )
    assert esik.status_code == 409 and esik.json()["kod"] == "PARAMETRE_KATALOGU_YOK"
    with client.app.state.session_factory() as session:
        esik_deger = session.execute(text("SELECT esik FROM altin_aday WHERE id = :id"), {"id": ilk.json()["aday_id"]}).scalar()
    assert esik_deger is None


def test_coklu_sozlesme_tek_kayit(client):
    vkn = sentetik_vkn()
    once = _say(client, "SELECT count(*) FROM party")
    alindi = _gonder(client, _govde(vkn, "soz-a"))
    assert alindi.status_code == 202, alindi.text
    ilk = alindi.json()["aday_id"]
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{ilk}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-soz-a"),
    )
    assert oneri.status_code == 200, oneri.text
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{ilk}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-soz-a"),
    )
    assert onay.status_code == 200, onay.text
    kayit = onay.json()["mdorm_id"]
    assert vkn not in onay.text
    ikinci = _gonder(client, _govde(vkn, "soz-b"))
    assert ikinci.status_code == 202, ikinci.text
    aday = ikinci.json()["aday_id"]
    bag = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": kayit},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-soz-b"),
    )
    assert bag.status_code == 200, bag.text
    onay_b = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-soz-b"),
    )
    assert onay_b.status_code == 200, onay_b.text
    assert vkn not in onay_b.text
    kimlikler = [kayit, onay_b.json()["mdorm_id"]]
    assert kimlikler[0] and kimlikler[0] == kimlikler[1]
    assert _say(client, "SELECT count(*) FROM party") == once + 1
    assert _say(client, "SELECT count(*) FROM altin_sozlesme") == 2
    sonuc = client.get(
        "/api/v1/taraf/altin-aday/sonuclar",
        headers=_baslik(client, key="sonuc", sub="svc-sonuc"),
    )
    assert sonuc.status_code == 200, sonuc.text
    assert vkn not in sonuc.text
    assert {row["sonuc"] for row in sonuc.json()["kayitlar"]} >= {"YENI", "BAGLANDI"}


def test_eksik_tckn_maske_ve_kvkk(client):
    tckn = sentetik_tckn()
    ad = "Sentetik Kisi Adayi"
    eksik = _gonder(
        client,
        _govde(sentetik_vkn(), "soz-eksik", tur="GERCEK", unvan_aday=ad, vkn_aday=[], tckn_aday=[]),
    )
    assert eksik.status_code == 202, eksik.text
    assert eksik.json()["durum"] == "EKSIK_KIMLIK"
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{eksik.json()['aday_id']}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-KVKK-01", key="eksik-oneri"),
    )
    assert oneri.status_code == 409 and oneri.json()["kod"] == "EKSIK_KIMLIK"
    tam = _gonder(
        client,
        _govde(sentetik_vkn(), "soz-kisi", tur="GERCEK", unvan_aday=ad, vkn_aday=[], tckn_aday=[tckn]),
    )
    assert tam.status_code == 202, tam.text
    gizli = client.get(
        f"/api/v1/taraf/altin-aday/{tam.json()['aday_id']}",
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="gizli"),
    )
    assert gizli.status_code == 404
    acik = client.get(
        f"/api/v1/taraf/altin-aday/{tam.json()['aday_id']}",
        headers=_baslik(client, pozisyon="POZ-KVKK-01", key="acik"),
    )
    assert acik.status_code == 200, acik.text
    assert tckn not in acik.text and ad in acik.text
    with client.app.state.session_factory() as session:
        denetim = " ".join(
            session.execute(text("SELECT coalesce(detail::text, '') FROM audit_log")).scalars()
        )
    assert ad not in denetim and tckn not in denetim


def test_eszamanli_onay_409(client):
    vkn = sentetik_vkn()
    alindi = _gonder(client, _govde(vkn, "soz-yaris"))
    aday = alindi.json()["aday_id"]
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="yaris-oneri"),
    )
    assert oneri.status_code == 200, oneri.text
    from mdorm.altin_aday import onayla
    from mdorm.errors import MdormError

    principal = client.app.state.tokens.verify(_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="yok")["Authorization"][7:])
    barrier = threading.Barrier(2)
    cikti: list[int] = []

    def calis() -> None:
        session = client.app.state.session_factory()
        try:
            barrier.wait(5)
            onayla(session, principal, aday, datetime.now(timezone.utc))
            session.commit()
            cikti.append(200)
        except MdormError as exc:
            session.rollback()
            cikti.append(exc.status)
        finally:
            session.close()

    ipler = [threading.Thread(target=calis) for _ in range(2)]
    for ip in ipler:
        ip.start()
    for ip in ipler:
        ip.join(10)
    assert sorted(cikti) == [200, 409]


def _dpapi_taklit(plain: bytes) -> bytes:
    return b"MDORM-DPAPI-TAKLIT\n" + plain


def _dpapi_yaz(tmp_path: Path, ad: str, csv_text: str, satir: int, sha_bozuk: bool = False) -> Path:
    import hashlib

    blob = _dpapi_taklit(csv_text.encode("utf-8"))
    dosya = tmp_path / f"{ad}.csv.dpapi"
    ozet = hashlib.sha256(blob).hexdigest()
    if sha_bozuk:
        ozet = "0" * 64
    if os.name == "nt":
        from mdorm.dosya_acl import allow_replace

        for yol in (dosya, tmp_path / f"{ad}.csv.dpapi.sha256", tmp_path / f"{ad}.satir_sayisi"):
            if yol.exists():
                allow_replace(yol)
    dosya.write_bytes(blob)
    (tmp_path / f"{ad}.csv.dpapi.sha256").write_text(f"{ozet}  {ad}.csv.dpapi\n", encoding="ascii")
    (tmp_path / f"{ad}.satir_sayisi").write_text(f"{satir}\n", encoding="ascii")
    for yol in (dosya, tmp_path / f"{ad}.csv.dpapi.sha256", tmp_path / f"{ad}.satir_sayisi"):
        if os.name == "nt":
            from mdorm.dosya_acl import protect_private

            protect_private(yol)
        else:
            os.chmod(yol, 0o600)
    return dosya


def test_dpapi_csv_sira_ve_eksik_tckn(client, tmp_path: Path):
    from mdorm.altin_aday import ice_dpapi_dosya
    from mdorm.errors import MdormError
    from mdorm.party import utcnow

    vkn = sentetik_vkn()
    parca = "12345"
    csv_text = (
        "contract_id,organization_id,tur,unvan_aday,vkn_aday,mersis_aday,tckn_aday,cari_eslesme_var,sektor,firma\n"
        f"soz-dosya,org-1,tuzel,Sentetik Kalem Anonim Sirketi,{vkn},,,false,04,702\n"
        f"soz-kisi,org-1,gercek_kisi,Sentetik Kisi Adayi,,,{parca},false,04,702\n"
    )
    cagri = {"n": 0}

    def cozucu(blob: bytes) -> bytes:
        cagri["n"] += 1
        assert blob.startswith(b"MDORM-DPAPI-TAKLIT\n")
        return blob[len(b"MDORM-DPAPI-TAKLIT\n") :]

    dosya = _dpapi_yaz(tmp_path, "aday", csv_text, 2, sha_bozuk=True)
    with client.app.state.session_factory() as session:
        try:
            ice_dpapi_dosya(session, dosya, utcnow(), cozucu)
            session.commit()
            kod = ""
        except MdormError as exc:
            session.rollback()
            kod = exc.kod
    assert kod == "OZET" and cagri["n"] == 0 and _say(client, "SELECT count(*) FROM altin_aday") == 0
    _dpapi_yaz(tmp_path, "aday", csv_text, 9)
    with client.app.state.session_factory() as session:
        try:
            ice_dpapi_dosya(session, dosya, utcnow(), cozucu)
            session.commit()
            kod = ""
        except MdormError as exc:
            session.rollback()
            kod = exc.kod
    assert kod == "SATIR" and cagri["n"] == 1 and _say(client, "SELECT count(*) FROM altin_aday") == 0
    bozuk = csv_text + "soz-x,org-1,yanlis,Yok,,,,false,04,702\n"
    _dpapi_yaz(tmp_path, "aday", bozuk, 3)
    with client.app.state.session_factory() as session:
        try:
            ice_dpapi_dosya(session, dosya, utcnow(), cozucu)
            session.commit()
            kod = ""
        except MdormError as exc:
            session.rollback()
            kod = exc.kod
    assert kod == "BICIM" and _say(client, "SELECT count(*) FROM altin_aday") == 0
    _dpapi_yaz(tmp_path, "aday", csv_text, 2)
    with client.app.state.session_factory() as session:
        ozet = ice_dpapi_dosya(session, dosya, utcnow(), cozucu)
        session.commit()
    assert ozet["yeni"] == 2 and vkn not in json.dumps(ozet) and parca not in json.dumps(ozet)
    liste = client.get("/api/v1/taraf/altin-aday", headers=_baslik(client, pozisyon="POZ-KVKK-01", key="kvkk-liste"))
    assert liste.status_code == 200, liste.text
    assert parca not in liste.text and vkn not in liste.text
    eksik = [row for row in liste.json()["kayitlar"] if row["contract_id"] == "soz-kisi"][0]
    assert eksik["durum"] == "EKSIK_KIMLIK" and eksik["eksik_kimlik"] is True
    red = client.post(
        f"/api/v1/taraf/altin-aday/{eksik['aday_id']}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-KVKK-01", key="bes-oneri"),
    )
    assert red.status_code == 409 and red.json()["kod"] == "EKSIK_KIMLIK"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    done = subprocess.run(
        [sys.executable, "-m", "mdorm.cli", "altin-aday", "ice-aktar", "--stdin", "--dosya-ozet", ozet["ozet"], "--satir-sayisi", "2"],
        cwd=str(ROOT),
        env=env,
        input=csv_text,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert vkn not in done.stdout and parca not in done.stdout and vkn not in done.stderr
    betik = (ROOT / "deploy" / "windows" / "Ice-Aktar-AltinAday.ps1").read_text(encoding="utf-8-sig")
    assert betik.index("Şifreli dosya özeti uyuşmuyor") < betik.index("Unprotect") < betik.index("Satır sayısı uyuşmuyor")
    assert not re.search(r"(?i)users\\(?!public\b)", betik)
    _ad_ozet = {
        "aa9df41d0b95391ed59f979050638863cfc4ea595508191afc6a743fe776343f",
        "d6cf8e6ccc742e44d0f00c9f36db5f64c0a65f33dcc34a953ec27fb902864f1f",
        "94e0da2ff29a8bd9e8147b21f7774180710649ec561541f3c1979219db70eccf",
        "5084ce23f371143579e845002dfcfb0949051007f37f7edf9bd3d4ab61f26fa4",
        "fab7ab8b134e15882ff0720211504ba2dae06729a1b789f75f56fbccaa023bbc",
        "d031ae1c0060391968a99488555b98f0fc6777defc956a9b7fd8ccaa0a836440",
        "4d041cfea263eb620a6c2054a7de0e2e35bce5194d17e0ebb59b719e8f709b85",
    }
    for parca in re.findall(r"[A-Za-z0-9._-]{4,}", betik):
        assert hashlib.sha256(parca.casefold().encode()).hexdigest() not in _ad_ozet
    assert "OturumSahibi" in betik and "CurrentUser" in betik
    assert "Yönetici veya servis hesabı çözemez." in betik and "TextFieldParser" in betik and "TrimEnd" in betik
    assert "gelen" in betik and "Invoke-MdrmNative" in betik
    assert "LastWriteTime" not in betik and "$LASTEXITCODE" not in betik and "Out-File" not in betik and "Set-Content" not in betik
