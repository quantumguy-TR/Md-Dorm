"""Kimlik sağlayıcı soyutlaması. Şimdi yalnız yerel parola; Entra sonra."""

from __future__ import annotations

from typing import Protocol

from mdorm.errors import MdormError


class KimlikSaglayici(Protocol):
    ad: str

    def hazir(self) -> bool: ...


class YerelParola:
    ad = "mdm"

    def hazir(self) -> bool:
        return True


class EntraOidc:
    """Bağlanmamış yer tutucu. Ağ çağrısı yapmaz."""

    ad = "entra"

    def hazir(self) -> bool:
        return False

    def dogrula(self, *_args, **_kwargs) -> None:
        raise MdormError("SAGLAYICI", "Entra henüz bağlı değil.", 501)


def saglayici(ad: str) -> KimlikSaglayici:
    if ad == "entra":
        return EntraOidc()
    return YerelParola()
