"""İlerleyen altın kayıt. Eşik veridir. Kimlik günlükte ve yanıtta düz yazılmaz."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.party import _GRUP_ICI_NOTE, _new_id, _next_code
from mdorm.present import mask
from mdorm.scope import principal_pairs, scope_matches
from mdorm.security import Principal
from mdorm.turkish import normalize_title
from mdorm.validators import iban_gecerli, kimlik_dogrula

log = logging.getLogger("mdorm.ilerleme")

DURUMLAR = frozenset({"aday", "dogrulanmamis_aday", "aktif", "askida", "pasif"})
KANALLAR = frozenset({"perakende", "servis", "akaryakit", "muayene"})
ERP_ISLEMLER = frozenset({"cari_kart_acma", "fatura", "odeme"})
TEKLIF = "teklif"
ISLEMLER = ERP_ISLEMLER | {TEKLIF}
AKTIF_KAYNAK = "clm_altin_onay"
TIP_AKTIF = "com.koyuncu.mdorm.taraf.aktiflesti"
TIP_GUNCEL = "com.koyuncu.mdorm.taraf.guncellendi"
TIP_ASKI = "com.koyuncu.mdorm.taraf.askiya_alindi"
TIP_IZLEME = "com.koyuncu.mdorm.taraf.izleme_uyarisi"


def _gun(now: datetime) -> date:
    return now.astimezone(timezone.utc).date()


def ozet_kimlik(value: str) -> str:
    text_value = re.sub(r"\s+", "", value or "")
    if len(text_value) <= 2:
        return "****"
    return "****" + text_value[-2:]


def _steward(principal: Principal) -> None:
    if not principal.has("VERI_YONETIMI"):
        raise MdormError("YETKI", "Bu işlem Veri Yönetimi rolündedir.", 403)


def _cevir(exc: BaseException) -> None:
    mesaj = str(getattr(exc, "orig", exc))
    if "gecis yok" in mesaj:
        raise MdormError("GECIS", "Bu yaşam geçişi kapalı.", 409) from exc
    if "aktivasyon clm" in mesaj or "aktivasyon sozlesme" in mesaj or "aktivasyon onayci" in mesaj:
        raise MdormError("AKTIVASYON", "Aktiflik sözleşme bağı ve onaycı olmadan yazılmaz.", 403) from exc
    if "istisna onayci" in mesaj or "dayanak onayci" in mesaj:
        raise MdormError("DORT_GOZ", "Onaylayan öneren olamaz.", 403) from exc
    if "onayci yok" in mesaj or "istek yok" in mesaj:
        raise MdormError("ONAYCI", "Onaylayan kayıtlı kullanıcı değil.", 403) from exc
    if isinstance(exc, IntegrityError):
        raise MdormError("TEKILLIK", "Kayıt çakıştı.", 409) from exc
    return None


def _audit(session: Session, principal: Principal, action: str, ref: str, detail: dict, now: datetime) -> None:
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action=action, object_ref=ref, detail=detail)


def olay_koy(session: Session, olay_id: str, tip: str, konu: str, data: dict, now: datetime) -> None:
    from mdorm.altin_aday import _istek
    from mdorm.config import get_settings

    if get_settings().karar_bilet:
        _istek(session, Principal("sistem", "SISTEM", "sistem", ("VERI_PLATFORMU",), (), (), kaynak="sistem"))
    session.execute(
        text("SELECT mdorm_olay_koy(:id, :tip, :konu, :govde, :now)"),
        {"id": olay_id, "tip": tip, "konu": konu, "govde": Jsonb(data), "now": now},
    )


_OPS = frozenset({"BT_YONETICISI", "VERI_PLATFORMU"})
_OKUMA = frozenset({"VERI_YONETIMI", "VERI_SORUMLUSU", "ANA_VERI_BIRIMI", "BT_YONETICISI", "VERI_PLATFORMU", "IC_DENETIM", "KVKK_SORUMLUSU", "FINANS", "KURAL_SAHIBI", "BAGIMSIZ_GOZDEN_GECIREN", "HUKUK", "CLM_OKUYUCU"})
_FINANS = frozenset({"VERI_YONETIMI", "BT_YONETICISI", "VERI_PLATFORMU", "FINANS"})


def _oku(principal: Principal) -> None:
    if not any(principal.has(rol) for rol in _OKUMA):
        raise MdormError("YETKI", "Bu okuma rolü yok.", 403)


def _finans(principal: Principal) -> bool:
    return any(principal.has(rol) for rol in _FINANS)


def _ops(principal: Principal) -> None:
    if not any(principal.has(rol) for rol in _OPS):
        raise MdormError("YETKI", "Dağıtım ve izleme yalnız işletim rolündedir.", 403)


def _parti_var(session: Session, party_id: str):
    row = session.execute(
        text("SELECT id, scope_sektor, scope_firma, party_type, recorded_at FROM party WHERE id = :id"),
        {"id": party_id},
    ).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "Taraf yok.", 404)
    return row


def _kapsam(session: Session, principal: Principal, party_id: str):
    row = _parti_var(session, party_id)
    if not principal_pairs(principal) or not scope_matches(principal, row["scope_sektor"], row["scope_firma"]):
        raise MdormError("KAPSAM", "Bu kapsamda işlem yok.", 403)
    return row


def _firmalar(principal: Principal) -> set[str] | None:
    pairs = principal_pairs(principal)
    if any(firma == "tum" for _sektor, firma in pairs):
        return None
    return {firma for _sektor, firma in pairs}


def durum_oku(session: Session, party_id: str) -> str | None:
    row = session.execute(text("SELECT durum FROM altin_yasam WHERE party_id = :id"), {"id": party_id}).scalar()
    return str(row) if row else None


def _iz_kaynak(principal: Principal, kaynak: str) -> str:
    if kaynak == "clm_altin_onay":
        return "clm"
    izin = {"oturum", "oidc", "sistem", "goc", "clm", "esleme"}
    if kaynak in izin:
        return kaynak
    gelen = getattr(principal, "kaynak", "oturum")
    return gelen if gelen in izin else "oturum"


def _istek_kur(session: Session, principal: Principal) -> None:
    from mdorm.altin_aday import _istek

    _istek(session, principal)


def gec(session: Session, party_id: str, yeni: str, principal: Principal, neden: str, kaynak: str, now: datetime) -> str:
    if yeni not in DURUMLAR:
        raise MdormError("BICIM", "Yaşam durumu tanınmıyor.", 422)
    if not neden.strip():
        raise MdormError("BICIM", "Gerekçe zorunludur.", 422)
    _parti_var(session, party_id)
    mevcut = durum_oku(session, party_id)
    if mevcut == yeni:
        return yeni
    try:
        _istek_kur(session, principal)
        onceki = session.execute(
            text(
                """
                SELECT mdorm_yasam_gec(:party, :yeni, :aktor, :pozisyon, :neden, :kaynak, :id, :zaman)
                """
            ),
            {
                "party": party_id,
                "yeni": yeni,
                "aktor": principal.sub,
                "pozisyon": principal.position_code,
                "neden": neden.strip()[:200],
                "kaynak": _iz_kaynak(principal, kaynak),
                "id": _new_id(),
                "zaman": now,
            },
        ).scalar()
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "ALTIN_YASAM", f"party:{party_id}", {"onceki": onceki, "yeni": yeni, "kaynak": kaynak}, now)
    log.info("yasam party=%s durum=%s kaynak=%s", party_id, yeni, kaynak)
    return str(onceki)


def clm_onay_aktiflestir(session: Session, principal: Principal, party_id: str, contract_id: str, now: datetime) -> None:
    if not party_id or not contract_id:
        raise MdormError("AKTIVASYON", "Aktiflik sözleşme bağı olmadan yazılmaz.", 403)
    kart = session.execute(
        text(
            """
            SELECT 1 FROM contract_card
            WHERE id = :sozlesme AND approved_by IS NOT NULL AND status <> 'TASLAK'
            """
        ),
        {"sozlesme": contract_id},
    ).scalar()
    bag = session.execute(
        text("SELECT 1 FROM altin_sozlesme WHERE mdorm_id = :party AND contract_id = :sozlesme"),
        {"party": party_id, "sozlesme": contract_id},
    ).scalar()
    if not kart or not bag:
        raise MdormError("AKTIVASYON", "Aktiflik sözleşme bağı olmadan yazılmaz.", 403)
    if durum_oku(session, party_id) == "aktif":
        return
    gec(session, party_id, "aktif", principal, "CLM sozlesme onayi", AKTIF_KAYNAK, now)


def kapi_karari(
    session: Session,
    party_id: str,
    islem: str,
    kanal: str,
    tutar: Decimal | None,
    para: str | None,
    sirket: str | None,
    now: datetime,
    principal: Principal | None = None,
) -> dict:
    if islem not in ISLEMLER:
        raise MdormError("BICIM", "İşlem türü tanınmıyor.", 422)
    if kanal and kanal not in KANALLAR:
        raise MdormError("BICIM", "Kanal tanınmıyor.", 422)
    if principal is not None:
        _oku(principal)
        _kapsam(session, principal, party_id)
        izin = _firmalar(principal)
        if sirket and izin is not None and sirket not in izin:
            raise MdormError("KAPSAM", "Bu şirket kodu kapsamda yok.", 403)
    else:
        _parti_var(session, party_id)
    durum = durum_oku(session, party_id)
    if durum is None:
        sonuc = {"uygun": False, "kod": "YOK_YASAM", "durum": None, "esik": None}
        _kapi_yaz(session, principal, party_id, islem, sonuc, now)
        return sonuc
    if islem == TEKLIF:
        uygun = durum in {"aday", "dogrulanmamis_aday", "aktif"}
        sonuc = {"uygun": uygun, "kod": "TEKLIF" if uygun else "DURUM", "durum": durum, "esik": None}
        _kapi_yaz(session, principal, party_id, islem, sonuc, now)
        return sonuc
    istisna = _istisna_sec(session, islem, kanal, tutar, para, sirket, _gun(now)) if durum == "aktif" else None
    if durum != "aktif":
        if _istisna_sec(session, islem, kanal, tutar, para, sirket, _gun(now)) is not None:
            log.info("istisna uygulanmadi party=%s islem=%s durum=%s", party_id, islem, durum)
        sonuc = {"uygun": False, "kod": "DURUM", "durum": durum, "esik": None}
        _kapi_yaz(session, principal, party_id, islem, sonuc, now)
        return sonuc
    if istisna is not None:
        sonuc = {"uygun": True, "kod": "ISTISNA", "durum": durum, "esik": str(istisna["tutar_esik"]), "kural_id": istisna["id"]}
        _kapi_yaz(session, principal, party_id, islem, sonuc, now)
        return sonuc
    sozlesme = session.execute(
        text("SELECT 1 FROM altin_sozlesme WHERE mdorm_id = :id LIMIT 1"),
        {"id": party_id},
    ).scalar()
    sonuc = {"uygun": bool(sozlesme), "kod": "SOZLESME" if sozlesme else "SOZLESME_YOK", "durum": durum, "esik": None}
    _kapi_yaz(session, principal, party_id, islem, sonuc, now)
    return sonuc


def _kapi_yaz(session: Session, principal: Principal | None, party_id: str, islem: str, sonuc: dict, now: datetime) -> None:
    if principal is None:
        return
    _audit(session, principal, "ISLEM_KAPI", f"party:{party_id}", {"islem": islem, "kod": sonuc["kod"], "uygun": sonuc["uygun"]}, now)


def _istisna_sec(session: Session, islem: str, kanal: str, tutar: Decimal | None, para: str | None, sirket: str | None, gun: date):
    if tutar is None or not para or not sirket or not kanal:
        return None
    return session.execute(
        text(
            """
            SELECT id, surum, tutar_esik, para_birimi
            FROM istisna_kural
            WHERE durum = 'YAYINDA'
              AND sirket_kodu = :sirket
              AND islem_turu = :islem
              AND kanal = :kanal
              AND para_birimi = :para
              AND tutar_esik IS NOT NULL
              AND tutar_esik >= :tutar
              AND gecerli_bas <= :gun
              AND gecerli_son >= :gun
            ORDER BY tutar_esik ASC, surum DESC, id ASC
            LIMIT 1
            """
        ),
        {"sirket": sirket, "islem": islem, "kanal": kanal, "para": para.upper(), "tutar": tutar, "gun": gun},
    ).mappings().one_or_none()


def aday_ac(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    _steward(principal)
    unvan = str(body.get("unvan") or "").strip()
    tur = str(body.get("tur") or "")
    sektor = str(body.get("sektor") or "")
    firma = str(body.get("firma") or "")
    if tur not in {"TUZEL", "GERCEK"} or len(unvan) < 3 or len(unvan) > 160 or len(sektor) != 2 or not firma:
        raise MdormError("BICIM", "Aday gövdesi eksik.", 422)
    party_id = _new_id()
    code = _next_code(session)
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
              status, version, data_class, scope_firma, scope_sektor, scope_note, source,
              valid_from, valid_to, recorded_at, requested_by, requested_by_position,
              approved_by, approved_by_position
            ) VALUES (
              :id, :code, :tur, :unvan, :norm, 'TR', NULL, :grup,
              'TASLAK', 1, :sinif, :firma, :sektor, :not, 'KULLANICI',
              :gun, NULL, :now, :isteyen, :poz, NULL, NULL
            )
            """
        ),
        {
            "id": party_id,
            "code": code,
            "tur": tur,
            "unvan": unvan,
            "norm": normalize_title(unvan),
            "grup": _GRUP_ICI_NOTE,
            "sinif": "KISISEL" if tur == "GERCEK" else "IC",
            "firma": [firma],
            "sektor": [sektor],
            "not": "Ilerleyen altin kayit",
            "gun": _gun(now),
            "now": now,
            "isteyen": principal.sub,
            "poz": principal.position_code,
        },
    )
    gec(session, party_id, "aday", principal, "Aday acildi", "steward", now)
    return {"koyuncu_global_id": party_id, "code": code, "durum": "aday"}


def yasam_oku(session: Session, principal: Principal, party_id: str, now: datetime) -> dict:
    _oku(principal)
    _kapsam(session, principal, party_id)
    _audit(session, principal, "YASAM_OKU", f"party:{party_id}", {}, now)
    return {"party_id": party_id, "durum": durum_oku(session, party_id)}


def yasam_iste(session: Session, principal: Principal, party_id: str, yeni: str, neden: str, now: datetime) -> dict:
    _steward(principal)
    _kapsam(session, principal, party_id)
    if yeni == "aktif":
        raise MdormError("AKTIVASYON", "Aktiflik yalnız CLM altın aday onayından gelir.", 403)
    try:
        gec(session, party_id, yeni, principal, neden, "steward", now)
    except MdormError:
        raise
    return {"party_id": party_id, "durum": durum_oku(session, party_id)}


def istisna_oner(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    _steward(principal)
    islem = str(body.get("islem_turu") or "")
    kanal = str(body.get("kanal") or "")
    sirket = str(body.get("sirket_kodu") or "").strip()
    if islem not in ERP_ISLEMLER or kanal not in KANALLAR or not sirket or len(sirket) > 32:
        raise MdormError("BICIM", "İstisna gövdesi eksik.", 422)
    if "tutar_esik" not in body or body.get("tutar_esik") is None:
        raise MdormError("BICIM", "Eşik veri olarak verilmelidir. Varsayılan yoktur.", 422)
    try:
        esik = Decimal(str(body["tutar_esik"]))
    except Exception as exc:
        raise MdormError("BICIM", "Eşik sayı olmalıdır.", 422) from exc
    if esik < 0:
        raise MdormError("BICIM", "Eşik negatif olamaz.", 422)
    para = str(body.get("para_birimi") or "").upper()
    if len(para) != 3:
        raise MdormError("BICIM", "Para birimi üç harftir.", 422)
    try:
        bas = date.fromisoformat(str(body.get("gecerli_bas")))
        son = date.fromisoformat(str(body.get("gecerli_son")))
    except ValueError as exc:
        raise MdormError("BICIM", "Geçerlilik tarihi eksik.", 422) from exc
    if son < bas:
        raise MdormError("BICIM", "Geçerlilik aralığı kapalı.", 422)
    kural_id = str(body.get("kural_id") or "").strip() or _new_id()
    surum = int(
        session.execute(text("SELECT COALESCE(MAX(surum), 0) + 1 FROM istisna_kural WHERE id = :id"), {"id": kural_id}).scalar()
    )
    session.execute(
        text(
            """
            INSERT INTO istisna_kural (
              id, surum, sirket_kodu, islem_turu, kanal, tutar_esik, para_birimi,
              gecerli_bas, gecerli_son, durum, oneren, onaylayan, olusturma
            ) VALUES (
              :id, :surum, :sirket, :islem, :kanal, :esik, :para,
              :bas, :son, 'ONAY_BEKLIYOR', :oneren, NULL, :now
            )
            """
        ),
        {
            "id": kural_id,
            "surum": surum,
            "sirket": sirket,
            "islem": islem,
            "kanal": kanal,
            "esik": esik,
            "para": para,
            "bas": bas,
            "son": son,
            "oneren": principal.sub,
            "now": now,
        },
    )
    _audit(session, principal, "ISTISNA_ONERI", f"istisna:{kural_id}", {"surum": surum, "islem": islem, "kanal": kanal}, now)
    return {"kural_id": kural_id, "surum": surum, "durum": "ONAY_BEKLIYOR"}


def istisna_onayla(session: Session, principal: Principal, kural_id: str, surum: int, now: datetime) -> dict:
    _steward(principal)
    row = session.execute(
        text("SELECT * FROM istisna_kural WHERE id = :id AND surum = :surum"),
        {"id": kural_id, "surum": surum},
    ).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "İstisna yok.", 404)
    if row["durum"] != "ONAY_BEKLIYOR":
        raise MdormError("CELISKI", "İstisna onayda değil.", 409)
    if principal.sub == row["oneren"]:
        raise MdormError("DORT_GOZ", "Öneren onaylayamaz.", 403)
    try:
        _istek_kur(session, principal)
        session.execute(
            text("SELECT mdorm_istisna_yayinla(:id, :surum, :onay)"),
            {"id": kural_id, "surum": surum, "onay": principal.sub},
        )
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "ISTISNA_ONAY", f"istisna:{kural_id}", {"surum": surum}, now)
    return {"kural_id": kural_id, "surum": surum, "durum": "YAYINDA"}


def sirket_yaz(session: Session, principal: Principal, party_id: str, body: dict, now: datetime) -> dict:
    _steward(principal)
    _kapsam(session, principal, party_id)
    kod = str(body.get("sirket_kodu") or "").strip()
    if not kod or len(kod) > 32:
        raise MdormError("BICIM", "Şirket kodu eksik.", 422)
    izin = _firmalar(principal)
    if izin is not None and kod not in izin:
        raise MdormError("KAPSAM", "Bu şirket kodu kapsamda yok.", 403)
    iban = str(body.get("iban") or "").replace(" ", "").upper()
    if iban and not iban_gecerli(iban):
        raise MdormError("BICIM", "IBAN geçersiz.", 422)
    vade = body.get("vade_gun")
    if vade is not None and (not isinstance(vade, int) or vade < 0 or vade > 3650):
        raise MdormError("BICIM", "Vade günü geçersiz.", 422)
    limit = body.get("kredi_limit")
    kayit = _new_id()
    session.execute(
        text(
            """
            INSERT INTO sirket_kodu (
              id, party_id, sirket_kodu, vade_gun, kredi_limit, para_birimi, iban, erp_hesap, durum, olusturan, olusturma
            ) VALUES (
              :id, :party, :kod, :vade, :limit, :para, :iban, :erp, 'aktif', :kim, :now
            )
            ON CONFLICT (party_id, sirket_kodu) DO UPDATE SET
              vade_gun = EXCLUDED.vade_gun,
              kredi_limit = EXCLUDED.kredi_limit,
              para_birimi = EXCLUDED.para_birimi,
              iban = EXCLUDED.iban,
              erp_hesap = EXCLUDED.erp_hesap
            """
        ),
        {
            "id": kayit,
            "party": party_id,
            "kod": kod,
            "vade": vade,
            "limit": None if limit is None else Decimal(str(limit)),
            "para": (str(body.get("para_birimi") or "").upper() or None),
            "iban": iban or None,
            "erp": (str(body.get("erp_hesap") or "")[:64] or None),
            "kim": principal.sub,
            "now": now,
        },
    )
    olay_koy(session, f"{party_id}:sirket:{kod}", TIP_GUNCEL, f"party:{party_id}", {"party_id": party_id, "sirket_kodu": kod}, now)
    _audit(session, principal, "SIRKET_KODU", f"party:{party_id}", {"sirket_kodu": kod}, now)
    return _sirket_govde(session, party_id, kod, principal)


def _sirket_govde(session: Session, party_id: str, kod: str, principal: Principal) -> dict:
    row = session.execute(
        text("SELECT * FROM sirket_kodu WHERE party_id = :id AND sirket_kodu = :kod"),
        {"id": party_id, "kod": kod},
    ).mappings().one()
    finans = _finans(principal)
    return {
        "koyuncu_global_id": party_id,
        "sirket_kodu": row["sirket_kodu"],
        "vade_gun": row["vade_gun"] if finans else None,
        "kredi_limit": None if not finans or row["kredi_limit"] is None else str(row["kredi_limit"]),
        "para_birimi": row["para_birimi"],
        "iban": mask(row["iban"]) if finans and row["iban"] else None,
        "erp_hesap": row["erp_hesap"] if finans else None,
        "durum": row["durum"],
    }


def sirket_liste(session: Session, principal: Principal, party_id: str, now: datetime) -> dict:
    _oku(principal)
    _kapsam(session, principal, party_id)
    izin = _firmalar(principal)
    rows = session.execute(text("SELECT sirket_kodu FROM sirket_kodu WHERE party_id = :id ORDER BY sirket_kodu"), {"id": party_id}).scalars()
    kayitlar = []
    for kod in rows:
        if izin is not None and kod not in izin:
            continue
        kayitlar.append(_sirket_govde(session, party_id, kod, principal))
    _audit(session, principal, "SIRKET_OKU", f"party:{party_id}", {"sayi": len(kayitlar)}, now)
    return {"koyuncu_global_id": party_id, "kayitlar": kayitlar}


def kimlik_bagla(session: Session, principal: Principal, tur: str, deger: str, now: datetime) -> dict:
    _steward(principal)
    if not principal_pairs(principal):
        raise MdormError("KAPSAM", "Boş kapsam işlem yapamaz.", 403)
    kimlik_dogrula(tur, deger, "TR")
    bulunan = session.execute(
        text(
            """
            SELECT party_id FROM party_identifier
            WHERE id_type = :tur AND id_value = :deger AND active AND country = 'TR'
            """
        ),
        {"tur": tur, "deger": deger},
    ).scalar()
    ozet = ozet_kimlik(deger)
    log.info("kimlik bagla tur=%s ozet=%s", tur, ozet)
    _audit(session, principal, "KIMLIK_BAGLA", "party:kimlik", {"tur": tur, "ozet": ozet, "bulundu": bool(bulunan)}, now)
    return {
        "koyuncu_global_id": bulunan,
        "bulundu": bool(bulunan),
        "kimlik_ozet": ozet_kimlik(deger),
        "tur": tur,
    }


def steward_ac(session: Session, principal: Principal, party_id: str, diger_party_id: str | None, neden: str, now: datetime) -> dict:
    _steward(principal)
    _kapsam(session, principal, party_id)
    if diger_party_id:
        if diger_party_id == party_id:
            raise MdormError("BICIM", "Taraf kendisiyle birleştirilmez.", 422)
        _kapsam(session, principal, diger_party_id)
    kayit = _new_id()
    session.execute(
        text(
            """
            INSERT INTO steward_eslesme (
              id, party_id, diger_party_id, durum, neden, olusturma, guncelleme
            ) VALUES (
              :id, :party, :diger, 'BEKLIYOR', :neden, :now, :now
            )
            """
        ),
        {"id": kayit, "party": party_id, "diger": diger_party_id, "neden": neden[:200], "now": now},
    )
    _audit(session, principal, "STEWARD_AC", f"steward:{kayit}", {"party_id": party_id}, now)
    return {"kayit_id": kayit, "durum": "BEKLIYOR"}


def _steward_satir(session: Session, kayit_id: str):
    row = session.execute(text("SELECT * FROM steward_eslesme WHERE id = :id"), {"id": kayit_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "Kuyruk kaydı yok.", 404)
    return row


def steward_sahiplen(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    _steward(principal)
    row = _steward_satir(session, kayit_id)
    if row["durum"] != "BEKLIYOR":
        raise MdormError("CELISKI", "Kayıt sahiplenilemez.", 409)
    session.execute(
        text("UPDATE steward_eslesme SET durum = 'SAHIP', sahip = :kim, guncelleme = :now WHERE id = :id"),
        {"kim": principal.sub, "now": now, "id": kayit_id},
    )
    _audit(session, principal, "STEWARD_SAHIP", f"steward:{kayit_id}", {}, now)
    return {"kayit_id": kayit_id, "durum": "SAHIP"}


def steward_birlestir(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    _steward(principal)
    row = _steward_satir(session, kayit_id)
    if row["durum"] != "SAHIP" or row["sahip"] != principal.sub:
        raise MdormError("CELISKI", "Birleştirme önerisi sahibi ister.", 409)
    if not row["diger_party_id"]:
        raise MdormError("BICIM", "Birleştirme ikinci taraf ister.", 422)
    if row["diger_party_id"] == row["party_id"]:
        raise MdormError("BICIM", "Taraf kendisiyle birleştirilmez.", 422)
    session.execute(
        text(
            """
            UPDATE steward_eslesme
            SET durum = 'ONAY_BEKLIYOR', oneren = :kim, guncelleme = :now
            WHERE id = :id
            """
        ),
        {"kim": principal.sub, "now": now, "id": kayit_id},
    )
    _audit(session, principal, "STEWARD_BIRLESTIR", f"steward:{kayit_id}", {}, now)
    return {"kayit_id": kayit_id, "durum": "ONAY_BEKLIYOR"}


def steward_birlestir_onay(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    _steward(principal)
    row = _steward_satir(session, kayit_id)
    if row["durum"] != "ONAY_BEKLIYOR":
        raise MdormError("CELISKI", "Birleştirme onayda değil.", 409)
    if principal.sub == row["oneren"] or principal.sub == row["sahip"]:
        raise MdormError("DORT_GOZ", "Öneren onaylayamaz.", 403)
    survivor = row["party_id"]
    kaynak = row["diger_party_id"]
    if not _parti_var(session, survivor) or not _parti_var(session, kaynak):
        raise MdormError("YOK", "Taraf yok.", 404)
    session.execute(
        text("UPDATE party_identifier SET active = false WHERE party_id = :id"),
        {"id": kaynak},
    )
    if durum_oku(session, kaynak) != "pasif":
        gec(session, kaynak, "pasif", principal, "Birlestirme", "steward_birlestirme", now)
    session.execute(
        text(
            """
            UPDATE steward_eslesme
            SET durum = 'BIRLESTI', onaylayan = :kim, survivor_id = :survivor, guncelleme = :now
            WHERE id = :id
            """
        ),
        {"kim": principal.sub, "survivor": survivor, "now": now, "id": kayit_id},
    )
    olay_koy(
        session,
        f"{kayit_id}:birlesti",
        TIP_GUNCEL,
        f"party:{row['party_id']}",
        {"party_id": survivor, "kaynak_party_id": kaynak, "durum": "BIRLESTI"},
        now,
    )
    _audit(session, principal, "STEWARD_BIRLESTI", f"steward:{kayit_id}", {"party_id": survivor}, now)
    return {"kayit_id": kayit_id, "durum": "BIRLESTI", "koyuncu_global_id": survivor}


def steward_red(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    _steward(principal)
    row = _steward_satir(session, kayit_id)
    if row["durum"] in {"BIRLESTI", "RED", "BOLUNDU"}:
        raise MdormError("CELISKI", "Kayıt kapanmış.", 409)
    session.execute(
        text("UPDATE steward_eslesme SET durum = 'RED', guncelleme = :now WHERE id = :id"),
        {"now": now, "id": kayit_id},
    )
    _audit(session, principal, "STEWARD_RED", f"steward:{kayit_id}", {}, now)
    return {"kayit_id": kayit_id, "durum": "RED"}


def steward_bol(session: Session, principal: Principal, kayit_id: str, now: datetime) -> dict:
    _steward(principal)
    row = _steward_satir(session, kayit_id)
    if row["durum"] != "SAHIP" or row["sahip"] != principal.sub:
        raise MdormError("CELISKI", "Bölme sahibi ister.", 409)
    kaynak = _parti_var(session, row["party_id"])
    sektorler = [str(item) for item in (kaynak["scope_sektor"] or [])]
    firmalar = [str(item) for item in (kaynak["scope_firma"] or [])]
    if not sektorler or not firmalar:
        raise MdormError("KAPSAM", "Bölünecek tarafın kapsamı yok.", 422)
    yeni = aday_ac(
        session,
        principal,
        {
            "unvan": "Bolunen sentetik aday",
            "tur": kaynak["party_type"],
            "sektor": sektorler[0],
            "firma": firmalar[0],
        },
        now,
    )
    session.execute(
        text(
            """
            UPDATE steward_eslesme
            SET durum = 'BOLUNDU', yeni_party_id = :yeni, guncelleme = :now
            WHERE id = :id
            """
        ),
        {"yeni": yeni["koyuncu_global_id"], "now": now, "id": kayit_id},
    )
    _audit(session, principal, "STEWARD_BOL", f"steward:{kayit_id}", {"yeni_party_id": yeni["koyuncu_global_id"]}, now)
    return {"kayit_id": kayit_id, "durum": "BOLUNDU", "yeni_koyuncu_global_id": yeni["koyuncu_global_id"]}


class DogrulamaSonuc:
    def __init__(self, ulasildi: bool, dogrulandi: bool, ozet: str):
        self.ulasildi = ulasildi
        self.dogrulandi = dogrulandi
        self.ozet = ozet


class Saglayici:
    """MERNIS/KPS, MERSİS ve GİB mükellef adaptörleri bu sınıfı uygular. Ağ çağrısı yoktur."""

    def ad(self) -> str:
        return "kapali"

    def sorgula(self, tur: str, ozet: str, ornek: str) -> DogrulamaSonuc:
        return DogrulamaSonuc(False, False, "ULASILAMADI")


class NoopSaglayici(Saglayici):
    def ad(self) -> str:
        return "noop"

    def sorgula(self, tur: str, ozet: str, ornek: str) -> DogrulamaSonuc:
        return DogrulamaSonuc(False, False, "ULASILAMADI")


class SentetikSaglayici(Saglayici):
    def ad(self) -> str:
        return "sentetik"

    def sorgula(self, tur: str, ozet: str, ornek: str) -> DogrulamaSonuc:
        if ornek == "gecerli":
            return DogrulamaSonuc(True, True, "SENTETIK")
        if ornek == "yok":
            return DogrulamaSonuc(True, False, "SENTETIK_RED")
        return DogrulamaSonuc(False, False, "ULASILAMADI")


def saglayici_sec(ad: str) -> Saglayici:
    if ad == "sentetik":
        return SentetikSaglayici()
    if ad == "noop":
        return NoopSaglayici()
    return Saglayici()


def dogrulama_kuyruk(session: Session, principal: Principal, party_id: str, tur: str, deger: str, ornek: str, saglayici: Saglayici, now: datetime) -> dict:
    _steward(principal)
    _kapsam(session, principal, party_id)
    if tur not in {"VKN", "TCKN", "MERSIS", "GIB"}:
        raise MdormError("BICIM", "Doğrulama türü tanınmıyor.", 422)
    if tur != "GIB":
        kimlik_dogrula("MERSIS" if tur == "MERSIS" else tur, deger, "TR")
    if ornek not in {"", "gecerli", "yok"}:
        raise MdormError("BICIM", "Örnek işareti gecerli, yok veya boştur.", 422)
    ozet = ozet_kimlik(deger)
    sonuc = saglayici.sorgula(tur, ozet, ornek)
    session.execute(
        text(
            """
            INSERT INTO dogrulama_istek (id, party_id, tur, kimlik_ozet, ornek, durum, saglayici, olusturma)
            VALUES (:id, :party, :tur, :ozet, :ornek, :durum, :saglayici, :now)
            """
        ),
        {
            "id": _new_id(),
            "party": party_id,
            "tur": tur,
            "ozet": ozet,
            "ornek": ornek,
            "durum": "DOGRULANDI" if sonuc.dogrulandi else "ULASILAMADI",
            "saglayici": saglayici.ad(),
            "now": now,
        },
    )
    yasam = durum_oku(session, party_id)
    if not sonuc.ulasildi and yasam == "aday":
        gec(session, party_id, "dogrulanmamis_aday", principal, "Saglayici ulasilamadi", "dogrulama", now)
    elif sonuc.dogrulandi and yasam == "dogrulanmamis_aday":
        gec(session, party_id, "aday", principal, "Sentetik dogrulama", "dogrulama", now)
    log.info("dogrulama tur=%s ozet=%s saglayici=%s ulasildi=%s", tur, ozet, saglayici.ad(), sonuc.ulasildi)
    _audit(session, principal, "DOGRULAMA_ISTEK", f"party:{party_id}", {"tur": tur, "ozet": ozet, "ulasildi": sonuc.ulasildi}, now)
    return {"party_id": party_id, "durum": durum_oku(session, party_id), "istek": "DOGRULANDI" if sonuc.dogrulandi else "ULASILAMADI", "kimlik_ozet": ozet}


def _dayanak_var(session: Session) -> bool:
    return bool(
        session.execute(
            text(
                """
                SELECT 1 FROM izleme_kvkk_dayanak
                WHERE gecerli AND durum = 'YAYINDA' AND onaylayan IS NOT NULL
                  AND onaylayan <> oneren AND length(btrim(metin)) > 0
                LIMIT 1
                """
            )
        ).scalar()
    )


def dayanak_oner(session: Session, principal: Principal, metin: str, now: datetime) -> dict:
    if not principal.has("KVKK_SORUMLUSU"):
        raise MdormError("YETKI", "Yasal dayanak önerisini KVKK rolü yazar.", 403)
    govde = (metin or "").strip()
    if len(govde) < 8:
        raise MdormError("BICIM", "Yasal dayanak metni eksik.", 422)
    kayit = _new_id()
    try:
        _istek_kur(session, principal)
        session.execute(
            text("SELECT mdorm_dayanak_oner(:id, :metin, :now)"),
            {"id": kayit, "metin": govde, "now": now},
        )
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "DAYANAK_ONERI", f"dayanak:{kayit}", {}, now)
    return {"dayanak_id": kayit, "durum": "ONAY_BEKLIYOR"}


def dayanak_onayla(session: Session, principal: Principal, dayanak_id: str, now: datetime) -> dict:
    if not principal.has("KVKK_SORUMLUSU"):
        raise MdormError("YETKI", "Yasal dayanak onayını KVKK rolü verir.", 403)
    try:
        _istek_kur(session, principal)
        session.execute(text("SELECT mdorm_dayanak_yayinla(:id, :onay)"), {"id": dayanak_id, "onay": principal.sub})
    except (IntegrityError, DBAPIError) as exc:
        _cevir(exc)
        raise
    _audit(session, principal, "DAYANAK_ONAY", f"dayanak:{dayanak_id}", {}, now)
    return {"dayanak_id": dayanak_id, "durum": "YAYINDA"}


def izleme_kos(session: Session, now: datetime, *, acik: bool, tckn: bool) -> dict:
    if not acik:
        return {"calisti": False, "neden": "KAPALI", "uyari": 0, "kvkk_dayanak": "GEREKLI" if tckn else "KAPALI"}
    if tckn and not _dayanak_var(session):
        return {"calisti": False, "neden": "DAYANAK_YOK", "uyari": 0, "kvkk_dayanak": "KAYIT_YOK"}
    rows = session.execute(
        text(
            """
            SELECT p.id, p.party_type,
                   EXISTS (
                     SELECT 1 FROM party_identifier i
                     WHERE i.party_id = p.id AND i.active AND i.id_type = 'VKN'
                   ) AS vkn,
                   EXISTS (
                     SELECT 1 FROM party_identifier i
                     WHERE i.party_id = p.id AND i.active AND i.id_type = 'TCKN'
                   ) AS tckn,
                   EXISTS (SELECT 1 FROM altin_sozlesme s WHERE s.mdorm_id = p.id) AS sozlesme
            FROM party p
            """
        )
    ).mappings()
    uyari = 0
    for row in rows:
        gercek = row["party_type"] == "GERCEK" or (row["tckn"] and not row["vkn"])
        if gercek and not tckn:
            continue
        if gercek and not row["sozlesme"]:
            continue
        if not gercek and not (row["party_type"] == "TUZEL" and row["vkn"] and row["sozlesme"]):
            continue
        kaynak = session.execute(
            text("SELECT yetkili_ozet, adres_ozet, faaliyet, konkordato FROM izleme_kaynak WHERE party_id = :id"),
            {"id": row["id"]},
        ).mappings().one_or_none()
        if kaynak is None:
            continue
        anlik = session.execute(
            text("SELECT yetkili_ozet, adres_ozet, faaliyet, konkordato FROM izleme_anlik WHERE party_id = :id"),
            {"id": row["id"]},
        ).mappings().one_or_none()
        if anlik is None:
            session.execute(
                text(
                    """
                    INSERT INTO izleme_anlik (party_id, yetkili_ozet, adres_ozet, faaliyet, konkordato, alindi)
                    VALUES (:id, :yetkili_ozet, :adres_ozet, :faaliyet, :konkordato, :now)
                    """
                ),
                {"id": row["id"], "now": now, "yetkili_ozet": kaynak["yetkili_ozet"], "adres_ozet": kaynak["adres_ozet"], "faaliyet": kaynak["faaliyet"], "konkordato": kaynak["konkordato"]},
            )
            continue
        guncel = {
            "yetkili_ozet": ("yetkili", "UPDATE izleme_anlik SET yetkili_ozet = :yeni, alindi = :now WHERE party_id = :id"),
            "adres_ozet": ("adres", "UPDATE izleme_anlik SET adres_ozet = :yeni, alindi = :now WHERE party_id = :id"),
            "faaliyet": ("faaliyet", "UPDATE izleme_anlik SET faaliyet = :yeni, alindi = :now WHERE party_id = :id"),
            "konkordato": ("konkordato", "UPDATE izleme_anlik SET konkordato = :yeni, alindi = :now WHERE party_id = :id"),
        }
        for kolon, (alan, sorgu) in guncel.items():
            if anlik[kolon] == kaynak[kolon]:
                continue
            uyari_id = _new_id()
            session.execute(
                text(
                    """
                    INSERT INTO izleme_uyari (id, party_id, alan, onceki, yeni, zaman)
                    VALUES (:id, :party, :alan, :onceki, :yeni, :now)
                    """
                ),
                {"id": uyari_id, "party": row["id"], "alan": alan, "onceki": anlik[kolon], "yeni": kaynak[kolon], "now": now},
            )
            session.execute(text(sorgu), {"yeni": kaynak[kolon], "now": now, "id": row["id"]})
            olay_koy(
                session,
                uyari_id,
                TIP_IZLEME,
                f"party:{row['id']}",
                {"party_id": row["id"], "alan": alan},
                now,
            )
            uyari += 1
    return {"calisti": True, "neden": "TAMAM", "uyari": uyari, "kvkk_dayanak": "YASAL_DAYANAK_GEREKLI" if tckn else "HARIC"}
