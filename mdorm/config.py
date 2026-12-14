"""Fail-closed yapılandırma. Güvensiz dağıtım varsayılanı yoktur."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mdorm.errors import ConfigError

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MDORM_", extra="ignore")

    env: Literal["DEV", "TEST", "UAT", "PROD"]
    host: str = "127.0.0.1"
    port: int = Field(gt=0, lt=65536)
    database_url: str
    database_url_owner: str | None = None
    karar_bilet: str = ""
    karar_bilet_dosya: str | None = None
    saglik_bilet_dosya: str | None = None
    allow_synthetic_oidc: bool = False
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_uri: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None
    bind_non_loopback: bool = False
    logo_write_enabled: bool = False
    external_live_calls: bool = False
    db_app_role: str = "mdorm_app"
    chain_head_dir: str | None = None
    sim_broker_dir: str | None = None
    siem_port: int | None = None
    blob_root: str = "var/belge"
    clm_service_token_enabled: bool = False
    clm_service_token_file: str | None = None
    clm_dogrulayici_token_enabled: bool = False
    clm_dogrulayici_token_file: str | None = None
    clm_dogrulayici_daily_cap: int = Field(default=50, ge=1, le=10000)
    clm_dogrulayici_rate_per_minute: int = Field(default=30, ge=1, le=1000)
    clm_rate_per_minute: int = Field(default=60, ge=1, le=1000)
    nexus_key: SecretStr | None = None
    # Nexus kalite özeti okuyucusu: yalnız GET /api/v1/kalite-ozeti. Varsayılan kapalıdır.
    nexus_okuyucu_token_enabled: bool = False
    nexus_okuyucu_token_file: str | None = None
    nexus_okuyucu_rate_per_minute: int = Field(default=12, ge=1, le=1000)
    nexus_key_file: str | None = None
    clm_anon_audit_per_minute: int = Field(default=10, ge=1, le=1000)
    # BP-CLM veritabanı (SQLite). MD-DORM yalnız okur (mode=ro). Boşsa Sözleşmeler sekmesi bağlantı yok der.
    clm_db_path: str | None = None
    clm_ui_url: str = "https://clm.koyuncu.com"
    auth_local: bool = False
    auth_local_loopback: bool = False
    https_enabled: bool = False
    network_open: bool = False
    tls_cert: str | None = None
    tls_key: str | None = None
    olay_webhook_acik: bool = False
    olay_imza_dosya: str | None = None
    olay_uc_izin: str = ""
    dogrulama_saglayici: Literal["kapali", "noop", "sentetik"] = "kapali"
    izleme_acik: bool = False
    izleme_tckn: bool = False

    @model_validator(mode="after")
    def _fail_closed(self) -> "Settings":
        if self.port == 8800:
            raise ConfigError("8800 Nexus portudur. MDORM bu portu kullanmaz.")
        if self.port == 8000:
            raise ConfigError("8000 hedef makinede mevcut dinleyiciye aittir. MDORM bu portu kullanmaz.")
        if self.database_url.startswith("sqlite"):
            raise ConfigError("SQLite kullanılmaz. PostgreSQL ICU tr-TR zorunludur; sessiz değiştirme yoktur.")
        if self.logo_write_enabled:
            raise ConfigError("Logo yazma kapalıdır (G-08). Bu bayrak açılmaz; ERP Komitesi kararı bu pakette yoktur.")
        if self.external_live_calls:
            raise ConfigError("Canlı dış çağrı kapalıdır. MERSİS, GİB, KPS ve Logo yalnız simülasyondur.")
        if self.host not in _LOOPBACK and not self.bind_non_loopback:
            raise ConfigError("Bağlama adresi geri döngüdür. Başka adres için MDORM_BIND_NON_LOOPBACK açıkça gerekir.")
        if self.allow_synthetic_oidc and self.env != "DEV":
            raise ConfigError("Sentetik OIDC yalnız MDORM_ENV=DEV iken açılır.")
        if self.allow_synthetic_oidc and self.host not in _LOOPBACK:
            raise ConfigError("Sentetik OIDC yalnız geri döngü adresinde açılır.")
        oidc_ready = bool(self.oidc_issuer and self.oidc_audience and self.oidc_jwks_uri and self.oidc_client_id)
        if self.network_open:
            if not self.auth_local or not self.https_enabled:
                raise ConfigError("Ağ açıklığı kimlik doğrulama ve HTTPS olmadan açılmaz.")
            if self.allow_synthetic_oidc:
                raise ConfigError("Ağ açıklığında sentetik kimlik kapalıdır.")
            if self.host in _LOOPBACK:
                raise ConfigError("Ağ açıklığı geri döngü adresine bağlanmaz.")
        if self.auth_local:
            loopback_test = (
                self.auth_local_loopback
                and self.env == "DEV"
                and self.host in _LOOPBACK
                and not self.network_open
            )
            if not self.https_enabled and not loopback_test:
                raise ConfigError("Parola girişi HTTPS olmadan açılmaz. Canlıda HTTPS zorunludur.")
        elif not self.allow_synthetic_oidc and not oidc_ready:
            raise ConfigError("OIDC yapılandırılmadı. Sağlayıcı (A-03) gelmeden sentetik kimlik yalnız DEV bayrağıyla açılır.")
        if self.env != "DEV":
            # 10.12.2026 kararı: kurumsal kimlik sağlayıcıya geçilene kadar DEV dışı ortamda
            # HTTPS üzerinden parola girişi yeterlidir. OIDC verilmişse kuralları yine aranır.
            yalniz_parola = self.auth_local and self.https_enabled and not (
                self.oidc_issuer or self.oidc_jwks_uri or self.oidc_client_id or self.oidc_audience
            )
            if not yalniz_parola:
                if not self.oidc_issuer or not self.oidc_issuer.startswith("https://"):
                    raise ConfigError("DEV dışı ortamda OIDC sağlayıcı adresi https olmalıdır.")
                if not self.oidc_jwks_uri or not self.oidc_jwks_uri.startswith("https://"):
                    raise ConfigError("DEV dışı ortamda JWKS adresi https olmalıdır.")
                if not oidc_ready:
                    raise ConfigError("DEV dışı ortamda OIDC sağlayıcı, hedef kitle, JWKS ve istemci kimliği zorunludur.")
            query = parse_qs(urlparse(self.database_url).query)
            if "require" not in query.get("sslmode", []):
                raise ConfigError("DEV dışı veritabanı bağlantısında sslmode=require zorunludur.")
        return self

    @property
    def synthetic_issuer(self) -> str:
        return f"http://{self.host}:{self.port}/dev-oidc"

    @property
    def audience(self) -> str:
        return self.oidc_audience or "mdorm"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    try:
        return Settings()
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Yapılandırma okunamadı: {exc}") from exc


_komut: dict[str, str] = {}


def komut_gizli_sil() -> None:
    _komut.clear()


def komut_gizli_kur(*, url: str = "", sahip: str = "", bilet: str = "") -> None:
    if url:
        _komut["database_url"] = url
    if sahip:
        _komut["database_url_owner"] = sahip
    if bilet:
        _komut["bilet"] = bilet


def komut_database_url() -> str:
    return _komut.get("database_url", "")


def komut_database_url_owner() -> str:
    return _komut.get("database_url_owner", "")


def komut_bilet() -> str:
    return _komut.get("bilet", "")
