"""Üretim sağlayıcısı uydurulmaz. JWKS yolu olumsuz vakalarla doğrulanır."""

import time

from authlib.jose import JsonWebKey, jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import pytest

from mdorm.config import Settings
from mdorm.errors import MdormError
from mdorm.security import TokenService


def _settings() -> Settings:
    return Settings(
        env="DEV",
        host="127.0.0.1",
        port=18741,
        database_url="postgresql://mdorm_app:sentetik@127.0.0.1:5432/mdorm_test",
        allow_synthetic_oidc=True,
        oidc_issuer="https://ornek.invalid/issuer",
        oidc_audience="mdorm",
        oidc_jwks_uri="https://ornek.invalid/jwks",
        oidc_client_id="mdorm-ornek",
        oidc_client_secret="ornek-sirr-degil",
    )


def _keys():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    jwk = JsonWebKey.import_key(public, {"kty": "RSA", "kid": "ornek-1", "use": "sig", "alg": "RS256"}).as_dict()
    jwk.update({"kid": "ornek-1", "use": "sig", "alg": "RS256"})
    return private, {"keys": [jwk]}


def _token(private, **overrides):
    now = int(time.time())
    payload = {
        "iss": "https://ornek.invalid/issuer",
        "aud": "mdorm",
        "sub": "u-ornek",
        "exp": now + 600,
        "iat": now,
        "position_code": "POZ-ORNEK",
        "position_title": "Örnek",
        "roles": ["VERI_SORUMLUSU"],
        "sektor": ["04"],
        "firma": ["702"],
    }
    payload.update(overrides)
    token = jwt.encode({"alg": "RS256", "kid": "ornek-1"}, payload, private)
    return token.decode() if isinstance(token, bytes) else token


def test_jwks_olumsuz_vakalar():
    private, jwks = _keys()
    service = TokenService(_settings())

    def fetch(_url):
        return jwks

    good = service.verify(_token(private), jwks_fetcher=fetch)
    assert good.position_code == "POZ-ORNEK"
    assert good.sektor == ("04",)
    with pytest.raises(MdormError):
        service.verify(_token(private, aud="baska"), jwks_fetcher=fetch)
    with pytest.raises(MdormError):
        service.verify(_token(private, iss="https://baska.invalid"), jwks_fetcher=fetch)
    with pytest.raises(MdormError):
        service.verify(_token(private, exp=int(time.time()) - 30), jwks_fetcher=fetch)
    with pytest.raises(MdormError):
        service.verify(_token(private, roles=[]), jwks_fetcher=fetch)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    with pytest.raises(MdormError):
        service.verify(_token(other_pem), jwks_fetcher=fetch)
    none_token = _token(private).split(".")
    forged = none_token[0] + "." + none_token[1] + "."
    with pytest.raises(MdormError):
        service.verify(forged, jwks_fetcher=fetch)
