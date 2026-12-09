"""OIDC bearer doğrulama ve sentetik DEV kimliği.

Kimlik sağlayıcı kararı (A-03) açık olduğu için gerçek sağlayıcıya bağlanılmaz.
Sentetik belirteç yalnız DEV ve geri döngüde üretilir. Kişi adı taşınmaz (G-12).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx
from authlib.jose import JsonWebKey, jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from mdorm.config import Settings
from mdorm.constants import BUSINESS_READ_ROLES, DECIDE_ROLES, SENSITIVE_ROLES
from mdorm.errors import MdormError

FIXTURES = (
    {
        "sub": "u-dev-sorumlu",
        "position_code": "POZ-MDM-UZMAN-01",
        "position_title": "Merkez Uzmanı",
        "roles": ["VERI_SORUMLUSU"],
        "sektor": ["04"],
        "firma": ["702"],
    },
    {
        "sub": "u-dev-sorumlu-01",
        "position_code": "POZ-MDM-UZMAN-02",
        "position_title": "Akaryakıt Merkez Uzmanı",
        "roles": ["VERI_SORUMLUSU"],
        "sektor": ["01"],
        "firma": ["701"],
    },
    {
        "sub": "u-dev-kontrol",
        "position_code": "POZ-MDM-KONTROL-01",
        "position_title": "Ana Veri Kontrol",
        "roles": ["ANA_VERI_BIRIMI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-kontrol-02",
        "position_code": "POZ-MDM-KONTROL-02",
        "position_title": "Ana Veri Kontrol İkinci",
        "roles": ["ANA_VERI_BIRIMI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-cift",
        "position_code": "POZ-MDM-CIFT-01",
        "position_title": "Çift Rollü Deneme Pozisyonu",
        "roles": ["VERI_SORUMLUSU", "ANA_VERI_BIRIMI"],
        "sektor": ["04"],
        "firma": ["702"],
    },
    {
        "sub": "u-dev-kural",
        "position_code": "POZ-KURAL-YAZAR-01",
        "position_title": "Kural Sahibi",
        "roles": ["KURAL_SAHIBI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-gozden",
        "position_code": "POZ-KURAL-ONAY-01",
        "position_title": "Bağımsız Gözden Geçiren",
        "roles": ["BAGIMSIZ_GOZDEN_GECIREN"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-denetim",
        "position_code": "POZ-DENETIM-01",
        "position_title": "İç Denetim",
        "roles": ["IC_DENETIM"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-platform",
        "position_code": "POZ-BT-01",
        "position_title": "BT Yöneticisi",
        "roles": ["BT_YONETICISI"],
        "sektor": [],
        "firma": [],
    },
    {
        "sub": "u-dev-konsey",
        "position_code": "POZ-KONSEY-01",
        "position_title": "Veri Konseyi",
        "roles": ["VERI_KONSEYI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-komite",
        "position_code": "POZ-KOMITE-01",
        "position_title": "Veri Komitesi",
        "roles": ["KOMITE"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-icra",
        "position_code": "POZ-ICRA-01",
        "position_title": "İcra Kurulu",
        "roles": ["ICRA_KURULU"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-kvkk-02",
        "position_code": "POZ-KVKK-02",
        "position_title": "KVKK Sorumlusu İkinci",
        "roles": ["KVKK_SORUMLUSU"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-kvkk",
        "position_code": "POZ-KVKK-01",
        "position_title": "KVKK Sorumlusu",
        "roles": ["KVKK_SORUMLUSU"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-veri-platform",
        "position_code": "POZ-PLATFORM-01",
        "position_title": "Veri Platformu",
        "roles": ["VERI_PLATFORMU"],
        "sektor": [],
        "firma": [],
    },
    {
        "sub": "u-dev-hukuk",
        "position_code": "POZ-HUKUK-01",
        "position_title": "Hukuk Müşavirliği",
        "roles": ["HUKUK"],
        "sektor": [],
        "firma": [],
    },
    {
        "sub": "u-dev-hukuk-702",
        "position_code": "POZ-HUKUK-702",
        "position_title": "Hukuk 702",
        "roles": ["HUKUK"],
        "sektor": ["04"],
        "firma": ["702"],
    },
    {
        "sub": "u-dev-steward",
        "position_code": "POZ-VERI-YON-01",
        "position_title": "Veri Yönetimi",
        "roles": ["VERI_YONETIMI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "u-dev-steward-02",
        "position_code": "POZ-VERI-YON-02",
        "position_title": "Veri Yönetimi İkinci",
        "roles": ["VERI_YONETIMI"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
    {
        "sub": "svc-clm-702",
        "position_code": "POZ-SVC-CLM-702",
        "position_title": "CLM okuyucu 702",
        "roles": ["CLM_OKUYUCU"],
        "sektor": ["04"],
        "firma": ["702"],
    },
    {
        "sub": "svc-clm-701",
        "position_code": "POZ-SVC-CLM-701",
        "position_title": "CLM okuyucu 701",
        "roles": ["CLM_OKUYUCU"],
        "sektor": ["01"],
        "firma": ["701"],
    },
    {
        "sub": "svc-clm-bos",
        "position_code": "POZ-SVC-CLM-BOS",
        "position_title": "CLM okuyucu kapsamsız",
        "roles": ["CLM_OKUYUCU"],
        "sektor": [],
        "firma": [],
    },
    {
        "sub": "svc-nexus",
        "position_code": "POZ-SVC-NEXUS",
        "position_title": "Nexus servis hesabı",
        "roles": ["SVC_NEXUS"],
        "sektor": ["tum"],
        "firma": ["tum"],
    },
)


@dataclass(frozen=True)
class Principal:
    sub: str
    position_code: str
    position_title: str
    roles: tuple[str, ...]
    sektor: tuple[str, ...]
    firma: tuple[str, ...]
    csrf: str = ""
    must_change: bool = False
    kapsam: tuple[tuple[str, str], ...] = ()
    kaynak: str = "oturum"

    def has(self, role: str) -> bool:
        return role in self.roles

    def can_read_business(self) -> bool:
        return bool(set(self.roles) & BUSINESS_READ_ROLES)

    def can_view_sensitive(self) -> bool:
        return bool(set(self.roles) & SENSITIVE_ROLES)

    def can_decide(self) -> bool:
        return bool(set(self.roles) & DECIDE_ROLES)


def fixture_by_position(position_code: str) -> dict:
    for item in FIXTURES:
        if item["position_code"] == position_code:
            return item
    raise MdormError("POZISYON_YOK", "Sentetik pozisyon tanımlı değil.", 404)


def fixture_by_sub(sub: str) -> dict:
    for item in FIXTURES:
        if item["sub"] == sub:
            return item
    raise MdormError("KIMLIK_YOK", "Sentetik kimlik tanımlı değil.", 404)


class TokenService:
    def __init__(self, settings: Settings):
        self.settings = settings
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._private = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        self._public = key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        self.kid = "dev-sentetik-1"

    def issue(self, fixture: dict, csrf: str) -> str:
        if not self.settings.allow_synthetic_oidc:
            raise MdormError("SENTETIK_OIDC_KAPALI", "Sentetik kimlik bu ortamda kapalı.", 403)
        now = int(time.time())
        payload = {
            "iss": self.settings.synthetic_issuer,
            "aud": self.settings.audience,
            "sub": fixture["sub"],
            "exp": now + 8 * 3600,
            "iat": now,
            "position_code": fixture["position_code"],
            "position_title": fixture["position_title"],
            "roles": fixture["roles"],
            "sektor": fixture["sektor"],
            "firma": fixture["firma"],
            "csrf": csrf,
        }
        token = jwt.encode({"alg": "RS256", "kid": self.kid}, payload, self._private)
        return token.decode() if isinstance(token, bytes) else token

    def public_jwk(self) -> dict:
        key = JsonWebKey.import_key(self._public, {"kty": "RSA", "kid": self.kid, "use": "sig", "alg": "RS256"})
        data = key.as_dict()
        data["kid"] = self.kid
        data["use"] = "sig"
        data["alg"] = "RS256"
        return data

    def verify(self, token: str, jwks_fetcher=None) -> Principal:
        issuer = _peek_issuer(token)
        if self.settings.allow_synthetic_oidc and issuer == self.settings.synthetic_issuer:
            claims = jwt.decode(token, self._public)
            claims.validate()
            self._check_exp(claims)
            self._check_audience(claims)
            return self._principal(claims)
        if not self.settings.oidc_jwks_uri:
            raise MdormError("OTURUM_GECERSIZ", "Belirteç doğrulanamadı.", 401)
        fetcher = jwks_fetcher or _fetch_jwks
        keyset = JsonWebKey.import_key_set(fetcher(self.settings.oidc_jwks_uri))
        try:
            claims = jwt.decode(token, keyset)
            claims.validate()
            self._check_exp(claims)
        except MdormError:
            raise
        except Exception as exc:
            raise MdormError("OTURUM_GECERSIZ", "OIDC belirteci doğrulanamadı.", 401) from exc
        if claims.get("iss") != self.settings.oidc_issuer:
            raise MdormError("OTURUM_GECERSIZ", "Belirtecin sağlayıcısı yapılandırılan OIDC ile aynı değil.", 401)
        azp = claims.get("azp")
        if azp and self.settings.oidc_client_id and str(azp) != self.settings.oidc_client_id:
            raise MdormError("OTURUM_GECERSIZ", "Belirtecin istemcisi yapılandırılan OIDC ile aynı değil.", 401)
        self._check_audience(claims)
        return self._principal(claims)

    def _check_exp(self, claims) -> None:
        exp = claims.get("exp") if hasattr(claims, "get") else None
        if exp is None:
            raise MdormError("OTURUM_GECERSIZ", "Belirtecin son kullanma zamanı yok.", 401)

    def _check_audience(self, claims) -> None:
        aud = claims.get("aud")
        expected = self.settings.audience
        if isinstance(aud, str):
            ok = aud == expected
        else:
            ok = expected in (aud or [])
        if not ok:
            raise MdormError("OTURUM_GECERSIZ", "Belirtecin hedef kitlesi MDORM değil.", 401)

    def _principal(self, claims) -> Principal:
        sub = claims.get("sub")
        position = claims.get("position_code")
        title = claims.get("position_title") or position
        roles = claims.get("roles") or []
        if not sub or not position or not isinstance(roles, list) or not roles:
            raise MdormError("OTURUM_GECERSIZ", "Belirteçte pozisyon kodu veya rol yok.", 401)
        return Principal(
            sub=str(sub),
            position_code=str(position),
            position_title=str(title),
            roles=tuple(str(role) for role in roles),
            sektor=tuple(str(item) for item in (claims.get("sektor") or [])),
            firma=tuple(str(item) for item in (claims.get("firma") or [])),
            csrf=str(claims.get("csrf") or ""),
        )


def _peek_issuer(token: str) -> str | None:
    import base64
    import json

    try:
        part = token.split(".")[1]
        padded = part + "=" * (-len(part) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        return claims.get("iss")
    except Exception:
        return None


def _fetch_jwks(url: str) -> dict:
    if not str(url or "").startswith("https://"):
        raise MdormError("OTURUM_GECERSIZ", "JWKS adresi https olmalıdır.", 401)
    try:
        with httpx.Client(timeout=5, follow_redirects=False) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.json()
    except MdormError:
        raise
    except Exception as exc:
        raise MdormError("OTURUM_GECERSIZ", "JWKS okunamadı.", 401) from exc
