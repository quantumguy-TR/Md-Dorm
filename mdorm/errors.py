"""Uygulama hataları. Kullanıcıya dönen metinler Türkçedir (G-07)."""


class MdormError(Exception):
    def __init__(self, kod: str, mesaj: str, status: int = 409, ayrintilar: dict | None = None):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj
        self.status = status
        self.ayrintilar = ayrintilar or {}

    def govde(self) -> dict:
        return {"kod": self.kod, "mesaj": self.mesaj, "ayrintilar": self.ayrintilar}


class ConfigError(MdormError):
    def __init__(self, mesaj: str, ayrintilar: dict | None = None):
        super().__init__("YAPILANDIRMA", mesaj, status=500, ayrintilar=ayrintilar)
