"""Birim testleri. MDM-F-010 hesap kodu, G-07 harf, VKN/TCKN/IBAN, JDM yasağı."""

import os

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mdorm.account import parse_account_code
from mdorm.config import Settings
from mdorm.errors import ConfigError, MdormError
from mdorm.jdmsec import build_decision_table, evaluate_graph, validate_graph
from mdorm.turkish import normalize_title, tr_lower, tr_upper
from mdorm.validators import iban_gecerli, sentetik_iban_tr, sentetik_tckn, sentetik_vkn, tckn_gecerli, vkn_gecerli


def test_g07_turkce_harf():
    assert tr_upper("istanbul") == "İSTANBUL"
    assert tr_upper("ığdır") == "IĞDIR"
    assert tr_lower("İSTANBUL") == "istanbul"
    assert tr_lower("IĞDIR") == "ığdır"
    assert "i\u0307" not in tr_lower("İSTANBUL")


def test_unvan_katlama():
    assert normalize_title("  örnek sanayi ve ticaret limited şirketi ") == "ÖRNEK SANTİC LTDŞTİ"
    assert normalize_title("Beta Ltd. Şti.") == "BETA LTDŞTİ"


def test_mdm_f010_hesap_kodu():
    gider = parse_account_code("760.04.0601.20.001.005")
    assert gider["tur"] == "GIDER_HESABI"
    assert gider["sektor"] == "04"
    assert gider["substring_sektor"] == "04"
    assert gider["masraf_merkezi_ilk_11"] == "760.04.0601"
    assert gider["hizmet_karti"] == "20.001.005"
    masraf = parse_account_code("760.04.0601.0000")
    assert masraf["tur"] == "MASRAF_MERKEZI"
    diger = parse_account_code("760.04.0601.01.0000")
    assert diger["tur"] == "DIGER_HESAP"
    assert diger["doviz_adi"] == "TL"
    with pytest.raises(MdormError):
        parse_account_code("760.04.06")


def test_jdm_function_reddi():
    graph = build_decision_table("mukerrer", [{"when": "== true", "sonuc": "KESIN_ENGEL", "gerekce": "engel"}])
    graph["nodes"].append({"id": "fn", "type": "functionNode", "name": "kod", "content": "1"})
    with pytest.raises(MdormError) as caught:
        validate_graph(graph)
    assert caught.value.kod == "JDM_YASAK_DUGUM"


def test_jdm_ifade_cagrisi_reddi():
    with pytest.raises(MdormError):
        build_decision_table("ad", [{"when": "upper(ad) == 'A'", "sonuc": "TEMIZ", "gerekce": "yok"}])


def test_zen_karar_tablosu():
    graph = build_decision_table(
        "mukerrer",
        [
            {"when": "== true", "sonuc": "KESIN_ENGEL", "gerekce": "cift kayit"},
            {"when": "== false", "sonuc": "TEMIZ", "gerekce": "tekil"},
        ],
    )
    assert evaluate_graph(graph, {"mukerrer": True})["sonuc"] == "KESIN_ENGEL"
    assert evaluate_graph(graph, {"mukerrer": False})["sonuc"] == "TEMIZ"


@given(st.integers(min_value=0, max_value=40))
@settings(max_examples=25)
def test_sentetik_kimlik_ozelligi(_seed):
    tckn = sentetik_tckn()
    vkn = sentetik_vkn()
    iban = sentetik_iban_tr()
    assert tckn_gecerli(tckn)
    assert not tckn_gecerli(tckn[:-1] + str((int(tckn[-1]) + 1) % 10))
    assert vkn_gecerli(vkn)
    assert not vkn_gecerli(vkn[:-1] + str((int(vkn[-1]) + 1) % 10))
    assert iban_gecerli(iban)
    assert not iban_gecerli(iban[:-1] + ("0" if iban[-1] != "0" else "1"))


def test_yapilandirma_fail_closed(monkeypatch):
    # Aynı PowerShell sürecinde Ilk-Yonetici MDORM_AUTH_LOCAL bırakır.
    # Ürün kuralı durur: DEV ve yerel kimlik OIDC'siz açılır. Bu vaka ikisini de kapalı ister.
    for key in list(os.environ):
        if key.startswith("MDORM_"):
            monkeypatch.delenv(key, raising=False)
    with pytest.raises(Exception):
        Settings(env="DEV", port=8741, database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev", allow_synthetic_oidc=False)
    with pytest.raises(Exception):
        Settings(
            env="PROD",
            port=8800,
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm?sslmode=require",
            allow_synthetic_oidc=False,
            oidc_issuer="https://idp.example/realms/mdorm",
            oidc_audience="mdorm",
            oidc_jwks_uri="https://idp.example/jwks",
            oidc_client_id="mdorm",
            oidc_client_secret="secret",
        )
    with pytest.raises(Exception):
        Settings(
            env="DEV",
            port=8741,
            host="192.0.2.10",
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
            allow_synthetic_oidc=True,
        )
    with pytest.raises(ConfigError):
        Settings(
            env="DEV",
            port=8741,
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
            allow_synthetic_oidc=True,
            logo_write_enabled=True,
        )
    with pytest.raises(ConfigError):
        Settings(
            env="DEV",
            port=8741,
            database_url="sqlite:///mdorm.db",
            allow_synthetic_oidc=True,
        )
    with pytest.raises(ConfigError, match="HTTPS"):
        Settings(
            env="DEV",
            host="127.0.0.1",
            port=8741,
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
            allow_synthetic_oidc=False,
            auth_local=True,
        )
    acik = Settings(
        env="DEV",
        host="127.0.0.1",
        port=8741,
        database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev",
        allow_synthetic_oidc=False,
        auth_local=True,
        auth_local_loopback=True,
    )
    assert acik.auth_local is True and acik.https_enabled is False
    with pytest.raises(ConfigError, match="HTTPS"):
        Settings(
            env="PROD",
            host="127.0.0.1",
            port=8741,
            database_url="postgresql+psycopg://mdorm_app:x@127.0.0.1/mdorm_dev?sslmode=require",
            allow_synthetic_oidc=False,
            auth_local=True,
            auth_local_loopback=True,
            https_enabled=False,
            oidc_issuer="https://idp.example/realms/mdorm",
            oidc_audience="mdorm",
            oidc_jwks_uri="https://idp.example/jwks",
            oidc_client_id="mdorm",
            oidc_client_secret="secret",
        )
