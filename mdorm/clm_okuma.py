"""BP-CLM sözleşmelerinin MD-DORM'dan okunması (12.12.2026 mimari kararı, 14.12.2026 kullanıcı isteği).

BP-CLM, MD-DORM'un sözleşme alt bileşenidir; sözleşmenin asıl kaydı BP-CLM'dedir. MD-DORM bu
kayıtları kopyalamaz, BP-CLM'nin SQLite veritabanını salt okunur (mode=ro, query_only) açarak
listeler. Ayrıntı ve düzenleme BP-CLM ekranındadır.

Görünürlük: grup geneli (tum/tum) kapsamı olan herkes bütün sözleşmeleri görür; diğerleri yalnız
tarafı kendi kapsamındaki bir MD-DORM iş ortağına bağlı sözleşmeleri görür. Gerçek kişi tarafın
adı maskesiz görme yetkisi yoksa gösterilmez.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.scope import has_tum, scope_matches
from mdorm.security import Principal

_AD_SUTUNLARI = ("legal_name", "unvan", "title", "name", "display_name", "trade_name")
ROL_AD = {"hizmet_alan": "Hizmet alan", "hizmet_saglayici": "Hizmet sağlayan", "alici": "Alıcı", "satici": "Satıcı",
          "musteri": "Müşteri"}
DURUM_AD = {"inceleme_bekliyor": "İnceleme bekliyor", "taslak": "Taslak", "muzakere": "Müzakere", "onayda": "Onayda",
            "yururlukte": "Yürürlükte", "sona_erdi": "Sona erdi", "feshedildi": "Feshedildi"}


# Sunucudaki BP-CLM'nin yeri; MDORM_CLM_DB_PATH verilmezse yalnız Windows'ta bu yol denenir.
VARSAYILAN_WINDOWS = r"C:\BPCLM\bp-clm\data\bpclm.db"


def baglan(yol: str | None) -> sqlite3.Connection:
    if not yol and os.name == "nt" and Path(VARSAYILAN_WINDOWS).is_file():
        yol = VARSAYILAN_WINDOWS
    if not yol:
        raise MdormError("CLM_BAGLANTI_YOK", "BP-CLM veritabanı yolu (MDORM_CLM_DB_PATH) tanımlı değil.", 503)
    p = Path(yol)
    if not p.is_file():
        raise MdormError("CLM_BAGLANTI_YOK", "BP-CLM veritabanı dosyası bulunamadı.", 503)
    con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only = 1")
    return con


def _bp_adlari(con: sqlite3.Connection, bp_ids: set[str]) -> dict[str, str]:
    if not bp_ids:
        return {}
    try:
        sutunlar = [r[1] for r in con.execute("PRAGMA table_info(business_partners)")]
    except sqlite3.Error:
        return {}
    ad = next((s for s in _AD_SUTUNLARI if s in sutunlar), None)
    if ad is None or "bp_id" not in sutunlar:
        return {}
    yer = ",".join("?" * len(bp_ids))
    return {r[0]: r[1] or "" for r in con.execute(f"SELECT bp_id, {ad} FROM business_partners WHERE bp_id IN ({yer})", tuple(bp_ids))}


def liste(con: sqlite3.Connection, session: Session, principal: Principal, *, ara: str = "", yalniz_bagli: bool = False,
          gercek_tam: bool = False) -> dict:
    turler = {r["code"]: r["name_tr"] for r in con.execute("SELECT code, name_tr FROM contract_types")}
    sozlesmeler = [dict(r) for r in con.execute(
        """
        SELECT contract_id, contract_number, title, contract_type, type_code, status, valid_from, valid_to,
               belirsiz_sureli, annual_value, currency
        FROM contracts ORDER BY contract_number
        """
    )]
    taraflar: dict[str, list[dict]] = {}
    bp_ids: set[str] = set()
    for r in con.execute(
        """
        SELECT contract_id, id, bp_id, party_role, mdorm_id, mdorm_party_code, taraf_tarafi, rol_teyit, provider_name
        FROM contract_parties ORDER BY contract_id, id
        """
    ):
        d = dict(r)
        taraflar.setdefault(d["contract_id"], []).append(d)
        if d["bp_id"]:
            bp_ids.add(d["bp_id"])
    bp_ad = _bp_adlari(con, bp_ids)
    mdorm_ids = {t["mdorm_id"] for ts in taraflar.values() for t in ts if t["mdorm_id"]}
    parti = {}
    if mdorm_ids:
        for r in session.execute(
            text("SELECT id, code, party_type, title_raw, scope_sektor, scope_firma FROM party WHERE id = ANY(:ids)"),
            {"ids": list(mdorm_ids)},
        ).mappings():
            parti[r["id"]] = dict(r)
    tum = has_tum(principal)
    q = (ara or "").strip().casefold()
    out = []
    for s in sozlesmeler:
        ts = taraflar.get(s["contract_id"], [])
        bagli = [t for t in ts if t["mdorm_id"] in parti]
        if not tum and not any(scope_matches(principal, parti[t["mdorm_id"]]["scope_sektor"], parti[t["mdorm_id"]]["scope_firma"])
                               for t in bagli):
            continue
        if yalniz_bagli and not bagli:
            continue
        gorunen = []
        for t in ts:
            p = parti.get(t["mdorm_id"]) if t["mdorm_id"] else None
            if p is not None:
                ad = p["title_raw"] if (p["party_type"] == "TUZEL" or gercek_tam) else "(gerçek kişi)"
            else:
                ad = bp_ad.get(t["bp_id"] or "", "") or (t["provider_name"] or "")
            gorunen.append({"rol": ROL_AD.get(t["party_role"], t["party_role"]), "biz": t["taraf_tarafi"] == "biz",
                            "teyit_bekliyor": t["rol_teyit"] == "teyit_bekliyor", "ad": ad,
                            "mdorm_id": p["id"] if p else None, "mdorm_kod": p["code"] if p else None})
        kayit = {
            "id": s["contract_id"], "no": s["contract_number"], "baslik": s["title"],
            "tur": turler.get(s["type_code"] or "", "") or s["type_code"] or s["contract_type"],
            "durum": DURUM_AD.get(s["status"], s["status"]), "baslangic": s["valid_from"] or "",
            "bitis": "Belirsiz süreli" if s["belirsiz_sureli"] else (s["valid_to"] or ""),
            "taraflar": gorunen, "bagli": len(bagli),
        }
        if q and q not in f"{kayit['no']} {kayit['baslik']} {' '.join(t['ad'] for t in gorunen)}".casefold():
            continue
        out.append(kayit)
    return {
        "sozlesmeler": out,
        "ozet": {"toplam": len(sozlesmeler), "gorunen": len(out),
                 "bagli_sozlesme": sum(1 for s in sozlesmeler if any(t["mdorm_id"] in parti for t in taraflar.get(s["contract_id"], []))),
                 "rol_teyit_bekleyen": sum(1 for ts in taraflar.values() for t in ts if t["rol_teyit"] == "teyit_bekliyor")},
    }
