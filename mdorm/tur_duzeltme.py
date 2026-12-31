"""Kart türü düzeltmesi (0.1.186, 31.12.2026).

Kullanıcı (30.12): şirket olarak açılmış kişi kartlarının listesi çıkarılsın; (31.12) "Onaylıyorum".
11.12 Logo aktarımında bir kısım kart "tur = tuzel" sütunuyla ama yalnız T.C. kimlik numarasıyla geldi. Bu kartlar
TÜZEL görünüyor, oysa vergi numarası yok ve unvanları kişi adı. Kural TUR-DUZELT-1 adayları seçer, yerel komut
ADAY yazar. Tüm kapsamlı Ana Veri Birimi gerekçeyle onaylayınca kartın türü GERÇEK, veri sınıfı KISISEL olur
(sürüm +1, entity_version, outbox, audit). Öneren yerel komut, onaylayan insandır (dört göz). Satırlar yalnız eklenir.

Aday koşulları: AKTIF, TÜZEL, etkin VKN ve MERSİS yok, etkin ve geçerli TCKN var, sicil satırı yok, sözleşmede taraf
değil, unvanda şirket türü eki ve rakam yok. Unvanda ticari iş sözcüğü geçen kart "şahıs işletmesi" diye işaretlenir
(sınıf B); o da gerçek kişidir.
"""

from __future__ import annotations

import re
from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session
from ulid import ULID

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.sicil_turet import _buyuk, sirket_turu
from mdorm.validators import tckn_gecerli

KURAL = "TUR-DUZELT-1"
DURUM_AD = {"ADAY": "Aday", "ONAYLANDI": "Onaylandı (tür değişti)", "REDDEDILDI": "Reddedildi"}
SINIF_AD = {"A": "Kişi adı", "B": "Şahıs işletmesi"}
_ISLETME = re.compile(
    r"(?<![A-ZÇĞİÖŞÜ])(T[İI]C|T[İI]CARET|SAN|SANAY[İI]|[İI]N[ŞS]|[İI]N[ŞS]AAT|PETROL|NAKL[İI]YAT|NAKL[İI]YE|TARIM|GIDA|"
    r"OTO|OTOMOT[İI]V|MOB[İI]LYA|MARKET|TEKST[İI]L|HAYVANCILIK|YAPI|MADENC[İI]L[İI]K|TUR[İI]ZM|[İI]TH|[İI]HR|PAZ|"
    r"PAZARLAMA|ELEKTR[İI]K|KUYUMCULUK|EML[AÂ]K|L[OÖ]KANTA|RESTORAN|TA[ŞS]IMACILIK|DAN[İI][ŞS]MANLIK)"
    r"(?![A-ZÇĞİÖŞÜ])"
)


def onaylar(principal: Principal | None) -> bool:
    from mdorm.scope import has_tum

    return principal is not None and principal.has("ANA_VERI_BIRIMI") and has_tum(principal)


def _guncel(session: Session, party_ids: list[str] | None = None) -> dict[str, dict]:
    ek = "WHERE party_id = ANY (:ids)" if party_ids else ""
    rows = session.execute(
        text(f"SELECT DISTINCT ON (party_id) * FROM party_tur_duzeltme {ek} ORDER BY party_id, zaman DESC, id DESC"),
        {"ids": party_ids} if party_ids else {},
    ).mappings().all()
    return {r["party_id"]: dict(r) for r in rows}


_ADAY_SQL = """
    SELECT p.id, p.code, p.title_raw,
           (SELECT i.id_value FROM party_identifier i WHERE i.party_id = p.id AND i.id_type = 'TCKN' AND i.active
            ORDER BY i.id_value LIMIT 1) AS tckn
    FROM party p
    WHERE p.party_type = 'TUZEL' AND p.status = 'AKTIF'
      AND NOT EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.active AND i.id_type IN ('VKN', 'MERSIS'))
      AND EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.active AND i.id_type = 'TCKN')
      AND NOT EXISTS (SELECT 1 FROM party_sicil s WHERE s.party_id = p.id)
      AND NOT EXISTS (SELECT 1 FROM contract_card c
                      WHERE p.id IN (c.company_party_id, c.karsi_taraf_id, c.aktivasyon_party_id))
    ORDER BY p.code
"""


def siniflandir(unvan: str, tckn: str | None) -> tuple[str, str]:
    """('A'|'B', '') ya da ('D', neden). D elle bakılır, aday yazılmaz."""
    if not tckn or not tckn_gecerli(tckn):
        return "D", "tckn_gecersiz"
    if sirket_turu(unvan):
        return "D", "sirket_eki"
    if re.search(r"\d", unvan or ""):
        return "D", "unvanda_rakam"
    if not (unvan or "").strip():
        return "D", "unvan_bos"
    return ("B", "") if _ISLETME.search(_buyuk(unvan)) else ("A", "")


def _yaz(session: Session, party_id: str, durum: str, sinif: str, isaretler: dict, surum: int | None,
         aktor: str, pozisyon: str, neden: str, now: datetime) -> None:
    session.execute(
        text(
            """
            INSERT INTO party_tur_duzeltme (id, party_id, durum, eski_tur, yeni_tur, sinif, isaretler, surum,
                                            aktor, pozisyon, neden, zaman)
            VALUES (:id, :p, :d, 'TUZEL', 'GERCEK', :s, :i, :v, :a, :po, :n, :z)
            """
        ),
        {"id": str(ULID()), "p": party_id, "d": durum, "s": sinif, "i": Jsonb(isaretler), "v": surum,
         "a": aktor, "po": pozisyon, "n": neden, "z": now},
    )


def oner(session: Session, actor: Principal, now: datetime, *, kuru: bool = False) -> dict:
    """TUR-DUZELT-1: adayları ADAY yazar. Güncel satırı ADAY/ONAYLANDI/REDDEDILDI olan kart yeniden yazılmaz."""
    rows = session.execute(text(_ADAY_SQL)).mappings().all()
    guncel = _guncel(session, [r["id"] for r in rows] or ["-"])
    sayac = {"incelenen": len(rows), "A": 0, "B": 0, "D": 0, "zaten_var": 0, "yazilan": 0, "kuru": kuru}
    d_neden: dict[str, int] = {}
    for r in rows:
        sinif, neden = siniflandir(r["title_raw"], r["tckn"])
        if sinif == "D":
            sayac["D"] += 1
            d_neden[neden] = d_neden.get(neden, 0) + 1
            continue
        sayac[sinif] += 1
        if r["id"] in guncel:
            sayac["zaten_var"] += 1
            continue
        sayac["yazilan"] += 1
        if not kuru:
            _yaz(session, r["id"], "ADAY", sinif, {"sahis_isletmesi": sinif == "B", "kural": KURAL}, None,
                 actor.sub, actor.position_code, f"{KURAL}: tüzel kartta yalnız T.C. kimlik numarası var", now)
    sayac["d_neden"] = d_neden
    if not kuru:
        append_audit(session, at=now, actor=actor.sub, position=actor.position_code, action="TUR_DUZELT_ONERI",
                     object_ref="tur-duzelt:oner", detail={k: str(v) for k, v in sayac.items()})
        session.commit()
    return sayac


def _tur_degistir(session: Session, principal: Principal, party_id: str, neden: str, aday: dict, now: datetime) -> int | None:
    from mdorm.party import _outbox, _snapshot

    p = session.execute(
        text("SELECT party_type, status, version, valid_from FROM party WHERE id = :id FOR UPDATE"), {"id": party_id}
    ).mappings().one_or_none()
    if p is None or p["party_type"] != "TUZEL" or p["status"] != "AKTIF":
        return None
    vkn = session.execute(
        text("SELECT 1 FROM party_identifier WHERE party_id = :p AND active AND id_type IN ('VKN', 'MERSIS')"),
        {"p": party_id}).first()
    if vkn is not None:
        return None
    surum = int(p["version"]) + 1
    session.execute(
        text("UPDATE party SET party_type = 'GERCEK', data_class = 'KISISEL', version = :v, recorded_at = :now WHERE id = :id"),
        {"v": surum, "now": now, "id": party_id},
    )
    session.execute(
        text(
            """
            INSERT INTO entity_version (
              entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
              approved_by, approved_by_position, source, valid_from, recorded_at
            ) VALUES (
              'party', :id, :v, :snap, :diff, :neden, :kim, :kim_poz, :onay, :onay_poz, 'DIS_KAYNAK', :gun, :now
            )
            """
        ),
        {"id": party_id, "v": surum, "snap": Jsonb(_snapshot(session, party_id)),
         "diff": Jsonb({"onceki_surum": surum - 1, "party_type": ["TUZEL", "GERCEK"], "data_class": "KISISEL",
                        "kural": KURAL, "sahis_isletmesi": bool((aday.get("isaretler") or {}).get("sahis_isletmesi"))}),
         "neden": neden, "kim": aday["aktor"], "kim_poz": aday["pozisyon"], "onay": principal.sub,
         "onay_poz": principal.position_code, "gun": now.date(), "now": now},
    )
    _outbox(session, "party.updated", party_id, {"party_id": party_id, "version": surum, "party_type": "GERCEK"}, None, now)
    return surum


def karar(session: Session, principal: Principal, now: datetime, party_ids: list[str], *, onay: bool, neden: str) -> dict:
    if not onaylar(principal):
        raise MdormError("YETKI", "Kart türü düzeltmesini tüm kapsamlı Ana Veri Birimi onaylar.", 403)
    neden = (neden or "").strip()
    if len(neden) < 3:
        raise MdormError("GEREKCE", "Gerekçe yazılmalıdır.", 422)
    ids = list(dict.fromkeys(party_ids))[:5000]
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
            raise MdormError("DORT_GOZ", "Öneriyi yapan onaylayamaz.", 403)
        if not onay:
            _yaz(session, pid, "REDDEDILDI", g["sinif"], g["isaretler"], None, principal.sub, principal.position_code, neden, now)
            sayac["reddedilen"] += 1
            continue
        surum = _tur_degistir(session, principal, pid, neden, g, now)
        if surum is None:
            sayac["kontrol_gecmedi"] += 1
            continue
        _yaz(session, pid, "ONAYLANDI", g["sinif"], g["isaretler"], surum, principal.sub, principal.position_code, neden, now)
        sayac["onaylanan"] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code,
                 action="TUR_DUZELT_ONAY" if onay else "TUR_DUZELT_RED", object_ref="tur-duzelt:karar",
                 detail={**{k: str(v) for k, v in sayac.items()}, "secilen": str(len(ids))})
    session.commit()
    return sayac


def ekran(session: Session, *, durum: str = "ADAY", sinif: str = "", q: str = "", sayfa: int = 1, sayfa_boyu: int = 100) -> dict:
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (t.party_id) t.*, p.code, p.title_raw, p.party_type,
                   (SELECT string_agg(DISTINCT l.firma_no, ', ') FROM party_company_link l WHERE l.party_id = t.party_id) AS firmalar
            FROM party_tur_duzeltme t JOIN party p ON p.id = t.party_id
            ORDER BY t.party_id, t.zaman DESC, t.id DESC
            """
        )
    ).mappings().all()
    hepsi = [dict(r) for r in rows]
    ozet = {d: sum(r["durum"] == d for r in hepsi) for d in DURUM_AD}
    sec = [r for r in hepsi if (not durum or r["durum"] == durum) and (not sinif or r["sinif"] == sinif)]
    if q:
        qq = q.strip().casefold()
        sec = [r for r in sec if qq in (r["code"] or "").casefold() or qq in (r["title_raw"] or "").casefold()]
    sec.sort(key=lambda r: (r["sinif"], r["code"] or ""))
    sayfa = max(1, int(sayfa))
    bas = (sayfa - 1) * sayfa_boyu
    return {"ozet": ozet, "satirlar": sec[bas:bas + sayfa_boyu], "tum_idler": [r["party_id"] for r in sec],
            "bulunan": len(sec), "sayfa": sayfa, "sayfa_sayisi": max(1, -(-len(sec) // sayfa_boyu))}


def kart_durumu(session: Session, party_id: str) -> dict | None:
    g = _guncel(session, [party_id]).get(party_id)
    return dict(g) if g else None
