"""Ana veri kalite özeti: Nexus'un okuduğu tek uç. Yalnız sayı döner, yalnız okur."""
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import kalite_ozeti
from mdorm.config import get_settings
from mdorm.errors import ConfigError
from mdorm.main import create_app
from mdorm.security import Principal
from mdorm.validators import sentetik_vkn

from tests.test_clm_taraf import _apply_secret_acl

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
YUKLEYEN = Principal("yukleyen", "POZ-ANAVERI-01", "yukleyen", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
GIZLI_UNVAN = "KALİTE ÖZETİ GİZLİ UNVAN A.Ş."


def _yukle(session, tmp_path):
    from mdorm import aktarim

    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
    sektor = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    v1, v2, v3 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    bozuk = v3[:-1] + str((int(v3[-1]) + 1) % 10)
    ortak = tmp_path / "ortak.csv"
    ortak.write_text(
        "kart_kodu;firma_no;sektor;unvan;vergi_no\n"
        f"C1;{firma};{sektor};{GIZLI_UNVAN};{v1}\n"
        f"C2;{firma};{sektor};BETA LTD;{v2}\n"
        f"C3;{firma};{sektor};BETA BAŞKA UNVAN LTD;{v2}\n"   # aynı numara farklı unvan: tutarlılık
        f"C4;{firma};{sektor};GAMA A.Ş.;{bozuk}\n"           # geçersiz numara: geçerlilik
        f"C5;{firma};{sektor};;{sentetik_vkn()}\n",          # unvan boş: tamlık
        encoding="utf-8",
    )
    aktarim.yukle(session, YUKLEYEN, ortak, "logo", NOW)
    kod = tmp_path / "masraf.csv"
    kod.write_text("code;definition_;firma_no\nM1;Merkez;%s\nM1;Merkez tekrar;%s\nM2;;%s\nM3;Depo;%s\n" % (firma, firma, firma, firma), encoding="utf-8")
    aktarim.yukle_kod(session, YUKLEYEN, kod, "masraf_merkezi", "logo", NOW)
    session.commit()
    return firma


def test_hesap_boyut_ve_bant(client, tmp_path):
    with client.app.state.session_factory() as session:
        firma = _yukle(session, tmp_path)
        once = session.execute(text("SELECT count(*) FROM audit_log")).scalar()
        ozet = kalite_ozeti.hesapla(session, NOW)
        assert session.execute(text("SELECT count(*) FROM audit_log")).scalar() == once
    assert ozet["surum"] == 1 and ozet["olcum_zamani"] == "2026-12-14T12:00:00Z"
    assert ozet["agirliklar"]["tamlik"] == 25.0 and ozet["esikler"] == {"yesil": 90.0, "sari": 75.0}
    setler = {s["veri_seti"]: s for s in ozet["veri_setleri"]}
    ortak = setler["is_ortagi"]
    assert (ortak["satir"], ortak["temiz"], ortak["sorunlu"], ortak["terfi"]) == (5, 1, 4, 0)
    assert ortak["boyutlar"] == {"tamlik": 80.0, "teklik": 100.0, "dogruluk": None, "tutarlilik": 60.0, "guncellik": None, "gecerlilik": 80.0}
    assert ortak["olculmeyen"] == ["dogruluk", "guncellik"]
    # (80*25 + 100*25 + 60*12,5 + 80*12,5) / 75
    assert ortak["skor"] == 83.33 and ortak["bant"] == "SARI"
    assert {s["kod"]: (s["boyut"], s["satir"]) for s in ortak["sorunlar"]} == {
        "KIMLIK_COK_UNVAN": ("tutarlilik", 2), "VKN_GECERSIZ": ("gecerlilik", 1), "UNVAN_BOS": ("tamlik", 1)}
    assert ortak["firmalar"] == [{"firma_no": firma, "satir": 5, "temiz": 1, "sorunlu": 4, "terfi": 0, "atlandi": 0, "skor": 83.33, "bant": "SARI"}]
    masraf = setler["masraf_merkezi"]
    assert masraf["alan"] == "Yönetim" and masraf["satir"] == 4
    assert masraf["boyutlar"]["tamlik"] == 75.0 and masraf["boyutlar"]["teklik"] == 50.0
    assert masraf["boyutlar"]["dogruluk"] is None and masraf["bant"] == "KIRMIZI"
    assert ozet["genel"]["satir"] == 9 and ozet["genel"]["sorunlu"] == 7
    # Genel satırda boyut yalnız ölçüldüğü satırlara bölünür: geçerlilik masraf merkezinde de (FIRMA_YOK) ölçülür,
    # 9 satırda 1 sorun; tutarlılık 9 satırda 4 sorun (iş ortağında 2, masraf merkezinde aynı kod iki adla 2).
    assert ozet["genel"]["boyutlar"]["gecerlilik"] == round(100 * 8 / 9, 2)
    assert ozet["genel"]["boyutlar"]["tutarlilik"] == round(100 * 5 / 9, 2)
    assert ozet["genel"]["boyutlar"]["guncellik"] is None
    assert {a["tablo"] for a in ozet["asil_kayit"]} >= {"party", "product", "fixed_asset"}
    assert GIZLI_UNVAN not in str(ozet) and "BETA" not in str(ozet)


def test_genel_boyut_yalniz_olculdugu_satirlara_bolunur():
    """Güncellik yalnız finans setinde ölçülür; genel değer finans satırlarına bölünmelidir (14.12.2026 düzeltmesi)."""
    genel = kalite_ozeti._Toplam()
    genel.ekle("TERFI", [], 1000, kalite_ozeti.DENETIMLER["is_ortagi"])
    genel.ekle("TEMIZ", [], 80, kalite_ozeti.DENETIMLER["kasa"])
    genel.ekle("SORUNLU", ["HAREKETSIZ"], 20, kalite_ozeti.DENETIMLER["kasa"])
    boyut = genel.ozet()["boyutlar"]
    assert boyut["guncellik"] == 80.0            # 1100 satıra bölünseydi 98,18 çıkardı
    assert boyut["tamlik"] == 100.0 and boyut["dogruluk"] is None
    assert boyut["tutarlilik"] == 100.0          # yalnız iş ortağında ölçülür: 1000 / 1000


def test_her_sorun_kodu_bir_boyuta_bagli():
    """Yükleme modüllerine yeni sorun kodu eklenirse boyutu da yazılmalıdır."""
    assert set(kalite_ozeti.SORUN_ADI) == set(kalite_ozeti.SORUN_BOYUTU)
    assert set(kalite_ozeti.SET_ADI) == set(kalite_ozeti.DENETIMLER) == set(kalite_ozeti.SET_ALANI)
    for veri_seti, kodlar in kalite_ozeti.DENETIMLER.items():
        assert set(kodlar) <= set(kalite_ozeti.SORUN_BOYUTU), veri_seti
    assert sum(kalite_ozeti.AGIRLIK.values()) == 100.0


def test_bos_veritabani_puan_uretmez(client):
    with client.app.state.session_factory() as session:
        ozet = kalite_ozeti.hesapla(session, NOW)
    assert ozet["veri_setleri"] == [] and ozet["genel"]["skor"] is None and ozet["genel"]["bant"] is None


def test_uc_belirtec_ister_ve_baska_yeri_okuyamaz(client, clean, tmp_path: Path):
    kalite_ozeti.onbellek_temizle()
    secret = "sentetik-nexus-kalite-belirtec"
    assert client.get(kalite_ozeti.YOL).status_code == 401
    assert client.get(kalite_ozeti.YOL, headers={"Authorization": f"Bearer {secret}"}).status_code == 401
    yol = tmp_path / "nexus.token"
    yol.write_text("token=" + secret + "\n", encoding="ascii")
    _apply_secret_acl(yol, private=False)
    base = get_settings()
    with pytest.raises(ConfigError) as acik:
        create_app(base.model_copy(update={"nexus_okuyucu_token_enabled": True, "nexus_okuyucu_token_file": str(yol)}))
    assert secret not in str(acik.value)
    _apply_secret_acl(yol, private=True)
    app = create_app(base.model_copy(update={
        "nexus_okuyucu_token_enabled": True, "nexus_okuyucu_token_file": str(yol), "nexus_okuyucu_rate_per_minute": 2}))
    assert "enabled=True" in repr(app.state.nexus_okuyucu) and secret not in repr(app.state.nexus_okuyucu)
    with client.app.state.session_factory() as session:
        _yukle(session, tmp_path)
    try:
        with TestClient(app) as yerel:
            baslik = {"Authorization": f"Bearer {secret}"}
            ilk = yerel.get(kalite_ozeti.YOL, headers=baslik)
            disari = [yerel.get(y, headers=baslik) for y in ("/v1/parameters", "/api/v1/taraf/sirketler", "/aktarim", "/v1/party")]
            yazma = yerel.post(kalite_ozeti.YOL, headers=baslik, json={})
            ikinci = yerel.get(kalite_ozeti.YOL, headers=baslik)
            ucuncu = yerel.get(kalite_ozeti.YOL, headers=baslik)
    finally:
        app.state.engine.dispose()
    assert ilk.status_code == 200 and ilk.json()["genel"]["satir"] == 9
    assert GIZLI_UNVAN not in ilk.text
    assert [r.status_code for r in disari] == [403, 403, 403, 403] and all(secret not in r.text for r in disari)
    assert yazma.status_code in (403, 405)
    assert ikinci.status_code == 200
    assert ucuncu.status_code == 429 and ucuncu.json()["kod"] == "HIZ"
    with Session(clean) as session:
        assert secret not in " ".join(session.execute(text("SELECT detail::text || actor FROM audit_log")).scalars().all())


def test_belirtec_clm_ile_ayni_olamaz(tmp_path: Path):
    secret = "ayni-sentetik-belirtec-x"
    a, b = tmp_path / "a.token", tmp_path / "b.token"
    for yol in (a, b):
        yol.write_text("token=" + secret + "\nfirma=702\nsektor=04\n", encoding="ascii")
        _apply_secret_acl(yol, private=True)
    with pytest.raises(ConfigError) as ayni:
        create_app(get_settings().model_copy(update={
            "clm_service_token_enabled": True, "clm_service_token_file": str(a),
            "nexus_okuyucu_token_enabled": True, "nexus_okuyucu_token_file": str(b)}))
    assert secret not in str(ayni.value)
