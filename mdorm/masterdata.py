"""Ürün, organizasyon, konum, sözleşme kartı ve birleştirme.

MDM-F-005 MDM-F-006 MDM-F-008 MDM-F-009 MDM-F-016 MDM-F-028 MDM-F-029 MDM-F-030 MDM-F-033

Kataloglar boş başlar. Eksik eklerdeki tür listesi yüklenmez.
"""

from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from mdorm.anaveri import approve_master, create_master, require_approved
from mdorm.auditlog import append_audit
from mdorm.engines import derive_sku
from mdorm.errors import MdormError
from mdorm.jsonutil import sha256_text
from mdorm.party import _new_id, _outbox
from mdorm.security import Principal
from mdorm.sozlesme_kart import create_contract_card


def require_catalog(session: Session, list_code: str, value_code: str) -> None:
    """Katalog denetimi. Değer yoksa ya da iş birimi teyit etmediyse kesin değer sayılmaz."""
    teyit = session.execute(
        text("SELECT teyit FROM configurable_value WHERE list_code = :list AND value_code = :value"),
        {"list": list_code, "value": value_code},
    ).scalar()
    if teyit is None:
        raise MdormError(
            "KATALOG_YOK",
            f"{list_code} kataloğunda {value_code} yok. Eksik ekten değer üretilmedi.",
            409,
            {"liste": list_code},
        )
    if not teyit:
        raise MdormError(
            "KATALOG_TEYITSIZ",
            f"{list_code} kataloğunda {value_code} iş birimi teyidi bekliyor. Teyitsiz değer kesin kural sayılmadı.",
            409,
            {"liste": list_code},
        )


def add_catalog_value(
    session: Session, principal: Principal, list_code: str, value_code: str, label: str, teyit: bool = True
) -> dict:
    """Değer ekler ya da var olan değerin teyit durumunu günceller. Etiket ilk yazıldığı gibi kalır."""
    if not principal.has("VERI_PLATFORMU") and not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Katalog değerini platform veya ana veri birimi yazar.", 403)
    if not list_code or not value_code or not label:
        raise MdormError("KATALOG", "Liste, değer ve etiket zorunlu.", 422)
    if not isinstance(teyit, bool):
        raise MdormError("KATALOG", "teyit true ya da false olmalıdır.", 422)
    session.execute(
        text(
            """
            INSERT INTO configurable_value (list_code, value_code, label, teyit)
            VALUES (:list, :value, :label, :teyit)
            ON CONFLICT (list_code, value_code) DO UPDATE SET teyit = EXCLUDED.teyit
            """
        ),
        {"list": list_code, "value": value_code, "label": label, "teyit": teyit},
    )
    return {"list_code": list_code, "value_code": value_code, "teyit": teyit}


def create_product_bundle(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Ürün kaydını veri sorumlusu açar.", 403)
    product_code = str(body.get("product_code") or "").strip()
    packaging_code = str(body.get("packaging_code") or "").strip()
    firmas = [str(item) for item in body.get("scope_firma") or []]
    sektors = [str(item) for item in body.get("scope_sektor") or []]
    if not firmas or not sektors:
        raise MdormError("KAPSAM_ZORUNLU", "Ürün firma ve sektör kapsamı zorunludur.", 422)
    sku = derive_sku(product_code, packaging_code)
    valid_from = body.get("valid_from") or now.date().isoformat()
    product = create_master(
        session,
        table="product",
        entity_type="product",
        payload={
            "code": product_code,
            "title": body.get("title") or product_code,
            "valid_from": valid_from,
            "valid_to": None,
            "scope_firma": firmas,
            "scope_sektor": sektors,
        },
        principal=principal,
        now=now,
        columns=("code", "title", "valid_from", "valid_to", "scope_firma", "scope_sektor"),
    )
    packaging = create_master(
        session,
        table="packaging",
        entity_type="packaging",
        payload={"code": packaging_code, "title": body.get("packaging_title") or packaging_code},
        principal=principal,
        now=now,
        columns=("code", "title"),
    )
    created = create_master(
        session,
        table="sku",
        entity_type="sku",
        payload={"product_id": product["id"], "packaging_id": packaging["id"], "code": sku},
        principal=principal,
        now=now,
        columns=("product_id", "packaging_id", "code"),
    )
    _outbox(session, "product.sku_created", created["id"], {"sku": sku, "product_code": product_code, "packaging_code": packaging_code}, correlation_id, now)
    return {"sku_id": created["id"], "sku": sku, "product_id": product["id"], "status": created["status"]}


def approve_product_bundle(session: Session, sku_id: str, principal: Principal, now: datetime) -> dict:
    row = session.execute(
        text("SELECT id, product_id, packaging_id FROM sku WHERE id = :id"),
        {"id": sku_id},
    ).mappings().one_or_none()
    if row is None:
        raise MdormError("YOK", "SKU yok.", 404)
    approve_master(session, table="product", entity_type="product", row_id=row["product_id"], principal=principal, now=now)
    approve_master(session, table="packaging", entity_type="packaging", row_id=row["packaging_id"], principal=principal, now=now)
    approved = approve_master(session, table="sku", entity_type="sku", row_id=sku_id, principal=principal, now=now)
    return {"sku_id": sku_id, "sku": approved["code"], "product_id": row["product_id"], "status": approved["status"]}


def create_org_unit(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str) -> dict:
    from mdorm.api import govde_zorunlu

    govde_zorunlu(body, "title")
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Organizasyon kaydını veri sorumlusu açar.", 403)
    number = session.execute(text("SELECT count(*) FROM org_unit")).scalar() or 0
    code = f"ORG-{int(number) + 1:06d}"
    created = create_master(
        session,
        table="org_unit",
        entity_type="org_unit",
        payload={
            "code": code,
            "title": body["title"],
            "parent_id": body.get("parent_id"),
            "managerial": Jsonb(body.get("managerial") or {}),
            "legal": Jsonb(body.get("legal") or {}),
            "financial": Jsonb(body.get("financial") or {}),
            "physical": Jsonb(body.get("physical") or {}),
            "valid_from": body.get("valid_from") or now.date().isoformat(),
            "valid_to": None,
            "scope_sektor": body.get("scope_sektor"),
            "scope_firma": body.get("scope_firma"),
        },
        principal=principal,
        now=now,
        columns=("code", "title", "parent_id", "managerial", "legal", "financial", "physical", "valid_from", "valid_to"),
    )
    _outbox(session, "org.unit_changed", created["id"], {"code": code}, correlation_id, now)
    return {"id": created["id"], "code": code, "status": created["status"]}


def approve_org_unit(session: Session, unit_id: str, principal: Principal, now: datetime) -> dict:
    approved = approve_master(session, table="org_unit", entity_type="org_unit", row_id=unit_id, principal=principal, now=now)
    return {"id": approved["id"], "code": approved["code"], "status": approved["status"]}


def create_location(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    """Eski /v1/locations yazımı. Taslak açar; onay /v1/anaveri/lokasyonlar/{id}/onayla yolundadır."""
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Lokasyon kaydını veri sorumlusu açar.", 403)
    for field in ("code", "city", "district"):
        if not body.get(field):
            raise MdormError("LOKASYON", f"{field} zorunlu.", 422)
    created = create_master(
        session,
        table="location",
        entity_type="location",
        payload={
            "code": body["code"],
            "city": body["city"],
            "district": body["district"],
            "neighborhood": body.get("neighborhood"),
            "street": body.get("street"),
            "building": body.get("building"),
            "postal_code": body.get("postal_code"),
            "location_kind": body.get("location_kind") or "DIGER",
            "party_id": body.get("party_id"),
            "org_unit_id": body.get("org_unit_id"),
            "scope_sektor": body.get("scope_sektor"),
            "scope_firma": body.get("scope_firma"),
        },
        principal=principal,
        now=now,
        columns=(
            "code",
            "city",
            "district",
            "neighborhood",
            "street",
            "building",
            "postal_code",
            "location_kind",
            "party_id",
            "org_unit_id",
        ),
    )
    return {"id": created["id"], "code": created["code"], "status": created["status"]}


def _kart_cagir(session: Session, principal: Principal, sql: str, params: dict) -> None:
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    try:
        session.execute(text(sql), params)
    except DBAPIError as exc:
        mesaj = str(getattr(exc, "orig", exc))
        if "kart kapi" in mesaj or "istek yok" in mesaj:
            raise MdormError("KAPI", "Kapı geçişi yazılamadı.", 409) from exc
        raise


def create_contract(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    """Eski /v1/contracts yazımı. Taslak açar; kapıdan önce dört göz onayı gerekir."""
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Sözleşme kartını veri sorumlusu açar.", 403)
    require_catalog(session, "SOZLESME_TURU", str(body.get("type_code") or ""))
    created = create_contract_card(session, body, principal, now)
    excerpt = str(body.get("excerpt") or "")
    if excerpt:
        session.execute(
            text("INSERT INTO contract_clause (id, contract_id, clause_no, quote_sha256, excerpt) VALUES (:id, :contract, :no, :sha, :excerpt)"),
            {"id": _new_id(), "contract": created["id"], "no": body.get("clause_no") or "1", "sha": sha256_text(excerpt), "excerpt": excerpt},
        )
    return {"id": created["id"], "status": created["status"]}


def pass_gate(session: Session, principal: Principal, contract_id: str, gate: str, now: datetime) -> dict:
    row = session.execute(text("SELECT * FROM contract_card WHERE id = :id"), {"id": contract_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    if gate == "KAPI1":
        if row["status"] == "TASLAK":
            raise MdormError("DORT_GOZ", "Taslak sözleşme dört göz onayı olmadan kapıya girmez.", 409)
        if not principal.has("HUKUK"):
            raise MdormError("YETKI", "Kapı 1 hukuk onayını ister.", 403)
        if principal.sub == row["party_a"]:
            raise MdormError("DORT_GOZ", "Taraf kartı onaylayamaz.", 403)
        _kart_cagir(session, principal, "SELECT mdorm_kart_kapi(:id, 'KAPI1')", {"id": contract_id})
        _outbox(session, "contract.card_updated", contract_id, {"status": "KAPI2_BEKLIYOR", "kapi": "KAPI1"}, "sozlesme", now)
        return {"id": contract_id, "status": "KAPI2_BEKLIYOR"}
    if gate != "KAPI2":
        raise MdormError("KAPI", "Kapı KAPI1 veya KAPI2 olmalıdır.", 422)
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Kapı 2 ana veri birimini ister.", 403)
    if row["status"] == "TASLAK" or not row["approved_by"]:
        raise MdormError("DORT_GOZ", "Onaysız kart yürürlüğe girmez.", 409)
    if row["status"] != "KAPI2_BEKLIYOR" or row["gate1"] != "GECTI":
        raise MdormError("KAPI", "Kapı 2, kapı 1 geçmeden açılmaz.", 409)
    if row["valid_to"] is not None and row["valid_to"] < now.date():
        raise MdormError("KAPI", "Süresi bitmiş sözleşme yürürlüğe girmez.", 409)
    _kart_cagir(session, principal, "SELECT mdorm_kart_kapi(:id, 'KAPI2')", {"id": contract_id})
    _outbox(session, "contract.card_updated", contract_id, {"status": "YURURLUKTE", "kapi": "KAPI2"}, "sozlesme", now)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SOZLESME_KAPI2", object_ref=f"contract:{contract_id}", detail={})
    return {"id": contract_id, "status": "YURURLUKTE"}


def request_merge(session: Session, principal: Principal, survivor_id: str, source_id: str, reason: str, now: datetime) -> dict:
    if survivor_id == source_id:
        raise MdormError("BIRLESTIRME", "Kayıt kendisiyle birleştirilemez.", 422)
    first, second = sorted((survivor_id, source_id))
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:first)), pg_advisory_xact_lock(hashtext(:second))"),
        {"first": first, "second": second},
    )
    if not reason or len(reason) < 3:
        raise MdormError("GEREKCE", "Gerekçe zorunlu.", 422)
    for party_id in (survivor_id, source_id):
        status = session.execute(text("SELECT status FROM party WHERE id = :id"), {"id": party_id}).scalar()
        if status != "AKTIF":
            raise MdormError("PARTY_YOK", "Birleştirme yalnız aktif kayıtlar içindir.", 422)
    open_merge = session.execute(
        text("SELECT id FROM merge_record WHERE source_id = :id AND status = 'ONAY_BEKLIYOR'"),
        {"id": source_id},
    ).scalar()
    if open_merge:
        raise MdormError("BIRLESTIRME", "Bu kaynak için bekleyen birleştirme var.", 409)
    merge_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO merge_record (id, survivor_id, source_id, status, requested_by, reason, created_at, prior_source_status)
            VALUES (:id, :survivor, :source, 'ONAY_BEKLIYOR', :actor, :reason, :now, 'AKTIF')
            """
        ),
        {"id": merge_id, "survivor": survivor_id, "source": source_id, "actor": principal.sub, "reason": reason, "now": now},
    )
    task_id = _new_id()
    session.execute(
        text("INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, requested_by) VALUES (:id, 'merge', :subject, 'ANA_VERI_BIRIMI', 'BEKLIYOR', :now, :actor)"),
        {"id": task_id, "subject": merge_id, "now": now, "actor": principal.sub},
    )
    return {"id": merge_id, "gorev": task_id}


def apply_merge(session: Session, principal: Principal, task: dict, now: datetime, correlation_id: str) -> dict:
    row = session.execute(text("SELECT * FROM merge_record WHERE id = :id"), {"id": task["subject_id"]}).mappings().one()
    if principal.sub == row["requested_by"]:
        raise MdormError("DORT_GOZ", "Birleştirmeyi açan onaylayamaz.", 403, {"kural": "BRM18-007"})
    session.execute(text("UPDATE party SET status = 'PASIF' WHERE id = :id"), {"id": row["source_id"]})
    session.execute(
        text("UPDATE merge_record SET status = 'BIRLENDI', approved_by = :actor WHERE id = :id"),
        {"actor": principal.sub, "id": row["id"]},
    )
    _outbox(session, "party.merged", row["survivor_id"], {"survivor_id": row["survivor_id"], "source_id": row["source_id"]}, correlation_id, now)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="PARTY_BIRLENDI", object_ref=f"merge:{row['id']}", detail={"kaynak": row["source_id"]})
    return {"durum": "BIRLENDI", "id": row["id"], "source_id": row["source_id"]}


def replace_clause(session: Session, principal: Principal, contract_id: str, excerpt: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Hüküm metnini veri sorumlusu veya hukuk yazar.", 403)
    row = session.execute(text("SELECT gate1, gate2 FROM contract_card WHERE id = :id"), {"id": contract_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    if not excerpt or len(excerpt.strip()) < 3:
        raise MdormError("HUKUM", "Hüküm alıntısı zorunlu.", 422)
    digest = sha256_text(excerpt.strip())
    session.execute(
        text(
            """
            INSERT INTO contract_clause (id, contract_id, clause_no, quote_sha256, excerpt)
            VALUES (:id, :contract, '1', :sha, :excerpt)
            """
        ),
        {"id": _new_id(), "contract": contract_id, "sha": digest, "excerpt": excerpt.strip()},
    )
    dropped = row["gate1"] == "GECTI"
    if dropped:
        _kart_cagir(session, principal, "SELECT mdorm_kart_metin_dus(:id)", {"id": contract_id})
    _outbox(session, "contract.card_updated", contract_id, {"metin_degisti": True, "onay_dustu": dropped, "sha256": digest}, "sozlesme", now)
    return {"id": contract_id, "onay_dustu": dropped, "sha256": digest}


def create_category(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Kategori kaydını veri sorumlusu açar.", 403)
    level = int(body.get("level") or 0)
    if level not in {1, 2, 3, 4}:
        raise MdormError("KATEGORI", "Kategori seviyesi 1 ile 4 arasındadır.", 422)
    sector = str(body.get("sector_code") or "").strip()
    if level < 4 and sector:
        raise MdormError("KATEGORI", "Seviye 1–3 grup ortaktır. Sektör kodu yazılmaz.", 422)
    if level == 4 and not sector:
        raise MdormError("KATEGORI", "Seviye 4 iş koluna özgüdür. Sektör kodu zorunlu.", 422)
    parent_id = body.get("parent_id")
    if level == 1 and parent_id:
        raise MdormError("KATEGORI", "Seviye 1 üst kategori almaz.", 422)
    if level > 1:
        parent = session.execute(text("SELECT level FROM category WHERE id = :id"), {"id": parent_id}).one_or_none()
        if parent is None or int(parent.level) != level - 1:
            raise MdormError("KATEGORI", "Üst kategori bir önceki seviyede olmalıdır.", 422)
    code = str(body.get("code") or "").strip()
    title = str(body.get("title") or "").strip()
    if not code or not title:
        raise MdormError("KATEGORI", "Kod ve başlık zorunlu.", 422)
    category_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO category (
              id, code, title, level, parent_id, sector_code, status, version, valid_from, recorded_at
            ) VALUES (
              :id, :code, :title, :level, :parent, :sector, 'AKTIF', 1, :valid_from, :now
            )
            """
        ),
        {
            "id": category_id,
            "code": code,
            "title": title,
            "level": level,
            "parent": parent_id,
            "sector": sector or None,
            "valid_from": body.get("valid_from") or now.date(),
            "now": now,
        },
    )
    return {"id": category_id, "code": code, "level": level}


def map_logo_org(session: Session, principal: Principal, body: dict) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Logo eşlemesini veri sorumlusu yazar.", 403)
    codes = {key: str(body.get(key) or "").strip() for key in ("workplace", "department", "factory", "warehouse", "cost_center")}
    if not any(codes.values()):
        raise MdormError("ESLEME_YOK", "12b şablonu ekte yok. Boş Logo kodu uydurulmadı.", 409)
    require_approved(session, "org_unit", str(body.get("org_id") or ""), frozenset({"ONAYLI"}))
    if not str(body.get("firma_no") or "").strip():
        raise MdormError("FIRMA", "Firma numarası zorunlu.", 422)
    map_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO logo_org_map (id, org_id, firma_no, workplace, department, factory, warehouse, cost_center)
            VALUES (:id, :org, :firma, :workplace, :department, :factory, :warehouse, :cost_center)
            """
        ),
        {"id": map_id, "org": body["org_id"], "firma": str(body["firma_no"]).strip(), **codes},
    )
    return {"id": map_id}


def list_products(session: Session, principal: Principal | None = None) -> list[dict]:
    params: dict = {}
    where = ""
    filters = []
    if principal is not None:
        from mdorm.scope import scope_sql

        fragment, scope_params = scope_sql(principal, "p.scope_sektor", "p.scope_firma")
        filters.append(fragment)
        params.update(scope_params)
    filters.append("p.status = 'ONAYLI'")
    filters.append("s.status = 'ONAYLI'")
    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    rows = session.execute(
        text(
            f"""
            SELECT s.id, s.code AS sku, p.id AS product_id, p.code AS product_code, g.code AS packaging_code,
                   p.title, p.status, p.scope_sektor, p.scope_firma
            FROM sku s
            JOIN product p ON p.id = s.product_id
            JOIN packaging g ON g.id = s.packaging_id
            {where}
            ORDER BY s.code
            """
        ),
        params,
    ).mappings()
    return [dict(row) for row in rows]


def list_org_units(session: Session, as_of: datetime | None, principal: Principal | None = None) -> list[dict]:
    from mdorm.scope import scope_sql

    fragment, params = ("true", {})
    if principal is not None:
        fragment, params = scope_sql(principal, "scope_sektor", "scope_firma")
    if as_of is None:
        sql = f"""
            SELECT id, code, title, status, version, valid_from, valid_to, managerial, legal, financial, physical
            FROM org_unit
            WHERE status = 'ONAYLI' AND {fragment}
            ORDER BY code
        """
    else:
        sql = f"""
            SELECT id, code, title, status, version, valid_from, valid_to, managerial, legal, financial, physical
            FROM org_unit
            WHERE status = 'ONAYLI'
              AND valid_from <= CAST(:as_of AS date)
              AND (valid_to IS NULL OR valid_to > CAST(:as_of AS date))
              AND recorded_at <= :as_of
              AND {fragment}
            ORDER BY code
        """
        params = {**params, "as_of": as_of}
    rows = session.execute(text(sql), params).mappings()
    return [dict(row) for row in rows]


def list_locations(session: Session, durum: str = "ONAYLI", principal: Principal | None = None) -> list[dict]:
    if durum not in {"ONAYLI", "TASLAK", "HEPSI"}:
        raise MdormError("DURUM", "Lokasyon listesi ONAYLI, TASLAK veya HEPSI ister.", 422)
    from mdorm.scope import scope_sql

    fragment, params = ("true", {})
    if principal is not None:
        fragment, params = scope_sql(principal, "scope_sektor", "scope_firma")
    if durum == "HEPSI":
        sql = f"SELECT id, code, city, district, neighborhood, street, building, postal_code, status FROM location WHERE {fragment} ORDER BY code"
    else:
        sql = f"SELECT id, code, city, district, neighborhood, street, building, postal_code, status FROM location WHERE status = :durum AND {fragment} ORDER BY code"
        params = {**params, "durum": durum}
    rows = session.execute(text(sql), params).mappings()
    return [dict(row) for row in rows]


def list_refdata(session: Session, list_code: str) -> list[dict]:
    rows = session.execute(
        text("SELECT value_code, label, teyit FROM configurable_value WHERE list_code = :list ORDER BY value_code"),
        {"list": list_code},
    ).mappings()
    return [dict(row) for row in rows]


def unmerge(session: Session, principal: Principal, merge_id: str, now: datetime, correlation_id: str) -> dict:
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Ayırmayı ana veri birimi yapar.", 403)
    row = session.execute(text("SELECT * FROM merge_record WHERE id = :id"), {"id": merge_id}).mappings().one_or_none()
    if row is None or row["status"] != "BIRLENDI":
        raise MdormError("BIRLESTIRME", "Birleşmiş kayıt yok.", 404)
    if principal.sub in {row["approved_by"], row["requested_by"]}:
        raise MdormError("DORT_GOZ", "Birleştirmeyi açan veya onaylayan ayıramaz.", 403)
    session.execute(text("UPDATE party SET status = 'AKTIF' WHERE id = :id"), {"id": row["source_id"]})
    session.execute(
        text("UPDATE merge_record SET status = 'AYRILDI', unmerged_by = :actor, unmerged_at = :now WHERE id = :id"),
        {"actor": principal.sub, "now": now, "id": merge_id},
    )
    _outbox(session, "party.unmerged", row["source_id"], {"merge_id": merge_id, "source_id": row["source_id"]}, correlation_id, now)
    return {"durum": "AYRILDI", "source_id": row["source_id"]}
