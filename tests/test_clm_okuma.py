"""Sözleşmeler sekmesi BP-CLM'yi salt okunur okur (14.12.2026)."""
import sqlite3

from sqlalchemy import text

from mdorm import clm_okuma
from mdorm.security import Principal
from mdorm.validators import sentetik_vkn
from tests.test_sicil import _ortak

TUM = Principal("okur", "POZ-ANAVERI-02", "okur", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
DAR = Principal("dar", "POZ-ANAVERI-03", "dar", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("99", "999"),))


def _clm_db(path, mdorm_id):
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE contract_types (code TEXT PRIMARY KEY, name_tr TEXT NOT NULL);
        CREATE TABLE business_partners (bp_id TEXT PRIMARY KEY, legal_name TEXT);
        CREATE TABLE contracts (contract_id TEXT PRIMARY KEY, contract_number TEXT, title TEXT, contract_type TEXT,
          type_code TEXT, status TEXT, valid_from TEXT, valid_to TEXT, belirsiz_sureli INTEGER DEFAULT 0,
          annual_value REAL, currency TEXT);
        CREATE TABLE contract_parties (id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id TEXT, bp_id TEXT, party_role TEXT,
          mdorm_id TEXT, mdorm_party_code TEXT, taraf_tarafi TEXT, rol_teyit TEXT, provider_name TEXT);
        INSERT INTO contract_types VALUES ('CT-09', 'Hizmet sözleşmesi');
        INSERT INTO business_partners VALUES ('BP-1', 'DIŞ EĞİTİM LTD');
        INSERT INTO contracts VALUES ('CTR-1', 'NX-SZL-0000AAAA', 'Eğitim hizmeti', 'hizmet', 'CT-09', 'inceleme_bekliyor', '2026-01-01', NULL, 1, NULL, 'TRY');
        INSERT INTO contracts VALUES ('CTR-2', 'NX-SZL-0000BBBB', 'Bağsız sözleşme', 'hizmet', NULL, 'inceleme_bekliyor', NULL, '2026-12-31', 0, NULL, 'TRY');
        INSERT INTO contract_parties (contract_id, bp_id, party_role, mdorm_id, taraf_tarafi, rol_teyit) VALUES ('CTR-1', NULL, 'hizmet_alan', :m, 'biz', 'teyit_bekliyor');
        INSERT INTO contract_parties (contract_id, bp_id, party_role, taraf_tarafi) VALUES ('CTR-1', 'BP-1', 'hizmet_saglayici', 'karsi');
        INSERT INTO contract_parties (contract_id, bp_id, party_role) VALUES ('CTR-2', 'BP-1', 'alici');
        """.replace(":m", f"'{mdorm_id}'")
    )
    con.commit()
    con.close()


def test_liste_ve_kapsam(client, tmp_path):
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, sentetik_vkn())
        db = tmp_path / "bpclm.db"
        _clm_db(db, pid)
        con = clm_okuma.baglan(str(db))
        try:
            hepsi = clm_okuma.liste(con, session, TUM)
            assert hepsi["ozet"] == {"toplam": 2, "gorunen": 2, "bagli_sozlesme": 1, "rol_teyit_bekleyen": 1}
            s1 = hepsi["sozlesmeler"][0]
            assert s1["tur"] == "Hizmet sözleşmesi" and s1["bitis"] == "Belirsiz süreli"
            assert s1["taraflar"][0]["mdorm_id"] == pid and s1["taraflar"][0]["teyit_bekliyor"]
            assert s1["taraflar"][1]["ad"] == "DIŞ EĞİTİM LTD" and s1["taraflar"][1]["mdorm_id"] is None
            assert len(clm_okuma.liste(con, session, TUM, yalniz_bagli=True)["sozlesmeler"]) == 1
            assert [s["no"] for s in clm_okuma.liste(con, session, TUM, ara="bağsız")["sozlesmeler"]] == ["NX-SZL-0000BBBB"]
            assert clm_okuma.liste(con, session, DAR)["sozlesmeler"] == []
            # Salt okunur: yazma reddedilir.
            try:
                con.execute("DELETE FROM contracts")
                raise AssertionError("yazma geçti")
            except sqlite3.Error:
                pass
        finally:
            con.close()


def test_sekme_ekrani(client, tmp_path):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user

    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, sentetik_vkn())
    db = tmp_path / "bpclm.db"
    _clm_db(db, pid)
    _user(client, "clm.okur", "onaylayici", "tum", "tum")
    _login(client, "clm.okur", "parola-kapsam-1")
    eski = client.app.state.settings.clm_db_path
    try:
        client.app.state.settings.clm_db_path = None
        r = client.get("/sozlesmeler")
        assert r.status_code == 200 and "MDORM_CLM_DB_PATH" in r.text
        client.app.state.settings.clm_db_path = str(db)
        r = client.get("/sozlesmeler")
        assert r.status_code == 200, r.text
        assert "NX-SZL-0000AAAA" in r.text and "/#/sozlesme/CTR-1" in r.text and "rol teyit bekliyor" in r.text
        assert "BPCLM üzerine kurulmamıştır" not in r.text
        assert r.text.count("/#/sozlesme/CTR-1") >= 6 and "BP-CLM ekranını aç" in r.text
        r = client.get("/anaveri")
        assert r.status_code == 200, r.text
        assert "sözleşme BP-CLM&#39;den salt okunur" in r.text or "sözleşme BP-CLM'den salt okunur" in r.text
    finally:
        client.app.state.settings.clm_db_path = eski
