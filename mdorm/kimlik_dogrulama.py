"""Gerçek kişi akışı ve bireysel kimlik doğrulaması (14 Aralık 2026 kullanıcı isteği).

Hibrit akış: gerçek kişi kaydında önce VKN ile TOBB/MERSİS sicili sorgulanır (mdorm.sicil).
Sicilde kaydı olan şahıs işletmesidir (tacir): sicil alanları, ticari mümessil ve ehliyet
şerhleri (velayet, vesayet, yasal danışmanlık) sicil tablolarında tutulur. Ticari kaydı olmayan
bireysel kişi için kimlik KPS, e-Devlet onaylı paylaşım ya da yetkili KYC sağlayıcısıyla
doğrulanır. MD-DORM doğrulamayı kendisi yapmaz (KPS erişimi yok); sağlayıcının SONUCUNU kaydeder.

KVKK veri en azlığı: anne/baba adı, doğum yeri, medeni hal ve kimlik kartı seri numarası
saklanmaz; yalnız eşleşme işaretleri, vefat durumu ve adres kodu (UAVT) tutulur.
Esnaf ve Sanatkârlar Odası'na kayıtlı küçük esnaf MERSİS'te yoktur (ESBİS); bu durumda sicil
"bulunamadı" döner ve kişi bireysel akışa düşer.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal

YONTEMLER = ("KPS", "EDEVLET_ONAY", "KYC_SAGLAYICI", "BELGE_ELLE")
SONUCLAR = ("DOGRULANDI", "ESLESMEDI", "VEFAT", "BULUNAMADI", "HATA")
DAYANAKLAR = ("SOZLESME", "KANUNI_YUKUMLULUK", "ACIK_RIZA", "MESRU_MENFAAT")
YAZAN_ROLLER = frozenset({"KVKK_SORUMLUSU", "ANA_VERI_BIRIMI", "SVC_NEXUS"})
_ALANLAR = ("yontem", "saglayici", "sonuc", "ad_soyad_eslesti", "dogum_tarihi_eslesti", "kimlik_karti_gecerli",
            "yabanci_kimlik", "uavt_kodu", "il", "ilce", "dayanak", "dayanak_ref", "kanit_ref")
_SAKLANMAZ = ("anne", "baba", "dogum_yeri", "medeni", "seri", "tckn", "kimlik_no", "ad", "soyad")


def akis(session: Session, party_id: str) -> dict:
    """Kaydın hangi doğrulama yolunda olduğunu söyler; yazmaz."""
    p = session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": party_id}).scalar()
    if p is None:
        raise MdormError("YOK", "Kayıt yok.", 404)
    s = session.execute(
        text("SELECT bulunamadi, kayit_turu FROM party_sicil WHERE party_id = :p ORDER BY sorgu_zamani DESC, id DESC LIMIT 1"),
        {"p": party_id},
    ).mappings().one_or_none()
    if p == "TUZEL":
        return {"tur": "TUZEL", "yol": "SICIL" if s and not s["bulunamadi"] else "SICIL_SORGUSU_GEREKIR"}
    if s is not None and not s["bulunamadi"]:
        return {"tur": "GERCEK", "yol": "SAHIS_ISLETMESI"}
    vkn = session.execute(
        text("SELECT 1 FROM party_identifier WHERE party_id = :p AND id_type = 'VKN' AND active LIMIT 1"), {"p": party_id}
    ).scalar()
    if s is None and vkn:
        return {"tur": "GERCEK", "yol": "SICIL_SORGUSU_GEREKIR"}
    d = guncel(session, party_id)
    return {"tur": "GERCEK", "yol": "BIREYSEL", "dogrulama": d["sonuc"] if d else "YAPILMADI"}


def guncel(session: Session, party_id: str) -> dict | None:
    r = session.execute(
        text("SELECT * FROM party_kimlik_dogrulama WHERE party_id = :p ORDER BY zaman DESC, id DESC LIMIT 1"), {"p": party_id}
    ).mappings().one_or_none()
    return dict(r) if r else None


def _bool(v):
    if v is None or isinstance(v, bool):
        return v
    raise MdormError("BICIM", "Eşleşme alanları true, false ya da boş olmalıdır.", 422)


def kaydet(session: Session, principal: Principal, party_id: str, body: dict, now: datetime) -> dict:
    if not isinstance(body, dict):
        raise MdormError("BICIM", "Gövde eksik.", 422)
    if not (set(principal.roles) & YAZAN_ROLLER):
        raise MdormError("YETKI", "Kimlik doğrulama sonucunu KVKK sorumlusu, ana veri birimi ya da servis hesabı yazar.", 403)
    fazla = sorted(k for k in body if any(x in k.lower() for x in _SAKLANMAZ) and k not in _ALANLAR)
    if fazla:
        raise MdormError("KVKK", "Bu alanlar saklanmaz (veri en azlığı): " + ", ".join(fazla), 422)
    p = session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": party_id}).scalar()
    if p is None:
        raise MdormError("YOK", "Kayıt yok.", 404)
    if p != "GERCEK":
        raise MdormError("TUR", "Kimlik doğrulaması yalnız gerçek kişi içindir; tüzel kişi sicille doğrulanır.", 422)
    yontem, sonuc, dayanak = body.get("yontem"), body.get("sonuc"), body.get("dayanak")
    if yontem not in YONTEMLER or sonuc not in SONUCLAR or dayanak not in DAYANAKLAR:
        raise MdormError("BICIM", "yontem, sonuc ve dayanak tanımlı değerlerden biri olmalıdır.", 422)
    if dayanak == "ACIK_RIZA" and not str(body.get("dayanak_ref") or "").strip():
        raise MdormError("KVKK", "Açık rıza dayanağında rıza kaydının referansı zorunludur.", 422)
    from ulid import ULID

    rid = str(ULID())
    deger = {
        "id": rid, "party": party_id, "yontem": yontem, "saglayici": str(body.get("saglayici") or "")[:200],
        "sonuc": sonuc, "adsoyad": _bool(body.get("ad_soyad_eslesti")), "dogum": _bool(body.get("dogum_tarihi_eslesti")),
        "kart": _bool(body.get("kimlik_karti_gecerli")), "yabanci": bool(body.get("yabanci_kimlik") or False),
        "uavt": str(body.get("uavt_kodu") or "")[:20], "il": str(body.get("il") or "")[:100], "ilce": str(body.get("ilce") or "")[:100],
        "dayanak": dayanak, "dref": str(body.get("dayanak_ref") or "")[:200], "kref": str(body.get("kanit_ref") or "")[:200],
        "now": now, "kim": principal.sub, "poz": principal.position_code or "",
    }
    session.execute(
        text(
            """
            INSERT INTO party_kimlik_dogrulama (id, party_id, yontem, saglayici, sonuc, ad_soyad_eslesti, dogum_tarihi_eslesti,
              kimlik_karti_gecerli, yabanci_kimlik, uavt_kodu, il, ilce, dayanak, dayanak_ref, kanit_ref, zaman, kaydeden, pozisyon)
            VALUES (:id, :party, :yontem, :saglayici, :sonuc, :adsoyad, :dogum, :kart, :yabanci, :uavt, :il, :ilce,
                    :dayanak, :dref, :kref, :now, :kim, :poz)
            """
        ),
        deger,
    )
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KIMLIK_DOGRULAMA",
                 object_ref=f"party:{party_id}", detail={"id": rid, "yontem": yontem, "sonuc": sonuc, "dayanak": dayanak})
    return {"id": rid, "sonuc": sonuc, "yontem": yontem}
