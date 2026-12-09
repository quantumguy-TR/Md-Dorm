"""Grup içi şirket listesi. VKN düz metin saklanmaz; yalnız özeti durur."""

from __future__ import annotations

import hashlib
from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.party import _new_id
from mdorm.security import Principal


def vkn_ozet(vkn: str) -> str:
    temiz = "".join(ch for ch in str(vkn or "") if ch.isdigit())
    if len(temiz) != 10:
        raise MdormError("BICIM", "Grup şirket kaydı sentetik VKN ister.", 422)
    return hashlib.sha256(temiz.encode("ascii")).hexdigest()


def oner(session: Session, principal: Principal, vkn: str, gerekce: str, kaldir: bool, now: datetime) -> dict:
    if not principal.has("VERI_YONETIMI"):
        raise MdormError("YETKI", "Grup şirket listesini Veri Yönetimi yazar.", 403)
    if len(gerekce.strip()) < 3:
        raise MdormError("BICIM", "Gerekçe zorunludur.", 422)
    ozet = vkn_ozet(vkn)
    try:
        kayit = session.execute(
            text("SELECT mdorm_grup_oner(:ozet, :oneren, :gerekce, :kaldir, :now)"),
            {"ozet": ozet, "oneren": principal.sub, "gerekce": gerekce.strip(), "kaldir": kaldir, "now": now},
        ).scalar()
    except Exception as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "grup yok" in mesaj:
            raise MdormError("YOK", "Yayındaki grup şirket kaydı yok.", 404) from exc
        if "grup var" in mesaj:
            raise MdormError("CELISKI", "Bu özet için açık kayıt var.", 409) from exc
        raise
    return {"id": kayit, "durum": "KALDIR_BEKLIYOR" if kaldir else "ONAY_BEKLIYOR", "vkn_ozet": ozet}


def onayla(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    if not principal.has("VERI_YONETIMI"):
        raise MdormError("YETKI", "Grup şirket onayını Veri Yönetimi verir.", 403)
    try:
        yeni = session.execute(
            text("SELECT mdorm_grup_onay(:id, :onay, :poz, :now)"),
            {"id": kayit_id, "onay": principal.sub, "poz": principal.position_code, "now": now},
        ).scalar()
    except Exception as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "grup dort goz" in mesaj:
            raise MdormError("DORT_GOZ", "Öneren kendi kaydını onaylayamaz.", 403) from exc
        if "grup yok" in mesaj:
            raise MdormError("YOK", "Grup şirket kaydı yok.", 404) from exc
        if "grup durum" in mesaj:
            raise MdormError("DURUM", "Bu kayıt onay beklemiyor.", 409) from exc
        raise
    ozet = session.execute(text("SELECT vkn_ozet FROM grup_sirket WHERE id = :id"), {"id": kayit_id}).scalar()
    return {"id": kayit_id, "durum": yeni, "vkn_ozet": ozet}
