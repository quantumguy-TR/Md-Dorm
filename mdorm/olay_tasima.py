"""CloudEvents taşıma. Üretici bu arabirimi bilmez.

Webhook varsayılan kapalıdır. RabbitMQ adaptörü aynı arabirimi uygular;
üretici kodu değişmez. Canlı kuyruk bu pakette yoktur.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.orm import Session

KAYNAK = "urn:mdorm:taraf"
_OLU_DENEME = 5


class OlayTasima(Protocol):
    def gonder(self, govde: bytes, hedef: str, imza: str) -> None:
        """Olayı bir uca bırakır. Gövde CloudEvents JSON baytıdır."""


def imzala(secret: bytes, govde: bytes) -> str:
    return "sha256=" + hmac.new(secret, govde, hashlib.sha256).hexdigest()


def cloudevent(olay_id: str, tip: str, konu: str | None, data: dict, zaman: datetime) -> bytes:
    govde = {
        "specversion": "1.0",
        "id": olay_id,
        "source": KAYNAK,
        "type": tip,
        "subject": konu,
        "time": zaman.isoformat(),
        "datacontenttype": "application/json",
        "data": data,
    }
    return json.dumps(govde, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


class BellekTasima:
    """Test ve kapalı çalışma. Ağ çağrısı yapmaz."""

    def __init__(self, hata: BaseException | None = None):
        self.hata = hata
        self.giden: list[dict] = []

    def gonder(self, govde: bytes, hedef: str, imza: str) -> None:
        if self.hata is not None:
            raise self.hata
        self.giden.append({"hedef": hedef, "imza": imza, "govde": govde})


class WebhookTasima:
    """HMAC başlıklı HTTP. Yalnız https veya geri döngü. Varsayılan yol bu değildir."""

    def gonder(self, govde: bytes, hedef: str, imza: str) -> None:
        parsed = urlsplit(hedef)
        yerel = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        if parsed.scheme == "http" and not yerel:
            raise OSError("uc izinli degil")
        if parsed.scheme not in {"https", "http"}:
            raise OSError("uc izinli degil")
        import httpx

        response = httpx.post(
            hedef,
            content=govde,
            headers={"Content-Type": "application/cloudevents+json", "X-MDORM-Imza": imza},
            timeout=5.0,
        )
        response.raise_for_status()


def _izinli(url: str, izin: frozenset[str]) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return bool(host) and host in izin


def dagit(
    session: Session,
    simdi: datetime,
    *,
    acik: bool,
    secret: bytes | None,
    tasima: OlayTasima | None,
    izin: frozenset[str] | None = None,
) -> dict:
    if not acik:
        return {"calisti": False, "neden": "KAPALI", "gonderilen": 0, "olu": 0}
    izin = izin or frozenset()
    if not izin:
        return {"calisti": False, "neden": "IZIN_YOK", "gonderilen": 0, "olu": 0}
    if secret is None or tasima is None:
        return {"calisti": False, "neden": "SIR_YOK", "gonderilen": 0, "olu": 0}
    uclar = session.execute(text("SELECT id, url FROM olay_uc WHERE aktif ORDER BY id")).mappings().all()
    uclar = [uc for uc in uclar if _izinli(uc["url"], izin)]
    if not uclar:
        return {"calisti": False, "neden": "IZIN_YOK", "gonderilen": 0, "olu": 0}
    from mdorm.altin_aday import _istek
    from mdorm.config import get_settings
    from mdorm.security import Principal

    if get_settings().karar_bilet:
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
    rows = session.execute(
        text("SELECT * FROM mdorm_olay_bekleyen(:simdi)"),
        {"simdi": simdi},
    ).mappings()
    gonderilen = 0
    olu = 0
    for row in rows:
        data = row["govde"]
        if isinstance(data, str):
            data = json.loads(data)
        govde = cloudevent(row["id"], row["tip"], row["konu"], data, row["olusturma"])
        imza = imzala(secret, govde)
        hata = False
        for uc in uclar:
            once = session.execute(
                text("SELECT durum FROM olay_teslim WHERE olay_id = :olay AND uc_id = :uc"),
                {"olay": row["id"], "uc": uc["id"]},
            ).scalar()
            if once == "GONDERILDI":
                continue
            try:
                tasima.gonder(govde, uc["url"], imza)
            except Exception:
                hata = True
                session.execute(
                    text(
                        """
                        INSERT INTO olay_teslim (olay_id, uc_id, durum, deneme, zaman)
                        VALUES (:olay, :uc, 'HATA', :deneme, :zaman)
                        ON CONFLICT (olay_id, uc_id) DO UPDATE
                        SET durum = 'HATA', deneme = EXCLUDED.deneme, zaman = EXCLUDED.zaman
                        """
                    ),
                    {"olay": row["id"], "uc": uc["id"], "deneme": int(row["deneme"]) + 1, "zaman": simdi},
                )
                continue
            session.execute(
                text(
                    """
                    INSERT INTO olay_teslim (olay_id, uc_id, durum, deneme, zaman)
                    VALUES (:olay, :uc, 'GONDERILDI', :deneme, :zaman)
                    ON CONFLICT (olay_id, uc_id) DO UPDATE
                    SET durum = 'GONDERILDI', deneme = EXCLUDED.deneme, zaman = EXCLUDED.zaman
                    """
                ),
                {"olay": row["id"], "uc": uc["id"], "deneme": int(row["deneme"]) + 1, "zaman": simdi},
            )
        if hata:
            deneme = int(row["deneme"]) + 1
            if deneme >= _OLU_DENEME:
                session.execute(
                    text("SELECT mdorm_olay_durum(:id, 'OLU', :deneme, NULL, 'teslim denemesi doldu')"),
                    {"id": row["id"], "deneme": deneme},
                )
                olu += 1
            else:
                session.execute(
                    text("SELECT mdorm_olay_durum(:id, NULL, :deneme, :sonraki, 'YENIDEN')"),
                    {"id": row["id"], "deneme": deneme, "sonraki": simdi + timedelta(minutes=2**deneme)},
                )
            continue
        session.execute(
            text("SELECT mdorm_olay_durum(:id, 'GONDERILDI', :deneme, NULL, NULL)"),
            {"id": row["id"], "deneme": int(row["deneme"]) + 1},
        )
        gonderilen += 1
    return {"calisti": True, "neden": "TAMAM", "gonderilen": gonderilen, "olu": olu}
