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


def _rapor_klasoru(tmp_path, vkn, mersis="0784000481982944", ad="kyb-rapor"):
    """fraud.com /v1/sirket yanıtının gerçek yapısı (30.12.2026 iki canlı rapordan, kişisel veriler örnek):
    company{...} içinde künye ve adres; status, group, founding, management, shareholders, branches, risk_flags,
    data_date üst düzeyde. Sunucudaki dosyalar {istek_ucu, http_status, yanit} sargısıyla saklanır."""
    import json

    d = tmp_path / ad
    d.mkdir()
    ara = _sirket(vkn, bayrak=["iflas"], band="yuksek", mersis=mersis)
    sirket = {
        "company": {"mersis_no": mersis, "name": "ÖRNEK DOKUMA ANONİM ŞİRKETİ", "tax_id": vkn, "tax_id_source": "mersis_tuzel",
                    "trade_registry_no": "54692", "capital": 114000000, "capital_declared_date": "2022-03-01T00:00:00Z",
                    "sole_proprietorship": False,
                    "address": {"address": "ÖRNEK MAH. NO:5 OSMANGAZİ / BURSA", "city": "BURSA", "district": "OSMANGAZI",
                                "start_date": "2015-01-01T00:00:00Z", "companies_at_address": 9, "risky_companies_at_address": 5}},
        "status": {"status": "aktif", "date": None},
        "group": {"entity_no": "0" + vkn, "main_mersis_no": mersis, "record_count": 3, "ambiguous": False, "branch_count": 2},
        "branches": [{"name": "Ankara Şubesi", "mersis_no": mersis[:-1] + "5", "status": "kapanmis", "match_method": "mersis"},
                     {"name": "Doğubayazıt Şubesi", "mersis_no": mersis[:-1] + "7", "status": "aktif", "match_method": "mersis"}],
        "previous_records": [], "next_record": None,
        "shareholders": [{"name": "Ali Örnek", "type": "gercek", "share_amount": 8500000, "share_pct": 100,
                          "national_id": "498******66", "registered_date": "2026-06-25T00:00:00Z", "announcement_no": "36591"}],
        "ownership_warning": None,
        "management": [
            {"name": "ÖRNEK DENETİM LTD. ŞTİ.", "title": "Denetçi", "start_date": "2026-11-19T00:00:00Z", "announcement_no": "21453"},
            {"name": "Ali Örnek", "national_id": "498******66", "title": "Yönetim Kurulu Başkanı",
             "authority": "Müştereken Temsile Yetkilidir", "start_date": "2025-12-22T00:00:00Z", "announcement_no": "23161"},
        ],
        "beneficial_ownership": {"threshold_pct": 25, "chain": [], "beneficial_owners": [], "status": "undetermined", "unresolved_pct": 100},
        "risk_score": {"score": 42, "band": "yuksek", "indicator_count": 4, "unverified": False,
                       "components": [{"component": "iflas", "points": 12, "value": "1", "evidence": "talep", "date": "2021-05-26"}]},
        "risk_flags": [{"flag": "iflas", "active": True, "last_stage": "talep", "first_date": "2021-05-26T00:00:00Z",
                        "last_date": "2021-05-26T00:00:00Z", "event_count": 1, "evidence_announcement_no": "297652"},
                       {"flag": "haciz", "active": False}],
        "court_decisions": [], "review_signals": [],
        "changes": {"ownership": {"last_change_date": None, "changes_last_12_months": 0}},
        "founding": {"source": "founding_announcement", "founding_date": "1999-04-12T00:00:00Z", "legal_form": "ANONİM ŞİRKET",
                     "nace_code": "13.30.01", "nace_description": "Kumaş boyama", "tax_office": "ERTUĞRULGAZİ VERGİ DAİRESİ"},
        "data_date": "2026-12-28T00:00:00Z",
    }
    sar = lambda uc, g: {"istek_ucu": uc, "http_status": 200, "yanit": g}  # noqa: E731
    yaz = {"ara": sar("/v1/ara", {"total": 1, "companies": [ara]}), "sirket": sar("/v1/sirket", sirket),
           "ubo": sar("/v1/sirket/ubo", {"mersis_no": mersis, "threshold_pct": 25, "status": "undetermined", "unresolved_pct": 100,
                                         "beneficial_owners": [], "chain": [], "chain_warnings": []}),
           "ag": sar("/v1/sirket/ag", {"mersis_no": mersis, "connections": [{"mersis_no": "0274163097500001", "strength": "guclu"}] * 3,
                                       "summary": {"guclu": 3}, "total": 3})}
    for ad_, v in yaz.items():
        (d / f"{ad_}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    return d


def test_kyb_rapor_yukle(client, tmp_path):
    """0.1.184: sunucuda saklanan ücretli rapor dosyaları istek atmadan sicil kaydına yazılır."""
    from mdorm import kyb_rapor

    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        p = _ortak(session, tmp_path, vkn)
        d = _rapor_klasoru(tmp_path, vkn)
        kuru = kyb_rapor.yukle(session, KOMUT, NOW, party_id=p, klasor=d, kuru=True)
        assert kuru["durum"] == "KURU" and kuru["kisi"] == 2 and kuru["ortak"] == 1 and kuru["sube"] == 2 and kuru["ag_baglanti"] == 3
        assert kuru["adres"] == "ÖRNEK MAH. NO:5 OSMANGAZİ / BURSA"
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == 0
        s = kyb_rapor.yukle(session, KOMUT, NOW, party_id=p, klasor=d)
        r = session.execute(text(
            """SELECT kaynak, kart, sicil_no, il, ilce, durum, sube_sayisi, ham, adres, vergi_dairesi, isletme_turu, nace_ana,
                      nace_kodlari, faaliyet_konusu, kurulus_tescil::text AS kt, merkez_sube FROM party_sicil WHERE id = :i"""),
            {"i": s["sicil_id"]}).mappings().one()
        assert (r["adres"], r["vergi_dairesi"], r["isletme_turu"], r["nace_ana"], list(r["nace_kodlari"]), r["faaliyet_konusu"], r["kt"]) == (
            "ÖRNEK MAH. NO:5 OSMANGAZİ / BURSA", "ERTUĞRULGAZİ VERGİ DAİRESİ", "ANONİM ŞİRKET", "13.30.01", ["13.30.01"],
            "Kumaş boyama", "1999-04-12")
        assert (r["kaynak"], r["kart"], r["sicil_no"], r["il"], r["ilce"], r["durum"], r["sube_sayisi"], r["merkez_sube"]) == (
            "KYB_RADAR_ARAMA", "RAPOR", "54692", "BURSA", "OSMANGAZI", "AKTIF", 2, "MERKEZ")
        assert r["ham"]["sirket"]["risk_score"]["band"] == "yuksek" and r["ham"]["ubo"]["status"] == "undetermined"
        assert r["ham"]["data_date"].startswith("2026-12-28")
        serh = session.execute(text("SELECT tur, aciklama, karar_tarihi FROM party_sicil_serh WHERE sicil_id = :i"),
                               {"i": s["sicil_id"]}).all()
        assert len(serh) == 1 and serh[0][0] == "IFLAS" and serh[0][2] is None
        assert "talep" in serh[0][1] and "297652" in serh[0][1] and "2021-05-26" in serh[0][1]
        kisi = session.execute(text(
            """SELECT tur, gorev, musterek, yetki_baslangic::text, temsil_sekli, yetki_kapsami, pay_yuzde::text, pay_tutar::text, kisi_turu
               FROM party_sicil_kisi WHERE sicil_id = :i ORDER BY tur, sira"""), {"i": s["sicil_id"]}).all()
        assert [tuple(k) for k in kisi] == [
            ("DENETCI", "Denetçi", "", "2026-11-19", "", "TTSG ilan 21453", None, None, "TUZEL"),
            ("ORTAK", "Ortak", "", "2026-06-25", "", "TTSG ilan 36591", "100", "8500000", "GERCEK"),
            ("YETKILI", "Yönetim Kurulu Başkanı", "EVET", "2025-12-22", "Müştereken Temsile Yetkilidir", "TTSG ilan 23161", None, None, "GERCEK")]
        # Ekran ve iş ortağı kutusu son satırı okur: bant ve bayrak aynı kalır.
        kb = kyb.kart_bilgisi(session, p)
        assert kb["bant"] == "yuksek" and kb["bayraklar"] == ["iflas"]
        r3 = risk.hesapla(session, KOMUT, NOW, party_ids=[p])
        assert r3["bakilan"] == 1 and "R3_IFLAS_KONKORDATO" in {b["kod"] for b in risk.bulgular(session, p, NOW)}
    from tests.test_kapsam_054 import _login, _user

    _user(client, "kyb.rapor", "yazar", "tum", "tum")
    _login(client, "kyb.rapor")
    sayfa = client.get(f"/partiler/{p}")
    assert sayfa.status_code == 200
    for metin in ("ERTUĞRULGAZİ VERGİ DAİRESİ", "13.30.01", "ANONİM ŞİRKET", "12.04.1999", "Müştereken Temsile Yetkilidir"):
        assert metin in sayfa.text, metin


def test_kyb_rapor_founding_yok_subesiz(client, tmp_path):
    """Kuruluş ilanı olmayan rapor (founding null) ve şubesiz şirket: alanlar boş kalır, şube sayısı 0 yazılır."""
    import json

    from mdorm import kyb_rapor

    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        p = _ortak(session, tmp_path, vkn)
        d = _rapor_klasoru(tmp_path, vkn)
        g = json.loads((d / "sirket.json").read_text(encoding="utf-8"))
        g["yanit"].update(founding=None, branches=[], group={"branch_count": 0}, risk_flags=[], shareholders=[])
        for m in g["yanit"]["management"]:
            m.pop("authority", None)
            m.pop("national_id", None)
        (d / "sirket.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
        alan, _ = kyb_rapor.alan_uret(kyb_rapor.oku(d), vkn)
        assert alan["kurulus_tescil"] is None and alan["isletme_turu"] == "" and alan["nace_kodlari"] == []
        assert alan["vergi_dairesi"] == "" and alan["sube_sayisi"] == 0 and alan["adres"]
        assert [k["tur"] for k in alan["kisiler"]] == ["DENETCI", "YETKILI"] and alan["kisiler"][1]["temsil_sekli"] == ""
        # Rapor bayrak listesi boşsa arama sonucundaki süren bayrağa düşülür.
        assert [r["tur"] for r in alan["serhler"]] == ["IFLAS"]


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


def test_sirket_turu_unvandan():
    from mdorm.sicil_turet import sirket_turu

    assert sirket_turu("ZBAMM TEKNOLOJİ LİMİTED ŞİRKETİ") == "LİMİTED ŞİRKET"
    assert sirket_turu("ÖRNEK İNŞ. TİC. LTD. ŞTİ.") == "LİMİTED ŞİRKET"
    assert sirket_turu("Örnek Gıda Ltd.Şti") == "LİMİTED ŞİRKET"
    assert sirket_turu("ÖRNEK DOKUMA ANONİM ŞİRKETİ") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK PETROL A.Ş.") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK A.Ş. İSTANBUL ŞUBESİ") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK KÖYÜ TARIMSAL KALKINMA KOOPERATİFİ") == "KOOPERATİF"
    assert sirket_turu("ALİ VE VELİ KOLLEKTİF ŞİRKETİ") == "KOLLEKTİF ŞİRKET"
    assert sirket_turu("AS TEKSTİL") == "" and sirket_turu("ÖRNEK VAKFI") == "" and sirket_turu("") == ""
    assert sirket_turu("KAS MAKİNA") == "" and sirket_turu("ÖRNEK LTD ŞTİ") == "LİMİTED ŞİRKET"
    # Sunucudaki 86 tanınmayan unvandan çıkan desenler (30.12.2026)
    assert sirket_turu("ÖRNEK LİMİTED  ŞİRKETİ") == "LİMİTED ŞİRKET"
    assert sirket_turu("ÖRNEK ANONİM ŞTİ") == "ANONİM ŞİRKET" and sirket_turu("ÖRNEK ANONİM ŞİKETİ") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK BANKASI TÜRK ANONİM ORTAKLIĞI") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK ANONİM TÜRK SİGORTA ŞİRKETİ") == "ANONİM ŞİRKET"
    assert sirket_turu("ÖRNEK DERNEĞİ İKTİSADİ İŞLETMESİ") == "İKTİSADİ İŞLETME"
    assert sirket_turu("ÖRNEK BELEDİYESİ FEN İŞLERİ") == ""


def test_sicil_turet(client, tmp_path):
    """0.1.184: kontörsüz türetme yeni TURETIM satırı yazar; eski satır, şerh ve bant aynen kalır."""
    from mdorm import sicil_turet

    v1, v2, v3 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        p1 = _ortak(session, tmp_path, v1)
        p2 = _ortak(session, tmp_path, v2)
        p3 = _ortak(session, tmp_path, v3)
        s1 = dict(_sirket(v1, bayrak=["iflas"], band="yuksek"), name="ÖRNEK GIDA LTD. ŞTİ.")
        s2 = dict(_sirket(v2, durum="kapanmis", mersis="0222222222200002"), name="ÖRNEK VAKFI")
        t = Sahte({v1: [s1], v2: [s2]})
        kyb.tara(session, KOMUT, NOW, azami=10, ayar=_ayar(), tasima=t, uyu=lambda s: None)
        kuru = sicil_turet.calistir(session, KOMUT, NOW, kuru=True)
        assert (kuru["kart"], kuru["isletme_turu"], kuru["terkin_tescil"]) == (2, 1, 1)
        assert kuru["tur_dagilimi"] == {"LİMİTED ŞİRKET": 1}
        once = session.execute(text("SELECT count(*) FROM party_sicil")).scalar()
        sonuc = sicil_turet.calistir(session, KOMUT, NOW)
        assert sonuc["yazilan"] == 2
        assert session.execute(text("SELECT count(*) FROM party_sicil")).scalar() == once + 2
        r1 = session.execute(text("SELECT id, kart, isletme_turu, unvan, ham FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1"),
                             {"p": p1}).mappings().one()
        assert (r1["kart"], r1["isletme_turu"]) == ("TURETIM", "LİMİTED ŞİRKET") and r1["ham"]["turetim"]["kural"]
        assert session.execute(text("SELECT tur FROM party_sicil_serh WHERE sicil_id = :i"), {"i": r1["id"]}).scalars().all() == ["IFLAS"]
        r2 = session.execute(text("SELECT isletme_turu, terkin_tescil::text FROM party_sicil WHERE party_id = :p AND kart = 'TURETIM'"),
                             {"p": p2}).one()
        assert tuple(r2) == ("", "2026-02-09")
        kb = kyb.kart_bilgisi(session, p1)
        assert kb["bant"] == "yuksek" and kb["bayraklar"] == ["iflas"]
        # İkinci çalıştırma yeni satır yazmaz; bulunamayan kart (p3) hiç aday olmaz.
        assert sicil_turet.calistir(session, KOMUT, NOW, kuru=True)["kart"] == 0
        assert session.execute(text("SELECT count(*) FROM party_sicil WHERE party_id = :p AND kart = 'TURETIM'"), {"p": p3}).scalar() == 0


def test_kyb_aday_yukle_ve_onay(client, tmp_path):
    """0.1.185: bulunamayan karta unvan adayı ADAY yazılır; onaya kadar sicil ve bant değişmez; onayda KYB satırı yazılır."""
    import json

    from mdorm import kyb_aday
    from mdorm.errors import MdormError
    from tests.test_kapsam_054 import _login, _user

    v1, v2 = sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        p1 = _ortak(session, tmp_path, v1)
        p2 = _ortak(session, tmp_path, v2)
        kyb.tara(session, KOMUT, NOW, azami=10, ayar=_ayar(), tasima=Sahte({v2: [_sirket(v2)]}), uyu=lambda s: None)
        assert kyb.kart_bilgisi(session, p1)["bulunamadi"] is True
        aday = dict(_sirket("213******42", bayrak=["iflas"], band="yuksek", mersis="0333333333300001"), name="ALİ ÖRNEK GIDA")
        dosya = tmp_path / "dogrulama.jsonl"
        dosya.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in [
            {"party_id": p1, "benzerlik": 0.97, "isaretler": {"sahis_isletmesi": True}, "sirket": aday},
            {"party_id": p2, "benzerlik": 0.99, "isaretler": {}, "sirket": aday},  # p2 zaten eşleşmiş: atlanır
        ]), encoding="utf-8")
        kuru = kyb_aday.yukle(session, KOMUT, NOW, dosya=dosya, kuru=True)
        assert (kuru["yazilan"], kuru["bulunamadi_degil"]) == (1, 1)
        assert session.execute(text("SELECT count(*) FROM party_kyb_aday")).scalar() == 0
        kyb_aday.yukle(session, KOMUT, NOW, dosya=dosya)
        assert kyb_aday.yukle(session, KOMUT, NOW, dosya=dosya)["zaten_var"] == 1
        # Onaya kadar kartın sicili ve bandı değişmez
        assert kyb.kart_bilgisi(session, p1)["bulunamadi"] is True
        try:
            kyb_aday.karar(session, KOMUT, NOW, [p1], onay=True, neden="deneme")
            raise AssertionError("yetki hatası bekleniyordu")
        except MdormError as exc:
            assert exc.kod == "YETKI"
    _user(client, "kyb.aday", "onaylayici", "tum", "tum")
    oturum = _login(client, "kyb.aday")
    sayfa = client.get("/kyb-aday")
    assert sayfa.status_code == 200 and "ALİ ÖRNEK GIDA" in sayfa.text and "şahıs işletmesi" in sayfa.text
    kart = client.get(f"/partiler/{p1}")
    assert kart.status_code == 200 and "KYB unvan adayı" in kart.text
    r = client.post("/kyb-aday/karar", data={"csrf": oturum["csrf"], "party_id": p1, "islem": "onayla",
                                             "neden": "Unvan ve sahibi aynı"}, follow_redirects=False)
    assert r.status_code == 303 and "onaylanan+1" in r.headers["location"], r.headers["location"]
    with client.app.state.session_factory() as session:
        kb = kyb.kart_bilgisi(session, p1)
        assert kb["bulunamadi"] is False and kb["bant"] == "yuksek" and kb["bayraklar"] == ["iflas"]
        assert kyb_aday.kart_durumu(session, p1)["durum"] == "ONAYLANDI"
        ham = session.execute(text("SELECT ham FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1"),
                              {"p": p1}).scalar()
        assert ham["eslesme"]["neden"] == "Unvan ve sahibi aynı"
