"""Ortak kapsam kapısı. API ve arayüz aynı işlevi kullanır.

Boş sektör veya boş firma hiçbir kayıt görmez. Grup rolü bu kuralı gevşetmez.
Tüm kiracılar yalnız açık `tum` kapsamıyla görünür.
"""

from __future__ import annotations

from sqlalchemy import text

from mdorm.errors import MdormError
from mdorm.security import Principal

GROUP_READ_ROLES = frozenset({"ANA_VERI_BIRIMI", "IC_DENETIM", "KVKK_SORUMLUSU", "HUKUK", "SVC_NEXUS"})
TUM = "tum"


def _pair_sees(pairs: tuple[tuple[str, str], ...], sector_set: set[str], firm_set: set[str]) -> bool:
    for sektor, firma in pairs:
        if (sektor == TUM or sektor in sector_set) and (firma == TUM or firma in firm_set):
            return True
    return False


def principal_pairs(principal: Principal) -> tuple[tuple[str, str], ...]:
    """Kapsam çiftleri. Eksenler ayrı listeler olarak çaprazlanmaz; aynı sıradaki çiftler tutulur."""
    raw = tuple(getattr(principal, "kapsam", ()) or ())
    if raw:
        return raw
    if not principal.sektor or not principal.firma or len(principal.sektor) != len(principal.firma):
        return ()
    return tuple(zip(principal.sektor, principal.firma))


def has_tum(principal: Principal) -> bool:
    return any(sektor == TUM and firma == TUM for sektor, firma in principal_pairs(principal))


def scope_matches(principal: Principal, sektors, firmas) -> bool:
    sector_set = {str(item) for item in (sektors or [])}
    firm_set = {str(item) for item in (firmas or [])}
    return _pair_sees(principal_pairs(principal), sector_set, firm_set)


def record_pairs(sektors, firmas) -> tuple[tuple[str, str], ...] | None:
    """Aynı sıradaki çiftler. Uzunluklar eşit değilse eksenler çaprazlanmaz."""
    sectors = [str(item) for item in (sektors or [])]
    firms = [str(item) for item in (firmas or [])]
    if not sectors or not firms or len(sectors) != len(firms):
        return None
    return tuple(zip(sectors, firms))


def write_pair_ok(principal: Principal, sektors, firmas) -> bool:
    """Yazılan her çift, principal çiftlerinden biriyle tam eşleşir. `tum`/`tum` hepsini yazar."""
    owned = principal_pairs(principal)
    if any(sektor == TUM and firma == TUM for sektor, firma in owned):
        return True
    target = record_pairs(sektors, firmas)
    if not owned or target is None:
        return False
    for sektor, firma in target:
        if not any((own_s == TUM or own_s == sektor) and (own_f == TUM or own_f == firma) for own_s, own_f in owned):
            return False
    return True


def require_write_pair(principal: Principal, sektors, firmas) -> None:
    """SKU, lokasyon, org, ambalaj ve ana veri yazması bu kapıdan geçer."""
    if not write_pair_ok(principal, sektors, firmas):
        raise MdormError("KAPSAM", "Bu kapsamda yazma yok.", 403)


def scope_sql(principal: Principal, sector_col: str = "scope_sektor", firm_col: str = "scope_firma") -> tuple[str, dict]:
    """Boş kapsam `false` döner. Çiftler çapraz çarpılmaz. `tum` o boyutta süzmez."""
    pairs = principal_pairs(principal)
    if not pairs:
        return "false", {}
    parts: list[str] = []
    params: dict = {}
    for index, (sektor, firma) in enumerate(pairs):
        parts.append(
            f"((:k_s{index} = 'tum' OR :k_s{index} = ANY({sector_col})) AND (:k_f{index} = 'tum' OR :k_f{index} = ANY({firm_col})))"
        )
        params[f"k_s{index}"] = sektor
        params[f"k_f{index}"] = firma
    return "(" + " OR ".join(parts) + ")", params


def is_group_reader(principal: Principal) -> bool:
    return bool(set(principal.roles) & GROUP_READ_ROLES)


def annotate_merge(session, row: dict) -> dict:
    data = dict(row)
    if str(data.get("subject_type") or "") != "merge" or data.get("merge_scopes") is not None:
        return data
    parties = session.execute(
        text(
            """
            SELECT p.scope_sektor, p.scope_firma
            FROM merge_record m
            JOIN party p ON p.id IN (m.survivor_id, m.source_id)
            WHERE m.id = :id
            """
        ),
        {"id": data.get("subject_id")},
    ).all()
    data["merge_scopes"] = [(party.scope_sektor, party.scope_firma) for party in parties]
    return data


def bt_onay_gorevi(row: dict) -> bool:
    """BT ekranı yalnız boş kapsam ve hesap görevini gösterir. İş kaydı bu listeye girmez."""
    payload = row.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}
    entity = str(row.get("entity_type") or "")
    subject = str(row.get("subject_type") or "")
    if payload.get("bos_kapsam") is True or entity == "bos_kapsam":
        return True
    return entity in {"hesap", "kullanici", "app_user"} or subject in {"hesap", "kullanici", "app_user"}


def task_visible(principal: Principal, row: dict) -> bool:
    """Onay kuyruğu. Boş kapsam hiçbir görevi görmez. Atanmış olmak kapsamı aşmaz."""
    subject = str(row.get("subject_type") or "")
    if subject == "change_request":
        payload = row.get("payload") or {}
        if isinstance(payload, dict) and bt_onay_gorevi(row):
            return principal.has("BT_YONETICISI") or has_tum(principal)
    if principal.has("BT_YONETICISI") or not principal_pairs(principal):
        return False
    if subject == "change_request":
        payload = row.get("payload") or {}
        if not isinstance(payload, dict):
            return False
        return scope_matches(principal, payload.get("scope_sektor"), payload.get("scope_firma"))
    if subject == "merge":
        scopes = row.get("merge_scopes")
        if not scopes:
            return False
        return all(scope_matches(principal, sectors, firms) for sectors, firms in scopes)
    if subject == "oznitelik":
        return principal.has("ANA_VERI_BIRIMI") or has_tum(principal)
    if subject.startswith("rule"):
        scope = row.get("rule_scope") or {}
        if not isinstance(scope, dict):
            return False
        sektors = scope.get("sektor") or []
        firmas = scope.get("firma") or []
        if sektors or firmas:
            return can_see(principal, sektors, firmas)
        return has_tum(principal) and (
            is_group_reader(principal) or principal.has("KURAL_SAHIBI") or principal.has("BAGIMSIZ_GOZDEN_GECIREN")
        )
    if "scope_sektor" in row or "scope_firma" in row:
        return can_see(principal, row.get("scope_sektor"), row.get("scope_firma"))
    return has_tum(principal)


def hukuk_tenant_visible(principal: Principal, sektors, firmas) -> bool:
    """Hukuk kaydı sektör/firma çiftiyle eşleşir. Eksenler çaprazlanmaz. Boş kapsam görmez."""
    if not principal.has("HUKUK"):
        return False
    return scope_matches(principal, sektors, firmas)


def can_see(principal: Principal, sektors, firmas) -> bool:
    if not principal.can_read_business():
        return False
    return scope_matches(principal, sektors, firmas)
