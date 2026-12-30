"""Altın kayıt (veri) işareti (0.1.179, 30.12.2026).

Kullanıcı isteği: "fraud.com sonuçlarını kullanarak içerideki müşteri kartlarının doğrulanmış ve eksiksiz
olanlarını altın kayıt için işaretleyelim."

Kural ALTIN-KAYIT-1 yalnız öneri üretir (ADAY). İşareti Ana Veri Birimi (tüm kapsamlı) gerekçeyle onaylar
ya da reddeder; öneren yerel komuttur, onaylayan insandır (dört göz). Satırlar yalnız eklenir.
Kartın verisi sonradan bozulursa (KYB bayrağı, durum, unvan, aktarım sorunu) kural ADAY/ONAYLANDI işaretini
DUSTU yapar. altin_yasam (sözleşme/CLM yaşamı ve finans kapısı) bu işaretten etkilenmez.

Kapsam: Logo'da 120 (alıcılar) hesap kodlu kartla gelen tüzel müşteri. Gerçek kişi müşteri KYB'de yoktur,
ilk turda işaretlenmez.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session
from ulid import ULID

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.kyb import KAYNAK as KYB_KAYNAK
from mdorm.security import Principal
from mdorm.turkish import normalize_title

KURAL = "ALTIN-KAYIT-1"
MUSTERI_ONEK = "120"
UYGUN_BANT = ("gostergesiz", "dusuk")

# Kontrol kodu -> ekranda görünen ad. Sıra ekrandaki sıradır.
KONTROL_AD = {
    "kart_aktif": "Kart aktif",
    "vkn": "Geçerli, tek vergi numarası",
    "kyb_eslesti": "fraud.com'da vergi numarasıyla eşleşti",
    "kyb_aktif": "Sicil durumu aktif",
    "bayrak_yok": "Süren risk bayrağı yok",
    "bant_uygun": "fraud.com risk bandı düşük ya da göstergesiz",
    "oneri_dusuk": "MD-DORM risk önerisi Düşük",
    "karar_engel_yok": "Geçerli Orta/Yüksek risk kararı yok",
    "mersis": "MERSİS numarası var",
    "unvan_ayni": "Unvan fraud.com ile aynı",
    "il": "İl var",
    "adres": "Adres var",
    "vergi_dairesi": "Vergi dairesi var",
    "firma_bagi": "Logo firma bağı var",
    "aktarim_sorunsuz": "Açık aktarım sorunu yok",
}
DOGRULAMA = ("kyb_eslesti", "kyb_aktif", "bayrak_yok", "bant_uygun", "oneri_dusuk", "karar_engel_yok", "unvan_ayni")
SINIF_AD = {"TAM": "Tüm kontroller geçti", "UNVAN_FARKI": "Yalnız unvan yazımı farklı (teyit gerekir)"}
DURUM_AD = {"ADAY": "Aday", "ONAYLANDI": "Altın kayıt", "REDDEDILDI": "Reddedildi", "DUSTU": "Düştü"}


def _id() -> str:
    return str(ULID())


def onaylar(principal: Principal | None) -> bool:
    from mdorm.scope import has_tum

    return principal is not None and principal.has("ANA_VERI_BIRIMI") and has_tum(principal)


_KARTLAR = f"""
WITH ak AS (
    -- Aktarım satırları kart başına tek geçişte toplanır (0.1.180: kart başına alt sorgu tüm tabloyu tarıyordu).
    SELECT a.party_id,
           bool_or(a.durum = 'TERFI' AND coalesce(a.ham ->> 'kart_kodu', '') LIKE '{MUSTERI_ONEK}%') AS musteri,
           bool_or(a.durum = 'TERFI' AND coalesce(a.diger ->> 'il', a.ham ->> 'il', '') <> '') AS logo_il,
           bool_or(a.durum = 'TERFI' AND coalesce(a.diger ->> 'adres', a.ham ->> 'adres', '') <> '') AS adres,
           bool_or(a.durum = 'TERFI' AND coalesce(a.diger ->> 'vergi_dairesi', a.ham ->> 'vergi_dairesi', '') <> '') AS vergi_dairesi,
           bool_or(a.durum IN ('SORUNLU', 'KAYNAKTA_DEGISTI')) AS aktarim_sorun
    FROM aktarim_satir a WHERE a.party_id IS NOT NULL {{ak_ek}}
    GROUP BY a.party_id
), kyb AS (
    SELECT DISTINCT ON (s.party_id) s.party_id, s.id AS sicil_id, s.unvan, s.mersis_no, s.vergi_no, s.durum, s.il,
           s.bulunamadi, s.ham
    FROM party_sicil s WHERE s.kaynak = '{KYB_KAYNAK}' {{s_ek}}
    ORDER BY s.party_id, s.sorgu_zamani DESC, s.id DESC
), vkn AS (
    SELECT i.party_id, array_agg(i.id_value) AS vkn FROM party_identifier i
    WHERE i.id_type = 'VKN' AND i.active GROUP BY i.party_id
), oneri AS (
    SELECT DISTINCT ON (r.party_id) r.party_id, r.seviye FROM party_risk r WHERE r.tur = 'KURAL'
    ORDER BY r.party_id, r.zaman DESC, r.id DESC
), engel AS (
    SELECT DISTINCT r.party_id FROM party_risk r WHERE r.tur = 'KARAR' AND r.seviye IN ('ORTA', 'YUKSEK')
      AND (r.gecerlilik_bitis IS NULL OR r.gecerlilik_bitis > CURRENT_DATE)
), bag AS (
    SELECT l.party_id, count(*) AS firma_bagi FROM party_company_link l WHERE l.status = 'AKTIF' GROUP BY l.party_id
)
SELECT p.id, p.code, p.status, p.title_raw, p.title_norm, p.party_type, p.scope_sektor, p.scope_firma,
       v.vkn, k.sicil_id, k.unvan AS kyb_unvan, k.mersis_no, k.vergi_no AS kyb_vkn, k.durum AS kyb_durum, k.il AS kyb_il,
       k.bulunamadi, k.ham, o.seviye AS oneri, (e.party_id IS NOT NULL) AS karar_engel,
       coalesce(b.firma_bagi, 0) AS firma_bagi, ak.logo_il, ak.adres, ak.vergi_dairesi, ak.aktarim_sorun
FROM party p
JOIN ak ON ak.party_id = p.id AND ak.musteri
LEFT JOIN kyb k ON k.party_id = p.id
LEFT JOIN vkn v ON v.party_id = p.id
LEFT JOIN oneri o ON o.party_id = p.id
LEFT JOIN engel e ON e.party_id = p.id
LEFT JOIN bag b ON b.party_id = p.id
WHERE p.party_type = 'TUZEL' {{ek}}
ORDER BY p.code
"""


def _kontrol(r: dict) -> dict[str, bool]:
    sirket = ((r.get("ham") or {}).get("sirket") or {}) if r.get("sicil_id") else {}
    bant = str((sirket.get("risk_score") or {}).get("band") or "")
    bayraklar = [b for b in (sirket.get("active_risk_flags") or []) if isinstance(b, str)]
    vkn = list(r.get("vkn") or [])
    eslesti = bool(r.get("sicil_id")) and not r.get("bulunamadi")
    return {
        "kart_aktif": r["status"] == "AKTIF",
        "vkn": len(vkn) == 1,
        "kyb_eslesti": eslesti and len(vkn) == 1 and str(r.get("kyb_vkn") or "") == vkn[0],
        "kyb_aktif": eslesti and str(r.get("kyb_durum") or "") == "AKTIF",
        "bayrak_yok": eslesti and not bayraklar,
        "bant_uygun": eslesti and bant in UYGUN_BANT,
        "oneri_dusuk": r.get("oneri") == "DUSUK",
        "karar_engel_yok": not r.get("karar_engel"),
        "mersis": bool(str(r.get("mersis_no") or "").strip()),
        "unvan_ayni": eslesti and normalize_title(str(r.get("kyb_unvan") or "")) == (r.get("title_norm") or ""),
        "il": bool(str(r.get("kyb_il") or "").strip()) or bool(r.get("logo_il")),
        "adres": bool(r.get("adres")),
        "vergi_dairesi": bool(r.get("vergi_dairesi")),
        "firma_bagi": int(r.get("firma_bagi") or 0) > 0,
        "aktarim_sorunsuz": not r.get("aktarim_sorun"),
    }


def _sinif(k: dict[str, bool]) -> str | None:
    """Tüm kontroller geçtiyse TAM; yalnız unvan tutmuyorsa UNVAN_FARKI; yoksa aday değil."""
    eksik = [kod for kod, ok in k.items() if not ok]
    if not eksik:
        return "TAM"
    if eksik == ["unvan_ayni"]:
        return "UNVAN_FARKI"
    return None


def _guncel(session: Session, party_ids: list[str] | None = None) -> dict[str, dict]:
    ek = "WHERE party_id = ANY (:ids)" if party_ids else ""
    rows = session.execute(
        text(f"SELECT DISTINCT ON (party_id) * FROM party_altin_isaret {ek} ORDER BY party_id, zaman DESC, id DESC"),
        {"ids": party_ids} if party_ids else {},
    ).mappings().all()
    return {r["party_id"]: dict(r) for r in rows}


def degerlendir(session: Session, party_ids: list[str] | None = None) -> list[dict]:
    if party_ids:
        sql = _KARTLAR.format(ek="AND p.id = ANY (:ids)", ak_ek="AND a.party_id = ANY (:ids)", s_ek="AND s.party_id = ANY (:ids)")
    else:
        sql = _KARTLAR.format(ek="", ak_ek="", s_ek="")
    rows = session.execute(text(sql), {"ids": party_ids} if party_ids else {}).mappings().all()
    sonuc = []
    for r in rows:
        k = _kontrol(dict(r))
        sonuc.append({**dict(r), "kontrol": k, "sinif": _sinif(k)})
    return sonuc


def _yaz(session: Session, party_id: str, durum: str, sinif: str, kontrol: dict, sicil_id: str | None,
         aktor: str, pozisyon: str, neden: str, now: datetime) -> None:
    from psycopg.types.json import Jsonb

    session.execute(
        text(
            """
            INSERT INTO party_altin_isaret (id, party_id, durum, sinif, kural, kontrol, sicil_id, aktor, pozisyon, neden, zaman)
            VALUES (:id, :p, :d, :s, :k, :kt, :si, :a, :po, :n, :z)
            """
        ),
        {"id": _id(), "p": party_id, "d": durum, "s": sinif, "k": KURAL, "kt": Jsonb(kontrol), "si": sicil_id,
         "a": aktor, "po": pozisyon, "n": neden, "z": now},
    )


def oner(session: Session, actor: Principal, now: datetime, *, kuru: bool = False,
         party_ids: list[str] | None = None) -> dict:
    """Kuralı çalıştırır: yeni uygun kart ADAY, bozulan ADAY/ONAYLANDI DUSTU. Çıktı yalnız sayıdır."""
    kartlar = degerlendir(session, party_ids)
    guncel = _guncel(session, party_ids)
    sayac = {"musteri_tuzel": len(kartlar), "tam": 0, "unvan_farki": 0, "yeni_aday": 0, "sinif_degisti": 0,
             "dustu": 0, "onayli": 0, "reddedilmis": 0, "kuru": kuru}
    eksik: dict[str, int] = {kod: 0 for kod in KONTROL_AD}
    for c in kartlar:
        for kod, ok in c["kontrol"].items():
            if not ok:
                eksik[kod] += 1
        s = c["sinif"]
        if s == "TAM":
            sayac["tam"] += 1
        elif s == "UNVAN_FARKI":
            sayac["unvan_farki"] += 1
        g = guncel.get(c["id"])
        gd = g["durum"] if g else None
        if s is None:
            if gd in ("ADAY", "ONAYLANDI"):
                sayac["dustu"] += 1
                if not kuru:
                    _yaz(session, c["id"], "DUSTU", g["sinif"], c["kontrol"], c["sicil_id"], actor.sub, actor.position_code,
                         "Kural kontrolü artık geçmiyor: " + ", ".join(k for k, ok in c["kontrol"].items() if not ok), now)
            continue
        if gd == "ONAYLANDI":
            sayac["onayli"] += 1
            continue
        if gd == "REDDEDILDI" and g["sinif"] == s:
            sayac["reddedilmis"] += 1
            continue
        if gd == "ADAY" and g["sinif"] == s:
            continue
        if gd == "ADAY":
            sayac["sinif_degisti"] += 1
        else:
            sayac["yeni_aday"] += 1
        if not kuru:
            _yaz(session, c["id"], "ADAY", s, c["kontrol"], c["sicil_id"], actor.sub, actor.position_code,
                 f"{KURAL}: {SINIF_AD[s]}", now)
    sayac["eksik_kontrol"] = eksik
    if not kuru:
        append_audit(session, at=now, actor=actor.sub, position=actor.position_code, action="ALTIN_ISARET_ONERI",
                     object_ref="altin-isaret:kural", detail={k: v for k, v in sayac.items() if k != "eksik_kontrol"})
        session.commit()
    return sayac


def karar(session: Session, principal: Principal, now: datetime, party_ids: list[str], *, onay: bool, neden: str) -> dict:
    """Ana Veri Birimi ADAY kartları onaylar (ONAYLANDI) ya da reddeder. Onayda kontroller yeniden yapılır:
    veri bozulduysa kart onaylanmaz. UNVAN_FARKI sınıfında onay, unvan farkının teyit edildiği anlamına gelir."""
    if not onaylar(principal):
        raise MdormError("YETKI", "Altın kayıt işaretini tüm kapsamlı Ana Veri Birimi onaylar.", 403)
    neden = (neden or "").strip()
    if len(neden) < 3:
        raise MdormError("GEREKCE", "Gerekçe yazılmalıdır.", 422)
    ids = list(dict.fromkeys(party_ids))[:5000]
    if not ids:
        raise MdormError("SECIM", "Kart seçilmedi.", 422)
    guncel = _guncel(session, ids)
    simdi = {c["id"]: c for c in degerlendir(session, ids)}
    sayac = {"onaylanan": 0, "reddedilen": 0, "aday_degil": 0, "kontrol_gecmedi": 0}
    for pid in ids:
        g = guncel.get(pid)
        if not g or g["durum"] != "ADAY":
            sayac["aday_degil"] += 1
            continue
        c = simdi.get(pid)
        if onay:
            if c is None or c["sinif"] is None:
                sayac["kontrol_gecmedi"] += 1
                continue
            _yaz(session, pid, "ONAYLANDI", c["sinif"], c["kontrol"], c["sicil_id"], principal.sub, principal.position_code,
                 neden, now)
            sayac["onaylanan"] += 1
        else:
            _yaz(session, pid, "REDDEDILDI", g["sinif"], (c or {}).get("kontrol") or g["kontrol"], g["sicil_id"],
                 principal.sub, principal.position_code, neden, now)
            sayac["reddedilen"] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code,
                 action="ALTIN_ISARET_ONAY" if onay else "ALTIN_ISARET_RED", object_ref="altin-isaret:karar",
                 detail={**sayac, "secilen": len(ids)})
    session.commit()
    return sayac


BENZERLIK_ARALIK = {"90": (90.0, 101.0), "70": (70.0, 90.0), "50": (50.0, 70.0), "0": (0.0, 50.0)}
BENZERLIK_AD = {"90": "%90 ve üstü", "70": "%70–89", "50": "%50–69", "0": "%50'nin altı"}


def _benzerlik(session: Session, satirlar: list[dict]) -> None:
    """MD-DORM unvanı ile fraud.com unvanının benzerlik yüzdesi. Eşleme eşikleriyle aynı ölçü:
    iki unvan normalize_title ile katlanır, PostgreSQL pg_trgm similarity() ile karşılaştırılır (0–100)."""
    cift = [(i, normalize_title(r.get("title_raw") or ""), normalize_title(r.get("kyb_unvan") or ""))
            for i, r in enumerate(satirlar) if r.get("kyb_unvan")]
    for r in satirlar:
        r["benzerlik"] = None
    if not cift:
        return
    rows = session.execute(
        text("SELECT k, similarity(a, b) FROM unnest(CAST(:k AS int[]), CAST(:a AS text[]), CAST(:b AS text[])) AS t(k, a, b)"),
        {"k": [c[0] for c in cift], "a": [c[1] for c in cift], "b": [c[2] for c in cift]},
    ).all()
    for k, v in rows:
        satirlar[k]["benzerlik"] = round(float(v or 0.0) * 100, 1)


def ekran(session: Session, *, durum: str = "ADAY", sinif: str = "", q: str = "", benzerlik: str = "", sayfa: int = 1,
          sayfa_boyu: int = 100) -> dict:
    """Güncel işaretler: özet + süzülmüş liste. Liste tüm kapsamlı Ana Veri Birimi içindir."""
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (i.party_id) i.*, p.code, p.title_raw, s.unvan AS kyb_unvan, s.mersis_no
            FROM party_altin_isaret i JOIN party p ON p.id = i.party_id
            LEFT JOIN party_sicil s ON s.id = i.sicil_id
            ORDER BY i.party_id, i.zaman DESC, i.id DESC
            """
        )
    ).mappings().all()
    hepsi = [dict(r) for r in rows]
    _benzerlik(session, hepsi)
    ozet = {d: {s: sum(r["durum"] == d and r["sinif"] == s for r in hepsi) for s in SINIF_AD} for d in DURUM_AD}
    sec = [r for r in hepsi if (not durum or r["durum"] == durum) and (not sinif or r["sinif"] == sinif)]
    if q:
        qq = q.strip().casefold()
        sec = [r for r in sec if qq in (r["code"] or "").casefold() or qq in (r["title_raw"] or "").casefold()
               or qq in (r["mersis_no"] or "")]
    if benzerlik in BENZERLIK_ARALIK:
        alt, ust = BENZERLIK_ARALIK[benzerlik]
        sec = [r for r in sec if r["benzerlik"] is not None and alt <= r["benzerlik"] < ust]
    # Önce TAM, sonra unvan farkı benzerliği yüksekten düşüğe.
    sec.sort(key=lambda r: (r["sinif"] != "TAM", -(r["benzerlik"] or 0.0), r["code"] or ""))
    farkli = [r for r in hepsi if r["sinif"] == "UNVAN_FARKI" and r["durum"] == "ADAY"]
    dagilim = {k: sum(1 for r in farkli if r["benzerlik"] is not None and a <= r["benzerlik"] < u)
               for k, (a, u) in BENZERLIK_ARALIK.items()}
    sayfa = max(1, int(sayfa))
    bas = (sayfa - 1) * sayfa_boyu
    return {"ozet": ozet, "benzerlik_dagilim": dagilim, "satirlar": sec[bas:bas + sayfa_boyu], "tum_idler": [r["party_id"] for r in sec],
            "bulunan": len(sec), "sayfa": sayfa, "sayfa_sayisi": max(1, -(-len(sec) // sayfa_boyu))}


def kart_durumu(session: Session, party_id: str) -> dict | None:
    g = _guncel(session, [party_id]).get(party_id)
    return dict(g) if g else None
