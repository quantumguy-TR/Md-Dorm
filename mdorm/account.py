"""Hesap kodu çözümü. MDM-F-010. Biçimler tasarım paketi §3.3 ile sınırlıdır."""

from __future__ import annotations

import re

from mdorm.errors import MdormError

_MASRAF = re.compile(r"^(?P<kebir>\d{3})\.(?P<sektor>\d{2})\.(?P<birim>\d{4})\.(?P<devam>\d{4})$")
_GIDER = re.compile(
    r"^(?P<kebir>\d{3})\.(?P<sektor>\d{2})\.(?P<birim>\d{4})\.(?P<h1>\d{2})\.(?P<h2>\d{3})\.(?P<h3>\d{3})$"
)
_DIGER = re.compile(
    r"^(?P<kebir>\d{3})\.(?P<sektor>\d{2})\.(?P<birim>\d{4})\.(?P<doviz>\d{2})\.(?P<devam>\d{4})$"
)


def parse_account_code(code: str) -> dict:
    """`refdata.parse_account_code` karşılığı.

    Sektör, belgedeki T-SQL `SUBSTRING(CODE,5,2)` kuralıyla da okunur.
    Biçim uymuyorsa alan uydurulmaz.
    """
    raw = (code or "").strip()
    substring_sektor = raw[4:6] if len(raw) >= 6 else ""
    gider = _GIDER.fullmatch(raw)
    if gider:
        parsed = gider.groupdict()
        hizmet = f"{parsed['h1']}.{parsed['h2']}.{parsed['h3']}"
        result = {
            "tur": "GIDER_HESABI",
            "kebir": parsed["kebir"],
            "sektor": parsed["sektor"],
            "birim": parsed["birim"],
            "masraf_merkezi_ilk_11": raw[:11],
            "hizmet_karti": hizmet,
            "doviz": None,
            "devam": None,
        }
    else:
        masraf = _MASRAF.fullmatch(raw)
        diger = _DIGER.fullmatch(raw)
        if masraf and not diger:
            parsed = masraf.groupdict()
            result = {
                "tur": "MASRAF_MERKEZI",
                "kebir": parsed["kebir"],
                "sektor": parsed["sektor"],
                "birim": parsed["birim"],
                "devam": parsed["devam"],
                "doviz": None,
                "masraf_merkezi_ilk_11": None,
                "hizmet_karti": None,
            }
        elif diger:
            parsed = diger.groupdict()
            result = {
                "tur": "DIGER_HESAP",
                "kebir": parsed["kebir"],
                "sektor": parsed["sektor"],
                "birim": parsed["birim"],
                "doviz": parsed["doviz"],
                "doviz_adi": "TL" if parsed["doviz"] == "01" else None,
                "devam": parsed["devam"],
                "masraf_merkezi_ilk_11": None,
                "hizmet_karti": None,
            }
        else:
            raise MdormError(
                "HESAP_KODU_COZULEMEDI",
                "Hesap kodu belgedeki biçimlerden birine uymuyor. Eksik biçim için değer uydurulmadı.",
                422,
                {"kod": raw},
            )
    if result["sektor"] != substring_sektor:
        raise MdormError(
            "TUTARSIZ_SEKTOR",
            "Ayrıştırılan sektör ile SUBSTRING(CODE,5,2) aynı değil.",
            422,
            {"ayristirilan": result["sektor"], "substring": substring_sektor},
        )
    result["substring_sektor"] = substring_sektor
    return result
