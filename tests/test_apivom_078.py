"""Apivom bağlayıcısı. Canlı HTTP yok. Fikstürler kurgusaldır."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text

from mdorm.apivom import ApivomSettings, load_settings, mask_payload, query_card
from mdorm.official_port import NETWORK_ATTEMPTS, verify_company
from mdorm.validators import tckn_gecerli, vkn_kontrol_hanesi


VKN = "123456789" + vkn_kontrol_hanesi("123456789")
MERSIS = "0123456789012345"
KEY = "sentetik-anahtar-degil"


def _tckn() -> str:
    digits = [1, 0, 0, 0, 0, 0, 0, 0, 1]
    tenth = (sum(digits[0::2]) * 7 - sum(digits[1::2])) % 10
    digits.append(tenth)
    digits.append(sum(digits[:10]) % 10)
    value = "".join(str(item) for item in digits)
    assert tckn_gecerli(value)
    return value


class Kayit:
    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def request(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "body": body, "timeout": timeout, "header": headers.get("x-api-key")})
        if KEY in url:
            raise AssertionError("anahtar url'de")
        step = self.steps.pop(0)
        if step == "zaman":
            raise TimeoutError()
        return step


def _ayar(**over) -> ApivomSettings:
    base = load_settings({"MDORM_APIVOM_ENABLED": "1", "MDORM_APIVOM_API_KEY": KEY, "MDORM_APIVOM_DAILY_BUDGET_USD": "10"})
    for key, value in over.items():
        setattr(base, key, value)
    return base


def _kart(data, **envelope):
    body = {"data": data, "upstreamStatus": 200, "charged": True, "chargeMinor": "40", "cached": False}
    body.update(envelope)
    return {"status": 200, "body": body}


def _bakiye(minor="100000"):
    return {"status": 200, "body": {"balanceMinor": minor, "currency": "USD"}}


def _merkez(**over):
    row = {"MersisNo": MERSIS, "Unvani": "ORNEK ANONIM SIRKET", "Durumu": "Aktif", "FirmaNevi": "ANONIM SIRKET"}
    row.update(over)
    return row


def test_kapali_ve_anahtarsiz_ag_yok():
    before = NETWORK_ATTEMPTS
    kayit = Kayit([])
    kapali = query_card(load_settings({}), "ONBOARDING", {"VergiNo": VKN}, transport=kayit)
    assert kapali["durum"] == "NOT_CONFIGURED" and kapali["ag"] is False and kayit.calls == []
    anahtarsiz = query_card(load_settings({"MDORM_APIVOM_ENABLED": "true"}), "ONBOARDING", {"VergiNo": VKN}, transport=kayit)
    assert anahtarsiz["gerekce"] == "ANAHTAR_YOK" and kayit.calls == []
    kapi = verify_company({"saglayici": "APIVOM", "amac": "ONBOARDING", "VergiNo": VKN, "tasima": kayit})
    assert kapi["durum"] == "NOT_CONFIGURED" and NETWORK_ATTEMPTS == before


def test_cagri_suresi_ayirma_altinda_kalir():
    from mdorm.errors import ConfigError

    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=300, max_retries=2)
    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=299, max_retries=1)
    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=float("nan"), max_retries=0)
    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=float("inf"), max_retries=0)
    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=0, max_retries=0)
    with pytest.raises(ConfigError):
        ApivomSettings(timeout_sec=-1, max_retries=0)
    guvenli = load_settings({"MDORM_APIVOM_TIMEOUT_SEC": "20", "MDORM_APIVOM_MAX_RETRIES": "2"})
    assert guvenli.timeout_sec == 20 and guvenli.max_retries == 2
    with pytest.raises(ConfigError):
        load_settings({"MDORM_APIVOM_TIMEOUT_SEC": "400", "MDORM_APIVOM_MAX_RETRIES": "2"})


def test_butce_asimi_ve_bulunamayan_ucretsiz():
    kayit = Kayit([_bakiye(), _kart({"Merkez": []}, charged=False, chargeMinor=None)])
    butce = query_card(_ayar(daily_budget_usd=Decimal("0.10")), "ONBOARDING", {"VergiNo": VKN}, transport=kayit)
    assert butce["gerekce"] == "BUTCE" and butce["veri_sapmasi"] is False and kayit.calls == []
    yok = query_card(_ayar(), "ONBOARDING", {"VergiNo": VKN}, transport=kayit)
    assert yok["maliyet_usd"] == "0" and yok["charged"] is False
    assert yok["karsilastirma"]["gerekce"] == "KAYIT_YOK"


def test_onbellek_ucretsiz_ve_force_yalniz_istenirse():
    kayit = Kayit([_bakiye(), _kart({"Merkez": [_merkez()]}, cached=True, charged=True)])
    golden = {"unvan": "ORNEK ANONIM SIRKET", "mersis": MERSIS}
    sonuc = query_card(_ayar(), "ONBOARDING", {"VergiNo": VKN}, transport=kayit, golden=golden)
    assert sonuc["cached"] is True and sonuc["maliyet_usd"] == "0" and sonuc["charged"] is False
    assert "force=true" not in kayit.calls[-1]["url"]
    assert sonuc["durum"] == "MATCH" and sonuc["altin_degisti"] is False and sonuc["resmi_kanit"] is False
    taze = Kayit([_bakiye(), _kart({"Merkez": [_merkez()]})])
    zorla = query_card(_ayar(), "ONBOARDING", {"VergiNo": VKN}, force=True, transport=taze, golden=golden)
    assert zorla["force"] is True
    assert "force=true" in taze.calls[-1]["url"]


def test_sapma_dort_goz_ve_maske(clean):
    tckn = _tckn()
    data = {
        "Merkez": [_merkez(Unvani="BASKA UNVAN")],
        "Naceler": [{"NACEKodu": "62.01", "AnaFaliyetMi": "True"}],
        "AdresDetay": [{"Satir": "kurgusal adres"}],
        "AktifTemsilciler": [{"Adi": "ORNEK", "TCKimlikNoMersisNo": tckn, "Yetki": "münferit"}],
        "IflasKonkordato": [{"Kayit": "kurgusal"}],
        "SonGazete": "kurgusal-pdf",
    }
    kayit = Kayit([_bakiye(), _kart(data)])
    golden = {"unvan": "ORNEK ANONIM SIRKET", "mersis": MERSIS, "nace": ["62.01"], "adres": "eski", "temsilciler": ["eski"]}
    sonuc = query_card(_ayar(), "RISK", {"VergiNo": VKN}, transport=kayit, golden=golden)
    assert sonuc["kart"] == "KART03"
    assert sonuc["durum"] == "MISMATCH" and sonuc["altin_degisti"] is False
    masked = sonuc["maskeli"]["data"]["AktifTemsilciler"][0]["TCKimlikNoMersisNo"]
    assert tckn not in masked and masked.startswith(tckn[:2]) and masked.endswith(tckn[-2:])
    assert KEY not in str(sonuc["maskeli"])
    now = datetime.now(timezone.utc)
    from mdorm.apivom import store_evidence

    with clean.begin() as session:
        saklanan = store_evidence(session, sonuc, party_id=None, actor="sentez", now=now)
        tasks = session.execute(text("SELECT count(*) FROM approval_task WHERE subject_type IN ('apivom_sapma', 'apivom_temsil')")).scalar()
        proof = session.execute(text("SELECT bool_and(official_proof = false) FROM apivom_evidence")).scalar()
        nace = session.execute(text("SELECT count(*) FROM apivom_nace")).scalar()
        gazette = session.execute(text("SELECT official_proof FROM apivom_gazette")).scalar()
        proposal = session.execute(text("SELECT status FROM apivom_representation_proposal")).scalar()
    assert tasks >= 1 and proof is True and nace == 1 and gazette is False and proposal == "BEKLIYOR"
    assert saklanan["resmi_kanit"] is False


def test_rota_yapilandirilir_ve_coklu_merkez():
    env = {"MDORM_APIVOM_ENABLED": "1", "MDORM_APIVOM_API_KEY": KEY, "MDORM_APIVOM_ROUTE_KART01": "/mersis/api/v1/ozel-yol", "MDORM_APIVOM_AUTH_HEADER": "x-api-key"}
    ayar = load_settings(env)
    assert ayar.routes["KART01"] == "/mersis/api/v1/ozel-yol"
    assert ayar.public()["anahtar"] == "var" and KEY not in str(ayar.public())
    kayit = Kayit([_bakiye(), _kart({"Merkez": [_merkez(), _merkez(MersisNo="9999999999999999")]})])
    sonuc = query_card(ayar, "ONBOARDING", {"VergiNo": VKN}, transport=kayit, golden={"unvan": "ORNEK ANONIM SIRKET"})
    assert sonuc["durum"] == "REVIEW" and sonuc["karsilastirma"]["gerekce"] == "COKLU_MERKEZ"
    assert kayit.calls[-1]["url"].endswith("/mersis/api/v1/ozel-yol")
    nesne = Kayit([_bakiye(), _kart({"Merkez": {"Unvani": "ORNEK"}})])
    bozuk = query_card(ayar, "ONBOARDING", {"VergiNo": VKN}, transport=nesne)
    assert bozuk["karsilastirma"]["gerekce"] == "MERKEZ_NESNE"


def test_hiz_ve_zaman_asimi_mismatch_degil():
    kayit = Kayit(["zaman", "zaman", "zaman"])
    simdi = datetime.now(timezone.utc)
    sonuc = query_card(_ayar(max_retries=1, min_interval_sec=30), "IMZA", {"VergiNo": VKN}, transport=kayit, last_call=simdi - timedelta(seconds=1), now=simdi)
    assert sonuc["gerekce"] == "HIZ" and kayit.calls == []
    gec = query_card(_ayar(max_retries=1, min_interval_sec=0), "IMZA", {"VergiNo": VKN}, transport=kayit, now=simdi)
    assert gec["durum"] == "UNAVAILABLE" and gec["gerekce"] == "ZAMAN"
    assert gec.get("karsilastirma") is None


def test_anahtar_repr_ve_dosya_izi(tmp_path):
    import os

    from mdorm.dosya_acl import access_is_private, protect_private
    from mdorm.errors import ConfigError

    ayar = ApivomSettings(enabled=True, api_key=KEY)
    assert KEY not in repr(ayar)
    assert ayar.plain_key() == KEY
    acik = tmp_path / "anahtar"
    acik.write_text(KEY + "\n", encoding="utf-8")
    if os.name == "nt":
        if access_is_private(acik):
            pytest.skip("Windows geçici dosyası zaten özel ACL ile açıldı. Olumsuz ACL alt denetimi bu konakta kurulamadı. Atlama geçti sayılmaz.")
        with pytest.raises(ConfigError):
            load_settings({"MDORM_APIVOM_API_KEY_FILE": str(acik), "MDORM_APIVOM_ENABLED": "1"})
        protect_private(acik)
    else:
        acik.chmod(0o644)
        with pytest.raises(ConfigError):
            load_settings({"MDORM_APIVOM_API_KEY_FILE": str(acik), "MDORM_APIVOM_ENABLED": "1"})
        protect_private(acik)
    gizli = load_settings({"MDORM_APIVOM_API_KEY_FILE": str(acik), "MDORM_APIVOM_ENABLED": "1"})
    assert gizli.plain_key() == KEY
    assert KEY not in repr(gizli)
    assert access_is_private(acik)


def test_tasima_yoksa_cagri_hata_doner():
    sonuc = query_card(ApivomSettings(enabled=True, api_key=KEY), "ONBOARDING", {"VergiNo": VKN})
    assert sonuc["durum"] == "UNAVAILABLE" and sonuc["gerekce"] == "TASIMA" and sonuc["ag"] is False
