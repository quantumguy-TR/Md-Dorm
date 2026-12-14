"""İş ortağı riski (12 Aralık 2026 kararı): kural bulgusu + birim kararı.

Kurallar yalnız öneri üretir. Geçerli seviye, Satınalma, Finans ya da Hukuk'un
gerekçeli kararıdır; karar yoksa seviye DEGERLENDIRILMEDI kalır. Eşik ve ağırlık
uydurulmaz: kurallar yalnız sıralıdır (KRITIK > UYARI > BILGI_EKSIK).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal

KURAL_SURUMU = "RISK-KURAL-2"
SEVIYELER = ("DUSUK", "ORTA", "YUKSEK", "DEGERLENDIRILMEDI")
SEVIYE_AD = {"DUSUK": "Düşük", "ORTA": "Orta", "YUKSEK": "Yüksek", "DEGERLENDIRILMEDI": "Değerlendirilmedi"}
KARAR_ROLLERI = {"RISK_SATINALMA": "SATINALMA", "RISK_FINANS": "FINANS", "HUKUK": "HUKUK"}
HESAP_ROLLERI = frozenset({"ANA_VERI_BIRIMI", "BT_YONETICISI"})
SICIL_ESKI_GUN = 365

KURALLAR = {
    "R1_BLOKE": ("KRITIK", "Kayıt bloke durumda."),
    "R2_SICIL_KAPALI": ("KRITIK", "Ticaret sicilinde terkin, tasfiye ya da kapanış görünüyor."),
    "R3_IFLAS_KONKORDATO": ("KRITIK", "Sicilde iflas ya da konkordato kaydı var."),
    "R4_SICIL_BULUNAMADI": ("UYARI", "Sicil sorgusunda şirket bulunamadı."),
    "R5_SICIL_ESKI": ("UYARI", "Son sicil sorgusu bir yıldan eski."),
    "R6_KIMLIK_YOK": ("UYARI", "Etkin vergi ya da kimlik numarası yok."),
    "R7_KIMLIK_GECERSIZ": ("UYARI", "Vergi ya da kimlik numarası denetim hanesini geçmiyor."),
    "R8_SICIL_YOK": ("BILGI_EKSIK", "Tüzel kişi için sicil sorgusu yapılmadı."),
    # RISK-KURAL-2 (0.1.163): Şirket Kartı 04 şerhleri, gerçek kişi ehliyet şerhleri ve kimlik doğrulaması.
    "R9_TASFIYE_KAYYIM_TEDBIR": ("KRITIK", "Sicilde tasfiye, kayyım ya da tedbir şerhi var."),
    "R10_REHIN_HACIZ": ("UYARI", "Sicilde rehin ya da haciz şerhi var."),
    "R11_EHLIYET_KISITI": ("KRITIK", "İşletme sahibinde velayet, vesayet ya da yasal danışmanlık kaydı var; Hukuk'a yönlendirilir."),
    "R12_VEFAT": ("KRITIK", "Kimlik doğrulamasında kişi vefat etmiş görünüyor."),
    "R13_KIMLIK_ESLESMEDI": ("UYARI", "Bireysel kimlik doğrulaması eşleşmedi."),
    "R14_KIMLIK_DOGRULANMADI": ("BILGI_EKSIK", "Ticari kaydı olmayan gerçek kişi için kimlik doğrulaması yapılmadı."),
}
_SERH_KRITIK = {"IFLAS", "KONKORDATO"}
_SERH_KAPATICI = {"TASFIYE", "KAYYIM", "TEDBIR"}
_SERH_UYARI = {"REHIN", "HACIZ"}
_SERH_EHLIYET = {"VELAYET", "VESAYET", "YASAL_DANISMANLIK"}
_KAPALI = ("TERK", "TASF", "KAPAN", "IFLAS", "İFLAS")
_BOS_IFLAS = {"", "YOK", "HAYIR", "-", "0", "FALSE"}


def _ulid() -> str:
    from ulid import ULID

    return str(ULID())


def _kimlik_gecerli(id_type: str, deger: str, ulke: str) -> bool:
    from mdorm.validators import kimlik_dogrula

    try:
        kimlik_dogrula(id_type, deger, ulke)
    except MdormError:
        return False
    return True


def bulgular(session: Session, party_id: str, now: datetime) -> list[dict]:
    p = session.execute(text("SELECT id, party_type, status FROM party WHERE id = :p"), {"p": party_id}).mappings().one_or_none()
    if p is None:
        raise MdormError("YOK", "Kayıt yok.", 404)
    sonuc: list[str] = []
    if p["status"] == "BLOKE":
        sonuc.append("R1_BLOKE")
    s = session.execute(
        text(
            """
            SELECT id, sorgu_zamani, terkin_tescil, durum, iflas_konkordato, bulunamadi
            FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1
            """
        ),
        {"p": party_id},
    ).mappings().one_or_none()
    serh = set()
    if s is not None and not s["bulunamadi"]:
        serh = {r[0] for r in session.execute(text("SELECT DISTINCT tur FROM party_sicil_serh WHERE sicil_id = :s"), {"s": s["id"]})}
    if p["party_type"] == "GERCEK":
        if s is not None and not s["bulunamadi"]:
            # Şahıs işletmesi (tacir): sicil kuralları ve ehliyet şerhleri.
            durum = (s["durum"] or "").upper()
            if s["terkin_tescil"] is not None or any(k in durum for k in _KAPALI):
                sonuc.append("R2_SICIL_KAPALI")
            if serh & _SERH_KRITIK:
                sonuc.append("R3_IFLAS_KONKORDATO")
            if serh & _SERH_EHLIYET:
                sonuc.append("R11_EHLIYET_KISITI")
        else:
            d = session.execute(
                text("SELECT sonuc FROM party_kimlik_dogrulama WHERE party_id = :p ORDER BY zaman DESC, id DESC LIMIT 1"),
                {"p": party_id},
            ).scalar()
            if d == "VEFAT":
                sonuc.append("R12_VEFAT")
            elif d in ("ESLESMEDI", "BULUNAMADI"):
                sonuc.append("R13_KIMLIK_ESLESMEDI")
            elif d != "DOGRULANDI":
                sonuc.append("R14_KIMLIK_DOGRULANMADI")
    if p["party_type"] == "TUZEL":
        if s is None:
            sonuc.append("R8_SICIL_YOK")
        elif s["bulunamadi"]:
            sonuc.append("R4_SICIL_BULUNAMADI")
        else:
            durum = (s["durum"] or "").upper()
            if s["terkin_tescil"] is not None or any(k in durum for k in _KAPALI):
                sonuc.append("R2_SICIL_KAPALI")
            if (s["iflas_konkordato"] or "").strip().upper() not in _BOS_IFLAS or serh & _SERH_KRITIK:
                sonuc.append("R3_IFLAS_KONKORDATO")
            if serh & _SERH_KAPATICI:
                sonuc.append("R9_TASFIYE_KAYYIM_TEDBIR")
            if serh & _SERH_UYARI:
                sonuc.append("R10_REHIN_HACIZ")
            if s["sorgu_zamani"] < now - timedelta(days=SICIL_ESKI_GUN):
                sonuc.append("R5_SICIL_ESKI")
    kimlikler = session.execute(
        text("SELECT id_type, id_value, country FROM party_identifier WHERE party_id = :p AND active"), {"p": party_id}
    ).all()
    if not kimlikler:
        sonuc.append("R6_KIMLIK_YOK")
    elif any(not _kimlik_gecerli(k.id_type, k.id_value, k.country) for k in kimlikler):
        sonuc.append("R7_KIMLIK_GECERSIZ")
    return [{"kod": k, "agirlik": KURALLAR[k][0], "aciklama": KURALLAR[k][1]} for k in sonuc]


def oneri(bulgu: list[dict]) -> str:
    agirliklar = {b["agirlik"] for b in bulgu}
    if "KRITIK" in agirliklar:
        return "YUKSEK"
    if "UYARI" in agirliklar:
        return "ORTA"
    if "BILGI_EKSIK" in agirliklar:
        return "DEGERLENDIRILMEDI"
    return "DUSUK"


def _son(session: Session, party_id: str, tur: str):
    return session.execute(
        text("SELECT * FROM party_risk WHERE party_id = :p AND tur = :t ORDER BY zaman DESC, id DESC LIMIT 1"),
        {"p": party_id, "t": tur},
    ).mappings().one_or_none()


def _kural_yaz(session: Session, principal: Principal, party_id: str, now: datetime) -> tuple[str, bool]:
    bulgu = bulgular(session, party_id, now)
    seviye = oneri(bulgu)
    son = _son(session, party_id, "KURAL")
    kodlar = [b["kod"] for b in bulgu]
    if son is not None and son["seviye"] == seviye and son["kural_surumu"] == KURAL_SURUMU and \
            [b.get("kod") for b in (son["bulgular"] or [])] == kodlar:
        return son["id"], False
    rid = _ulid()
    session.execute(
        text(
            """
            INSERT INTO party_risk (id, party_id, tur, seviye, bulgular, kural_surumu, zaman, kaydeden, pozisyon)
            VALUES (:id, :p, 'KURAL', :s, :b, :v, :now, :kim, :poz)
            """
        ),
        {"id": rid, "p": party_id, "s": seviye, "b": Jsonb(bulgu), "v": KURAL_SURUMU, "now": now,
         "kim": principal.sub, "poz": principal.position_code},
    )
    return rid, True


def hesapla(session: Session, principal: Principal, now: datetime, *, party_ids: list[str] | None = None,
            azami: int = 1000) -> dict:
    """Kural katmanını çalıştırır. Değişmeyen sonuç ikinci kez yazılmaz. Çıktı yalnız sayıdır."""
    if not (HESAP_ROLLERI & set(principal.roles)):
        raise MdormError("YETKI", "Risk kuralları Ana Veri Birimi ya da BT tarafından çalıştırılır.", 403)
    if party_ids:
        hedef = list(party_ids)
    else:
        hedef = [r[0] for r in session.execute(
            text(
                """
                SELECT p.id FROM party p
                LEFT JOIN LATERAL (SELECT max(zaman) AS z FROM party_risk r WHERE r.party_id = p.id AND r.tur = 'KURAL') k ON true
                WHERE p.status IN ('AKTIF', 'BLOKE')
                ORDER BY k.z NULLS FIRST, p.id
                LIMIT :n
                """
            ),
            {"n": max(1, int(azami))},
        ).all()]
    yazilan = 0
    dagilim = {s: 0 for s in SEVIYELER}
    for pid in hedef:
        rid, yeni = _kural_yaz(session, principal, pid, now)
        yazilan += int(yeni)
        seviye = session.execute(text("SELECT seviye FROM party_risk WHERE id = :i"), {"i": rid}).scalar()
        dagilim[seviye] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="RISK_KURAL",
                 object_ref=None, detail={"surum": KURAL_SURUMU, "bakilan": len(hedef), "yazilan": yazilan, "oneri": dagilim})
    session.commit()
    return {"surum": KURAL_SURUMU, "bakilan": len(hedef), "yazilan": yazilan, "oneri": dagilim}


def karar_birimi(principal: Principal) -> str | None:
    for rol, birim in KARAR_ROLLERI.items():
        if principal.has(rol):
            return birim
    return None


def karar_ver(session: Session, principal: Principal, now: datetime, party_id: str, *, seviye: str, gerekce: str,
              gecerlilik_bitis: date | None = None) -> dict:
    birim = karar_birimi(principal)
    if birim is None:
        raise MdormError("YETKI", "Risk kararını Satınalma, Finans ya da Hukuk verir.", 403)
    if seviye not in SEVIYELER:
        raise MdormError("SEVIYE", "Seviye Düşük, Orta, Yüksek ya da Değerlendirilmedi olmalıdır.", 422)
    gerekce = (gerekce or "").strip()
    if len(gerekce) < 10:
        raise MdormError("GEREKCE", "Gerekçe en az 10 karakter olmalıdır.", 422)
    if gecerlilik_bitis is not None and gecerlilik_bitis <= now.date():
        raise MdormError("TARIH", "Geçerlilik bitişi ileri bir tarih olmalıdır.", 422)
    from mdorm.scope import scope_matches as can_see

    p = session.execute(text("SELECT scope_sektor, scope_firma FROM party WHERE id = :p"), {"p": party_id}).mappings().one_or_none()
    if p is None or not can_see(principal, p["scope_sektor"], p["scope_firma"]):
        raise MdormError("YOK", "Kayıt yok.", 404)
    dayanak, _ = _kural_yaz(session, principal, party_id, now)
    rid = _ulid()
    session.execute(
        text(
            """
            INSERT INTO party_risk (id, party_id, tur, seviye, kural_surumu, birim, gerekce, dayanak_id, gecerlilik_bitis,
                                    zaman, kaydeden, pozisyon)
            VALUES (:id, :p, 'KARAR', :s, :v, :b, :g, :d, :bitis, :now, :kim, :poz)
            """
        ),
        {"id": rid, "p": party_id, "s": seviye, "v": KURAL_SURUMU, "b": birim, "g": gerekce, "d": dayanak,
         "bitis": gecerlilik_bitis, "now": now, "kim": principal.sub, "poz": principal.position_code},
    )
    kural = session.execute(text("SELECT seviye FROM party_risk WHERE id = :i"), {"i": dayanak}).scalar()
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="RISK_KARAR",
                 object_ref=f"party:{party_id}",
                 detail={"risk_id": rid, "seviye": seviye, "birim": birim, "kural_onerisi": kural,
                         "farkli": kural != seviye, "gecerlilik_bitis": gecerlilik_bitis.isoformat() if gecerlilik_bitis else None})
    session.commit()
    return {"risk_id": rid, "seviye": seviye, "birim": birim, "kural_onerisi": kural}


def guncel(session: Session, party_id: str, now: datetime) -> dict:
    """Geçerli seviye yalnız birim kararından gelir. Kural sonucu ayrı alanda öneri olarak döner."""
    karar = _son(session, party_id, "KARAR")
    kural = _son(session, party_id, "KURAL")
    gecerli = karar is not None and (karar["gecerlilik_bitis"] is None or karar["gecerlilik_bitis"] > now.date())
    return {
        "seviye": karar["seviye"] if gecerli else "DEGERLENDIRILMEDI",
        "kaynak": "KARAR" if gecerli else ("SURESI_DOLDU" if karar is not None else "KARAR_YOK"),
        "birim": karar["birim"] if gecerli else None,
        "karar_zamani": karar["zaman"].isoformat() if karar is not None else None,
        "gecerlilik_bitis": karar["gecerlilik_bitis"].isoformat() if karar is not None and karar["gecerlilik_bitis"] else None,
        "kural_onerisi": kural["seviye"] if kural is not None else None,
        "kural_zamani": kural["zaman"].isoformat() if kural is not None else None,
        "bulgu_kodlari": [b.get("kod") for b in (kural["bulgular"] or [])] if kural is not None else [],
    }


def gecmis(session: Session, party_id: str, limit: int = 50) -> list[dict]:
    rows = session.execute(
        text("SELECT * FROM party_risk WHERE party_id = :p ORDER BY zaman DESC, id DESC LIMIT :n"), {"p": party_id, "n": limit}
    ).mappings().all()
    return [dict(r) for r in rows]


def bekleyenler(session: Session, principal: Principal, limit: int = 200) -> list[dict]:
    """Kural önerisi Yüksek ya da Orta olup geçerli kararı olmayan kayıtlar (kapsama göre)."""
    from mdorm.scope import scope_matches as can_see

    rows = session.execute(
        text(
            """
            SELECT p.id, p.code, p.party_type, p.title_raw, p.scope_sektor, p.scope_firma, k.seviye, k.zaman
            FROM party p
            JOIN LATERAL (SELECT seviye, zaman FROM party_risk r WHERE r.party_id = p.id AND r.tur = 'KURAL'
                          ORDER BY zaman DESC, id DESC LIMIT 1) k ON true
            WHERE k.seviye IN ('YUKSEK', 'ORTA')
              AND NOT EXISTS (SELECT 1 FROM party_risk d WHERE d.party_id = p.id AND d.tur = 'KARAR'
                              AND (d.gecerlilik_bitis IS NULL OR d.gecerlilik_bitis > CURRENT_DATE))
            ORDER BY (k.seviye = 'YUKSEK') DESC, k.zaman, p.id
            LIMIT :n
            """
        ),
        {"n": limit * 5},
    ).mappings().all()
    return [dict(r) for r in rows if can_see(principal, r["scope_sektor"], r["scope_firma"])][:limit]


def ozet(session: Session) -> dict:
    r = session.execute(
        text(
            """
            SELECT (SELECT count(DISTINCT party_id) FROM party_risk WHERE tur = 'KURAL') AS kurala_bakilan,
                   (SELECT count(DISTINCT party_id) FROM party_risk WHERE tur = 'KARAR') AS karar_verilen,
                   (SELECT count(*) FROM party_risk WHERE tur = 'KARAR') AS karar_satiri
            """
        )
    ).mappings().one()
    dagilim = session.execute(
        text(
            """
            SELECT k.seviye, count(*) FROM (
              SELECT DISTINCT ON (party_id) party_id, seviye FROM party_risk WHERE tur = 'KURAL'
              ORDER BY party_id, zaman DESC, id DESC) k GROUP BY k.seviye
            """
        )
    ).all()
    return {**{k: int(v) for k, v in r.items()}, "kural_onerisi": {s: int(n) for s, n in dagilim}}
