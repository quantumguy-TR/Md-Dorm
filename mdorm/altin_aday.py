"""CLM altın aday kuyruğu. Kayıt dört gözden önce açılmaz.

Kimlik yanıtta maskelidir. Kişi adı denetime yazılmaz. Eşik uydurulmaz.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.dosya_acl import access_is_private, reddet_reparse_zinciri
from mdorm.errors import MdormError
from mdorm.jsonutil import canonical, sha256_text
from mdorm.party import _GRUP_ICI_NOTE, _new_id, _next_code, utcnow
from mdorm.present import mask
from mdorm.scope import can_see, principal_pairs, scope_matches
from mdorm.security import Principal
from mdorm.turkish import normalize_title
from mdorm.validators import denetim_karakteri, kimlik_dogrula

router = APIRouter(prefix="/api/v1/taraf", tags=["altin-aday"])

_YONTEM = frozenset({"YENI", "BAGLA", "RED"})
_TUR = {"tuzel": "TUZEL", "gercek": "GERCEK", "gercek_kisi": "GERCEK"}
_CSV_SUTUN = frozenset({"contract_id", "organization_id", "tur", "unvan_aday", "vkn_aday", "mersis_aday", "tckn_aday", "cari_eslesme_var", "sektor", "firma", "kaynak", "kaynak_turu", "teyit_gerekli"})
_CSV_ZORUNLU = ("contract_id", "organization_id", "tur", "unvan_aday", "sektor", "firma")
_KIMLIK_ANAHTAR = frozenset({"unvan", "unvan_aday", "resmi_unvan", "vkn", "vkn_aday", "mersis", "mersis_aday", "tckn", "tckn_aday"})


def get_session(request: Request):
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _audit(session: Session, principal: Principal, action: str, ref: str, detail: dict, now: datetime) -> None:
    temiz = {key: value for key, value in detail.items() if key not in _KIMLIK_ANAHTAR}
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action=action,
        object_ref=ref,
        detail=temiz,
    )


def _cevir(exc: BaseException) -> None:
    if isinstance(exc, IntegrityError):
        raise MdormError("TEKILLIK", "Aday kararı çakıştı.", 409) from exc
    if isinstance(exc, DBAPIError):
        mesaj = str(getattr(exc, "orig", exc))
        if "onerensiz" in mesaj or "dort goz" in mesaj:
            raise MdormError("DORT_GOZ", "Öneren onaylayamaz.", 403) from exc
        if "cakisti" in mesaj or "uyusmuyor" in mesaj:
            raise MdormError("CELISKI", "Aday kararı çakıştı.", 409) from exc
        if "eksik kimlik" in mesaj:
            raise MdormError("EKSIK_KIMLIK", "Eksik kimlik yeni kayda veya bağa gitmez.", 409) from exc
        if "karar gecersiz" in mesaj:
            raise MdormError("BICIM", "Karar yalnız ONAY veya RED.", 422) from exc
        if "parti kapsamda yok" in mesaj:
            raise MdormError("ACILAMADI", "Yeni kayıt açılamadı.", 409) from exc
        if "onay kaydi yok" in mesaj or "karari degismez" in mesaj or "karar satiri degismez" in mesaj or "dogrudan yazilamaz" in mesaj or "uygulama rolune kapali" in mesaj or "istek" in mesaj:
            raise MdormError("KILIT", "Karar kaydı bu rolle yazılamaz.", 409) from exc
    return None


def _metin(body: dict, alan: str, azami: int) -> str:
    value = body.get(alan)
    if not isinstance(value, str) or not value.strip() or len(value) > azami or "|" in value:
        raise MdormError("BICIM", "Gövde eksik.", 422)
    if denetim_karakteri(value):
        raise MdormError("BICIM", "Metin denetim karakteri içeremez.", 422)
    return value.strip()


def _liste(body: dict, alan: str) -> list[str]:
    raw = body.get(alan, [])
    if raw is None:
        raw = []
    if not isinstance(raw, list) or len(raw) > 8:
        raise MdormError("BICIM", "Gövde eksik.", 422)
    found: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip() or len(item) > 40 or denetim_karakteri(item):
            raise MdormError("BICIM", "Gövde eksik.", 422)
        found.append(item.strip())
    return found


def _tur_oku(value) -> str:
    if not isinstance(value, str):
        raise MdormError("BICIM", "Gövde eksik.", 422)
    tur = _TUR.get(value.strip().casefold().replace("-", "_"))
    if tur is None:
        raise MdormError("BICIM", "Tür tuzel veya gercek_kisi olmalıdır.", 422)
    return tur


def govde_oku(body: dict) -> dict:
    if not isinstance(body, dict):
        raise MdormError("BICIM", "Gövde eksik.", 422)
    if body.get("kaynak") != "BP-CLM" or body.get("kaynak_turu") != "OCR":
        raise MdormError("BICIM", "Kaynak BP-CLM ve OCR olmalıdır.", 422)
    if body.get("teyit_gerekli") is not True:
        raise MdormError("BICIM", "Teyit gerekli olmadan aday alınmaz.", 422)
    if not isinstance(body.get("cari_eslesme_var"), bool):
        raise MdormError("BICIM", "Gövde eksik.", 422)
    tur = _tur_oku(body.get("tur"))
    unvan = _metin(body, "unvan_aday", 300)
    contract_id = _metin(body, "contract_id", 80)
    organization_id = _metin(body, "organization_id", 80)
    vkn = _liste(body, "vkn_aday")
    mersis = _liste(body, "mersis_aday")
    tckn = _liste(body, "tckn_aday")
    for value in vkn:
        kimlik_dogrula("VKN", value, "TR")
    for value in mersis:
        kimlik_dogrula("MERSIS", value, "TR")
    eksik_parca = False
    gecerli_tckn: list[str] = []
    for value in tckn:
        if re.fullmatch(r"\d{5}", value):
            eksik_parca = True
            gecerli_tckn.append(value)
            continue
        kimlik_dogrula("TCKN", value, "TR")
        gecerli_tckn.append(value)
    tckn = gecerli_tckn
    tam_tckn = any(re.fullmatch(r"\d{11}", value) for value in tckn)
    eksik = (tur == "GERCEK" and (not tam_tckn or eksik_parca)) or (tur == "TUZEL" and not vkn and not mersis)
    return {
        "kaynak": "BP-CLM",
        "contract_id": contract_id,
        "organization_id": organization_id,
        "tur": tur,
        "unvan_aday": unvan,
        "vkn_aday": vkn,
        "mersis_aday": mersis,
        "tckn_aday": tckn,
        "kaynak_turu": "OCR",
        "teyit_gerekli": True,
        "cari_eslesme_var": body["cari_eslesme_var"],
        "eksik_kimlik": eksik,
    }


def _idem_anahtar(sektor: list[str], firma: list[str], contract: str, org: str) -> str:
    kapsam = ",".join(f"{sol}|{sag}" for sol, sag in zip(sektor, firma))
    return f"{kapsam}::{contract}|{org}"


def _tek_kapsam(principal: Principal, body: dict) -> tuple[list[str], list[str]]:
    pairs = principal_pairs(principal)
    if not pairs:
        raise MdormError("KAPSAM", "Boş kapsam aday gönderemez.", 403)
    if len(pairs) == 1 and not body.get("sektor") and not body.get("firma"):
        return [pairs[0][0]], [pairs[0][1]]
    secim = (str(body.get("sektor") or "").strip(), str(body.get("firma") or "").strip())
    if secim not in pairs:
        raise MdormError("KAPSAM", "Aday tek kapsam çifti ister.", 403)
    return [secim[0]], [secim[1]]


def _gorur(principal: Principal, sektor, firma, tur: str) -> bool:
    if tur == "GERCEK" and not principal.has("KVKK_SORUMLUSU"):
        if principal.has("CLM_ADAY_GONDEREN") and scope_matches(principal, sektor, firma):
            return True
        return False
    if principal.has("CLM_ADAY_GONDEREN") and scope_matches(principal, sektor, firma):
        return True
    return can_see(principal, sektor, firma)


def _kilit_kimlik(session: Session, govde: dict) -> None:
    for kind, values in (("VKN", govde["vkn_aday"]), ("MERSIS", govde["mersis_aday"]), ("TCKN", govde["tckn_aday"])):
        for value in values:
            session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:anahtar))"), {"anahtar": f"{kind}:{value}"})


def _tam_eslesme(session: Session, govde: dict, principal: Principal, kapsam: tuple | None = None) -> list[dict]:
    found: list[dict] = []
    seen: set[str] = set()
    for kind, values, yontem in (("VKN", govde["vkn_aday"], "VKN"), ("MERSIS", govde["mersis_aday"], "MERSIS")):
        for value in values:
            rows = session.execute(
                text(
                    """
                    SELECT p.id, p.scope_sektor, p.scope_firma
                    FROM party p
                    JOIN party_identifier i ON i.party_id = p.id
                    WHERE i.id_type = :tur AND i.id_value = :deger AND i.active AND p.status = 'AKTIF'
                    """
                ),
                {"tur": kind, "deger": value},
            ).mappings()
            for row in rows:
                if kapsam is not None and not (set(row["scope_sektor"] or []) & set(kapsam[0]) and set(row["scope_firma"] or []) & set(kapsam[1])):
                    continue
                if row["id"] in seen or not can_see(principal, row["scope_sektor"], row["scope_firma"]):
                    continue
                seen.add(row["id"])
                found.append({"mdorm_id": row["id"], "yontem": yontem, "guven": "TAM"})
    return found


# Unvan benzerliği: veritabanı en yakın adayları üçlü harf benzerliğiyle (pg_trgm) seçer.
# Skor pg_trgm similarity'dir (0.1.160'tan beri; eşik ölçümüyle aynı ölçek) ve bant
# esleme_esik kararından gelir. Bütün taraflar belleğe çekilmez.
_UNVAN_ON_ELEME = 200


def _unvan_skor(session: Session, govde: dict, principal: Principal) -> list[dict]:
    hedef = normalize_title(govde["unvan_aday"])
    if not hedef:
        return []
    rows = session.execute(
        text(
            """
            SELECT id, title_norm, scope_sektor, scope_firma,
                   similarity(title_norm, CAST(:hedef AS text)) AS oran
            FROM party
            WHERE status = 'AKTIF' AND party_type = :tur AND title_norm IS NOT NULL
            ORDER BY title_norm <-> CAST(:hedef AS text), id
            LIMIT :ust
            """
        ),
        {"tur": govde["tur"], "hedef": hedef, "ust": _UNVAN_ON_ELEME},
    ).mappings()
    from mdorm import esleme_esik

    esik = esleme_esik.guncel(session).get(govde["tur"])
    skorlar: list[dict] = []
    for row in rows:
        if not can_see(principal, row["scope_sektor"], row["scope_firma"]):
            continue
        oran = float(row["oran"] or 0.0)
        if oran <= 0:
            continue
        # Eşik çağrıdan alınmaz (esik alanı boş kalır); bant 0077 kararından gelir.
        bant = esleme_esik.siniflandir(esik, oran) if esik else None
        skorlar.append({"mdorm_id": row["id"], "skor": round(oran, 4), "esik": None, "bant": bant})
    skorlar.sort(key=lambda item: item["skor"], reverse=True)
    return skorlar[:5]


def _maskeli(values: list[str]) -> list[str]:
    return [mask(value) or "****" for value in values]


def _ozet(row, principal: Principal) -> dict:
    gizli = row["tur"] == "GERCEK" and not principal.has("KVKK_SORUMLUSU")
    return {
        "aday_id": row["id"],
        "mdorm_id": row["mdorm_id"],
        "tur": row["tur"],
        "resmi_unvan": None if gizli else row["resmi_unvan"],
        "unvan_aday": None if gizli else row["unvan_aday"],
        "vkn": _maskeli(list(row["vkn_aday"] or [])),
        "mersis": _maskeli(list(row["mersis_aday"] or [])),
        "yontem": row["yontem"],
        "guven": row["guven"],
        "sonuc": row["sonuc"],
        "contract_id": row["contract_id"],
        "karar_zamani": row["karar_zamani"].isoformat() if row["karar_zamani"] else None,
        "durum": row["durum"],
        "eksik_kimlik": row["eksik_kimlik"],
        "esik": None,
    }


def _satir(session: Session, aday_id: str):
    return session.execute(text("SELECT * FROM altin_aday WHERE id = :id"), {"id": aday_id}).mappings().one_or_none()


def kaydet(session: Session, principal: Principal, body: dict, idem_header: str | None, now: datetime) -> dict:
    if not principal.has("CLM_ADAY_GONDEREN"):
        raise MdormError("YETKI", "Adayı yalnız CLM_ADAY_GONDEREN gönderir.", 403)
    govde = govde_oku(body)
    sektor, firma = _tek_kapsam(principal, body)
    anahtar = _idem_anahtar(sektor, firma, govde["contract_id"], govde["organization_id"])
    if idem_header != anahtar:
        raise MdormError("IDEMPOTENCY", "Idempotency-Key kapsam, sözleşme ve organizasyon kimliğidir.", 400)
    ozet = sha256_text(canonical(govde))
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:anahtar))"), {"anahtar": anahtar})
    var = session.execute(
        text("SELECT id, govde_ozet, durum, sonuc, eksik_kimlik FROM altin_aday WHERE idem_anahtar = :anahtar AND sonuc <> 'RED'"),
        {"anahtar": anahtar},
    ).mappings().one_or_none()
    if var is not None:
        if var["govde_ozet"] != ozet:
            raise MdormError("IDEMPOTENCY_CATISMA", "Aynı sözleşme ve organizasyon farklı gövdeyle kullanılamaz.", 409)
        return {
            "status": 200,
            "replay": True,
            "govde": {"aday_id": var["id"], "durum": var["durum"], "sonuc": var["sonuc"], "eksik_kimlik": var["eksik_kimlik"]},
        }
    aday_id = _new_id()
    durum = "EKSIK_KIMLIK" if govde["eksik_kimlik"] else "BEKLIYOR"
    try:
        session.execute(
            text(
                """
                INSERT INTO altin_aday (
                  id, kaynak, contract_id, organization_id, tur, unvan_aday,
                  vkn_aday, mersis_aday, tckn_aday, kaynak_turu, teyit_gerekli,
                  cari_eslesme_var, eksik_kimlik, durum, sonuc, scope_sektor, scope_firma,
                  talep_eden, esik, olusturma, guncelleme, idem_anahtar, govde_ozet
                ) VALUES (
                  :id, :kaynak, :contract_id, :organization_id, :tur, :unvan,
                  :vkn, :mersis, :tckn, :kaynak_turu, true,
                  :cari, :eksik, :durum, 'BEKLIYOR', :sektor, :firma,
                  :talep, NULL, :now, :now, :anahtar, :ozet
                )
                """
            ),
            {
                "id": aday_id,
                "kaynak": govde["kaynak"],
                "contract_id": govde["contract_id"],
                "organization_id": govde["organization_id"],
                "tur": govde["tur"],
                "unvan": govde["unvan_aday"],
                "vkn": govde["vkn_aday"],
                "mersis": govde["mersis_aday"],
                "tckn": govde["tckn_aday"],
                "kaynak_turu": govde["kaynak_turu"],
                "cari": govde["cari_eslesme_var"],
                "eksik": govde["eksik_kimlik"],
                "durum": durum,
                "sektor": sektor,
                "firma": firma,
                "talep": principal.sub,
                "now": now,
                "anahtar": anahtar,
                "ozet": ozet,
            },
        )
    except IntegrityError as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "ALTIN_ADAY_ALINDI", f"altin-aday:{aday_id}", {"tur": govde["tur"], "contract_id": govde["contract_id"], "durum": durum}, now)
    return {"status": 202, "replay": False, "govde": {"aday_id": aday_id, "durum": durum, "sonuc": "BEKLIYOR", "eksik_kimlik": govde["eksik_kimlik"]}}


def liste(session: Session, principal: Principal, durum: str | None) -> dict:
    if not principal_pairs(principal):
        raise MdormError("KAPSAM", "Boş kapsam aday görmez.", 403)
    if durum is not None and durum not in {"BEKLIYOR", "ONERI", "EKSIK_KIMLIK", "YENI", "BAGLANDI", "RED"}:
        raise MdormError("BICIM", "Durum tanınmıyor.", 422)
    rows = session.execute(text("SELECT * FROM altin_aday ORDER BY guncelleme DESC")).mappings()
    kayitlar = []
    for row in rows:
        if not _gorur(principal, row["scope_sektor"], row["scope_firma"], row["tur"]):
            continue
        if durum and row["durum"] != durum and row["sonuc"] != durum:
            continue
        kayitlar.append(_ozet(row, principal))
    return {"kayitlar": kayitlar}


def getir(session: Session, principal: Principal, aday_id: str) -> dict:
    if not principal_pairs(principal):
        raise MdormError("KAPSAM", "Boş kapsam aday görmez.", 403)
    row = _satir(session, aday_id)
    if row is None or not _gorur(principal, row["scope_sektor"], row["scope_firma"], row["tur"]):
        raise MdormError("YOK", "Aday yok.", 404)
    govde = {
        "tur": row["tur"],
        "unvan_aday": row["unvan_aday"],
        "vkn_aday": list(row["vkn_aday"] or []),
        "mersis_aday": list(row["mersis_aday"] or []),
        "tckn_aday": list(row["tckn_aday"] or []),
    }
    ozet = _ozet(row, principal)
    if row["tur"] != "GERCEK" or principal.has("KVKK_SORUMLUSU"):
        ozet["unvan_aday"] = None if row["tur"] == "GERCEK" and not principal.has("KVKK_SORUMLUSU") else row["unvan_aday"]
    ozet["tam_eslesme"] = _tam_eslesme(session, govde, principal)
    ozet["unvan_skor"] = _unvan_skor(session, govde, principal)
    ozet["esik"] = None
    return ozet


def sonuclar(session: Session, principal: Principal, since: str | None) -> dict:
    if not principal_pairs(principal):
        raise MdormError("KAPSAM", "Boş kapsam sonuç görmez.", 403)
    sinir = None
    if since:
        try:
            sinir = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError as exc:
            raise MdormError("BICIM", "Güncelleme sınırı tarih olmalıdır.", 422) from exc
        if sinir.tzinfo is None:
            sinir = sinir.replace(tzinfo=timezone.utc)
    rows = session.execute(text("SELECT * FROM altin_aday ORDER BY guncelleme DESC")).mappings()
    kayitlar = []
    for row in rows:
        if not _gorur(principal, row["scope_sektor"], row["scope_firma"], row["tur"]):
            continue
        if sinir is not None and row["guncelleme"] <= sinir:
            continue
        kayitlar.append(_ozet(row, principal))
    return {"kayitlar": kayitlar}


def _rol_oneri(principal: Principal, tur: str) -> None:
    if tur == "GERCEK":
        if not principal.has("KVKK_SORUMLUSU"):
            raise MdormError("YETKI", "Gerçek kişi adayını yalnız KVKK rolü inceler.", 403)
        return
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Öneriyi veri sorumlusu yazar.", 403)


def _rol_onay(principal: Principal, tur: str) -> None:
    if tur == "GERCEK":
        if not principal.has("KVKK_SORUMLUSU"):
            raise MdormError("YETKI", "Gerçek kişi kararını yalnız KVKK rolü verir.", 403)
        return
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Onayı ana veri birimi verir.", 403)


def _istek(session: Session, principal: Principal) -> None:
    import hashlib
    import hmac
    import secrets
    import time

    from mdorm.config import get_settings, komut_bilet
    from mdorm.jsonutil import canonical

    bilet = komut_bilet()
    if not bilet:
        bilet = get_settings().karar_bilet or ""
    govde = canonical(
        {
            "actor": principal.sub,
            "nonce": secrets.token_hex(16),
            "pozisyon": principal.position_code,
            "roller": sorted(principal.roles),
            "zaman": int(time.time()),
        }
    )
    imza = hmac.new(bilet.encode("utf-8"), govde.encode("utf-8"), hashlib.sha256).hexdigest()
    session.execute(text("SELECT mdorm_istek_ac(:govde, :imza)"), {"govde": govde, "imza": imza})


def oneri_yaz(session: Session, principal: Principal, aday_id: str, body: dict, now: datetime) -> dict:
    if not isinstance(body, dict):
        raise MdormError("BICIM", "Gövde eksik.", 422)
    if "esik" in body:
        raise MdormError("ESIK", "Eşik çağrıda verilmez; 14.12.2026 kararındaki eşikler kullanılır.", 422)
    yontem = body.get("yontem")
    if yontem not in _YONTEM:
        raise MdormError("BICIM", "Gövde eksik.", 422)
    row = _satir(session, aday_id)
    if row is None or not _gorur(principal, row["scope_sektor"], row["scope_firma"], row["tur"]):
        raise MdormError("YOK", "Aday yok.", 404)
    if not list(row["scope_sektor"] or []) or not list(row["scope_firma"] or []):
        raise MdormError("KAPSAM", "Boş kapsam aday gönderemez.", 403)
    _rol_oneri(principal, row["tur"])
    if row["sonuc"] != "BEKLIYOR" or row["durum"] == "ONERI":
        raise MdormError("CELISKI", "Aday öneriye açık değil.", 409)
    if row["eksik_kimlik"] and yontem != "RED":
        raise MdormError("EKSIK_KIMLIK", "Eksik kimlik yeni kayda veya bağa gitmez.", 409)
    hedef = body.get("mdorm_id")
    if yontem == "BAGLA":
        if not isinstance(hedef, str) or not hedef.strip():
            raise MdormError("BICIM", "Bağlanacak kayıt yok.", 422)
        _parti_uygun(session, principal, row, hedef.strip())
        hedef = hedef.strip()
    else:
        hedef = None
    try:
        _istek(session, principal)
        session.execute(
            text("SELECT mdorm_altin_oneri(:aday, :yontem, :mdorm, :now)"),
            {"aday": aday_id, "yontem": yontem, "mdorm": hedef or "", "now": now},
        )
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "ALTIN_ADAY_ONERI", f"altin-aday:{aday_id}", {"yontem": yontem, "tur": row["tur"]}, now)
    return {"aday_id": aday_id, "durum": "ONERI", "yontem": yontem}


def _parti_uygun(session: Session, principal: Principal, row, mdorm_id: str) -> dict:
    party = session.execute(
        text("SELECT id, party_type, title_raw, scope_sektor, scope_firma, status FROM party WHERE id = :id"),
        {"id": mdorm_id},
    ).mappings().one_or_none()
    if party is None or party["status"] != "AKTIF" or not can_see(principal, party["scope_sektor"], party["scope_firma"]):
        raise MdormError("YOK", "Bağlanacak kayıt yok.", 404)
    if party["party_type"] != row["tur"]:
        raise MdormError("ESLESME", "Kayıt türü adayla aynı değil.", 409)
    for kind, values in (("VKN", list(row["vkn_aday"] or [])), ("MERSIS", list(row["mersis_aday"] or []))):
        if not values:
            continue
        mevcut = session.execute(
            text(
                """
                SELECT id_value FROM party_identifier
                WHERE party_id = :id AND id_type = :tur AND active
                """
            ),
            {"id": mdorm_id, "tur": kind},
        ).scalars().all()
        if mevcut and set(mevcut).isdisjoint(values):
            raise MdormError("ESLESME", "Kimlik mevcut kayıtla çakışıyor.", 409)
    return party


def _kimlik_ekle(session: Session, party_id: str, govde_tur: str, values: list[str], kind: str) -> None:
    for value in values:
        if kind == "TCKN" and re.fullmatch(r"\d{5}", value):
            continue
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:anahtar))"), {"anahtar": f"{kind}:{value}"})
        var = session.execute(
            text(
                """
                SELECT 1 FROM party_identifier
                WHERE id_type = :tur AND id_value = :deger AND active
                """
            ),
            {"tur": kind, "deger": value},
        ).first()
        if var is not None:
            raise MdormError("ACILAMADI", "Yeni kayıt açılamadı.", 409)
        try:
            session.execute(
                text(
                    """
                    INSERT INTO party_identifier (party_id, id_type, id_value, country, active)
                    VALUES (:party, :tur, :deger, 'TR', true)
                    """
                ),
                {"party": party_id, "tur": kind, "deger": value},
            )
        except IntegrityError as exc:
            raise MdormError("ACILAMADI", "Yeni kayıt açılamadı.", 409) from exc


def _parti_ac(session: Session, principal: Principal, row, now: datetime, *, kaynak_notu: str = "CLM altın aday", neden: str = "CLM altın aday onayı", kod: str | None = None) -> str:
    party_id = _new_id()
    code = kod or _next_code(session)
    title = row["unvan_aday"]
    data_class = "KISISEL" if row["tur"] == "GERCEK" else "IC"
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
              status, version, data_class, scope_firma, scope_sektor, scope_note, source,
              valid_from, valid_to, recorded_at, requested_by, requested_by_position,
              approved_by, approved_by_position
            ) VALUES (
              :id, :code, :tur, :title, :norm, 'TR', NULL, :grup,
              'AKTIF', 1, :sinif, :firma, :sektor, :not, 'DIS_KAYNAK',
              :gun, NULL, :now, :isteyen, :isteyen_poz, :onay, :onay_poz
            )
            """
        ),
        {
            "id": party_id,
            "code": code,
            "tur": row["tur"],
            "title": title,
            "norm": normalize_title(title),
            "grup": _GRUP_ICI_NOTE,
            "sinif": data_class,
            "firma": list(row["scope_firma"]),
            "sektor": list(row["scope_sektor"]),
            "not": kaynak_notu,
            "gun": date.today(),
            "now": now,
            "isteyen": row["oneren"],
            "isteyen_poz": principal.position_code,
            "onay": principal.sub,
            "onay_poz": principal.position_code,
        },
    )
    _kimlik_ekle(session, party_id, row["tur"], list(row["vkn_aday"] or []), "VKN")
    _kimlik_ekle(session, party_id, row["tur"], list(row["mersis_aday"] or []), "MERSIS")
    _kimlik_ekle(session, party_id, row["tur"], list(row["tckn_aday"] or []), "TCKN")
    for sektor, firma in zip(list(row["scope_sektor"]), list(row["scope_firma"])):
        if len(str(sektor)) != 2 or str(sektor) == "tum":
            continue
        session.execute(
            text(
                """
                INSERT INTO party_company_link (party_id, firma_no, sektor, logo_clcard_code, logo_logicalref, status)
                VALUES (:party, :firma, :sektor, NULL, NULL, 'AKTIF')
                """
            ),
            {"party": party_id, "firma": firma, "sektor": sektor},
        )
    session.execute(
        text(
            """
            INSERT INTO entity_version (
              entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
              approved_by, approved_by_position, source, valid_from, recorded_at
            ) VALUES (
              'party', :id, 1, :snapshot, NULL, :neden, :isteyen, :isteyen_poz,
              :onay, :onay_poz, 'DIS_KAYNAK', :gun, :now
            )
            """
        ),
        {
            "id": party_id,
            "snapshot": Jsonb({"party_id": party_id, "code": code, "party_type": row["tur"], "version": 1}),
            "neden": neden,
            "isteyen": row["oneren"],
            "isteyen_poz": principal.position_code,
            "onay": principal.sub,
            "onay_poz": principal.position_code,
            "gun": date.today(),
            "now": now,
        },
    )
    return party_id


def _bagla(session: Session, principal: Principal, mdorm_id: str, row, now: datetime) -> None:
    _istek(session, principal)
    session.execute(
        text(
            """
            SELECT mdorm_sozlesme_bagla(:mdorm, :contract, :org, :aday, :now)
            """
        ),
        {"mdorm": mdorm_id, "contract": row["contract_id"], "org": row["organization_id"], "aday": row["id"], "now": now},
    )


def _mevcut_kayit(session: Session, principal: Principal, row) -> tuple[str, str] | None:
    govde = {
        "tur": row["tur"],
        "unvan_aday": row["unvan_aday"],
        "vkn_aday": list(row["vkn_aday"] or []),
        "mersis_aday": list(row["mersis_aday"] or []),
        "tckn_aday": list(row["tckn_aday"] or []),
    }
    tam = _tam_eslesme(session, govde, principal, (list(row["scope_sektor"] or []), list(row["scope_firma"] or [])))
    if not tam:
        return None
    return tam[0]["mdorm_id"], tam[0]["yontem"]


def onayla(session: Session, principal: Principal, aday_id: str, now: datetime, karar: str | None = None) -> dict:
    try:
        row = session.execute(
            text("SELECT * FROM altin_aday WHERE id = :id"),
            {"id": aday_id},
        ).mappings().one_or_none()
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    if row is None or not _gorur(principal, row["scope_sektor"], row["scope_firma"], row["tur"]):
        raise MdormError("YOK", "Aday yok.", 404)
    if not list(row["scope_sektor"] or []) or not list(row["scope_firma"] or []):
        raise MdormError("KAPSAM", "Boş kapsam aday gönderemez.", 403)
    if row["sonuc"] != "BEKLIYOR" or row["durum"] != "ONERI" or not row["oneren"] or not row["oneri_yontem"]:
        raise MdormError("CELISKI", "Aday onayda değil.", 409)
    if principal.sub == row["oneren"] or principal.sub == row["talep_eden"]:
        raise MdormError("DORT_GOZ", "Öneren onaylayamaz.", 403)
    _rol_onay(principal, row["tur"])
    if row["eksik_kimlik"] and row["oneri_yontem"] != "RED":
        raise MdormError("EKSIK_KIMLIK", "Eksik kimlik yeni kayda veya bağa gitmez.", 409)
    yontem = row["oneri_yontem"]
    mdorm_id = row["oneri_mdorm_id"]
    guven = None
    resmi = None
    try:
        if karar == "RED":
            sonuc = "RED"
            yontem = "RED"
        elif yontem == "RED":
            raise MdormError("BICIM", "RED önerisi yalnız RED kararla kapanır.", 422)
        else:
            _kilit_kimlik(session, {"vkn_aday": list(row["vkn_aday"] or []), "mersis_aday": list(row["mersis_aday"] or []), "tckn_aday": list(row["tckn_aday"] or [])})
            if yontem == "BAGLA":
                party = _parti_uygun(session, principal, row, mdorm_id)
                resmi = party["title_raw"] if row["tur"] != "GERCEK" or principal.has("KVKK_SORUMLUSU") else None
                sonuc = "BAGLANDI"
                uygulanan = "BAGLA"
            else:
                if _mevcut_kayit(session, principal, row) is not None:
                    raise MdormError("ACILAMADI", "Yeni kayıt açılamadı.", 409)
                mdorm_id = _parti_ac(session, principal, row, now)
                sonuc = "YENI"
                uygulanan = "YENI"
                resmi = row["unvan_aday"] if row["tur"] != "GERCEK" else None
            yontem = uygulanan
        if row["contract_id"] and sonuc in {"YENI", "BAGLANDI"}:
            kart_satir = session.execute(
                text("SELECT approved_by, status FROM contract_card WHERE id = :id"),
                {"id": row["contract_id"]},
            ).one_or_none()
            if kart_satir is not None and (kart_satir.approved_by is None or kart_satir.status == "TASLAK"):
                raise MdormError("KART", "Onaysız sözleşme kartı tarafı bağlamış gibi gösterilmez.", 409)
        if guven is None and sonuc == "BAGLANDI" and row["oneri_yontem"] == "YENI":
            guven = "TAM"
        uygulanan_yontem = "RED" if sonuc == "RED" else yontem
        unvan = "" if sonuc == "RED" else (resmi if resmi is not None else row["unvan_aday"])
        if row["tur"] == "GERCEK" and not principal.has("KVKK_SORUMLUSU"):
            unvan = ""
        _istek(session, principal)
        session.execute(
            text("SELECT mdorm_altin_onay(:aday, :now, :sonuc, :mdorm, :unvan, :yontem, :guven, :karar)"),
            {
                "aday": aday_id,
                "now": now,
                "sonuc": sonuc,
                "mdorm": "" if sonuc == "RED" or not mdorm_id else mdorm_id,
                "unvan": unvan or "",
                "yontem": uygulanan_yontem,
                "guven": guven or "",
                "karar": "RED" if karar == "RED" else "ONAY",
            },
        )
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    if sonuc == "YENI" and mdorm_id and row["contract_id"]:
        ad = session.execute(
            text("SELECT aktivasyon_aday_id FROM contract_card WHERE id = :id"),
            {"id": row["contract_id"]},
        ).scalar()
        if ad is not None:
            if ad != aday_id:
                raise MdormError("AKTIVASYON", "Kart bu adayı adlandırmıyor.", 403)
            try:
                session.execute(
                    text("SELECT mdorm_kart_aday_bagla(:kart, :aday, :party)"),
                    {"kart": row["contract_id"], "aday": aday_id, "party": mdorm_id},
                )
            except DBAPIError as exc:
                mesaj = str(getattr(exc, "orig", exc))
                if "aktivasyon sozlesme" in mesaj or "kart yazilamaz" in mesaj:
                    raise MdormError("AKTIVASYON", "Kart bu adayı adlandırmıyor.", 409) from exc
                raise
    if sonuc in {"YENI", "BAGLANDI"} and mdorm_id and row["contract_id"]:
        _bagla(session, principal, mdorm_id, row, now)
        kart = session.execute(
            text(
                """
                SELECT 1 FROM contract_card
                WHERE id = :sozlesme AND approved_by IS NOT NULL AND status <> 'TASLAK'
                """
            ),
            {"sozlesme": row["contract_id"]},
        ).scalar()
        if kart:
            from mdorm.ilerleme import clm_onay_aktiflestir

            clm_onay_aktiflestir(session, principal, mdorm_id, row["contract_id"], now)
    _audit(
        session,
        principal,
        "ALTIN_ADAY_KARAR",
        f"altin-aday:{aday_id}",
        {"sonuc": sonuc, "yontem": "RED" if sonuc == "RED" else yontem, "tur": row["tur"], "contract_id": row["contract_id"]},
        now,
    )
    return {"aday_id": aday_id, "sonuc": sonuc, "mdorm_id": None if sonuc == "RED" else mdorm_id, "yontem": "RED" if sonuc == "RED" else yontem, "guven": guven, "esik": None}


def _hiz(request: Request, principal: Principal) -> None:
    if not request.app.state.yazma_rate.allow(principal.sub):
        raise MdormError("HIZ", "Yazma hız sınırı aşıldı.", 429)


def _principal(request: Request) -> Principal:
    from mdorm.api import get_principal

    return get_principal(request)


@router.post("/altin-aday")
def post_aday(body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    sonuc = kaydet(session, principal, body, request.headers.get("idempotency-key"), utcnow())
    response = JSONResponse(sonuc["govde"], status_code=sonuc["status"])
    if sonuc["replay"]:
        response.headers["Idempotent-Replay"] = "true"
    return response


@router.get("/altin-aday")
def get_adaylar(request: Request, durum: str | None = None, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    return liste(session, principal, durum)


@router.get("/altin-aday/sonuclar")
def get_sonuclar(request: Request, guncellenme_sonrasi: str | None = None, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    return sonuclar(session, principal, guncellenme_sonrasi)


@router.get("/altin-aday/{aday_id}")
def get_aday(aday_id: str, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    return getir(session, principal, aday_id)


@router.post("/altin-aday/{aday_id}/oneri")
def post_oneri(aday_id: str, body: dict, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return oneri_yaz(session, principal, aday_id, body, utcnow())


class OnayGovde(BaseModel):
    model_config = ConfigDict(extra="forbid")
    karar: Literal["ONAY", "RED"]


@router.post("/altin-aday/{aday_id}/onay")
def post_onay(aday_id: str, body: OnayGovde, request: Request, session: Session = Depends(get_session), principal: Principal = Depends(_principal)):
    _hiz(request, principal)
    return onayla(session, principal, aday_id, utcnow(), body.karar)


def _coz(blob: bytes, key: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if len(key) != 32 or len(blob) <= 12:
        raise MdormError("ANAHTAR", "Dosya açılmadı.", 422)
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], None)
    except Exception as exc:
        raise MdormError("ANAHTAR", "Dosya açılmadı.", 422) from exc


def _sifrele(plain: bytes, key: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if len(key) != 32:
        raise MdormError("ANAHTAR", "Dosya yazılmadı.", 422)
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plain, None)


def _anahtar(path: Path) -> bytes:
    from mdorm.backupcrypto import coz_anahtar

    try:
        return coz_anahtar(path.read_bytes())
    except Exception as exc:
        raise MdormError("ANAHTAR", "Anahtar açılmadı.", 422) from exc


def dpapi_current_user(blob: bytes) -> bytes:
    """Yerel çözme yoktur. Resmi açılış oturum sahibinin betiğindedir."""
    raise MdormError("DPAPI", "DPAPI CurrentUser yalnız oturum sahibinin betiğiyle açılır.", 422)


def _yan_dosyalar(dosya: Path) -> tuple[Path, Path]:
    name = dosya.name
    if not name.endswith(".csv.dpapi"):
        raise MdormError("BICIM", "Dosya adı csv.dpapi olmalıdır.", 422)
    ad = name[: -len(".csv.dpapi")]
    if not ad or ad.strip(".") == "":
        raise MdormError("BICIM", "Dosya adı csv.dpapi olmalıdır.", 422)
    return dosya.with_name(name + ".sha256"), dosya.with_name(ad + ".satir_sayisi")


def _sha_beklenen(path: Path) -> str:
    try:
        raw = path.read_text(encoding="ascii").strip().split()
    except UnicodeError as exc:
        raise MdormError("OZET", "Şifreli dosya özeti okunamadı. Satır yazılmadı.", 422) from exc
    if not raw or not re.fullmatch(r"[0-9a-fA-F]{64}", raw[0]):
        raise MdormError("OZET", "Şifreli dosya özeti okunamadı. Satır yazılmadı.", 422)
    return raw[0].lower()


def _satir_beklenen(path: Path) -> int:
    try:
        raw = path.read_text(encoding="ascii").strip()
    except UnicodeError as exc:
        raise MdormError("SATIR", "Satır sayısı okunamadı. Satır yazılmadı.", 422) from exc
    if not re.fullmatch(r"\d+", raw):
        raise MdormError("SATIR", "Satır sayısı okunamadı. Satır yazılmadı.", 422)
    return int(raw)


def _bool_hucre(value, default: bool) -> bool:
    if value is None or str(value).strip() == "":
        return default
    text = str(value).strip().casefold()
    if text in {"true", "1", "evet", "yes"}:
        return True
    if text in {"false", "0", "hayir", "hayır", "no"}:
        return False
    raise MdormError("BICIM", "Satır kabul edilmedi.", 422)


def _liste_hucre(value) -> list[str]:
    if value is None or str(value).strip() == "":
        return []
    return [part.strip() for part in re.split(r"[;|]", str(value)) if part.strip()]


def csv_kayitlari(plain: bytes) -> list[dict]:
    """Başlık ve satırlar. Düz metin diske yazılmaz. Şema tutmazsa kayıt dönmez."""
    try:
        text = plain.decode("utf-8-sig")
    except UnicodeError as exc:
        raise MdormError("BICIM", "Dosya gövdesi okunamadı. Satır yazılmadı.", 422) from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise MdormError("BICIM", "Başlık yok. Satır yazılmadı.", 422)
    alanlar = [str(name or "").strip().casefold() for name in reader.fieldnames]
    if any(not name or name not in _CSV_SUTUN for name in alanlar):
        raise MdormError("BICIM", "Sütun tanınmıyor. Satır yazılmadı.", 422)
    if any(name not in alanlar for name in _CSV_ZORUNLU):
        raise MdormError("BICIM", "Sütun eksik. Satır yazılmadı.", 422)
    kayitlar: list[dict] = []
    for ham in reader:
        if ham is None or all(not str(value or "").strip() for value in ham.values()):
            continue
        satir = {str(key or "").strip().casefold(): value for key, value in ham.items()}
        try:
            govde = govde_oku(
                {
                    "kaynak": (satir.get("kaynak") or "BP-CLM").strip() or "BP-CLM",
                    "kaynak_turu": (satir.get("kaynak_turu") or "OCR").strip() or "OCR",
                    "teyit_gerekli": _bool_hucre(satir.get("teyit_gerekli"), True),
                    "cari_eslesme_var": _bool_hucre(satir.get("cari_eslesme_var"), False),
                    "contract_id": satir.get("contract_id"),
                    "organization_id": satir.get("organization_id"),
                    "tur": satir.get("tur"),
                    "unvan_aday": satir.get("unvan_aday"),
                    "vkn_aday": _liste_hucre(satir.get("vkn_aday")),
                    "mersis_aday": _liste_hucre(satir.get("mersis_aday")),
                    "tckn_aday": _liste_hucre(satir.get("tckn_aday")),
                }
            )
        except MdormError as exc:
            raise MdormError(exc.kod, "Satır kabul edilmedi. Satır yazılmadı.", exc.status) from exc
        sektor = str(satir.get("sektor") or "").strip()
        firma = str(satir.get("firma") or "").strip()
        if not sektor or not firma:
            raise MdormError("KAPSAM", "Satır kapsamı boş. Satır yazılmadı.", 403)
        govde["sektor"] = sektor
        govde["firma"] = firma
        kayitlar.append(govde)
    return kayitlar


def _kapsam_kodu(session: Session, sektor: str, firma: str) -> None:
    sektor_var = session.execute(text("SELECT 1 FROM ref_sector WHERE code = :kod"), {"kod": sektor}).one_or_none()
    firma_var = session.execute(text("SELECT 1 FROM ref_logo_firm WHERE firma_no = :kod"), {"kod": firma}).one_or_none()
    if sektor_var is None or firma_var is None:
        raise MdormError("BICIM", "Satır kabul edilmedi. Satır yazılmadı.", 422)


def _yaz_kayitlar(session: Session, kayitlar: list[dict], ozet: str, now: datetime) -> dict:
    for govde in kayitlar:
        _kapsam_kodu(session, govde["sektor"], govde["firma"])
    yeni = 0
    for govde in kayitlar:
        principal = Principal(
            "ice-aktar",
            "POZ-ICE-AKTAR",
            "İçe aktarma",
            ("CLM_ADAY_GONDEREN",),
            (govde["sektor"],),
            (govde["firma"],),
        )
        anahtar = _idem_anahtar([govde["sektor"]], [govde["firma"]], govde["contract_id"], govde["organization_id"])
        sonuc = kaydet(session, principal, govde, anahtar, now)
        if not sonuc["replay"]:
            yeni += 1
    if kayitlar:
        _audit(
            session,
            Principal("ice-aktar", "POZ-ICE-AKTAR", "İçe aktarma", ("CLM_ADAY_GONDEREN",), (kayitlar[0]["sektor"],), (kayitlar[0]["firma"],)),
            "ALTIN_ADAY_ICE",
            "altin-aday:ice",
            {"adet": len(kayitlar), "yeni": yeni, "sha256": ozet},
            now,
        )
    return {"adet": len(kayitlar), "yeni": yeni, "ozet": ozet}


def csv_kayit_say(plain: bytes) -> int:
    try:
        text = plain.decode("utf-8-sig")
    except UnicodeError as exc:
        raise MdormError("BICIM", "Dosya gövdesi okunamadı. Satır yazılmadı.", 422) from exc
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return 0
    return sum(1 for row in rows[1:] if any(str(cell).strip() for cell in row))


def ice_csv(session: Session, plain: bytes, ozet: str, satir: int, now: datetime) -> dict:
    if csv_kayit_say(plain) != satir:
        raise MdormError("SATIR", "Satır sayısı uyuşmuyor. Satır yazılmadı.", 422)
    return _yaz_kayitlar(session, csv_kayitlari(plain), ozet, now)


def ice_dpapi_dosya(session: Session, dosya: Path, now: datetime, cozucu=None) -> dict:
    """Özet, çözme, satır sayısı, şema. Biri tutmazsa hiç satır yazılmaz."""
    reddet_reparse_zinciri(dosya)
    ozet_yol, satir_yol = _yan_dosyalar(dosya)
    for yol in (dosya, ozet_yol, satir_yol):
        reddet_reparse_zinciri(yol)
        if not yol.is_file():
            raise MdormError("YOK", "İçe aktarma dosyası eksik. Satır yazılmadı.", 422)
        if not access_is_private(yol):
            raise MdormError("ACL", "Dosya yalnız sahibi tarafından okunabilir.", 403)
    beklenen = _sha_beklenen(ozet_yol)
    beklenen_satir = _satir_beklenen(satir_yol)
    blob = dosya.read_bytes()
    gercek = hashlib.sha256(blob).hexdigest()
    if gercek != beklenen:
        raise MdormError("OZET", "Şifreli dosya özeti uyuşmuyor. Satır yazılmadı.", 422)
    acici = cozucu or dpapi_current_user
    try:
        plain = acici(blob)
    except MdormError:
        raise
    except Exception as exc:
        raise MdormError("DPAPI", "DPAPI CurrentUser çözülemedi. Satır yazılmadı.", 422) from exc
    return ice_csv(session, plain, gercek, beklenen_satir, now)


def disa_yaz(session: Session, cikti: Path, anahtar: Path) -> dict:
    if not anahtar.is_file():
        raise MdormError("ANAHTAR", "Anahtar yok.", 422)
    reddet_reparse_zinciri(cikti.parent)
    reddet_reparse_zinciri(anahtar)
    if cikti.exists() or not access_is_private(anahtar):
        raise MdormError("ACL", "Dışa aktarım yazılmadı.", 403)
    import json

    rows = session.execute(text("SELECT * FROM altin_aday WHERE sonuc IN ('YENI', 'BAGLANDI') ORDER BY guncelleme")).mappings()
    kayitlar = []
    for row in rows:
        kayitlar.append(
            {
                "mdorm_id": row["mdorm_id"],
                "tur": row["tur"],
                "resmi_unvan": None if row["tur"] == "GERCEK" else row["resmi_unvan"],
                "vkn": list(row["vkn_aday"] or []),
                "mersis": list(row["mersis_aday"] or []),
                "tckn": [] if row["tur"] == "GERCEK" else list(row["tckn_aday"] or []),
                "yontem": row["yontem"],
                "guven": row["guven"],
                "sonuc": row["sonuc"],
                "contract_id": row["contract_id"],
                "karar_zamani": row["karar_zamani"].isoformat() if row["karar_zamani"] else None,
            }
        )
    blob = _sifrele(json.dumps({"kayitlar": kayitlar}, ensure_ascii=False).encode("utf-8"), _anahtar(anahtar))
    cikti.write_bytes(blob)
    from mdorm.dosya_acl import protect_private

    protect_private(cikti)
    return {"adet": len(kayitlar), "ozet": hashlib.sha256(blob).hexdigest()}
