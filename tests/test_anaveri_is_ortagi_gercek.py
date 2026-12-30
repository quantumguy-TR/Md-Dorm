"""0.1.183: Ana veri ekranları gerçek kayıtları sayar ve listeler; deneme (SENTETİK) kayıtları gösterilmez."""

import re

from sqlalchemy import text

from mdorm.sentetik_yukle import yukle, yukleyici_oturum
from mdorm.validators import sentetik_vkn
from tests.test_e2e import party_body, write


def _gercek_tuzel(client, unvan: str) -> None:
    govde = party_body(sentetik_vkn())
    govde["payload"]["title_raw"] = unvan
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert gonder.status_code == 200, gonder.text
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "gercek kayit"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text


def _satir_sayisi(html: str, oge: str) -> int:
    eslesme = re.search(re.escape(oge) + r"</a></td>\s*<td>(\d+)", html)
    assert eslesme, html
    return int(eslesme.group(1))


def test_is_ortagi_gercek_kayitlari_sayar_deneme_gostermez(client):
    session = yukleyici_oturum()
    try:
        yukle(session)
        session.commit()
    finally:
        session.close()
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    once = client.get("/anaveri/6").text
    _gercek_tuzel(client, "Gercek Ornek Ticaret")
    sayfa = client.get("/anaveri/6")
    assert sayfa.status_code == 200
    assert "Sentetik kayıt" not in sayfa.text
    assert "sentetik DEV" not in sayfa.text
    assert _satir_sayisi(sayfa.text, "Tüzel Kişi (MERSIS)") == _satir_sayisi(once, "Tüzel Kişi (MERSIS)") + 1
    with client.app.state.session_factory() as s:
        gercek = s.execute(
            text("SELECT count(*) FROM party WHERE party_type = 'TUZEL' AND title_raw NOT LIKE 'SENTET%'")
        ).scalar()
        deneme = s.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
    assert deneme > 0
    assert _satir_sayisi(sayfa.text, "Tüzel Kişi (MERSIS)") <= gercek
    liste = client.get("/anaveri/6/1?q=Gercek Ornek")
    assert "Gercek Ornek Ticaret" in liste.text
    for indeks in (0, 1):
        assert "SENTETİK" not in client.get(f"/anaveri/6/{indeks}").text
    with client.app.state.session_factory() as s:
        kisi = s.execute(text("SELECT id FROM party WHERE title_raw = 'SENTETİK Kişi 01'")).scalar()
    detay = client.get(f"/anaveri/6/0/{kisi}", follow_redirects=False)
    assert detay.status_code == 303
    alanlar = client.get("/anaveri/5")
    assert alanlar.status_code == 200 and "SENTETİK" not in client.get("/anaveri/5/0").text
