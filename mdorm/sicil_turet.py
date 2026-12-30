"""Kontör harcamadan sicil alanı türetme (0.1.184, 30.12.2026 kullanıcı isteği).

Kullanıcı: "Diğer tüm kayıtlarda ... kontör harcamadan alabileceğimiz tüm verileri alalım". Ücretsiz KYB araması
şirket türünü ve terkin tarihini ayrı alan olarak vermez; ikisi eldeki veriden türetilir:

- Şirket türü (`isletme_turu`): unvanın sonundaki ek (LİMİTED ŞİRKETİ, LTD. ŞTİ., ANONİM ŞİRKETİ, A.Ş., KOOPERATİFİ,
  KOLLEKTİF ŞİRKETİ, KOMANDİT ŞİRKETİ). Ek tanınmazsa alan boş kalır (vakıf, dernek, kamu kurumu vb.).
- Terkin tescil tarihi (`terkin_tescil`): durumu KAPANMIS olan şirkette aramanın getirdiği durum tarihi
  (ham sirket.status.date). Tasfiye ve nakil terkin değildir, yazılmaz.

party_sicil yalnız eklemeli olduğu için (0073 tetikleyicisi) eski satır değişmez: son KYB satırı, kişi, şerh ve şube
satırlarıyla birlikte aynen kopyalanır, yalnız türetilen boş alanlar doldurulur; kart TURETIM, ham'a `turetim` notu
(kaynak satır, alanlar, kural) eklenir. API'ye istek atılmaz.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.kyb import KAYNAK
from mdorm.security import Principal

KART = "TURETIM"
KURAL = "UNVAN-EKI-1 / KAPANIS-TARIHI-1"

# (desen, şirket türü). Raporun founding.legal_form biçimiyle aynı yazım.
_EKLER = (
    (r"SERMAYES[İI]\s+PAYLARA\s+B[ÖO]L[ÜU]NM[ÜU][ŞS]\s+KOMAND[İI]T\s+[ŞS][İI]R?KET[İI]?", "SERMAYESİ PAYLARA BÖLÜNMÜŞ KOMANDİT ŞİRKET"),
    (r"KOMAND[İI]T\s+([ŞS][İI]R?KET[İI]?|[ŞS]T[İI])", "KOMANDİT ŞİRKET"),
    (r"KOLLEKT[İI]F\s+([ŞS][İI]R?KET[İI]?|[ŞS]T[İI])", "KOLLEKTİF ŞİRKET"),
    (r"KOOPERAT[İI]F[İI]?", "KOOPERATİF"),
    # ANONİM ŞİRKETİ / ŞTİ / ŞİKETİ (yazım hatası) / ORTAKLIĞI / "ANONİM TÜRK SİGORTA ŞİRKETİ"
    (r"ANON[İI]M(\s+[A-ZÇĞİÖŞÜ]+){0,3}?\s+([ŞS][İI]R?KET[İI]?|[ŞS]T[İI]|ORTAKLI[ĞG]I)", "ANONİM ŞİRKET"),
    (r"(?<![A-ZÇĞİÖŞÜ])(A\s*\.\s*[ŞS]\.?|AŞ)(?![A-ZÇĞİÖŞÜ])", "ANONİM ŞİRKET"),
    (r"L[İI]M[İI]TED\s+([ŞS][İI]R?KET[İI]?|[ŞS]T[İI])", "LİMİTED ŞİRKET"),
    (r"(?<![A-ZÇĞİÖŞÜ])LTD\s*\.?\s*([ŞS]T[İI]\.?)?", "LİMİTED ŞİRKET"),
    (r"[İI]KT[İI]SAD[İI]\s+[İI][ŞS]LETMES[İI]", "İKTİSADİ İŞLETME"),
)


def _buyuk(s: str) -> str:
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


def sirket_turu(unvan: str) -> str:
    """Unvandaki son tür ekine göre şirket türü; tanınmazsa ''. Birden çok ek varsa en sondaki geçerli
    (ör. 'X A.Ş. İSTANBUL ŞUBESİ' anonim; 'Y LİMİTED ŞİRKETİ' limited)."""
    u = _buyuk(unvan)
    secilen, son = "", -1
    for desen, tur in _EKLER:
        for m in re.finditer(desen, u):
            if m.end() > son:
                secilen, son = tur, m.end()
    return secilen


def _kapanis_tarihi(satir: dict, ham: dict) -> date | None:
    if satir.get("durum") != "KAPANMIS":
        return None
    st = ((ham or {}).get("sirket") or {}).get("status") or {}
    v = str(st.get("date") or "")[:10]
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


_SON = """
    SELECT * FROM (
        SELECT DISTINCT ON (s.party_id) s.* FROM party_sicil s
        JOIN party p ON p.id = s.party_id AND p.party_type = 'TUZEL'
        WHERE TRUE {ek}
        ORDER BY s.party_id, s.sorgu_zamani DESC, s.id DESC
    ) son WHERE son.kaynak = :kaynak AND NOT son.bulunamadi
"""


def adaylar(session: Session, party_ids: list[str] | None = None) -> list[dict]:
    """Son sicil satırı KYB olan (elle ya da TOBB'dan daha yeni satırı olmayan) ve türetilecek alanı boş kartlar."""
    ek = "AND s.party_id = ANY(:ids)" if party_ids else ""
    sonuc = []
    for r in session.execute(text(_SON.format(ek=ek)), {"ids": party_ids or [], "kaynak": KAYNAK}).mappings():
        r = dict(r)
        alanlar: dict[str, Any] = {}
        if not r.get("isletme_turu"):
            t = sirket_turu(r.get("unvan") or "")
            if t:
                alanlar["isletme_turu"] = t
        if r.get("terkin_tescil") is None:
            k = _kapanis_tarihi(r, r.get("ham") or {})
            if k:
                alanlar["terkin_tescil"] = k
        if alanlar:
            sonuc.append({"satir": r, "alanlar": alanlar})
    return sonuc


def _kopya(session: Session, sicil_id: str) -> tuple[list, list, list]:
    def al(tablo: str, sira: str) -> list[dict]:
        return [dict(x) for x in session.execute(
            text(f"SELECT * FROM {tablo} WHERE sicil_id = :s ORDER BY {sira}"), {"s": sicil_id}).mappings()]

    return al("party_sicil_kisi", "tur, sira"), al("party_sicil_serh", "sira"), al("party_sicil_sube", "sira")


def calistir(session: Session, principal: Principal, now: datetime, *, kuru: bool = False,
             party_ids: list[str] | None = None) -> dict:
    from mdorm.sicil import kaydet

    liste = adaylar(session, party_ids)
    tur_say: dict[str, int] = {}
    for a in liste:
        t = a["alanlar"].get("isletme_turu")
        if t:
            tur_say[t] = tur_say.get(t, 0) + 1
    sonuc = {"durum": "KURU" if kuru else "TAMAM", "kart": len(liste),
             "isletme_turu": sum("isletme_turu" in a["alanlar"] for a in liste),
             "terkin_tescil": sum("terkin_tescil" in a["alanlar"] for a in liste),
             "tur_dagilimi": dict(sorted(tur_say.items(), key=lambda x: -x[1]))}
    if kuru:
        sonuc["ornek"] = [{"unvan": a["satir"]["unvan"], **{k: str(v) for k, v in a["alanlar"].items()}} for a in liste[:15]]
        return sonuc
    yazilan = 0
    for a in liste:
        r, alanlar = a["satir"], a["alanlar"]
        kisiler, serhler, subeler = _kopya(session, r["id"])
        alan = {k: v for k, v in r.items() if k not in ("id", "party_id", "kaynak", "kart", "evidence_id", "sorgu_zamani",
                                                      "ham", "kaydeden")}
        alan.update(alanlar)
        alan["kisiler"], alan["serhler"], alan["subeler"] = kisiler, serhler, subeler
        ham = dict(r.get("ham") or {})
        ham["turetim"] = {"kaynak_sicil_id": r["id"], "kural": KURAL,
                          "alanlar": {k: str(v) for k, v in alanlar.items()},
                          "not": "Kontör harcanmadan eldeki veriden türetildi; sicil kaydı değildir."}
        kaydet(session, r["party_id"], alan, kaynak=KAYNAK, kart=KART, evidence_id=r.get("evidence_id"), ham=ham,
               kaydeden=principal.sub, now=now)
        yazilan += 1
        if yazilan % 500 == 0:
            session.commit()
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SICIL_SORGU",
                 object_ref="sicil:turet", detail={"kural": KURAL, "kart": str(yazilan),
                                                   "isletme_turu": str(sonuc["isletme_turu"]),
                                                   "terkin_tescil": str(sonuc["terkin_tescil"])})
    session.commit()
    sonuc["yazilan"] = yazilan
    return sonuc
