"""Unvan benzerliği: ön eleme veritabanında yapılır, doğru aday kalabalıkta kaybolmaz. Yalnız sentetik değer."""

from __future__ import annotations

from sqlalchemy import text

from mdorm.altin_aday import _UNVAN_ON_ELEME
from mdorm.validators import sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _gonder, _govde


def test_dogru_aday_kalabalikta_bulunur(client):
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, valid_to, recorded_at, requested_by, requested_by_position
                )
                SELECT 'kalabalik-' || n, 'BP-KLB-' || n, 'TUZEL', 'Sentetik ' || md5(n::text), upper(md5(n::text)), 'TR', NULL,
                       'not', 'AKTIF', 1, 'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI',
                       DATE '2026-01-01', NULL, CURRENT_TIMESTAMP, 'test', 'POZ'
                  FROM generate_series(1, :adet) AS n
                """
            ),
            {"adet": _UNVAN_ON_ELEME * 3},
        )
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, valid_to, recorded_at, requested_by, requested_by_position
                ) VALUES (
                  'zz-hedef', 'BP-HEDEF-1', 'TUZEL', 'Sentetik Deneme Kimya', 'SENTETİK DENEME KİMYA', 'TR', NULL,
                  'not', 'AKTIF', 1, 'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI',
                  DATE '2026-01-01', NULL, CURRENT_TIMESTAMP, 'test', 'POZ'
                )
                """
            )
        )
        session.commit()
    ilk = _gonder(client, _govde(sentetik_vkn(), "soz-kalabalik", unvan_aday="Sentetik Deneme Kimya Anonim Sirketi"))
    assert ilk.status_code == 202, ilk.text
    detay = client.get(
        f"/api/v1/taraf/altin-aday/{ilk.json()['aday_id']}",
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oku-kalabalik"),
    )
    assert detay.status_code == 200, detay.text
    skorlar = detay.json()["unvan_skor"]
    assert skorlar and skorlar[0]["mdorm_id"] == "zz-hedef", skorlar
    assert len(skorlar) <= 5
