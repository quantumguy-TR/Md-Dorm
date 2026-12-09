"""On üç alan. Sentetik yük, rol, maske, dört göz, kutu ve temizlik."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import text

from mdorm.sentetik_yukle import planla
from mdorm.validators import sentetik_kimlik
from tests.e2e.kurulum import komut, kurulum_koku
from tests.test_e2e import bearer, party_body, write

_API = {
    1: "/v1/anaveri/bankalar",
    2: "/v1/anaveri/canli-maliyet",
    3: "/v1/anaveri/kalite-standartlari",
    4: "/v1/anaveri/markalar",
    5: "/v1/anaveri/lokasyonlar",
    6: "/v1/parties",
    7: "/v1/anaveri/lojistik",
    8: "/v1/anaveri/gumruk",
    9: "/v1/anaveri/ortak-hizmetler",
    10: "/v1/anaveri/ik-pozisyon",
    11: "/v1/anaveri/raporlama-hiyerarsi",
    12: "/v1/anaveri/urun-agaci",
    13: "/v1/anaveri/sablonlar",
}


def _giris(client, pozisyon: str) -> None:
    yanit = client.post("/giris", data={"position_code": pozisyon})
    assert yanit.status_code in {200, 303}, yanit.text


def test_on_uc_alan_uctan_uca(client, tmp_path):
    govde = party_body(sentetik_kimlik("VKN", 92001))
    govde["payload"]["title_raw"] = "Gercek Kalici Sirket"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "gercek kayit kalir"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text

    kok = kurulum_koku(tmp_path)
    kuru = komut(kok, "yukle", "--kuru")
    assert kuru.returncode == 0, kuru.stderr[-400:]
    plan = planla()
    assert len({satir["sira"] for satir in plan}) == 13
    assert len(plan) == 63
    kuru_satir = [satir.split("\t") for satir in kuru.stdout.splitlines() if satir.count("\t") == 2]
    assert len(kuru_satir) == 63
    assert all(parca[2] == "5" for parca in kuru_satir)
    yukle = komut(kok, "yukle")
    assert yukle.returncode == 0, yukle.stderr[-500:]
    ikinci = komut(kok, "yukle")
    assert ikinci.returncode == 0 and "yazilan\t0" in ikinci.stdout, ikinci.stdout[-200:]

    roller = {
        "uzman": "POZ-MDM-UZMAN-01",
        "kontrol": "POZ-MDM-KONTROL-01",
        "yonetici": "POZ-VERI-YON-01",
    }
    tablo = []
    with client.app.state.session_factory() as session:
        kisi = session.execute(text("SELECT id FROM party WHERE title_raw = 'SENTETİK Kişi 01'")).scalar()
        dort = session.execute(
            text("SELECT requested_by, approved_by FROM party WHERE title_raw = 'SENTETİK Kişi 01'")
        ).one()
        surum = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'party' AND entity_id = :id"),
            {"id": kisi},
        ).scalar()
        yayin = session.execute(text("SELECT count(*) FROM outbox_event WHERE published_at IS NOT NULL")).scalar()
    assert dort.requested_by != dort.approved_by
    assert surum >= 1
    assert yayin == 0

    api = client.get(f"/v1/parties/{kisi}", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert api.status_code == 200, api.text
    assert "SENTETIK-TCKN-" not in api.text
    assert api.json()["maskelendi"] is True
    gecmis = client.get(f"/v1/parties/{kisi}", headers=bearer(client, "POZ-MDM-KONTROL-01"), params={"as_of": "2026-12-31T00:00:00+00:00"})
    assert gecmis.status_code == 200, gecmis.text
    kural = client.get("/v1/rulesets/current", headers=bearer(client, "POZ-KURAL-YAZAR-01"))
    assert kural.status_code != 500, kural.text

    for sira in range(1, 14):
        alan = next(satir["alan"] for satir in plan if satir["sira"] == sira)
        yuk = 0
        for rol, poz in roller.items():
            _giris(client, poz)
            sayfa = client.get(f"/anaveri/{sira}")
            assert sayfa.status_code == 200, sayfa.text
            if rol == "yonetici":
                assert "görmez" in sayfa.text
            else:
                assert "SENTETIK-TCKN-" not in sayfa.text
                assert "SENTETIK-VKN-" not in sayfa.text
                assert "SENTETIK-MERSIS-" not in sayfa.text
        baslik = bearer(client, "POZ-MDM-UZMAN-01")
        liste = client.get(_API[sira], headers=baslik)
        assert liste.status_code == 200, liste.text
        govde = liste.json()
        kayit = govde.get("kayitlar") or govde.get("items") or []
        yuk = len(kayit)
        assert yuk >= 1, alan
        if sira == 6:
            _giris(client, "POZ-MDM-UZMAN-01")
            detay = client.get(f"/anaveri/6/0/{kisi}")
            assert detay.status_code == 200
            assert "SENTETIK-TCKN-" not in detay.text
            assert "SENTETİK Kişi 01" not in detay.text
            with client.app.state.session_factory() as session:
                iz = session.execute(
                    text("SELECT count(*) FROM access_audit WHERE object_ref = :r AND actor = 'u-dev-sorumlu'"),
                    {"r": f"party:{kisi}"},
                ).scalar()
            assert iz >= 1
        tablo.append({"alan": alan, "yuklenen": yuk, "roller": list(roller), "maske": True, "temizlik": False})

    temiz = komut(kok, "temizle")
    assert temiz.returncode == 0, temiz.stderr[-300:]
    onay = komut(kok, "temizle", "--onayla")
    assert onay.returncode == 0, onay.stderr[-400:]
    with client.app.state.session_factory() as session:
        kalan_bayrak = session.execute(text("SELECT count(*) FROM sentetik_kayit")).scalar()
        kalan_sentetik = session.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
        gercek = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'Gercek Kalici Sirket'")).scalar()
    assert kalan_bayrak == 0
    assert kalan_sentetik == 0
    assert gercek == 1
    for satir in tablo:
        satir["temizlik"] = True
    (tmp_path / "e2e-alanlar.json").write_text(json.dumps(tablo, ensure_ascii=False), encoding="utf-8")
