"""fraud.com KYB Radar ücretsiz arama ile sicil önerisi (0.1.176, 30.12.2026)."""
from datetime import datetime, timezone

from sqlalchemy import text

from mdorm import kyb, risk
from mdorm.validators import sentetik_vkn
from tests.test_sicil import KOMUT, _ortak

NOW = datetime(2026, 12, 30, 7, 0, tzinfo=timezone.utc)


def _sirket(vkn, durum="aktif", bayrak=(), mersis="0839126715000001", band="dusuk"):
    return {"mersis_no": mersis, "name": "ÖRNEK SİBER GÜVENLİK ANONİM ŞİRKETİ", "tax_id": vkn, "tax_id_source": "gt_tuzel",
            "capital": 250000, "status": {"status": durum, "date": "2026-02-09T00:00:00Z"},
            "active_risk_flags": list(bayrak), "risk_score": {"score": 3, "band": band}, "city": "KONYA"}


class Sahte:
    def __init__(self, yanit, status=None):
        self.yanit, self.status, self.cagri = yanit, status or {}, []

    def get(self, url, params, headers, timeout):
        self.cagri.append((url, dict(params), headers.get("Authorization")))
        q = params["q"]
        st = self.status.get(q, 200)
        if isinstance(st, list):
            st = st.pop(0) if st else 200
        if st != 200:
            return {"status": st, "body": {"error": "x"}, "retry_after": "1"}
        sirketler = self.yanit.get(q, [])
        return {"status": 200, "body": {"query": q, "page": 1, "total": len(sirketler), "companies": sirketler},
                "retry_after": None}


def _ayar():
    return kyb.KybAyar(etkin=True, anahtar="test-kyb-anahtari", aralik_sn=0)


def test_esles_ve_alan():
    vkn = sentetik_vkn()
    baska = _sirket("1111111111", mersis="0111111111100001")
    kapali = _sirket(vkn, durum="kapanmis", mersis="0999")
    aktif = _sirket(vkn, bayrak=["haciz", "konkordato"])
    s, adet = kyb.esles({"companies": [baska, kapali, aktif]}, vkn)
    assert adet == 2 and s is aktif
    alan = kyb.alan_uret(s)
    assert alan["durum"] == "AKTIF" and alan["mersis_no"] == "0839126715000001" and alan["il"] == "KONYA"
    assert [r["tur"] for r in alan["serhler"]] == ["HACIZ", "KONKORDATO"]
    assert alan["iflas_konkordato"] == "KONKORDATO" and str(alan["sermaye_tutar"]) == "250000"
    assert kyb.esles({"companies": [baska]}, vkn) == (None, 0)
    t = kyb.alan_uret(_sirket(vkn, bayrak=["terkin", "mahkeme"]))
    assert [r["tur"] for r in t["serhler"]] == ["DIGER", "DIGER"] and "TERKIN" in t["serhler"][0]["aciklama"]
    assert "TERK" in t["durum"]
    assert kyb.alan_uret(None) == {"bulunamadi": True}


def test_ara_yeniden_dener_ve_anahtar_hatasi():
    uyku = []
    t = Sahte({"123": []}, status={"123": [429, 503, 200]})
    y = kyb.ara(_ayar(), "123", t, uyu=uyku.append)
    assert y["durum"] == "TAMAM" and len(t.cagri) == 3 and len(uyku) == 2
    assert t.cagri[0][2] == "Bearer test-kyb-anahtari"
    assert kyb.ara(_ayar(), "9", Sahte({}, status={"9": 401}), uyu=uyku.append)["durum"] == "ANAHTAR"
    assert kyb.ara(_ayar(), "9", Sahte({}, status={"9": 403}), uyu=uyku.append)["durum"] == "YETKI"


def test_anahtar_dosyasi(tmp_path):
    d = tmp_path / "kyb.key"
    d.write_text("Bearer abc123\n", encoding="utf-8")
    d.chmod(0o600)
    a = kyb.ayar_oku({"MDORM_KYB_ENABLED": "1", "MDORM_KYB_ANAHTAR_DOSYASI": str(d)})
    assert a.etkin and a.anahtar == "abc123" and "abc123" not in repr(a) and "abc123" not in str(a.acik())
    assert kyb.ayar_oku({}).hazir() is False


def test_tara_yazar_ve_risk_onerisi(client, tmp_path):
    v1, v2, v3 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        p1 = _ortak(session, tmp_path, v1)
        p2 = _ortak(session, tmp_path, v2)
        p3 = _ortak(session, tmp_path, v3)
        t = Sahte({v1: [_sirket(v1)], v2: [_sirket(v2, bayrak=["iflas", "terkin", "mahkeme"], band="kritik")]})
        assert kyb.tara(session, KOMUT, NOW, kuru=True, ayar=_ayar(), tasima=t)["aday"] == 3 and not t.cagri
        sonuc = kyb.tara(session, KOMUT, NOW, azami=10, ayar=_ayar(), tasima=t, uyu=lambda s: None)
        assert sonuc["durum"] == "TAMAM" and sonuc["kaydedilen"] == 3
        assert sonuc["eslesen"] == 2 and sonuc["bulunamadi"] == 1 and sonuc["bayrakli"] == 1
        assert sonuc["risk_bandi"] == {"dusuk": 1, "kritik": 1}
        s = session.execute(text("SELECT kaynak, kart, mersis_no, durum, bulunamadi FROM party_sicil WHERE party_id = :p"),
                            {"p": p1}).one()
        assert tuple(s) == ("KYB_RADAR_ARAMA", "ARAMA", "0839126715000001", "AKTIF", False)
        # Altın kayıt değişmez: iş ortağı unvanı aynı kalır.
        assert session.execute(text("SELECT count(*) FROM party_sicil_serh")).scalar() == 3
        # Kesilip yeniden başlarsa aynı kartlar yeniden aranmaz.
        assert kyb.tara(session, KOMUT, NOW, ayar=_ayar(), tasima=t)["aday"] == 0
        r = risk.hesapla(session, KOMUT, NOW, party_ids=[p1, p2, p3])
        assert r["bakilan"] == 3
        bulgu2 = {b["kod"] for b in risk.bulgular(session, p2, NOW)}
        bulgu3 = {b["kod"] for b in risk.bulgular(session, p3, NOW)}
        assert {"R3_IFLAS_KONKORDATO", "R2_SICIL_KAPALI"} <= bulgu2 and "R4_SICIL_BULUNAMADI" in bulgu3
        # Kural yalnız öneri üretir: seviye birim kararı olmadan Değerlendirilmedi kalır.
        assert risk.guncel(session, p2, NOW)["seviye"] == "DEGERLENDIRILMEDI"


def test_tara_kapali_ve_anahtar_yok(client, tmp_path):
    with client.app.state.session_factory() as session:
        _ortak(session, tmp_path, sentetik_vkn())
        assert kyb.tara(session, KOMUT, NOW, ayar=kyb.KybAyar(etkin=False), tasima=Sahte({}))["durum"] == "KAPALI"
        assert kyb.tara(session, KOMUT, NOW, ayar=kyb.KybAyar(etkin=True), tasima=Sahte({}))["durum"] == "ANAHTAR_YOK"
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == 0


def test_kyb_ekrani_ve_kart(client, tmp_path):
    """0.1.178: /risk/kyb özet + süzgeç, iş ortağı sayfasında KYB bandı."""
    from tests.test_kapsam_054 import _login, _user

    v1, v2, v3 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        p1 = _ortak(session, tmp_path, v1)
        p2 = _ortak(session, tmp_path, v2)
        p3 = _ortak(session, tmp_path, v3)
        t = Sahte({v1: [_sirket(v1)], v2: [_sirket(v2, bayrak=["iflas"], band="kritik", mersis="0222222222200002")]})
        kyb.tara(session, KOMUT, NOW, azami=10, ayar=_ayar(), tasima=t, uyu=lambda s: None)
        risk.hesapla(session, KOMUT, NOW, party_ids=[p1, p2, p3])
    _user(client, "kyb.satinalma", "risk_satinalma", "tum", "tum")
    _login(client, "kyb.satinalma")
    r = client.get("/risk/kyb")
    assert r.status_code == 200
    assert f"/partiler/{p1}" in r.text and f"/partiler/{p2}" in r.text and f"/partiler/{p3}" in r.text
    assert "Kritik (60+): 1" in r.text and "İflas: 1" in r.text
    kritik = client.get("/risk/kyb?bant=kritik").text
    assert f"/partiler/{p2}" in kritik and f"/partiler/{p1}" not in kritik
    yok = client.get("/risk/kyb?durum=bulunamadi").text
    assert f"/partiler/{p3}" in yok and f"/partiler/{p2}" not in yok
    ara = client.get("/risk/kyb?q=0222222222200002").text
    assert f"/partiler/{p2}" in ara and f"/partiler/{p1}" not in ara
    assert client.get("/risk/kyb?bant=<x>&sayfa=1").status_code == 200
    assert "/risk/kyb" in client.get("/risk").text
    with client.app.state.session_factory() as session:
        assert kyb.kart_bilgisi(session, p3)["bulunamadi"] is True
    _user(client, "kyb.okur", "yazar", "tum", "tum")
    _login(client, "kyb.okur")
    kart = client.get(f"/partiler/{p2}")
    assert kart.status_code == 200
    assert "KYB Radar (fraud.com)" in kart.text and "Kritik (60+) (3)" in kart.text and "iflas" in kart.text


def _rapor_klasoru(tmp_path, vkn, mersis="0784000481982944"):
    import json

    d = tmp_path / "kyb-rapor"
    d.mkdir()
    ara = _sirket(vkn, bayrak=["iflas"], band="yuksek", mersis=mersis)
    sirket = {
        "company": {"mersis_no": mersis, "name": "ÖRNEK DOKUMA ANONİM ŞİRKETİ", "tax_id": vkn, "trade_registry_no": "54692",
                    "status": {"status": "aktif", "date": None}, "capital": 114000000, "tax_office": "ERTUĞRULGAZİ",
                    "address": {"address": "ÖRNEK MAH. NO:5 OSMANGAZİ/BURSA", "city": "BURSA", "district": "OSMANGAZİ",
                                "companies_at_address": 9, "risky_companies_at_address": 5}},
        "founding": {"date": "1999-04-12", "legal_form": "Anonim Şirket", "nace_code": "13.30.01"},
        "branches": [{"name": "Ankara Şubesi", "mersis_no": mersis[:-1] + "5", "status": "kapanmis"},
                     {"name": "Doğubayazıt Şubesi", "mersis_no": mersis[:-1] + "7", "status": "aktif"}],
        "shareholders": [],
        "management": [
            {"name": "ÖRNEK DENETİM LTD. ŞTİ.", "role": "Denetçi", "start_date": "2026-11-19", "announcement_no": "21453"},
            {"name": "Ali Örnek", "id_masked": "498******66", "role": "YK Başkanı", "start_date": "2025-12-22",
             "representation": "müşterek", "announcement_no": "23161"},
        ],
        "risk_flags": [{"flag": "iflas", "active": True, "last_stage": "talep", "first_date": "2021-05-26",
                        "last_date": "2021-05-26", "event_count": 1, "evidence_announcement_no": 297652},
                       {"flag": "haciz", "active": False}],
        "data_date": "2026-12-28",
    }
    yaz = {"ara": {"status": 200, "body": {"total": 1, "companies": [ara]}}, "sirket": {"status": 200, "body": sirket},
           "ubo": {"status": "undetermined", "unresolved_pct": 100, "beneficial_owners": [], "chain": []},
           "ag": {"links": [{"mersis_no": "0274163097500001"}] * 3}}
    for ad, v in yaz.items():
        (d / f"{ad}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    return d


def test_kyb_rapor_yukle(client, tmp_path):
    """0.1.184: sunucuda saklanan ücretli rapor dosyaları istek atmadan sicil kaydına yazılır."""
    from mdorm import kyb_rapor

    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        p = _ortak(session, tmp_path, vkn)
        d = _rapor_klasoru(tmp_path, vkn)
        kuru = kyb_rapor.yukle(session, KOMUT, NOW, party_id=p, klasor=d, kuru=True)
        assert kuru["durum"] == "KURU" and kuru["kisi"] == 2 and kuru["sube"] == 2 and kuru["ag_baglanti"] == 3
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == 0
        s = kyb_rapor.yukle(session, KOMUT, NOW, party_id=p, klasor=d)
        r = session.execute(text("SELECT kaynak, kart, sicil_no, ilce, durum, sube_sayisi, ham, adres, vergi_dairesi, isletme_turu, nace_ana, kurulus_tescil::text AS kt FROM party_sicil WHERE id = :i"),
                            {"i": s["sicil_id"]}).mappings().one()
        assert (r["adres"], r["vergi_dairesi"], r["isletme_turu"], r["nace_ana"], r["kt"]) == (
            "ÖRNEK MAH. NO:5 OSMANGAZİ/BURSA", "ERTUĞRULGAZİ", "Anonim Şirket", "13.30.01", "1999-04-12")
        assert (r["kaynak"], r["kart"], r["sicil_no"], r["ilce"], r["durum"], r["sube_sayisi"]) == (
            "KYB_RADAR_ARAMA", "RAPOR", "54692", "OSMANGAZİ", "AKTIF", 2)
        assert r["ham"]["sirket"]["risk_score"]["band"] == "yuksek" and r["ham"]["ubo"]["status"] == "undetermined"
        serh = session.execute(text("SELECT tur, aciklama, karar_tarihi FROM party_sicil_serh WHERE sicil_id = :i"),
                               {"i": s["sicil_id"]}).all()
        assert len(serh) == 1 and serh[0][0] == "IFLAS" and serh[0][2] is None
        assert "talep" in serh[0][1] and "297652" in serh[0][1] and "2021-05-26" in serh[0][1]
        kisi = session.execute(text("SELECT tur, gorev, musterek, yetki_baslangic::text FROM party_sicil_kisi WHERE sicil_id = :i ORDER BY tur, sira"),
                               {"i": s["sicil_id"]}).all()
        assert [tuple(k) for k in kisi] == [("DENETCI", "Denetçi", "", "2026-11-19"), ("YETKILI", "YK Başkanı", "EVET", "2025-12-22")]
        # Ekran ve iş ortağı kutusu son satırı okur: bant ve bayrak aynı kalır.
        kb = kyb.kart_bilgisi(session, p)
        assert kb["bant"] == "yuksek" and kb["bayraklar"] == ["iflas"]
        r3 = risk.hesapla(session, KOMUT, NOW, party_ids=[p])
        assert r3["bakilan"] == 1 and "R3_IFLAS_KONKORDATO" in {b["kod"] for b in risk.bulgular(session, p, NOW)}


def test_kyb_rapor_vkn_uyusmazsa_yazmaz(client, tmp_path):
    from mdorm import kyb_rapor

    with client.app.state.session_factory() as session:
        p = _ortak(session, tmp_path, sentetik_vkn())
        d = _rapor_klasoru(tmp_path, sentetik_vkn())
        try:
            kyb_rapor.yukle(session, KOMUT, NOW, party_id=p, klasor=d)
            raise AssertionError("hata bekleniyordu")
        except kyb_rapor.RaporHatasi:
            pass
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == 0
