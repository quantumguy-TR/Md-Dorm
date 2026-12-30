"""KYB unvan adayı (0.1.185, 30.12.2026).

Kullanıcı: "Diğer tüm kayıtlarda kontör harcamadan alabileceğimiz tüm verileri alalım" ve 92 aday için "Yazalım".
Vergi numarasıyla fraud.com KYB Radar'da bulunamayan tüzel kartlar ücretsiz aramada unvanla aranır, en iyi aday
MERSİS numarasıyla yeniden aranarak doğrulanır (sunucuda ayrı adım, kontör yok). Doğrulanan aday bu tabloya ADAY
olarak yazılır. Adayın bayrağı ve bandı kartın sicilini ve risk kurallarını ETKİLEMEZ.

Ana Veri Birimi (tüm kapsamlı) adayı gerekçeyle onaylarsa kartın KYB sicil satırı (kaynak KYB_RADAR_ARAMA, kart ARAMA)
adayın arama sonucuyla yazılır; reddederse yalnız red satırı eklenir. Öneren yerel komut, onaylayan insandır
(dört göz). Satırlar yalnız eklenir.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session
from ulid import ULID

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.kyb import KAYNAK, KART, alan_uret
from mdorm.security import Principal
from mdorm.sicil import kimlik_temizle

YONTEM = "UNVAN_ARAMA+MERSIS_DOGRULAMA"
DURUM_AD = {"ADAY": "Aday", "ONAYLANDI": "Onaylandı (sicile yazıldı)", "REDDEDILDI": "Reddedildi"}


def onaylar(principal: Principal | None) -> bool:
    from mdorm.scope import has_tum

    return principal is not None and principal.has("ANA_VERI_BIRIMI") and has_tum(principal)


def _guncel(session: Session, party_ids: list[str] | None = None) -> dict[str, dict]:
    ek = "WHERE party_id = ANY (:ids)" if party_ids else ""
    rows = session.execute(
        text(f"SELECT DISTINCT ON (party_id) * FROM party_kyb_aday {ek} ORDER BY party_id, zaman DESC, id DESC"),
        {"ids": party_ids} if party_ids else {},
    ).mappings().all()
    return {r["party_id"]: dict(r) for r in rows}


def _son_sicil(session: Session, party_id: str) -> dict | None:
    r = session.execute(
        text("SELECT id, kaynak, bulunamadi FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1"),
        {"p": party_id}).mappings().one_or_none()
    return dict(r) if r else None


def _yaz(session: Session, party_id: str, durum: str, aday: dict, sicil_id: str | None, aktor: str, pozisyon: str,
         neden: str, now: datetime) -> None:
    from psycopg.types.json import Jsonb

    session.execute(
        text(
            """
            INSERT INTO party_kyb_aday (id, party_id, durum, mersis_no, aday_unvan, aday_vergi_no, benzerlik, yontem,
                                        isaretler, sirket, sicil_id, aktor, pozisyon, neden, zaman)
            VALUES (:id, :p, :d, :m, :u, :v, :b, :y, :i, :s, :si, :a, :po, :n, :z)
            """
        ),
        {"id": str(ULID()), "p": party_id, "d": durum, "m": aday["mersis_no"], "u": aday["aday_unvan"],
         "v": aday.get("aday_vergi_no") or "", "b": aday.get("benzerlik"), "y": aday.get("yontem") or YONTEM,
         "i": Jsonb(aday.get("isaretler") or {}), "s": Jsonb(kimlik_temizle(aday["sirket"])), "si": sicil_id,
         "a": aktor, "po": pozisyon, "n": neden, "z": now},
    )


def _satir_oku(satir: dict) -> dict:
    sirket = satir.get("sirket")
    if not isinstance(sirket, dict) or not sirket.get("mersis_no"):
        raise MdormError("DOSYA", "Satırda arama sonucu (sirket, mersis_no) yok.", 422)
    b = satir.get("benzerlik")
    if isinstance(b, (int, float)) and not isinstance(b, bool):
        b = Decimal(str(round(b * 100 if b <= 1 else b, 2)))
    else:
        b = None
    return {"party_id": str(satir.get("party_id") or ""), "mersis_no": str(sirket["mersis_no"]),
            "aday_unvan": str(sirket.get("name") or ""), "aday_vergi_no": str(sirket.get("tax_id") or ""),
            "benzerlik": b, "isaretler": satir.get("isaretler") or {}, "sirket": sirket}


def yukle(session: Session, actor: Principal, now: datetime, *, dosya: Path, kuru: bool = False) -> dict:
    """JSONL: her satır {"party_id", "benzerlik" (0-1 ya da %), "isaretler": {...}, "sirket": <arama sonucu>}.
    Yalnız son sicil satırı KYB 'bulunamadı' olan tüzel kartlara ADAY yazılır; aynı MERSİS ile güncel ADAY/ONAYLANDI/
    REDDEDILDI satırı varsa atlanır. API'ye istek atmaz."""
    satirlar = [json.loads(x) for x in dosya.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    sayac = {"satir": len(satirlar), "yazilan": 0, "kart_yok": 0, "tuzel_degil": 0, "bulunamadi_degil": 0,
             "zaten_var": 0, "kuru": kuru}
    adaylar = [_satir_oku(s) for s in satirlar]
    guncel = _guncel(session, [a["party_id"] for a in adaylar] or ["-"])
    for a in adaylar:
        tur = session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": a["party_id"]}).scalar()
        if tur is None:
            sayac["kart_yok"] += 1
            continue
        if tur != "TUZEL":
            sayac["tuzel_degil"] += 1
            continue
        s = _son_sicil(session, a["party_id"])
        if s is None or s["kaynak"] != KAYNAK or not s["bulunamadi"]:
            sayac["bulunamadi_degil"] += 1
            continue
        g = guncel.get(a["party_id"])
        if g and g["mersis_no"] == a["mersis_no"]:
            sayac["zaten_var"] += 1
            continue
        sayac["yazilan"] += 1
        if not kuru:
            _yaz(session, a["party_id"], "ADAY", a, None, actor.sub, actor.position_code,
                 f"{YONTEM}: unvan benzerliği %{a['benzerlik']}" if a["benzerlik"] is not None else YONTEM, now)
    if not kuru:
        append_audit(session, at=now, actor=actor.sub, position=actor.position_code, action="KYB_ADAY_ONERI",
                     object_ref="kyb-aday:yukle", detail={k: str(v) for k, v in sayac.items()})
        session.commit()
    return sayac


def karar(session: Session, principal: Principal, now: datetime, party_ids: list[str], *, onay: bool, neden: str) -> dict:
    """Ana Veri Birimi ADAY'ı onaylar (kartın KYB sicil satırı adayın arama sonucuyla yazılır) ya da reddeder.
    Onay anında kartın son sicil satırı hâlâ KYB 'bulunamadı' olmalıdır; değilse onaylanmaz."""
    from mdorm.sicil import kaydet

    if not onaylar(principal):
        raise MdormError("YETKI", "KYB unvan adayını tüm kapsamlı Ana Veri Birimi onaylar.", 403)
    neden = (neden or "").strip()
    if len(neden) < 3:
        raise MdormError("GEREKCE", "Gerekçe yazılmalıdır.", 422)
    ids = list(dict.fromkeys(party_ids))[:2000]
    if not ids:
        raise MdormError("SECIM", "Kart seçilmedi.", 422)
    guncel = _guncel(session, ids)
    sayac = {"onaylanan": 0, "reddedilen": 0, "aday_degil": 0, "kontrol_gecmedi": 0}
    for pid in ids:
        g = guncel.get(pid)
        if not g or g["durum"] != "ADAY":
            sayac["aday_degil"] += 1
            continue
        if g["aktor"] == principal.sub:
            raise MdormError("DORT_GOZ", "Adayı öneren onaylayamaz.", 403)
        if not onay:
            _yaz(session, pid, "REDDEDILDI", g, None, principal.sub, principal.position_code, neden, now)
            sayac["reddedilen"] += 1
            continue
        s = _son_sicil(session, pid)
        if s is None or s["kaynak"] != KAYNAK or not s["bulunamadi"]:
            sayac["kontrol_gecmedi"] += 1
            continue
        sirket = g["sirket"]
        alan = alan_uret(sirket)
        ham = {"kaynak": "fraud.com KYB Radar /v1/ara (unvanla bulunan aday, Ana Veri Birimi onayı)", "sirket": sirket,
               "eslesme": {"yontem": g["yontem"], "aday_id": g["id"], "benzerlik": str(g["benzerlik"]),
                           "isaretler": g["isaretler"], "onaylayan": principal.position_code, "neden": neden}}
        sicil_id = kaydet(session, pid, alan, kaynak=KAYNAK, kart=KART, evidence_id=None, ham=ham,
                          kaydeden=principal.sub, now=now)
        _yaz(session, pid, "ONAYLANDI", g, sicil_id, principal.sub, principal.position_code, neden, now)
        sayac["onaylanan"] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code,
                 action="KYB_ADAY_ONAY" if onay else "KYB_ADAY_RED", object_ref="kyb-aday:karar",
                 detail={**{k: str(v) for k, v in sayac.items()}, "secilen": str(len(ids))})
    session.commit()
    return sayac


def ekran(session: Session, *, durum: str = "ADAY", q: str = "", sayfa: int = 1, sayfa_boyu: int = 100) -> dict:
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (a.party_id) a.*, p.code, p.title_raw,
                   (SELECT i.id_value FROM party_identifier i WHERE i.party_id = a.party_id AND i.id_type = 'VKN' AND i.active
                    ORDER BY i.id_value LIMIT 1) AS vkn
            FROM party_kyb_aday a JOIN party p ON p.id = a.party_id
            ORDER BY a.party_id, a.zaman DESC, a.id DESC
            """
        )
    ).mappings().all()
    hepsi = []
    for r in rows:
        r = dict(r)
        s = r["sirket"] or {}
        r["aday_durum"] = str((s.get("status") or {}).get("status") or "")
        r["bant"] = str((s.get("risk_score") or {}).get("band") or "")
        r["bayraklar"] = [b for b in (s.get("active_risk_flags") or []) if isinstance(b, str)]
        r["il"] = str(s.get("city") or "")
        hepsi.append(r)
    ozet = {d: sum(r["durum"] == d for r in hepsi) for d in DURUM_AD}
    sec = [r for r in hepsi if not durum or r["durum"] == durum]
    if q:
        qq = q.strip().casefold()
        sec = [r for r in sec if qq in (r["code"] or "").casefold() or qq in (r["title_raw"] or "").casefold()
               or qq in (r["aday_unvan"] or "").casefold() or qq in (r["mersis_no"] or "")]
    sec.sort(key=lambda r: (-(r["benzerlik"] or 0), r["code"] or ""))
    sayfa = max(1, int(sayfa))
    bas = (sayfa - 1) * sayfa_boyu
    return {"ozet": ozet, "satirlar": sec[bas:bas + sayfa_boyu], "tum_idler": [r["party_id"] for r in sec],
            "bulunan": len(sec), "sayfa": sayfa, "sayfa_sayisi": max(1, -(-len(sec) // sayfa_boyu))}


def kart_durumu(session: Session, party_id: str) -> dict | None:
    g = _guncel(session, [party_id]).get(party_id)
    return dict(g) if g else None
