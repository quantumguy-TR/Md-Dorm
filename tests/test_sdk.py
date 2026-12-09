import pytest

from sdk.mdorm_client import MdormClient, ServisErisilemedi


def test_istemci_kesintide_temiz_varsaymaz():
    client = MdormClient("http://127.0.0.1:9", "yok")
    with pytest.raises(ServisErisilemedi):
        client.decide({"decision_key": "PARTY_GIRIS"}, "anahtar")
    assert client.ruleset_version is None
