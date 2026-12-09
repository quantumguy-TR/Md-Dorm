"""Ana veri doğrulama kuralları. Canlı kamu veya Nexus çağrısı yoktur."""

from __future__ import annotations

from datetime import date, timedelta

from mdorm.errors import MdormError
from mdorm.validators import tckn_gecerli

INSTRUMENT_KINDS = frozenset({"TEMINAT_MEKTUBU", "IPOTEK", "CEK", "SENET"})
COLLATERAL_KINDS = frozenset({"TEMINAT_MEKTUBU", "IPOTEK"})
OBLIGATION_KINDS = frozenset({"SLA", "CEZAI_SART", "FIYAT"})
DATE_KINDS = frozenset({"YENILEME", "FESIH", "IHBAR"})
LICENSE_KINDS = frozenset({"EPDK", "CEVRE", "ISLETME"})
AUTHORITY_DOC_KINDS = frozenset({"IMZA_SIRKULERI", "VEKALETNAME"})
DISPUTE_KINDS = frozenset({"DAVA", "ICRA", "UYUSMAZLIK"})
IP_KINDS = frozenset({"MARKA", "FIKRI"})
CHANNEL_KINDS = frozenset({"ONLINE", "POS", "DBS"})
LOGISTICS_KINDS = frozenset({"KARGO", "NAKLIYE", "NAVLUN", "DEPO_ICI", "SATINALMA", "SATIS"})
CUSTOMS_DIRECTIONS = frozenset({"ITHALAT", "IHRACAT"})
LOCATION_KINDS = frozenset({"DIGER", "AKARYAKIT", "GES"})
SERVICE_KINDS = frozenset({"ISG", "CEVRE", "TEKNOLOJI", "TEMIZLIK"})
LIFE_NEXT = {
    "TASLAK": frozenset({"AKTIF"}),
    "AKTIF": frozenset({"DURDURULDU"}),
    "DURDURULDU": frozenset({"AKTIF", "ARSIV"}),
    "ARSIV": frozenset(),
}
PARTY_ROLES = frozenset({
    "MUSTERI", "TEDARIKCI", "LOJISTIK", "BANKA", "KAMU",
    "BAYI", "OEM", "GUMRUK_MUSAVIRI",
    "LOJISTIK_KARGO", "LOJISTIK_NAKLIYE", "LOJISTIK_NAVLUN", "LOJISTIK_DEPO",
    "LOJISTIK_SATINALMA", "LOJISTIK_SATIS",
})


def _reject_tckn(value: str, field: str) -> None:
    digits = "".join(char for char in str(value) if char.isdigit())
    if len(digits) == 11 and tckn_gecerli(digits):
        raise MdormError("KIMLIK", f"{field} gerçek TCKN taşıyamaz.", 422)


def compute_deadline(kind: str, anchor: date, notice_days: int) -> date:
    """Yenileme ve fesih son günü çapa eksi ihbar. İhbar son günü çapa artı süre."""
    if kind not in DATE_KINDS:
        raise MdormError("KURAL", "Kritik tarih türü yenileme, fesih veya ihbar olmalıdır.", 422)
    if notice_days < 0:
        raise MdormError("KURAL", "İhbar günü negatif olamaz.", 422)
    if kind == "IHBAR":
        return anchor + timedelta(days=notice_days)
    return anchor - timedelta(days=notice_days)


def rule_instrument(payload: dict) -> None:
    if payload.get("kind") not in INSTRUMENT_KINDS:
        raise MdormError("KURAL", "Finans aracı teminat, ipotek, çek veya senet olmalıdır.", 422)
    _reject_tckn(str(payload.get("reference_code") or ""), "reference_code")


def rule_collateral(instrument_kind: str) -> None:
    if instrument_kind not in COLLATERAL_KINDS:
        raise MdormError("KURAL", "Teminat bağı yalnız teminat mektubu veya ipotek ile kurulur.", 422)


def rule_obligation(payload: dict) -> None:
    if payload.get("kind") not in OBLIGATION_KINDS:
        raise MdormError("KURAL", "Yükümlülük SLA, cezai şart veya fiyat olmalıdır.", 422)


def rule_license(payload: dict) -> None:
    if payload.get("kind") not in LICENSE_KINDS:
        raise MdormError("KURAL", "Lisans EPDK, çevre veya işletme olmalıdır.", 422)
    _reject_tckn(str(payload.get("reference_code") or ""), "reference_code")


def rule_authority_doc(payload: dict) -> None:
    if payload.get("kind") not in AUTHORITY_DOC_KINDS:
        raise MdormError("KURAL", "Yetki belgesi imza sirküleri veya vekaletname olmalıdır.", 422)


def rule_kvkk_parties(controller: str, processor: str) -> None:
    if not controller or not processor or controller == processor:
        raise MdormError("KURAL", "Veri işleyen sözleşmesinde iki ayrı taraf gerekir.", 422)


def rule_dispute(payload: dict) -> None:
    if payload.get("kind") not in DISPUTE_KINDS:
        raise MdormError("KURAL", "Uyuşmazlık dava, icra veya uyuşmazlık olmalıdır.", 422)


def rule_ip(payload: dict) -> None:
    if payload.get("kind") not in IP_KINDS:
        raise MdormError("KURAL", "Fikri mülkiyet marka veya fikri kayıt olmalıdır.", 422)


def rule_channel(payload: dict) -> None:
    if payload.get("kind") not in CHANNEL_KINDS:
        raise MdormError("KURAL", "Tahsilat kanalı online, POS veya DBS olmalıdır.", 422)


def rule_logistics(payload: dict) -> None:
    if payload.get("kind") not in LOGISTICS_KINDS:
        raise MdormError("KURAL", "Lojistik türü kargo, nakliye, navlun, depo, satınalma veya satış olmalıdır.", 422)


def rule_customs(payload: dict) -> None:
    if payload.get("direction") not in CUSTOMS_DIRECTIONS:
        raise MdormError("KURAL", "Gümrük kaydı ithalat veya ihracat olmalıdır.", 422)
    if not str(payload.get("gtip_code") or "").strip():
        raise MdormError("KURAL", "GTİP kodu zorunludur.", 422)


def rule_location(payload: dict) -> None:
    if payload.get("location_kind") not in LOCATION_KINDS:
        raise MdormError("KURAL", "Lokasyon türü akaryakıt, GES veya diğer olmalıdır.", 422)


def rule_party_role(payload: dict) -> None:
    if payload.get("role_type") not in PARTY_ROLES:
        raise MdormError("KURAL", "Taraf rolü katalogda yok.", 422)


def rule_service(payload: dict) -> None:
    if payload.get("kind") not in SERVICE_KINDS:
        raise MdormError("KURAL", "Ortak hizmet İSG, çevre, teknoloji veya temizlik olmalıdır.", 422)


def rule_payroll(payload: dict) -> None:
    banned = {"amount", "salary", "ucret", "maas", "tutar"}
    if banned & {str(key).lower() for key in payload}:
        raise MdormError("KURAL", "Bordro referansı tutar taşımaz.", 422)


def rule_life(current: str, target: str) -> None:
    if target not in LIFE_NEXT.get(current, frozenset()):
        raise MdormError("KURAL", "Ürün yaşam döngüsü bu geçişe izin vermez.", 422)


def rule_template(payload: dict) -> None:
    version = int(payload.get("version_no") or 0)
    if version < 1 or not str(payload.get("body_text") or "").strip():
        raise MdormError("KURAL", "Şablon sürümü ve metni zorunludur.", 422)
